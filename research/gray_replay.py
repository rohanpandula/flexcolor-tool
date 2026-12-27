"""Withhold Gray on one known scanner image and test profile inheritance.

The original endpoints and Gradations identify an installed setup. Only Gray
comes from that setup when rendering the edited image. All remaining recipe
fields, including edited endpoints, are supplied. No automatic event is assumed.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from flexcolor.inversion import apply_c519_rgb14_tail
from flexcolor.profiles import image_setting, load_profile
from flexcolor.scanner_direct import _apply_usm_rgb14_rows
from flexcolor.scanner_fff import read_scanner_fff
from flexcolor.selected_graph import selected_curve_graph
from research.auto_level_histories import sha256


SOURCE = "e15fbef9a35c8647860ef0fdbfb63a7cca27669cfd3377e397d32ddc99f7a976"
TABLE = "f0e501cfbd89cf96816070a1042152948f5d96db4202190d0df8030ac37791ca"
PIXELS = "c2fcdd746e460c7f384769643bfc9860c9d540131fae7d6a41a678aaf2bd673e"
FIELDS = ("FilmType", "Shadow", "Highlight", "Gradations")


def select_profile(first, profiles):
    """Fail if the non-Gray fields leave more than one possible setup."""
    matches = []
    for name, profile in profiles:
        if profile and all(first[k] == profile[k] for k in FIELDS):
            matches.append((name, profile))
    if len(matches) != 1:
        raise ValueError(f"expected one matching original setup, found {len(matches)}")
    return matches[0]


def without_gray(record):
    return {k: v for k, v in record["ImageCorrection"].items() if k != "Gray"}


def _output(strip, tables, correction, start, stop):
    low = max(start - 1, 0)
    pixels = strip[low:stop + 1]
    if np.any(pixels & 3):
        raise ValueError("unexpected source alignment")
    mapped = apply_c519_rgb14_tail(
        pixels >> 2, tables, saturation=correction["Saturation"], lightness=correction["Lightness"],
    )
    rows = _apply_usm_rgb14_rows(
        mapped, halo_start=low, output_start=start, output_rows=stop - start,
        image_height=len(strip), amount=correction["USMAmount"],
        noise_limit=correction["USMNoiseLimit"],
    )
    return (rows >> 6).astype(np.uint8)


def check(source, profiles):
    if sha256(source) != SOURCE:
        raise ValueError("expected the original public color negative")
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    first, edited = without_gray(fff.all_settings[0]), without_gray(fff.settings)
    name, preset = select_profile(first, (
        (p, image_setting(load_profile(p))) for p in sorted(profiles.glob("*.xml*"))
    ))
    prediction = preset["Gray"]
    predicted = selected_curve_graph(dict(edited, Gray=prediction))
    reset = selected_curve_graph(dict(edited, Gray=[128] * 4))
    if hashlib.sha256(predicted.astype("<u2").tobytes()).hexdigest() != TABLE:
        raise ValueError("predicted table differs from the archived table")
    # Change one thing at a time. Endpoint edits and sharpening stay fixed.
    strip = fff.mapped_ifd0_u16()
    predicted_hash, reset_hash = hashlib.sha256(), hashlib.sha256()
    changes = np.zeros(3, dtype=np.int64)
    max_delta = 0
    for start in range(0, len(strip), 80):
        stop = min(start + 80, len(strip))
        primary = _output(strip, predicted, edited, start, stop)
        control = _output(strip, reset, edited, start, stop)
        predicted_hash.update(primary)
        reset_hash.update(control)
        changes += np.count_nonzero(primary != control, axis=(0, 1))
        max_delta = max(max_delta, int(np.abs(primary.astype(np.int16) - control).max()))
    if predicted_hash.hexdigest() != PIXELS or reset_hash.hexdigest() == PIXELS:
        raise ValueError("expected only the inherited Gray result to match the native hash")
    return {
        "scope": "One edited negative with known endpoints and finishing. No Auto label.",
        "source_sha256": SOURCE, "selected_index": fff.current_ix,
        "selection_fields": list(FIELDS), "profile": name.name, "profile_sha256": sha256(name),
        "predicted_gray": prediction, "target": sum(prediction[1:]) // 3,
        "matching_history_indices": [
            i for i, record in enumerate(fff.all_settings)
            if record["ImageCorrection"]["Gray"] == prediction
        ],
        "table_sha256": TABLE, "native_rgb8_sha256": predicted_hash.hexdigest(),
        "components": int(strip.size),
        "reset_control": {
            "rgb8_sha256": reset_hash.hexdigest(),
            "changed_lut_entries": int(np.count_nonzero(predicted != reset)),
            "changed_components": int(changes.sum()), "changed_rgb": changes.tolist(),
            "max_abs_delta_rgb8": max_delta,
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--negative", required=True, type=Path)
    parser.add_argument("--profiles", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.negative, args.profiles), indent=2))
