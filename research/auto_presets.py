"""Read Auto Levels controls and audit saved setup and 3F records.

Run python3 -m research.auto_presets with FLEXCOLOR_RE, FC_PUBLIC_SAMPLES
and FC_SUPERIA_SAMPLE or supply the corresponding command-line parameters.
No saved endpoints enter the levels reader. The optional analysis compares
stored fields and does not identify a user action or a scanner exposure.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import plistlib
from xml.parsers.expat import ExpatError

import numpy as np

from flexcolor.auto_input import read_scanner_tone
from flexcolor.profiles import image_setting, load_profile
from flexcolor.scanner_fff import read_scanner_fff
from research.auto_level_histories import PUBLIC, sha256


def controls(correction):
    """Return just the four stored Auto parameters for auto_levels(**kwargs).

    The caller selects the measurement method and validates film type,
    histogram activation and EnhancedShadow as part of the tone setup.
    """
    if not isinstance(correction, dict):
        raise ValueError("expected an ImageCorrection dictionary")
    result = {}
    for end in ("Shadow", "Highlight"):
        value = correction.get("Auto" + end)
        if type(value) is not int or not -100 <= value < 100:
            raise ValueError(f"Auto{end} must be an integer from -100 to 99")
        result["auto_" + end.lower()] = value
        flag = correction.get("RemoveCast" + end)
        if type(flag) is not bool:
            raise ValueError(f"RemoveCast{end} must be Boolean")
        result["remove_cast_" + end.lower()] = flag
    return result


def read_controls(path):
    """Load only the four controls from a setup or selected direct 3F record."""
    path = Path(path)
    try:
        correction = (
            read_scanner_tone(path)
            if path.suffix.lower() == ".fff"
            else image_setting(load_profile(path))
        )
    except (
        plistlib.InvalidFileException,
        ExpatError,
        AttributeError,
        KeyError,
        TypeError,
        OverflowError,
    ) as exc:
        raise ValueError("expected a FlexColor ImageSetting or scanner 3F") from exc
    return controls(correction)


def _endpoints(c):
    return tuple(c["Shadow"][1:] + c["Highlight"][1:])


def _distribution(rows, fields):
    return {
        key: dict(
            sorted(
                Counter(
                    json.dumps(row[key], allow_nan=False) if key in row else "absent"
                    for row in rows
                ).items()
            )
        )
        for key in fields.split()
    }


def _summary(records):
    corrections = [r["ImageCorrection"] for r in records]
    points = [_endpoints(c) for c in corrections]
    gray = [tuple(c["Gray"][1:]) for c in corrections]
    for c in corrections:
        controls(c)
    return {
        "records": len(corrections),
        "description": _distribution(
            [r["ImageDescription"] for r in records],
            "Exposure AdaptiveLight Aperture ISO CaptureType",
        ),
        "correction": _distribution(
            corrections,
            "AutoShadow AutoHighlight RemoveCastShadow RemoveCastHighlight ApplyHistogram "
            "EnhancedShadow ApplyCurves AutoGray EV Gamma Brightness Lightness Contrast",
        ),
        "distinct_endpoint_tuples": len(set(points)),
        "endpoint_words": 6 * len(points),
        "words_divisible_by_64": sum(x % 64 == 0 for p in points for x in p),
        "master_pair_is_rgb_min_max": sum(
            c["Shadow"][0] == min(c["Shadow"][1:])
            and c["Highlight"][0] == max(c["Highlight"][1:])
            for c in corrections
        ),
        "distinct_gray_rgb": len(set(gray)),
        "distinct_truncated_gray_means": len({sum(row) // 3 for row in gray}),
    }


def _nearest(train, query):
    # Lexicographic order of the unique endpoint tuples breaks distance ties.
    return int(np.argmin(np.sum((train - query) ** 2, axis=1)))


def _predictability(presets, archives):
    lookup = defaultdict(set)
    for c in presets:
        lookup[_endpoints(c)].add(tuple(c["Gray"][1:]))
    if len(lookup) < 8 or any(len(group) != 1 for group in lookup.values()):
        raise ValueError(
            "expected at least eight endpoint groups with unambiguous saved Gray"
        )
    x = np.array(sorted(lookup), dtype=np.int64)
    y = np.array([next(iter(lookup[tuple(p)])) for p in x])
    # Each different six-value tuple gets one vote. Exclude copies before
    # fitting any model. All query endpoints are taken from saved settings.
    predicted = []
    for i, row in enumerate(x):
        xt, yt = np.delete(x, i, axis=0), np.delete(y, i, axis=0)
        design = np.column_stack([np.ones(len(xt)), xt])
        coef, _, rank, _ = np.linalg.lstsq(design, yt, rcond=None)
        if rank != 7:
            raise ValueError("rank deficient endpoint data")
        predicted.append(
            [
                np.median(yt, axis=0),
                yt[_nearest(xt, row)],
                np.clip(np.rint(np.r_[1, row] @ coef), 1, 255),
            ]
        )
    scores = {}
    for name, estimate in zip(
        ("training_median", "nearest", "affine"), np.array(predicted).transpose(1, 0, 2)
    ):
        error = abs(estimate - y)
        scores[name] = {
            "exact_triplets": int(np.all(error == 0, axis=1).sum()),
            "channel_mae": round(float(error.mean()), 4),
            "channel_abs_p95": round(float(np.percentile(error, 95)), 4),
            "target_mae": round(
                float(abs(estimate.sum(axis=1) // 3 - y.sum(axis=1) // 3).mean()), 4
            ),
        }
    examples = {}
    for name, scan in archives.items():
        c = scan.settings["ImageCorrection"]
        if c["FilmType"] == 1:
            query = _endpoints(c)
            examples[name] = {
                "exact_endpoint_match": query in lookup,
                "nearest_preset_gray": y[_nearest(x, query)].tolist(),
                "selected_gray": c["Gray"][1:],
            }
    return {
        "method": "Deduplicate the six saved endpoint values, hold out one tuple at a time. Nearest uses Euclidean distance in RGB14. Affine fits an intercept and all six values, then rounds. Errors use 8-bit units. Target is the truncated mean. No image pixels enter these fits.",
        "unique_tuples": len(x),
        "scores": scores,
        "selected_negative_records_full_lookup": examples,
    }


def report(profiles, public_samples, genuine):
    records, digests = [], []
    for path in sorted(profiles.glob("*.xml*")):
        setting = load_profile(path)
        correction = image_setting(setting)
        if correction and correction.get("FilmType") == 1:
            records.append(setting["ImageSetting"])
            digests.append(sha256(path))
    paths = {name: public_samples / name for name in PUBLIC}
    paths["genuine-base-mode0.fff"] = genuine
    scans = {
        name: read_scanner_fff(p, load_ifd0_pixels=False) for name, p in paths.items()
    }
    histories = [r for scan in scans.values() for r in scan.all_settings]
    return {
        "limits": "Saved fields only. Exposure units and scanner gain are unknown. A shared value cannot establish the Auto method. Histories include edits on the same four images.",
        "color_negative_xml": {
            "sha256_of_sorted_hex_digests": hashlib.sha256(
                "".join(sorted(digests)).encode()
            ).hexdigest(),
            "unique_files": len(set(digests)),
            **_summary(records),
        },
        "scanner_histories": _summary(histories),
        "files": {
            name: {
                "sha256": sha256(paths[name]),
                "records": len(scan.all_settings),
                "selected_index": scan.current_ix,
                "film_type": scan.settings["ImageCorrection"]["FilmType"],
                "selected_controls": controls(scan.settings["ImageCorrection"]),
                "distinct_controls": len(
                    {
                        tuple(controls(r["ImageCorrection"]).values())
                        for r in scan.all_settings
                    }
                ),
            }
            for name, scan in scans.items()
        },
        "gray_from_saved_endpoints": _predictability(
            [r["ImageCorrection"] for r in records], scans
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, default=os.getenv("FLEXCOLOR_RE"))
    parser.add_argument(
        "--public-samples", type=Path, default=os.getenv("FC_PUBLIC_SAMPLES")
    )
    parser.add_argument("--genuine", type=Path, default=os.getenv("FC_SUPERIA_SAMPLE"))
    args = parser.parse_args()
    if None in vars(args).values():
        parser.error("provide --profiles, --public-samples and --genuine")
    print(json.dumps(report(**vars(args)), indent=2, allow_nan=False))
