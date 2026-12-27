"""Test saved gains against clear-film strips in a separate Sony roll.

Use the measurements from python3 -m research.sony_roll, which select up to
one patch per frame with two agreeing sides. This diagnostic measures edge
consistency only. No correction is applied to any photograph.
"""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import rawpy

from research.lento_station import load_station


def _trace(path, xywh, white, rgb):
    x, y, w, h = xywh
    with rawpy.imread(str(path)) as raw:
        s = raw.sizes
        if (s.crop_width != 9504 or s.crop_height != 6336 or raw.raw_pattern.tolist() != [[0, 1], [3, 2]]
                or raw.black_level_per_channel != [512]*4):
            raise ValueError("expected the original ILCE-7CR active frame and black levels")
        trace = []
        for f in np.linspace(-.30, .30, 13):
            xx = s.crop_left_margin + int(x+w*.25 + (0 if w<h else f*s.crop_width))//2*2
            yy = s.crop_top_margin + int(y+h*.25 + (f*s.crop_height if w<h else 0))//2*2
            ww, hh = w//4*2, h//4*2
            if min(xx, yy) < 0 or min(ww, hh) < 2 or xx+ww > s.raw_width or yy+hh > s.raw_height:
                raise ValueError("invalid strip location")
            patch = raw.raw_image[yy:yy+hh, xx:xx+ww].astype(float) - 512
            r, g, g2, b = [np.median(patch[i::2, j::2]) for i, j in [(0, 0), (0, 1), (1, 0), (1, 1)]]
            native = np.array([r, (g+g2)/2, b])
            if np.any(native <= 0) or np.any(native >= 15360-512):
                raise ValueError("unusable film strip median")

            def gain(station):
                grid = station.gain
                pos = ((xx+ww/2-s.left_margin)/s.width*grid.shape[1]-.5,
                       (yy+hh/2-s.top_margin)/s.height*grid.shape[0]-.5)
                return cv2.getRectSubPix(grid, (1, 1), pos)[0, 0]

            trace.append([native, native*gain(white), native*gain(rgb)])
        values = np.array(trace)
        return (values / values[6]).round(6)


def score(traces):
    a = np.asarray(traces)
    if len(a) < 3 or a.shape[1:] != (13, 3, 3) or not np.all(np.isfinite(a) & (a > 0)):
        raise ValueError("at least three valid strips per orientation required")
    # Recompute each position from the other frames only.
    raw = a[:, :, 0, :]
    prediction = np.stack([np.median(np.delete(raw, i, axis=0), axis=0) for i in range(len(a))])
    values = np.concatenate((a, (raw/prediction)[:, :, None, :]), axis=2)
    errors = abs(values[:, np.arange(13) != 6]-1)*100
    per_frame = np.median(errors, axis=(1, 3))
    return {
        "frames": len(a),
        "median_percent": np.median(errors, axis=(0, 1, 3)).round(4).tolist(),
        "p95_percent": np.percentile(errors, 95, axis=(0, 1, 3)).round(4).tolist(),
        "frames_improved_over_raw": (per_frame < per_frame[:, :1]).sum(axis=0).tolist(),
    }


def report(folder, analysis, station_folder):
    stations = [load_station(station_folder, k) for k in ("bw", "c41")]
    groups = {"vertical": [], "horizontal": []}
    seen = set()
    for row in json.loads(analysis.read_text())["measurements"]:
        if "base_xywh" not in row:
            continue
        path = (folder / row["name"]).resolve()
        if path.parent != folder.resolve() or path.suffix.lower() != ".arw" or path in seen:
            raise ValueError("expected distinct local ARWs in this folder")
        seen.add(path)
        x, y, w, h = row["base_xywh"]
        groups["vertical" if w < h else "horizontal"].append(
            _trace(path, (x, y, w, h), *stations))
    return {
        "scope": "Edge measurements on a different roll. Unknown alignment and illumination. No correction applied.",
        "metric": "Absolute percent deviation from strip center. Pool RGB across 12 other positions spanning the central 60% of each edge. Compare per-frame medians for improvement counts.",
        "order": ["original", "Lento white gains", "Lento sequential gains", "other same-roll strips"],
        "limits": "The last column leaves each frame out but uses the other strips of the same orientation. It cannot characterize the center or separate lens, film, holder and light.",
        **{key: score(group) for key, group in groups.items() if len(group) >= 3},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ["folder", "analysis", "station_folder"]:
        parser.add_argument(field, type=Path)
    print(json.dumps(report(**vars(parser.parse_args())), indent=2, allow_nan=False))
