"""Explore a change in film signal with the white reference held fixed.

Use estimated RGB14 TIFFs from rgb_preview with scanner Auto. This sensitivity
test does not infer the exposure, or model simultaneous remeasurement of white.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import tifffile

from flexcolor.auto_input import load_auto_input
from flexcolor.auto_negative import _crop, _render, _tables, _tone_setup
from research.auto_presets import read_controls
from research.rgb_preview import scanner_measurement


def table(stops, offset):
    if not np.isfinite(stops) or not -4 <= stops <= 4 or offset not in (0, 35):
        raise ValueError("expected at most four stops and an offset of 0 or 35")
    grid = np.arange(16384, dtype=float)
    if not stops:
        return grid.astype(np.uint16)
    pedestal = offset * 16383
    return np.rint(np.sqrt(np.maximum(grid**2-pedestal, 0)*2**stops + pedestal)
                   ).clip(0, 16383).astype(np.uint16)


def sweep(path, tone):
    codes, _ = load_auto_input(path, input_space="scanner-x5-rgb14")
    with tifffile.TiffFile(path) as f:
        meta = json.loads(f.pages[0].description)
    if not meta["source"].startswith("Estimated RGB14 from sequential camera negatives"):
        raise ValueError("expected camera estimates made by research.rgb_preview")
    geo = meta["geometry"]
    x, y, w, h = geo["meter_xywh"]
    ox, oy, ow, oh = geo["output_xywh"]
    rect = x-ox, y-oy, w, h
    if (oh, ow) != codes.shape[:2] or not (0 <= x-ox <= ow-w and 0 <= y-oy <= oh-h and w > 0 and h > 0):
        raise ValueError("invalid embedded metering geometry")
    settings = _tone_setup(tone, False)
    controls = read_controls(tone)
    results = []
    for stops in (-1., -1/3, 0., 1/3, 1.):
        arr = table(stops, meta["offset"])[codes]
        levels, info = scanner_measurement(arr, rect, controls, enhanced=settings.get("EnhancedShadow", False))
        sample = _crop(arr, rect)[::max(1, h//400), ::max(1, w//400)]
        rgb = _render(sample, _tables(settings, levels), False)
        results.append(dict(
            stops=round(stops, 6), median_y=round(float(np.median(rgb @ [.2126, .7152, .0722])), 3),
            at_upper_rail_rgb_pct=(100*np.mean(arr == 16383, axis=(0, 1))).round(5).tolist(),
            displayed_levels=info["display_rgb8"]))
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tone", type=Path)
    p.add_argument("files", type=Path, nargs="+")
    args = p.parse_args()
    print(json.dumps([dict(name=f.stem, results=sweep(f, args.tone)) for f in args.files],
                     indent=2, allow_nan=False))
