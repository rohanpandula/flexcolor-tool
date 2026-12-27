"""Compare pixel-only Auto Levels measurements to archived settings offline.

Run from the repository root with PYTHONPATH=. and provide --public-samples
(the three public FFFs), --genuine (genuine-base-mode0.fff) and optionally
--profiles (the extracted XML directory). JSON goes to standard output.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np

from flexcolor.auto_levels import auto_levels
from flexcolor.profiles import image_setting, load_profile
from flexcolor.scanner_fff import read_scanner_fff


PUBLIC = ("black&white.fff", "color_negative.fff", "color_positive.fff")
CROP = ("CropLeft", "CropTop", "CropRight", "CropBottom")


def sha256(path):
    with path.open("rb") as source:
        digest = hashlib.sha256()
        for block in iter(lambda: source.read(1 << 20), b""):
            digest.update(block)
        return digest.hexdigest()


def pixel_bounds(shape, crop, frame):
    h, w = shape[:2]
    if not any(crop):
        return 0, 0, w, h
    left, top, right, bottom = crop
    # Only the two stored scale factors are single precision. Truncate
    # origin and extent independently, including a declared full crop.
    sx, sy = float(np.float32(w / frame[0])), float(np.float32(h / frame[1]))
    return int(left * sx), int(top * sy), int((right - left) * sx), int((bottom - top) * sy)


def controls(c):
    return dict(negative=c["FilmType"] in (1, 2), auto_shadow=c["AutoShadow"],
                auto_highlight=c["AutoHighlight"], enhanced_shadow=c["EnhancedShadow"],
                remove_cast_shadow=c["RemoveCastShadow"],
                remove_cast_highlight=c["RemoveCastHighlight"])


def measure(plane, crop, frame, options):
    x, y, w, h = pixel_bounds(plane.shape, crop, frame)
    roi = plane[y:y + h, x:x + w]
    if min(x, y) < 0 or roi.shape[:2] != (h, w):
        raise ValueError("crop outside the raster")
    result = {"xywh": [x, y, w, h]}
    for method in ("spatial", "histogram"):
        v = auto_levels(roi, method=method, **options)
        result[method] = v.shadow + v.highlight
    return result


def compare(records, indexes, preview, full):
    predictions = np.array([p[m] for p in (preview, full) for m in ("spatial", "histogram")])
    saved = {}
    for i in indexes:
        c = records[i]["ImageCorrection"]
        key = tuple(c["Shadow"][1:] + c["Highlight"][1:])
        saved.setdefault(key, []).append(i)
    return [
        {"indexes": ids, "saved": rgb,
         "equal": (predictions == rgb).sum(axis=1).tolist(),
         "equal_if_floored": (predictions // 64 * 64 == rgb).sum(axis=1).tolist()}
        for rgb, ids in saved.items()
    ]


def check_file(path):
    # Some legacy samples retain bit 1 in the 16-bit container.
    scan = read_scanner_fff(path, validate_14bit=False)
    records = scan.all_settings
    options = controls(records[0]["ImageCorrection"])
    crops = {}
    for i, record in enumerate(records):
        if controls(record["ImageCorrection"]) != options:
            raise ValueError("these fixtures require uniform Auto controls per file")
        crop = tuple(record["ImageDescription"][k] for k in CROP)
        crops.setdefault(crop, []).append(i)
    frame = max(((r, b) for left, t, r, b in crops if left == t == 0 and r and b),
                key=lambda wh: wh[0] * wh[1], default=None)
    if not frame and any(map(any, crops)):
        raise ValueError("no full frame for scaling the saved crop")
    results = []
    preview14 = scan.preview_rgb16 >> 2
    for crop, indexes in crops.items():
        preview = measure(preview14, crop, frame, options)
        full = measure(scan.pixels_u14, crop, frame, options)
        results.append({"crop": crop, "preview": preview, "full": full,
                        "comparisons": compare(records, indexes, preview, full)})
    return {"sha256": sha256(path), "records": len(records), "controls": options,
            "inferred_frame": frame, "regions": results}


def check_profiles(directory, negative):
    settings = {p: c for p in directory.glob("*.xml*") if (c := image_setting(load_profile(p)))}
    shadows = [c["Shadow"][1:] for c in settings.values() if c["FilmType"] == 1]
    if not shadows:
        raise ValueError("no color negative profiles found")
    original = read_scanner_fff(negative, load_ifd0_pixels=False).all_settings[0]["ImageCorrection"]
    fields = ("Shadow", "Highlight", "Gray", "Gradations")
    matching = [p for p, c in settings.items() if all(c[k] == original[k] for k in fields)]
    digest = hashlib.sha256("".join(sorted(map(sha256, settings))).encode("ascii"))
    return {"image_settings": len(settings), "sha256_of_sorted_hex_digests": digest.hexdigest(),
            "color_negative_count": len(shadows),
            "median_color_shadow": np.median(shadows, axis=0).tolist(),
            "color_negative_record_0_fields": fields, "matching_presets": len(matching),
            "kodak_vps_iii_160_matches": directory / "Kodak_VPS_III_160.xml_2" in matching}


def report(public_samples, genuine, profiles):
    files = {name: check_file(public_samples / name) for name in PUBLIC}
    files["genuine-base-mode0.fff"] = check_file(genuine)
    result = {
        "hypotheses": "Both raster and method choices are hypotheses. Saved edits do not identify Auto.",
        "geometry": "Scanner coordinates. Zero crop uses all pixels. Frame inferred from largest origin-aligned crop.",
        "units": "Unrounded method outputs in RGB14, shadow RGB then highlight RGB. Both rasters shifted right two bits.",
        "counts": "Equal channels out of six, ordered preview spatial, preview histogram, full spatial, full histogram.",
        "equal_if_floored": "Diagnostic only. Floor each prediction to a multiple of 64 before comparison.",
        "files": files,
    }
    if profiles:
        result["profiles"] = check_profiles(profiles, public_samples / "color_negative.fff")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-samples", type=Path, required=True)
    parser.add_argument("--genuine", type=Path, required=True)
    parser.add_argument("--profiles", type=Path)
    data = report(**vars(parser.parse_args()))
    # Keep each short numeric vector on a single line.
    print(re.sub(r"\[[\s\d.,-]+\]", lambda m: " ".join(m[0].split()).replace("[ ", "[").replace(" ]", "]"),
                 json.dumps(data, indent=2, allow_nan=False)))
