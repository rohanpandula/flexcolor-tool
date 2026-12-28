"""Check the inverse and the limits of a neutral picker bin."""
import json
import os
from pathlib import Path

import numpy as np
import pytest

from flexcolor.selected_graph import selected_curve_graph
from research import negative_pivots as pivots


def _synthetic():
    identity = {"Points": [{"X": 0, "Y": 0}, {"X": 255, "Y": 255}]}
    bend = {"Points": [{"X": 0, "Y": 0}, {"X": 120, "Y": 96}, {"X": 255, "Y": 255}]}
    return {"FilmType": 1, "Gamma": 2.0, "Gray": [128, 155, 133, 97],
            "Shadow": [0, 100, 200, 300], "Highlight": [16383, 16100, 16000, 15900],
            "Gradations": [bend] + [identity]*6}


def test_inverse_bin_is_not_a_unique_code_and_gradations_precede_gray():
    c = _synthetic()
    row = pivots.anchors(c)
    assert row["target"] == 128  # Truncated mean, independent of the first Gray field.
    assert row["output_rgb8"] == [128]*3
    assert row["composition_mismatches"] == row["missed_target_codes"] == 0
    assert min(row["inverse_counts"]) > 1
    mid = np.array(row["mid_rgb14"])
    picker = selected_curve_graph(dict(c, Gray=[128]*4))
    for ch, g in enumerate(c["Gray"][1:]):
        hits = np.flatnonzero((picker[ch] >> 6) == g)
        assert len(hits) == row["inverse_counts"][ch]
        assert mid[ch] in hits
    disabled = selected_curve_graph(dict(c, ApplyCurves=False))
    assert not np.array_equal(disabled[np.arange(3), mid] >> 6, row["output_rgb8"])
    assert pivots.anchors(dict(c, ApplyCurves=False))["mid_rgb14"] != row["mid_rgb14"]


def test_reject_nonnegative_or_inactive_histogram():
    for change in ({"FilmType": 2}, {"ApplyHistogram": False}):
        with pytest.raises(ValueError, match="color negative"):
            pivots.anchors(dict(_synthetic(), **change))


@pytest.mark.slow
@pytest.mark.skipif(not os.getenv("FLEXCOLOR_RE"), reason="set FLEXCOLOR_RE to extracted profiles")
def test_negative_profile_report_reproduction():
    report = pivots.analyze(Path(os.environ["FLEXCOLOR_RE"]))
    saved = Path(pivots.__file__).with_suffix(".json")
    assert report == json.loads(saved.read_text())
    assert report["n"] == report["after_gray"]["neutral_n"] == 90
    assert report["missed_target_codes"] == 0
    assert report["distinct_selected_tables"] == 86
    assert report["transfer"]["standard_gray"]["exact_with_different_table_n"] == 0
