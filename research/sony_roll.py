"""Inspect one roll and estimate raw film color without using any paired scans."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from flexcolor.film_rim import measure_film_rim
from flexcolor.input_adapters import load_raw_linear


def inspect_frame(path):
    source = load_raw_linear(path)
    if source.metadata["camera_model"] != "sony ilce-7cr":
        raise ValueError("expected a Sony ILCE-7CR ARW")
    rim = measure_film_rim(source.pixels)
    if rim is None:
        return None
    x, y, w, h = rim.patch
    rgb = np.median(source.pixels[y:y+h, x:x+w], axis=(0, 1)).astype(float)
    return {"base_xywh": list(rim.patch), "evidence": rim.evidence,
            "rg_bg": (rgb[[0, 2]] / rgb[1]).tolist()}


def summarize(records):
    measured = [r["rg_bg"] for r in records if "rg_bg" in r]
    result = {
        "frames": len(records), "two_edges": len(measured), "rim_color": None,
        "limits": "A camera film-edge estimate only. Keep the same lighting, stock and sensor.",
        "measurements": records,
    }
    if len(measured) < 3:
        result["reason"] = "need at least three frames with matching strips on two sides"
        return result
    median = np.median(measured, axis=0)
    deviation = np.max(np.abs(measured / median - 1), axis=0)
    result["max_relative_deviation_rg_bg"] = deviation.tolist()
    if np.any(deviation > .05):
        result["reason"] = "edge colors disagree by more than 5% from the roll median"
    else:
        result["rim_color"] = median.tolist()
        result["option"] = "--rim-color " + " ".join(str(x) for x in median.tolist())
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="folder with one roll of Sony ILCE-7CR ARWs")
    args = parser.parse_args(argv)
    if not args.folder.is_dir():
        parser.error("expected a folder containing a single roll")
    files = sorted(p for p in args.folder.iterdir() if p.suffix.lower() == ".arw" and p.is_file())
    if not files:
        parser.error("no ARWs found in the selected folder")
    records = []
    for file in files:
        try:
            data = inspect_frame(file) or {"reason": "no matching pair of clear film strips"}
        except (ValueError, OSError, RuntimeError) as error:
            data = {"reason": str(error)}
        records.append({"name": file.name, **data})
    print(json.dumps(summarize(records), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
