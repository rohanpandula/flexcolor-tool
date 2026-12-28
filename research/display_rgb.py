"""Optional display conversion for the original Negative RGB standard recipe.

Use the archived Flextight Input profile, with the camera and metering
stages unchanged. This is a Little CMS comparison, independent of the
native FlexColor renderer and its host's working space preferences.
"""

from __future__ import annotations

from contextlib import contextmanager
import ctypes as ct
from ctypes.util import find_library
import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from flexcolor.inversion import (
    _c519_outer_negative_lut,
    apply_c519_post_lut_color_controls,
)
from flexcolor.scanner_curves import highshadow_curve_lut
from flexcolor.selected_graph import selected_curve_graph

INPUT_SHA = "f436a3fcd80aada10709bb64f0f0895a265d0b87596c90f72f8517768470d79f"
SRGB_SHA = "2b3aa1645779a9e634744faf9b01e9102b0c9b88fd6deced7934df86b949af7e"
SRGB_PROFILE = Path("/System/Library/ColorSync/Profiles/sRGB Profile.icc")
# Little CMS header lcms2.h, interleaved native-endian RGB words.
TYPE_RGB_16 = (4 << 16) | (3 << 3) | 2
NO_OPTIMIZE = 0x0100


def _profile(path, expected):
    with Path(path).open("rb") as stream:
        data = stream.read(1_000_001)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"unexpected color profile in {path}")
    return data


def _engine():
    name = find_library("lcms2")
    if not name:
        raise ValueError("display conversion needs Little CMS 2 (lcms2)")
    lib = ct.CDLL(name)
    ptr, word = ct.c_void_p, ct.c_uint32
    for key, output, inputs in (
        ("cmsOpenProfileFromMem", ptr, [ptr, word]),
        ("cmsCloseProfile", ct.c_int, [ptr]),
        ("cmsCreateTransform", ptr, [ptr, word, ptr, word, word, word]),
        ("cmsDeleteTransform", None, [ptr]),
        ("cmsDoTransform", None, [ptr, ptr, ptr, word]),
        ("cmsGetEncodedCMMversion", word, []),
    ):
        fn = getattr(lib, key)
        fn.argtypes = inputs
        fn.restype = output
    return lib


def check_rgb14(a):
    if (
        not isinstance(a, np.ndarray)
        or a.ndim != 3
        or a.shape[-1] != 3
        or not a.size
        or a.dtype != np.uint16
        or a.size // 3 >= 2**32
        or a.max() > 16383
    ):
        raise ValueError("expected a nonempty uint16 RGB14 image")


def transfer_stages(sample, setup, view8):
    """Compare image codes at four stages on the same unrotated grid.

    Use this diagnostic only with standard(), whose preset checks also
    guarantee the identity Gamma child and ordinary stretch endpoints.
    """
    from research.raw_auto import LUMA

    check_rgb14(sample)
    if view8.shape != sample.shape or view8.dtype != np.uint8:
        raise ValueError("display readings require the corresponding RGB8 sample")
    identity = np.arange(16384, dtype=np.uint16)
    outer = _c519_outer_negative_lut()
    levels = np.stack(
        [
            highshadow_curve_lut(identity, lo, hi)[outer]
            for lo, hi in zip(setup["Shadow"][1:], setup["Highlight"][1:])
        ]
    )
    indices = (np.arange(3), sample)
    tone = selected_curve_graph(setup)[indices]
    color = apply_c519_post_lut_color_controls(tone, saturation=15)

    def stats(image):
        gray = image @ LUMA
        return dict(
            median_y=round(float(np.median(gray)), 3),
            fraction_below_8=round(float(np.mean(gray < 8)), 6),
            fraction_above_247=round(float(np.mean(gray > 247)), 6),
        )

    return dict(
        sample_pixels=sample.size // 3,
        after_inversion_and_levels=stats(levels[indices] >> 6),
        after_standard_tone=stats(tone >> 6),
        after_saturation=stats(color >> 6),
        after_profile=stats(view8),
    )


