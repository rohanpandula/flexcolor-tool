"""Input adapters that emit explicit linear-RGB signal-space contracts."""

from __future__ import annotations

from contextlib import contextmanager
import itertools
import math
from pathlib import Path
import re
from typing import Sequence

import numpy as np

from .inversion import LINEAR_TIFF_PREPROCESSING_REVISION, LinearRGB


_AXES = ("r", "g", "b")
_AXIS_ORDERS = frozenset("".join(order) for order in itertools.permutations(_AXES))
_RAW_LINEAR_PREPROCESSING_VERSION = 1
_RGB_LIGHT_PREPROCESSING_VERSION = 2
_LINEAR_TIFF_UPSTREAM_REVISION = re.compile(
    r"[A-Za-z0-9](?:[A-Za-z0-9._+-]{0,126}[A-Za-z0-9])?"
)
_UNHANDLED_LINEAR_TIFF_TAGS = {
    301: "TransferFunction",
    318: "WhitePoint",
    319: "PrimaryChromaticities",
    340: "SMinSampleValue",
    341: "SMaxSampleValue",
    342: "TransferRange",
    532: "ReferenceBlackWhite",
    34675: "InterColorProfile",
    40961: "ColorSpace",
    42240: "Gamma",
    50712: "LinearizationTable",
    50713: "BlackLevelRepeatDim",
    50714: "BlackLevel",
    50715: "BlackLevelDeltaH",
    50716: "BlackLevelDeltaV",
    50717: "WhiteLevel",
    50721: "ColorMatrix1",
    50722: "ColorMatrix2",
    50723: "CameraCalibration1",
    50724: "CameraCalibration2",
    50725: "ReductionMatrix1",
    50726: "ReductionMatrix2",
    50727: "AnalogBalance",
    50728: "AsShotNeutral",
    50729: "AsShotWhiteXY",
    50940: "ProfileToneCurve",
    50964: "ForwardMatrix1",
    50965: "ForwardMatrix2",
    51008: "OpcodeList1",
    51009: "OpcodeList2",
    51022: "OpcodeList3",
}


@contextmanager
def _decoded_raw(rawpy_module, path):
    """Open a RAW and translate decoder failures into the adapter contract."""
    try:
        with rawpy_module.imread(str(path)) as raw:
            yield raw
    except (
        rawpy_module.LibRawError, rawpy_module.NotSupportedError, OSError,
    ) as error:
        raise ValueError(
            f"cannot decode RAW {Path(path)}: {type(error).__name__}: {error}"
        ) from error


def _tag_text(tags, code):
    tag = tags.get(code)
    if tag is None:
        return None
    value = tag.value
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="strict")
    value = " ".join(str(value).split())
    return value or None


def _raw_camera_model(path):
    """Read a stable camera identity from the TIFF-family RAW container."""
    try:
        import tifffile
    except ImportError as error:
        raise ImportError("Sony/DNG input needs tifffile for camera provenance") from error
    try:
        with tifffile.TiffFile(path) as tiff:
            tags = tiff.pages[0].tags
            unique = _tag_text(tags, 50708)  # DNG UniqueCameraModel
            make = _tag_text(tags, 271)
            model = _tag_text(tags, 272)
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError("RAW does not expose readable camera-model provenance") from error
    identity = unique or model
    if identity and make and not identity.casefold().startswith(make.casefold()):
        identity = f"{make} {identity}"
    if not identity:
        raise ValueError("RAW does not expose camera-model provenance")
    return identity.casefold()


def _raw_preprocessing_revision(rawpy_module, adapter, cv2_module=None):
    """Bind calibration to this adapter contract and its decoder implementation."""
    rawpy_version = getattr(rawpy_module, "__version__", None)
    libraw_version = getattr(rawpy_module, "libraw_version", None)
    if not isinstance(rawpy_version, str) or not rawpy_version or not libraw_version:
        raise ValueError("rawpy does not expose decoder-version provenance")
    decoder = f"rawpy-{rawpy_version}/libraw-{'.'.join(map(str, libraw_version))}"
    if adapter == "rawpy-linear":
        version = _RAW_LINEAR_PREPROCESSING_VERSION
    elif adapter == "sony-rgb-lights":
        if cv2_module is None:
            try:
                import cv2 as cv2_module
            except ImportError as error:
                raise ImportError(
                    "RGB-light registration needs opencv-python"
                ) from error
        cv2_version = getattr(cv2_module, "__version__", None)
        if not isinstance(cv2_version, str) or not cv2_version:
            raise ValueError("opencv does not expose registration-version provenance")
        version = _RGB_LIGHT_PREPROCESSING_VERSION
        decoder += f"/opencv-{cv2_version}"
    else:
        raise ValueError(f"unknown RAW preprocessing adapter {adapter!r}")
    return f"{adapter}-v{version}/{decoder}"


