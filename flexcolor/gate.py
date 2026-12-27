"""Measure a user-identified white-light empty holder in native camera RGB.

The file must be a separate exposure with the same lens, aperture, shutter,
ISO, light, focus and framing. EXIF and image checks can disprove a match.
Neither a smooth field nor a model name proves that the capture is correct.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from operator import index
from pathlib import Path

import numpy as np
import tifffile

from .input_adapters import load_raw_linear


def _positive(value):
    result = index(value)
    if result <= 0:
        raise ValueError("nonpositive EXIF value")
    return result


def _ratio(value):
    n, d = value
    return Fraction(_positive(n), _positive(d))


def _capture(path):
    """Only inspect tags. Never decode the negative a second time."""
    if path.suffix.casefold() != ".arw":
        raise ValueError("empty gate and negative must both be Sony ARW files")
    try:
        with tifffile.TiffFile(path) as tiff:
            main = tiff.pages[0]
            if (main.tags[271].value, main.tags[272].value) != ("SONY", "ILCE-7CR"):
                raise ValueError("expected Sony ILCE-7CR")
            raw = main.pages[0]
            tags = raw.tags
            if (raw.photometric != 32803 or raw.samplesperpixel != 1
                    or tags[33422].value != b"\x00\x01\x01\x02"):
                raise ValueError("expected RGGB sensor data")
            exif = main.tags[34665].value
            lens = exif["LensModel"]
            if not isinstance(lens, str) or not any(c.isalnum() for c in lens) or (
                    lens.strip().lower() in ("unknown", "n/a", "none")):
                raise ValueError("missing lens model")
            h, w = map(_positive, raw.shape)
            cw, ch = map(_positive, tags[50720].value)
            x, y = map(index, tags[50719].value)
            if (min(x, y) < 0 or x + cw > w or y + ch > h
                    or (cw, ch) != (exif["PixelXDimension"], exif["PixelYDimension"])):
                raise ValueError("inconsistent active dimensions")
            bits = _positive(raw.bitspersample)
            black = tuple(map(index, tags[29456].value))
            white = _positive(tags[50717].value)
            if (len(black) != 4 or len(set(black)) != 1
                    or bits not in (12, 14, 16) or not 0 <= black[0] < white < 2**bits):
                raise ValueError("invalid black or white levels")
            return {
                "lens": lens.strip(), "focal length": _ratio(exif["FocalLength"]),
                "aperture": _ratio(exif["FNumber"]), "ISO": _positive(exif["ISOSpeedRatings"]),
                "exposure": _ratio(exif["ExposureTime"]),
                "raw dimensions": (h, w), "active dimensions": (ch, cw),
                "crop origin": (x, y), "bit depth": bits,
                "black level": black[0], "white level": white,
            }
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, OSError) as error:
        raise ValueError(f"invalid or missing Sony gate capture metadata ({error})") from error


def _grid(pixels):
    """Measure local medians. Thresholds are conservative screening heuristics."""
    h, w, _ = pixels.shape
    if h < 136 or w < 200:
        raise ValueError("empty gate is too small to measure")
    # Test even the unsampled pixels for rail hits.
    if not (pixels.min() > 0 and pixels.max() < 1):
        raise ValueError("empty gate contains clipped or invalid samples")
    # Sample evenly inside each of 17 x 25 tiles without duplicating the full RAW.
    def positions(length, count):
        n = min(48, length // count)
        return ((np.arange(count*n) + 0.5) * length / (count*n)).astype(int).reshape(count, n)

    rows, cols = positions(h, 17), positions(w, 25)
    samples = pixels[rows[:, None, :, None], cols[None, :, None, :]]
    low, grid, high = np.percentile(samples, [5, 50, 95], axis=(2, 3))
    center = grid[8, 12]
    if center.min() < .03 or center.max() < .15:
        raise ValueError("empty gate is too dark to measure reliably")
    if center.min() / center.max() < .15:
        raise ValueError("expected a broad white light for the empty gate")
    # Screen both low-frequency shadows and texture. Coarse averages alone
    # could easily mistake a textured image or covered edge for a flat.
    peak = grid.max(axis=(0, 1))
    uniformity = np.median(grid, axis=(0, 1)) / peak
    if (np.any(uniformity < .70) or np.any(grid.min(axis=(0, 1)) < .50 * peak)
            or np.any((high - low) / grid > .25)
            or any(np.any(np.abs(np.diff(np.log(grid), axis=i)) > np.log(1.2)) for i in (0, 1))):
        raise ValueError("empty gate is not uniform. Check holder edges, film and shadows")
    grid.setflags(write=False)
    return grid


def _weights(start, length, full, nodes):
    # Coordinates refer to pixel centers. Beyond the outermost tile centers,
    # use the nearest measured reading instead of extrapolating.
    u = (np.arange(start, start+length) + .5) * nodes / full - .5
    u = np.clip(u, 0, nodes - 1)
    i = np.minimum(u.astype(int), nodes - 2)
    return i, u - i


@dataclass(frozen=True)
class WhiteGate:
    settings: dict
    grid: np.ndarray

    @property
    def center(self):
        return self.grid[8, 12]

    def correct(self, pixels, x, y):
        """Return camera RGB at center illumination. Preserve out-of-range values."""
        patch = np.asarray(pixels)
        if patch.ndim != 3 or patch.shape[2] != 3 or patch.dtype.kind != "f":
            raise ValueError("expected a linear RGB block")
        h, w = patch.shape[:2]
        fh, fw = self.settings["active dimensions"]
        x, y = index(x), index(y)
        if min(x, y) < 0 or min(h, w) < 1 or x+w > fw or y+h > fh:
            raise ValueError("block lies outside the empty gate")
        ix, wx = _weights(x, w, fw, self.grid.shape[1])
        iy, wy = _weights(y, h, fh, self.grid.shape[0])
        # Interpolate irradiance, then divide. Reversing the order biases
        # exposure, especially where the lens falls off toward the corners.
        a, b = iy[:, None], ix[None, :]
        left = self.grid[a, b] * (1 - wy[:, None, None]) + self.grid[a+1, b] * wy[:, None, None]
        right = self.grid[a, b+1] * (1 - wy[:, None, None]) + self.grid[a+1, b+1] * wy[:, None, None]
        light = left * (1 - wx[None, :, None]) + right * wx[None, :, None]
        return patch * (self.center / light)

    def report(self):
        s = self.settings
        return {
            "central_gate_rgb": self.center.tolist(),
            "grid_hw": list(self.grid.shape[:2]),
            "median_over_peak_rgb": (np.median(self.grid, axis=(0, 1)) /
                                     self.grid.max(axis=(0, 1))).tolist(),
            "min_over_peak_rgb": (self.grid.min(axis=(0, 1)) /
                                  self.grid.max(axis=(0, 1))).tolist(),
            "exposure_s": float(s["exposure"]), "iso": s["ISO"],
            "f_number": float(s["aperture"]), "focal_mm": float(s["focal length"]),
            "lens": s["lens"], "raw_hw": list(s["raw dimensions"]),
            "active_hw": list(s["active dimensions"]),
            "tag_black_level": s["black level"], "tag_white_level": s["white level"],
            "decoder_black_white": s["decoder levels"],
            "limits": "User-supplied empty holder. Matching light, focus, body and setup assumed.",
        }


def load_gate(gate_path, source_path, shape_hw):
    """Validate a separate white flat against the negative's capture metadata."""
    gate_path, source_path = Path(gate_path), Path(source_path)
    if gate_path.samefile(source_path):
        raise ValueError("empty gate must be a separate capture from the negative")
    ref, src = _capture(gate_path), _capture(source_path)
    for field, value in ref.items():
        if src[field] != value:
            raise ValueError(f"empty gate and source differ in {field}")
    if tuple(shape_hw) != ref["active dimensions"]:
        raise ValueError("source active dimensions disagree with empty gate")
    return _measure(gate_path, ref)


def _measure(gate_path, ref):
    shape_hw = ref["active dimensions"]
    flat = load_raw_linear(gate_path, fixed_scale=True)
    if (flat.space != "camera-native" or flat.metadata.get("adapter") != "rawpy-linear"
            or flat.metadata.get("camera_model") != "sony ilce-7cr"
            or flat.pixels.shape != (*shape_hw, 3)):
        raise ValueError("decoded empty gate must match the active Sony ILCE-7CR image")
    ref["decoder levels"] = flat.metadata.get("decoder_levels")
    return WhiteGate(ref, _grid(flat.pixels))


def main(argv=None):
    """Print a pre-capture flat check, independent of a negative or profile."""
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Check a Sony ILCE-7CR empty white holder.")
    parser.add_argument("empty", type=Path)
    args = parser.parse_args(argv)
    try:
        gate = _measure(args.empty, _capture(args.empty))
    except (ValueError, OSError, ImportError, RuntimeError) as error:
        parser.exit(1, f"cannot use this empty gate: {error}\n")
    print(json.dumps({
        "status": "passed image and metadata checks",
        "physical_calibration": False,
        "peak_tile_rgb": gate.grid.max(axis=(0, 1)).tolist(),
        **gate.report(),
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
