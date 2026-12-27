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
