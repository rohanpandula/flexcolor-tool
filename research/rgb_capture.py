"""Project a registered three-exposure set onto the measured camera responses."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from flexcolor.input_adapters import (
    _align, _crop_geometry, _decoded_raw, _estimate_shift, _raw_camera_model, _raw_layout, _raw_levels,
)
from research.fit_rgb_groups import LIMIT, OFF, weights
from research.rgb_tile_check import _disagreement
from research.rgb_validation import frame_tiles, measure_raw


def check_response(measured, signals, model):
    if measured["usable_tiles"] * 2 < measured["center_tiles"]:
        raise ValueError("less than half of center usable. Check exposure and clipping")
    matrix = np.array(model["matrix"])
    diff = np.abs(measured["channels_by_light"] - matrix)
    if diff.max() > LIMIT:
        raise ValueError(f"outside camera calibration by {diff.max()*100:.2f} percentage points. "
                         "Check light, exposure, film and RAW grouping")
    truth = np.diagonal(signals, axis1=1, axis2=2)
    projected = (signals*weights(matrix)).sum(axis=1)
    return dict(measured, fit_groups=model["fit_n"], max_ratio_difference_pp=float(diff.max()*100),
                weak_channels_disagree=_disagreement(signals*OFF, matrix),
                projection_vs_dominant_median_abs_pct=np.median(
                    100*abs(projected/truth-1), axis=0).round(5).tolist())


def _plane(raw, coeff):
    """Apply pedestal, normalize each site and align its centroid to the Bayer cell."""
    crop = _crop_geometry(raw)
    layout = _raw_layout(raw, crop)
    black, white = _raw_levels(raw)
    y, x, h, w = (crop[k] for k in ("top", "left", "height", "width"))
    pixels = raw.raw_image[y:y+h, x:x+w]
    result = np.zeros((h//2, w//2), dtype=np.float32)
    clipped = np.zeros_like(result, dtype=bool)
    for axis, factor in zip("rgb", coeff):
        locations = layout["positions"][axis]
        channel = np.zeros_like(result)
        for r, c in locations:
            i = layout["pattern"][r][c]
            clipped |= pixels[r::2, c::2] >= white[i]
            channel += (pixels[r::2, c::2].astype(np.float32)-black[i]) / (white[i]-black[i])
        offset = layout["offsets"][axis]
        if offset != (0., 0.):
            channel = _align(channel, offset)
        result += channel * np.float32(factor / len(locations))
    return result, (crop, layout, black, white), clipped


def register(planes, clipped):
    import cv2
    ref = planes["R"]
    h, w = ref.shape
    shifts = {"R": (0., 0.)}
    confidence = {"R": 1.}
    for light in "GB":
        shift, confidence[light] = _estimate_shift(ref, planes[light])
        if (not all(map(math.isfinite, (*shift, confidence[light])))
                or confidence[light] < .2 or max(map(abs, shift)) > 64):
            raise ValueError(f"unreliable {light} registration. Check that this is one frame")
        shifts[light] = shift
    dx, dy = np.ceil(np.max(np.abs(list(shifts.values())), axis=0)).astype(int) + 2
    if min(h-2*dy, w-2*dx) < 64:
        raise ValueError("insufficient overlapping area")
    result = np.empty((h-2*dy, w-2*dx, 3), dtype=np.float32)
    saturated = np.zeros(result.shape[:2], dtype=bool)
    for i, light in enumerate("RGB"):
        aligned = _align(planes[light], shifts[light]) if i else ref
        result[..., i] = aligned[dy:-dy, dx:-dx]
        # Include neighboring sites contributing to the first interpolation.
        mask = cv2.dilate(clipped[light].astype(np.uint8), np.ones((3, 3), np.uint8))
        if i:
            mask = _align(mask.astype(np.float32), shifts[light])
        saturated |= mask[dy:-dy, dx:-dx] > 0
    return np.maximum(result, 0, out=result), dict(shifts=shifts, confidence=confidence), saturated


def capture(paths):
    """Decode each input just once. No demosaic, gamma or camera white balance."""
    import rawpy
    paths = [Path(p).expanduser().resolve(strict=True) for p in paths]
    if len(set(paths)) != 3 or len(paths) != 3:
        raise ValueError("select three different RAW exposures")
    cameras = {_raw_camera_model(p) for p in paths}
    models = json.loads(Path(__file__).with_name("rgb_group_fit.json").read_text())["cameras"]
    if len(cameras) != 1 or not cameras.issubset(models):
        raise ValueError("choose one Sony A7CR or GFX100 II three-light set")
    camera = cameras.pop()
    model = models[camera]
    coeff = weights(model["matrix"])
    measurements, planes, order, clipped = {}, {}, [], {}
    expected = None
    for path in paths:
        with _decoded_raw(rawpy, path) as raw:
            measurement = measure_raw(raw, camera)
            samples = measurement[0]
            h, w = samples.shape[:2]
            central = np.median(samples[h//5:h-h//5, w//5:w-w//5], axis=(0, 1))
            i = int(central.argmax())
            light = "RGB"[i]
            if central[i] <= 1.1 * max(0, np.sort(central)[1]) or light in planes:
                raise ValueError("ambiguous RGB exposures. Check the RAW grouping")
            order.append(light)
            measurements[light] = measurement
            planes[light], geometry, clipped[light] = _plane(raw, coeff[:, i])
            if expected is not None and geometry != expected:
                raise ValueError("inconsistent crop, mosaic or RAW levels")
            expected = geometry
    report = check_response(*frame_tiles([measurements[ch] for ch in "RGB"]), model)
    stack, registration, saturated = register(planes, clipped)
    return stack, dict(report, input_order="".join(order), registration=registration), saturated
