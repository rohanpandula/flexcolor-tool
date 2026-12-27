"""Portable C519 selection-to-raster checks. No installed software required."""

from dataclasses import replace
import json
from pathlib import Path

import pytest

from research.verify_selected_pipeline import audit, compare_selection, graph_captures


def test_saved_selections_match_raw_stages_tables_and_native_rasters():
    expected = Path(__file__).parent / "research/selected_pipeline_evidence.json"
    assert audit() == json.loads(expected.read_text())


def test_one_changed_table_word_fails_even_before_pixel_comparison(tmp_path):
    capture = next(graph_captures())
    table = bytearray(capture.tables)
    table[0] ^= 1
    with pytest.raises(ValueError, match="selected tables differs in 1/49152"):
        compare_selection(replace(capture, tables=bytes(table)), tmp_path / "fixture.fff", {})


def test_recovered_c519_sources_are_distinct_from_retained_deltas():
    from research.verify_c519_sources import audit as recovered_audit
    from research.verify_selected_pipeline import raw_captures, sha256

    ledger = Path(__file__).parent / "research/c519_recovered_sources.json"
    cases = json.loads(ledger.read_bytes())["cases"]
    observed = recovered_audit()
    retained = {sha256(c.source) for collect in (graph_captures, raw_captures) for c in collect()}
    report = json.loads(ledger.with_name("selected_pipeline_evidence.json").read_bytes())
    retained.add(report["separate_radius_10_hash_only"]["source_sha256"])
    assert len(retained) == 42
    assert not retained.intersection(row["source_sha256"] for row in cases)
    assert observed["distinct_source_files"] == len(cases) == 44
    assert observed["distinct_rgb8_outputs"] == 20
    assert len(observed["same_retained_rgb16_tiff"]) == 19
    assert len(observed["decoded_rgb8_hash_only"]) == 25


def test_equal_settings_with_different_xml_are_not_the_same_source():
    from research.verify_c519_sources import recover
    from research.verify_selected_pipeline import ROOT, member

    ledger = Path(__file__).parent / "research/c519_recovered_sources.json"
    case = next(r for r in json.loads(ledger.read_bytes())["cases"] if r["name"] == "portra-gradations")
    base = member(ROOT / "c519_endpoints_one_v1", "reference.fff.gz")
    first = case["changes"]["Gradations"][0]["Points"][0]
    first["DY"] = first.pop("DY")
    # The dictionary is semantically identical but DY now follows X and Y.
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        recover(base, case)
