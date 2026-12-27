"""Compare two hypotheses for the detector input on four offline FFF previews.

Run from the repository root with PYTHONPATH=. and supply --public-samples
and --genuine. No saved film setting is available to either detector call.
"""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import re

import numpy as np
import tifffile

from flexcolor.capture_levels import capture_levels, prepare_detector_rows
from flexcolor.film_detector import detect_film
from flexcolor.scanner_fff import read_scanner_fff
from research.auto_level_histories import sha256


CLASSES = {0: "positive", 1: "color negative", 2: "black and white", None: "undetermined"}


def check_file(path):
    # Decode only the reduced scanner raster. No processed RGB8 or C519 crop.
    words = tifffile.imread(path, key=2)
    if words.dtype != np.uint16 or words.ndim != 3 or words.shape[-1] != 3:
        raise ValueError("expected RGB16 in IFD2")
    direct = words >> 2
    squared = (np.square(direct, dtype=np.uint32) // 16383).astype(np.uint16)
    detections = {name: detect_film(prepare_detector_rows(pixels))
                  for name, pixels in (("direct", direct), ("squared", squared))}

    forced = {name: asdict(capture_levels(d, negative=True)) for name, d in detections.items()}

    # Open the stored settings only after both pixel-based predictions.
    scan = read_scanner_fff(path, load_ifd0_pixels=False)
    saved, = {s["ImageCorrection"]["FilmType"] for s in scan.all_settings}
    return {
        "sha256": sha256(path), "preview_wh": words.shape[1::-1],
        "stored_film_type": saved, "stored_class": CLASSES[saved],
        "role": "unsupported monochrome control" if saved == 2 else "color comparison",
        "forced_negative_levels": forced if saved in (1, 2) else None,
        **{name: {**asdict(d), "returned_class": CLASSES[d.film_type],
                  "matches_stored": d.film_type == saved}
           for name, d in detections.items()},
    }


def report(public_samples, genuine):
    names = ("black&white.fff", "color_negative.fff", "color_positive.fff")
    files = {name: check_file(public_samples / name) for name in names}
    files["genuine-base-mode0.fff"] = check_file(genuine)
    color = [v for v in files.values() if v["stored_film_type"] in (0, 1)]
    return {
        "hypotheses": "Direct uses IFD2 RGB16 >> 2. Squared uses floor(direct squared / 16383) to test gamma 2. Both use the same horizontal median filter.",
        "limits": "Saved film type may be forced. Neither preview represents verified live sensor input.",
        "control": "Black and white is outside this detector's two classes. Exclude this control from color counts.",
        "decision": "Eligible samples with four or more of nine votes return color negative. Fewer return positive. Insufficient signal returns undetermined.",
        "forced_negative_levels": "Independent capture prediction with negative forced, default zero percentages and both cast corrections. Shown only for negatives.",
        "units": "RGB14 bounds. Low and high are the 5% and 95% estimates. Angles are in degrees in low, high order.",
        "color_files": len(color),
        "color_agreements": {key: sum(v[key]["matches_stored"] for v in color)
                             for key in ("direct", "squared")},
        "files": files,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-samples", required=True, type=Path)
    parser.add_argument("--genuine", required=True, type=Path)
    data = json.dumps(report(**vars(parser.parse_args())), indent=2)
    print(re.sub(r"\[[\s\d,]+\]", lambda m: json.dumps(json.loads(m[0])), data))