def _layout_from_pattern(pattern, color_desc):
    pattern = np.asarray(pattern)
    if pattern.shape != (2, 2):
        raise ValueError(f"unsupported CFA shape {pattern.shape}; expected 2x2 Bayer")
    description = bytes(color_desc).decode("ascii", errors="strict").lower()
    positions = {axis: [] for axis in _AXES}
    codes = {axis: set() for axis in _AXES}
    for row, col in itertools.product(range(2), repeat=2):
        code = int(pattern[row, col])
        if code >= len(description) or description[code] not in _AXES:
            raise ValueError(f"unsupported CFA color code {code}")
        axis = description[code]
        positions[axis].append((row, col))
        codes[axis].add(code)
    if {axis: len(value) for axis, value in positions.items()} != {
        "r": 1, "g": 2, "b": 1,
    }:
        raise ValueError("only Bayer R=1/G=2/B=1 mosaics are supported")
    offsets = {}
    for axis in _AXES:
        sites = np.asarray(positions[axis], dtype=np.float64)
        offsets[axis] = (
            float((0.5 - sites[:, 1].mean()) / 2),
            float((0.5 - sites[:, 0].mean()) / 2),
        )
    return {
        "pattern": pattern.astype(int).tolist(),
        "positions": {axis: tuple(value) for axis, value in positions.items()},
        "codes": {axis: tuple(sorted(value)) for axis, value in codes.items()},
        "offsets": offsets,
    }


def _crop_geometry(raw):
    sizes = raw.sizes
    if bool(sizes.crop_width) != bool(sizes.crop_height):
        raise ValueError("incomplete active crop in RAW metadata")
    if sizes.crop_width and sizes.crop_height:
        top, left = int(sizes.crop_top_margin), int(sizes.crop_left_margin)
        height, width = int(sizes.crop_height), int(sizes.crop_width)
    else:
        top, left = int(sizes.top_margin), int(sizes.left_margin)
        height, width = int(sizes.height), int(sizes.width)
    height -= height % 2
    width -= width % 2
    visible_top = top - int(sizes.top_margin)
    visible_left = left - int(sizes.left_margin)
    raw_height, raw_width = raw.raw_image.shape
    if (
        min(top, left, visible_top, visible_left) < 0
        or min(height, width) < 2
        or top + height > raw_height
        or left + width > raw_width
        or visible_top + height > int(sizes.height)
        or visible_left + width > int(sizes.width)
    ):
        raise ValueError("invalid active crop in RAW metadata")
    return {
        "top": top, "left": left, "height": height, "width": width,
        "visible_top": visible_top, "visible_left": visible_left,
    }


def _raw_layout(raw, crop):
    if raw.raw_pattern is None or np.asarray(raw.raw_pattern).shape != (2, 2):
        raise ValueError("only standard 2x2 Bayer RAW files are supported")
    colors = raw.raw_colors[
        crop["top"]:crop["top"] + crop["height"],
        crop["left"]:crop["left"] + crop["width"],
    ]
    return _layout_from_pattern(colors[:2, :2], raw.color_desc)


def _raw_levels(raw):
    black = tuple(map(float, raw.black_level_per_channel))
    camera_white = raw.camera_white_level_per_channel
    white = (
        tuple(map(float, camera_white))
        if camera_white is not None
        else (float(raw.white_level),) * len(black)
    )
    if len(black) < 4 or len(white) < 4:
        raise ValueError("RAW does not expose four Bayer black/white levels")
    return black, white