class Display:
    def __init__(self, lib, op, profile):
        self.lib = lib
        self.op = op
        self.profile = profile
        self.version = lib.cmsGetEncodedCMMversion()

    def convert(self, rgb14):
        """Expand 14 bits by repeating the high bits, then transform to sRGB."""
        if not self.op:
            raise ValueError("color transform already closed")
        check_rgb14(rgb14)
        src = np.ascontiguousarray((rgb14 << 2) | (rgb14 >> 12))
        dst = np.empty_like(src)
        self.lib.cmsDoTransform(
            self.op, src.ctypes.data, dst.ctypes.data, src.size // 3
        )
        return dst

    def standard(self, pixels, setup):
        """Retain the preset Gray and Gamma. Do not apply sharpening."""
        if (
            setup.get("InputProfile", {}).get("Name") != "Flextight Input"
            or setup.get("Convert") is not True
            or setup.get("FilmType") != 1
            or setup.get("Saturation") != 15
            or setup.get("Lightness") != 0
            or setup.get("ApplyCC") is not True
            or setup.get("ColorCorr") != [0] * 36
            or setup.get("Gray") != [128, 94, 92, 90]
            or setup.get("Gamma") != 2
            or setup.get("EnhancedShadow", False)
            or setup.get("DotColor") != [0] * 7 + [255] * 7
            or setup.get("ApplyHistogram") is not True
            or len(setup.get("Gradations", [])) != 7
            or any(
                [(p["X"], p["Y"]) for p in c["Points"]] != [(0, 0), (255, 255)]
                for c in setup["Gradations"]
            )
        ):
            raise ValueError("expected the original standard negative color controls")
        check_rgb14(pixels)
        tables = selected_curve_graph(setup)
        result = np.empty(pixels.shape, dtype=np.uint16)
        channels = np.arange(3)
        for start in range(0, len(pixels), 96):
            rows = slice(start, start + 96)
            tone = tables[channels, pixels[rows]]
            corrected = apply_c519_post_lut_color_controls(tone, saturation=15)
            result[rows] = self.convert(corrected)
        return result

    def save_new(self, path, rgb16):
        """Publish a complete tagged TIFF16 or PNG8. Existing names are refused."""
        if (
            rgb16.dtype != np.uint16
            or rgb16.ndim != 3
            or rgb16.shape[-1] != 3
            or not rgb16.size
            or path.suffix.lower() not in (".png", ".tif", ".tiff")
        ):
            raise ValueError("choose a new RGB PNG or TIFF output")
        with NamedTemporaryFile(dir=path.parent, suffix=path.suffix) as tmp:
            if path.suffix.lower() == ".png":
                from PIL import Image

                Image.fromarray((rgb16 >> 8).astype("u1")).save(
                    tmp, format="PNG", icc_profile=self.profile
                )
            else:
                import tifffile

                tifffile.imwrite(
                    tmp.name,
                    np.ascontiguousarray(rgb16),
                    photometric="rgb",
                    iccprofile=self.profile,
                    metadata=None,
                )
            tmp.flush()
            try:
                os.link(tmp.name, path)
            except FileExistsError as exc:
                raise ValueError(
                    f"output already exists, choose another filename ({path})"
                ) from exc


@contextmanager
def display_transform(archive, destination=SRGB_PROFILE):
    """Keep the pinned profile blobs alive through all native operations."""
    incoming = _profile(Path(archive) / "Flextight_Input.icc", INPUT_SHA)
    outgoing = _profile(destination, SRGB_SHA)
    lib = _engine()
    handles = []
    display = None
    try:
        for data in (incoming, outgoing):
            handle = lib.cmsOpenProfileFromMem(data, len(data))
            if not handle:
                raise ValueError("cannot open the required ICC profile")
            handles.append(handle)
        op = lib.cmsCreateTransform(
            handles[0], TYPE_RGB_16, handles[1], TYPE_RGB_16, 0, NO_OPTIMIZE
        )
        if not op:
            raise ValueError("cannot build the scanner to sRGB transform")
        display = Display(lib, op, outgoing)
        yield display
    finally:
        if display:
            lib.cmsDeleteTransform(display.op)
            display.op = None
        for handle in handles:
            lib.cmsCloseProfile(handle)
