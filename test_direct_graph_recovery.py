"""Portable metadata-only graph regressions against immutable native hashes."""

from copy import deepcopy
import json
from pathlib import Path

import pytest

from research.direct_color_recovery import selected_curve_graph, sha256
from research.direct_graph_audit import audit, negative_controls, neutral, saved_modern_cases


EVIDENCE = json.loads((Path(__file__).parent / "research/direct_graph_composition_evidence.json").read_text())


@pytest.mark.parametrize("case", EVIDENCE["cases"], ids=lambda case: case["name"])
def test_selected_graph_matches_existing_native_table_hash(case):
    result = selected_curve_graph(case["inputs"])
    assert result.shape == (3, 16384)
    assert sha256(result.astype("<u2", copy=False).tobytes()) == case["expected_native_sha256"]


def test_graph_negative_controls_retain_native_distinctions():
    assert negative_controls(EVIDENCE["cases"]) == EVIDENCE["negative_controls"]


@pytest.mark.parametrize("changes", (
    {"Gamma": 0}, {"Gamma": float("inf")}, {"Gamma": 1e300}, {"Gamma": True},
    {"ApplyHistogram": 1}, {"ApplyCurves": 0}, {"Contrast": 10},
    {"DotColor": [1] * 7 + [254] * 7},
    {"ApplyHistogram": False, "DotColor": [25] * 7 + [230] * 7},
    {"ApplyHistogram": False, "FilmType": 0},
))
def test_graph_rejects_unproven_or_unsafe_constructor_inputs(changes):
    correction = {**neutral(), **changes}
    with pytest.raises(ValueError):
        selected_curve_graph(correction)


def test_histogram_off_with_nonidentity_curves_remains_unproven():
    correction = deepcopy(next(case["inputs"] for case in EVIDENCE["cases"]
                               if case["name"] == "portra-master"))
    correction["ApplyHistogram"] = False
    with pytest.raises(ValueError, match="identity curves"):
        selected_curve_graph(correction)


def test_saved_modern_inputs_are_replayed_without_claiming_source_verification():
    results = saved_modern_cases()
    assert len(results) == 4
    for actual, saved in zip(results, EVIDENCE["cases"][-4:], strict=True):
        assert actual["verification"] == "saved graph inputs only"
        assert "source_sha256" not in actual and "correction_sha256" not in actual
        assert actual["saved_source_sha256"] == saved["source_sha256"]
        assert actual["saved_correction_sha256"] == saved["correction_sha256"]
        assert actual["generated_sha256"] == saved["expected_native_sha256"]
        assert actual["inputs"] == saved["inputs"]


def test_graph_audit_never_silently_substitutes_saved_inputs(tmp_path):
    with pytest.raises(ValueError, match="either --modern or --saved-modern"):
        audit(tmp_path, tmp_path)
    with pytest.raises(ValueError, match="choose --modern or --saved-modern"):
        audit(tmp_path, tmp_path, tmp_path, saved_modern=True)
    with pytest.raises(ValueError, match="required together"):
        audit(tmp_path, saved_modern=True)