def _linear_postprocess_kwargs(rawpy_module, white_level, black_level=0):
    """The regression-locked no-WB/no-matrix/no-gamma RawPy contract."""
    return {
        "demosaic_algorithm": rawpy_module.DemosaicAlgorithm.AHD,
        "output_color": rawpy_module.ColorSpace.raw,
        "user_wb": [1, 1, 1, 1],
        "use_camera_wb": False,
        "use_auto_wb": False,
        "user_flip": 0,
        # LibRaw applies user_sat after black subtraction. Its scale step is
        # intentional: this maps (raw - black) / (white - black) onto uint16.
        "user_sat": int(white_level - black_level),
        "gamma": (1, 1),
        "no_auto_bright": True,
        "output_bps": 16,
    }


def _postprocessed_active_crop(pixels, crop):
    """Extract the declared active RAW crop and require its exact RGB shape."""
    top, left = crop["visible_top"], crop["visible_left"]
    height, width = crop["height"], crop["width"]
    active = pixels[top:top + height, left:left + width]
    expected = (height, width, 3)
    if active.shape != expected:
        raise ValueError(
            f"postprocessed RAW active crop has shape {active.shape}; "
            f"expected {expected}"
        )
    return active


def _normalized_cells(raw, crop, layout):
    image = raw.raw_image[
        crop["top"]:crop["top"] + crop["height"],
        crop["left"]:crop["left"] + crop["width"],
    ].astype(np.float32)
    cells = image.reshape(
        crop["height"] // 2, 2, crop["width"] // 2, 2,
    ).transpose(0, 2, 1, 3)
    black, white = _raw_levels(raw)
    normalized = np.empty_like(cells, dtype=np.float32)
    for row, col in itertools.product(range(2), repeat=2):
        code = int(layout["pattern"][row][col])
        span = white[code] - black[code]
        if span <= 0:
            raise ValueError(f"invalid black/white levels for CFA code {code}")
        normalized[..., row, col] = np.clip(
            (cells[..., row, col] - black[code]) / span, 0.0, 1.0
        )
    return normalized


def _raw_summary(path):
    try:
        import rawpy
    except ImportError as error:
        raise ImportError("Sony/DNG input needs rawpy") from error
    camera_model = _raw_camera_model(path)
    preprocessing_revision = _raw_preprocessing_revision(
        rawpy, "sony-rgb-lights",
    )
    with _decoded_raw(rawpy, path) as raw:
        crop = _crop_geometry(raw)
        layout = _raw_layout(raw, crop)
        cells = _normalized_cells(raw, crop, layout)
        medians = {}
        maxima = {}
        clipped = {}
        black, white = _raw_levels(raw)
        raw_crop = raw.raw_image[
            crop["top"]:crop["top"] + crop["height"],
            crop["left"]:crop["left"] + crop["width"],
        ]
        color_crop = raw.raw_colors[
            crop["top"]:crop["top"] + crop["height"],
            crop["left"]:crop["left"] + crop["width"],
        ]
        for axis in _AXES:
            planes = [cells[..., row, col] for row, col in layout["positions"][axis]]
            sample = np.mean(planes, axis=0, dtype=np.float32).reshape(-1)[::64]
            medians[axis] = float(np.median(sample))
            maxima[axis] = float(max(float(plane.max()) for plane in planes))
            clipped[axis] = sum(
                int(np.count_nonzero(raw_crop[color_crop == code] >= white[code]))
                for code in layout["codes"][axis]
            )
        ranked = sorted(medians.values(), reverse=True)
        ratio = ranked[0] / max(ranked[1], 1e-12) if ranked[0] > 0 else 0.0
        return {
            "path": str(Path(path)),
            "camera_model": camera_model,
            "preprocessing_revision": preprocessing_revision,
            "raw_shape": tuple(raw.raw_image.shape),
            "crop": crop,
            "pattern": layout["pattern"],
            "color_desc": bytes(raw.color_desc),
            "black": black,
            "white": white,
            "positions": layout["positions"],
            "offsets": layout["offsets"],
            "median_response": medians,
            "max_response": maxima,
            "clipped": clipped,
            "dominant_axis": max(_AXES, key=medians.get),
            "dominance_ratio": float(ratio),
        }


