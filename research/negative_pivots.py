"""Invert the stored Gray picker bins of factory color-negative presets.

Run python3 -m research.negative_pivots with FLEXCOLOR_RE pointing to the
extracted profiles. This is an internal check of the selected curve graph.
It cannot identify a physical gray card, film base, or an automatic decision.
"""
import argparse
import json
import os
from pathlib import Path

import numpy as np

from flexcolor.inversion import _c519_outer_negative_lut, _c519_single_point_lut
from flexcolor.profiles import image_setting, load_profile
from flexcolor.selected_graph import selected_curve_graph


EXAMPLES = ("Negative_RGB_standard.xml", "Fuji_Superia_X_TRA_800.xml_2",
            "Kodak_Pro_100.xml_2", "Kodak_Gold_Max_400.xml_2")
RGB = np.arange(3)


def _nearest(table, targets):
    rows = np.broadcast_to(table, (3, 16384)).astype(np.int32)
    return np.abs(rows - np.asarray(targets)[:, None]).argmin(axis=1)


def _sample(table, codes):
    return table[RGB, codes].astype(int) >> 6


def anchors(c):
    """Find a representative inverse and check every member of each picker bin."""
    if (c["FilmType"] != 1 or not c.get("ApplyHistogram", True)
            or c.get("DotColor", [0]*7 + [255]*7) != [0]*7 + [255]*7):
        raise ValueError("expected color negative with active histogram and full output range")
    final = selected_curve_graph(c)
    picker = selected_curve_graph(dict(c, Gray=[128]*4))
    gray = np.array(c["Gray"][1:], dtype=int)
    target = int(gray.sum() // 3)
    # This is a bin center convention. The actual single-point constructor
    # has its control point at 64*g, at the lower edge of the picker bin.
    mid = _nearest(picker, gray * 64 + 32)
    matches = (picker >> 6) == gray[:, None]
    if not np.array_equal(_sample(picker, mid), gray):
        raise ValueError("Gray picker bin unreachable")
    outer = _c519_outer_negative_lut(enhanced_shadow=c.get("EnhancedShadow", False))
    shadow = _nearest(outer, c["Shadow"][1:])
    highlight = _nearest(outer, c["Highlight"][1:])
    if not np.all((highlight < mid) & (mid < shadow)):
        raise ValueError("expected interior Gray pivot between the two endpoint codes")

    # Pointwise composition need not commute with the final slope limiter.
    # Check the actual selected tables at all qualifying inputs.
    different = 0
    for ch, value in enumerate(gray):
        curve = _c519_single_point_lut(int(value), target)
        hits = matches[ch]
        different += int(np.count_nonzero(curve[picker[ch, hits]] != final[ch, hits]))
    return {
        "shadow_rgb14": shadow.tolist(), "highlight_rgb14": highlight.tolist(),
        "mid_rgb14": mid.tolist(), "inverse_counts": matches.sum(axis=1).tolist(),
        "gray_rgb8": gray.tolist(), "target": target,
        "output_rgb8": _sample(final, mid).tolist(),
        "output_rgb14": final[RGB, mid].tolist(),
        "missed_target_codes": int(np.count_nonzero(matches & ((final >> 6) != target))),
        "composition_mismatches": different,
    }


def _spread(values):
    """Channel range per preset, measured in integer picker or output bins."""
    values = np.asarray(values, dtype=int)
    span = np.ptp(values, axis=1)
    return {"neutral_n": int((span == 0).sum()), "median": float(np.median(span)),
            "p95": round(float(np.percentile(span, 95)), 3), "max": int(span.max())}


def _controls(profiles, results):
    standard = results[EXAMPLES[0]]
    b, m, h = (np.array(standard[k]) for k in ("shadow_rgb14", "mid_rgb14", "highlight_rgb14"))
    no_curves_before, no_curves_after, targets = [], [], []
    standard_table = selected_curve_graph(profiles[EXAMPLES[0]]).tobytes()
    distinct = {standard_table}
    same_as_standard = []
    gradations_affect_table = 0
    controls = {key: [] for key in ("standard_gray", "standard_mid", "standard_mid_over_shadow",
                                    "standard_fraction_between_endpoints")}
    for name, c in profiles.items():
        row = results[name]
        mid = np.array(row["mid_rgb14"])
        disabled = dict(c, ApplyCurves=False)
        before = selected_curve_graph(dict(disabled, Gray=[128]*4))
        after = selected_curve_graph(disabled)
        no_curves_before.append(_sample(before, mid))
        no_curves_after.append(_sample(after, mid))
        table = selected_curve_graph(c)
        gradations_affect_table += int(not np.array_equal(table, after))
        if name == EXAMPLES[0]:
            continue
        encoded = table.tobytes()
        distinct.add(encoded)
        same_as_standard.append(encoded == standard_table)
        targets.append(row["target"])
        shadow, highlight = np.array(row["shadow_rgb14"]), np.array(row["highlight_rgb14"])
        fixed_gray = selected_curve_graph(dict(c, Gray=profiles[EXAMPLES[0]]["Gray"]))
        controls["standard_gray"].append(_sample(fixed_gray, mid))
        controls["standard_mid"].append(_sample(table, m))
        ratio_mid = shadow * (m / b)
        fraction_mid = highlight + (shadow - highlight) * ((m - h) / (b - h))
        controls["standard_mid_over_shadow"].append(_sample(table, np.rint(ratio_mid).astype(int)))
        controls["standard_fraction_between_endpoints"].append(
            _sample(table, np.rint(fraction_mid).astype(int)))

    def compare(observed, expected, transfer=False):
        delta = np.abs(np.asarray(observed) - np.asarray(expected))
        exact = np.all(delta == 0, axis=1)
        summary = {**_spread(observed), "exact_n": int(exact.sum()),
                   "mean_abs_target_error": round(float(delta.mean()), 4)}
        if transfer:
            summary["exact_with_different_table_n"] = int((exact & ~np.array(same_as_standard)).sum())
        return summary
    gray = [r["gray_rgb8"] for r in results.values()]
    target = [[r["target"]] for r in results.values()]
    return {
        "distinct_selected_tables": len(distinct),
        "gradations_disabled_at_own_mid": {
            "tables_changed": gradations_affect_table,
            "before_gray_vs_stored_inputs": compare(no_curves_before, gray),
            "after_gray_vs_neutral_target": compare(no_curves_after, target),
        },
        "transfer": {
            "n": len(targets), "same_table_as_standard_n": sum(same_as_standard),
            "scope": "Exclude standard itself. Replace Gray only at each preset's own pivot, or keep its complete graph and transfer the standard pivot directly or normalized per channel. Endpoints stay fixed.",
            **{name: compare(values, np.asarray(targets)[:, None], transfer=True)
               for name, values in controls.items()},
        },
    }


def analyze(directory):
    profiles = {}
    for path in sorted(directory.glob("*.xml*")):
        c = image_setting(load_profile(path))
        if c and c["FilmType"] == 1:
            profiles[path.name] = c
    if not set(EXAMPLES).issubset(profiles):
        raise ValueError("missing factory color-negative example profiles")
    results = {k: anchors(c) for k, c in profiles.items()}
    rows = list(results.values())
    targets = [r["target"] for r in rows]
    counts = np.array([r["inverse_counts"] for r in rows])
    codes = np.array([r["mid_rgb14"] for r in rows])
    ratio = codes / np.array([r["shadow_rgb14"] for r in rows])
    return {
        "scope": "Assume stored Gray and endpoints are effective. Invert the graph with identity Gray at 64*g+32, then restore Gray and check floor(mean(g)). Circular recipe check only. No evidence of a measured neutral, film base, Auto decision, scanner response or final export.",
        "units": "Nearest RGB14 inputs, lowest code on ties. Shadow and highlight invert the outer negative curve. Spread is max minus min across RGB after dropping six bits. Neutral means equal bins. Exact means matching all three expected bins.",
        "n": len(rows),
        "target_min_median_max": [min(targets), float(np.median(targets)), max(targets)],
        "distinct_targets": len(set(targets)),
        "inverse_codes_per_channel_min_max": [int(counts.min()), int(counts.max())],
        "tested_channel_codes": int(counts.sum()),
        "missed_target_codes": sum(r["missed_target_codes"] for r in rows),
        "post_gray_composition_mismatches_rgb14": sum(r["composition_mismatches"] for r in rows),
        "before_gray": _spread([r["gray_rgb8"] for r in rows]),
        "after_gray": _spread([r["output_rgb8"] for r in rows]),
        "after_gray_equal_rgb14_n": sum(len(set(r["output_rgb14"])) == 1 for r in rows),
        "mid_over_shadow_p05_p50_p95": np.percentile(ratio, [5, 50, 95], axis=0).round(5).tolist(),
        **_controls(profiles, results),
        "examples": {name: results[name] for name in EXAMPLES},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, default=os.getenv("FLEXCOLOR_RE"))
    args = parser.parse_args()
    if args.profiles is None:
        parser.error("provide --profiles or set FLEXCOLOR_RE")
    print(json.dumps(analyze(args.profiles), indent=2, allow_nan=False))