def _assign_axis_summaries(summaries, axis_order="auto", min_dominance_ratio=1.1):
    if axis_order == "auto":
        if any(summary["dominance_ratio"] < min_dominance_ratio for summary in summaries):
            raise ValueError("ambiguous automatic RGB-light assignment")
        assigned = {summary["dominant_axis"]: summary for summary in summaries}
        if set(assigned) != set(_AXES):
            raise ValueError("RGB-light inputs do not have unique dominant axes")
        return assigned
    if axis_order not in _AXIS_ORDERS:
        raise ValueError(f"axis order must be auto or one of {sorted(_AXIS_ORDERS)}")
    assigned = dict(zip(axis_order, summaries))
    if any(
        summary["dominance_ratio"] >= min_dominance_ratio
        and summary["dominant_axis"] != axis
        for axis, summary in zip(axis_order, summaries)
    ):
        raise ValueError(
            "explicit RGB-light axis order contradicts strong native-axis response"
        )
    return assigned


def _assign_rgb_lights(paths, axis_order, min_dominance_ratio):
    resolved = tuple(Path(path).expanduser().resolve() for path in paths)
    if len(resolved) != 3 or len(set(resolved)) != 3:
        raise ValueError("RGB-light input requires three distinct RAW paths")
    summaries = tuple(_raw_summary(path) for path in resolved)
    first = summaries[0]
    for summary in summaries[1:]:
        for key in (
            "camera_model", "preprocessing_revision", "raw_shape", "crop",
            "pattern", "color_desc", "black", "white",
        ):
            if summary[key] != first[key]:
                raise ValueError(f"RGB-light RAW capture mismatch in {key}")
    return _assign_axis_summaries(summaries, axis_order, min_dominance_ratio), summaries


def _decode_rgb_light(path, axis):
    try:
        import rawpy
    except ImportError as error:
        raise ImportError("Sony/DNG input needs rawpy") from error
    with _decoded_raw(rawpy, path) as raw:
        crop = _crop_geometry(raw)
        layout = _raw_layout(raw, crop)
        cells = _normalized_cells(raw, crop, layout)
        direct = np.mean(
            [cells[..., row, col] for row, col in layout["positions"][axis]],
            axis=0,
            dtype=np.float32,
        )
        black, white = _raw_levels(raw)
        used_codes = {code for codes in layout["codes"].values() for code in codes}
        used_levels = {(black[code], white[code]) for code in used_codes}
        if len(used_levels) != 1:
            raise ValueError("demosaic adapter requires equal Bayer black/white levels")
        black_level, white_level = used_levels.pop()
        demosaiced = raw.postprocess(
            **_linear_postprocess_kwargs(rawpy, white_level, black_level)
        ).astype(np.float32) / 65535.0
        height, width = crop["height"], crop["width"]
        active = _postprocessed_active_crop(demosaiced, crop)
        gray = active.mean(axis=2, dtype=np.float32).reshape(
            height // 2, 2, width // 2, 2,
        ).mean(axis=(1, 3), dtype=np.float32)
        return direct, gray, layout["offsets"][axis]


def _registration_feature(plane, max_edge=1200):
    try:
        import cv2
    except ImportError as error:
        raise ImportError("RGB-light registration needs opencv-python") from error
    scale = min(1.0, max_edge / max(plane.shape))
    small = cv2.resize(plane, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    lo, hi = np.percentile(small, (1, 99))
    small = np.clip(
        (small - lo) / max(float(hi - lo), 1e-6), 0.0, 1.0,
    ).astype(np.float32, copy=False)
    gx = cv2.Sobel(small, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(small, cv2.CV_32F, 0, 1, ksize=3)
    return cv2.magnitude(gx, gy), scale


def _estimate_shift(reference, moving):
    import cv2

    ref, scale = _registration_feature(reference)
    mov, moving_scale = _registration_feature(moving)
    if ref.shape != mov.shape or abs(scale - moving_scale) > 1e-9:
        raise ValueError("registration proxies do not share geometry")
    window = cv2.createHanningWindow((ref.shape[1], ref.shape[0]), cv2.CV_32F)
    (dx, dy), response = cv2.phaseCorrelate(ref, mov, window)
    return (dx / scale, dy / scale), float(response)


def _align(plane, shift):
    import cv2

    dx, dy = shift
    matrix = np.asarray(((1, 0, -dx), (0, 1, -dy)), dtype=np.float32)
    return cv2.warpAffine(
        plane, matrix, (plane.shape[1], plane.shape[0]),
        flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
    )


def load_rgb_light_stack(
    paths: Sequence[str | Path],
    *,
    axis_order: str = "auto",
    method: str = "demosaic",
    min_dominance_ratio: float = 1.1,
    min_registration_response: float = 0.2,
    max_registration_shift: float = 64.0,
) -> LinearRGB:
    """Decode, identify, register, and stack three narrowband Bayer RAWs.

    Registration shifts are measured in half-resolution adapter-output pixels.
    """
    if method not in ("demosaic", "cfa"):
        raise ValueError("RGB-light method must be demosaic or cfa")
    if not math.isfinite(max_registration_shift) or max_registration_shift < 0:
        raise ValueError("max registration shift must be finite and nonnegative")
    assigned, summaries = _assign_rgb_lights(
        paths, axis_order, min_dominance_ratio,
    )
    direct, gray, offsets = {}, {}, {}
    for axis in _AXES:
        direct[axis], gray[axis], offsets[axis] = _decode_rgb_light(
            assigned[axis]["path"], axis,
        )
    shifts = {"r": (0.0, 0.0)}
    responses = {"r": 1.0}
    for axis in ("g", "b"):
        shifts[axis], responses[axis] = _estimate_shift(gray["r"], gray[axis])
        if (
            not all(math.isfinite(value) for value in (*shifts[axis], responses[axis]))
            or responses[axis] < min_registration_response
        ):
            raise ValueError(f"unreliable {axis.upper()} registration")
        if max(map(abs, shifts[axis])) > max_registration_shift:
            raise ValueError(
                f"{axis.upper()} registration shift exceeds configured maximum"
            )
    if method == "demosaic":
        alignment_shifts = shifts
        sources = gray
    else:
        alignment_shifts = {
            axis: (shifts[axis][0] + offsets[axis][0], shifts[axis][1] + offsets[axis][1])
            for axis in _AXES
        }
        sources = direct
    planes = [_align(sources[axis], alignment_shifts[axis]) for axis in _AXES]
    margin_x = math.ceil(
        max(abs(value[0]) for value in alignment_shifts.values())
    ) + 2
    margin_y = math.ceil(
        max(abs(value[1]) for value in alignment_shifts.values())
    ) + 2
    if margin_x * 2 >= planes[0].shape[1] or margin_y * 2 >= planes[0].shape[0]:
        raise ValueError("registration leaves no common image")
    pixels = np.stack(
        [plane[margin_y:-margin_y, margin_x:-margin_x] for plane in planes],
        axis=2,
    ).astype(np.float32, copy=False)
    return LinearRGB(
        pixels,
        space="camera-isolated",
        metadata={
            "adapter": "sony-rgb-lights",
            "camera_model": summaries[0]["camera_model"],
            "preprocessing_revision": summaries[0]["preprocessing_revision"],
            "method": method,
            "axis_assignment": {axis: assigned[axis]["path"] for axis in _AXES},
            "dominance_ratio": {
                axis: assigned[axis]["dominance_ratio"] for axis in _AXES
            },
            "registration_shift": shifts,
            "registration_shift_units": "half-resolution output pixels",
            "registration_response": responses,
            "source_summaries": summaries,
            "icc_profile": None,
        },
    )


def load_raw_linear(path: str | Path) -> LinearRGB:
    """Decode one Bayer ARW/DNG to linear camera-native RGB without a look."""
    try:
        import rawpy
    except ImportError as error:
        raise ImportError("Sony/DNG input needs rawpy") from error
    path = Path(path)
    camera_model = _raw_camera_model(path)
    preprocessing_revision = _raw_preprocessing_revision(rawpy, "rawpy-linear")
    with _decoded_raw(rawpy, path) as raw:
        crop = _crop_geometry(raw)
        black, white = _raw_levels(raw)
        layout = _raw_layout(raw, crop)
        used_codes = {code for codes in layout["codes"].values() for code in codes}
        used_levels = {(black[code], white[code]) for code in used_codes}
        if len(used_levels) != 1:
            raise ValueError("raw adapter requires equal Bayer black/white levels")
        black_level, white_level = used_levels.pop()
        pixels = raw.postprocess(
            **_linear_postprocess_kwargs(rawpy, white_level, black_level)
        ).astype(np.float32) / 65535.0
        pixels = _postprocessed_active_crop(pixels, crop)
    return LinearRGB(
        pixels,
        space="camera-native",
        metadata={
            "adapter": "rawpy-linear",
            "camera_model": camera_model,
            "preprocessing_revision": preprocessing_revision,
            "path": str(path),
            "icc_profile": None,
        },
    )


def load_linear_tiff(
    path: str | Path,
    *,
    space: str = "linear-rgb",
    upstream_preprocessing_revision: str | None = None,
) -> LinearRGB:
    """Load a linear TIFF/DNG in a caller-declared transmission or X5 space."""
    if space not in ("linear-rgb", "scanner-x5-rgb14"):
        raise ValueError(
            "linear TIFF input space must be linear-rgb or scanner-x5-rgb14"
        )
    preprocessing_revision = LINEAR_TIFF_PREPROCESSING_REVISION
    if upstream_preprocessing_revision is not None:
        if space != "linear-rgb":
            raise ValueError(
                "linear TIFF upstream preprocessing revision applies only to "
                "linear-rgb input"
            )
        if (
            not isinstance(upstream_preprocessing_revision, str)
            or _LINEAR_TIFF_UPSTREAM_REVISION.fullmatch(
                upstream_preprocessing_revision
            ) is None
        ):
            raise ValueError(
                "linear TIFF upstream preprocessing revision must be a 1-128 "
                "character ASCII token with alphanumeric ends and only letters, "
                "digits, '.', '_', '+', or '-'"
            )
        preprocessing_revision += f"/{upstream_preprocessing_revision}"
    try:
        import tifffile
    except ImportError as error:
        raise ImportError("linear TIFF input needs tifffile") from error
    path = Path(path)
    with tifffile.TiffFile(path) as tiff:
        if len(tiff.pages) != 1:
            raise ValueError("linear TIFF must contain exactly one image page")
        page = tiff.pages[0]
        if page.photometric != tifffile.PHOTOMETRIC.RGB:
            raise ValueError(
                "linear TIFF must declare RGB PhotometricInterpretation"
            )
        orientation = page.tags.get(274)
        if orientation is not None and int(orientation.value) != 1:
            raise ValueError(
                "linear TIFF Orientation must be 1; rotated metadata is unsupported"
            )
        unhandled = [
            name for code, name in _UNHANDLED_LINEAR_TIFF_TAGS.items()
            if code in page.tags
        ]
        if unhandled:
            raise ValueError(
                "linear TIFF has unhandled color/transfer metadata: "
                + ", ".join(unhandled)
            )
        if page.dtype == np.dtype(np.uint16) and page.bitspersample != 16:
            raise ValueError("linear TIFF uint16 samples require 16 BitsPerSample")
        pixels = page.asarray()
    if pixels.ndim != 3 or pixels.shape[2] != 3:
        raise ValueError(f"linear TIFF must be HxWx3 RGB, got {pixels.shape}")
    if pixels.dtype == np.uint16:
        if space == "scanner-x5-rgb14":
            if pixels.size and int(pixels.max()) > 16383:
                raise ValueError(
                    "corrected X5 uint16 TIFF must store RGB14 codes in [0, 16383]"
                )
            linear = pixels.astype(np.float32) / 16383.0
        else:
            linear = pixels.astype(np.float32) / 65535.0
    elif pixels.dtype.kind == "f":
        linear = pixels.astype(np.float32, copy=False)
    else:
        raise ValueError("linear TIFF must contain 16-bit or float RGB samples")
    return LinearRGB(
        linear,
        space=space,
        metadata={
            "adapter": "linear-tiff",
            "preprocessing_revision": preprocessing_revision,
            "path": str(path),
            "declared_space": space,
            "sample_encoding": (
                "uint16-rgb14-code"
                if space == "scanner-x5-rgb14" and pixels.dtype == np.uint16
                else "normalized-linear"
            ),
            "icc_profile": None,
        },
    )
