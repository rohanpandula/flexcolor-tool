"""Independent tests for the three-light relative response diagnostic."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from research import sony_bands as bands


SAVED = json.loads((Path(__file__).parent / "research/sony_bands.json").read_text())


def test_tile_means_preserve_both_greens_and_lower_rail_noise():
    raw = np.full((96, 144), 512, dtype=np.uint16)
    raw[::2, ::2] = 501
    raw[::2, 1::2] = 600
    raw[1::2, ::2] = 640
    raw[1::2, 1::2] = 810
    raw[48:, 96:] += 10
    result = bands._tile_means(raw)
    assert result.shape == (2, 3, 3)
    np.testing.assert_array_equal(result[0, 0], [501, 620, 810])
    np.testing.assert_array_equal(result[1, 2], [511, 630, 820])
    with pytest.raises(ValueError, match="whole"):
        bands._tile_means(raw[:-1])


def test_holdout_uses_measured_sum_and_does_not_train_on_right_half():
    matrix = np.array([[1., .1, .08], [.16, 1., .25], [.09, .05, 1.]])
    diagonal = np.random.default_rng(330).uniform(.02, .25, (5, 10, 3))
    signals = matrix * diagonal[:, :, None, :]
    signals[0, 0, 0, 0] = .01
    signals[2, 6, 1, 1] = .9
    result = bands._evaluate(signals)
    assert result["left_tiles"] == result["right_tiles"] == 24
    assert result["excluded"] == 2
    assert result["right_errors"]["max_pct"] == [0, 0, 0]
    assert min(result["right_without_separation"]["median_pct"]) > 0

    # Alter one test-side leak only. A circular check mixing the fitted
    # matrix with truth would still give perfect reconstruction.
    signals[:, 5:, 0, 1] += .01
    changed = bands._evaluate(signals)
    assert changed["left_response"] == result["left_response"] == matrix.tolist()
    assert changed["right_response_diagnostic"] != result["right_response_diagnostic"]
    assert changed["right_errors"]["median_pct"][0] > 0
    expected = 100 * np.abs(np.linalg.inv(matrix) @ [.01, 0., 0.]) / diagonal[0, 5]
    actual = bands._score(matrix, signals[0, 5].sum(axis=1)[None, :], diagonal[0, 5][None, :])
    np.testing.assert_allclose(actual["median_pct"], expected, atol=.00001)


def test_empty_incomplete_bad_and_singular_data_are_rejected():
    with pytest.raises(ValueError, match="independent"):
        bands._evaluate(np.full((3, 4, 3, 3), .1))
    with pytest.raises(ValueError, match="both halves"):
        bands._evaluate(np.zeros((3, 4, 3, 3)))
    for bad in (np.full((3, 4, 3, 3), np.nan), np.ones((3, 4, 2, 3))):
        with pytest.raises(ValueError, match="finite"):
            bands._evaluate(bad)


def test_wrong_sample_refused_before_decoding(tmp_path):
    name = next(iter(bands._HASHES))
    (tmp_path / name).write_bytes(b"unrelated")
    with pytest.raises(ValueError, match="SHA-256"):
        bands.report(tmp_path)


def test_saved_numbers_and_common_white_sensitivity():
    assert [row["sha256"] for row in SAVED["files"]] == list(bands._HASHES.values())
    assert all(row["at_or_above_camera_white"] == 0 for row in SAVED["files"])
    first = SAVED["nominal_span"]
    second = SAVED["camera_span_check"]
    assert first["left_tiles"] == second["left_tiles"] == 13068
    assert first["right_tiles"] == 13026 and second["right_tiles"] == 13042
    assert first["left_tiles"] + first["right_tiles"] + first["excluded"] == 132*198
    assert 2.10 < first["condition_2"] < 2.11
    np.testing.assert_allclose(first["right_errors"]["p95_pct"], [3.33, 6.27, 2.01], atol=.01)
    assert first["generic_sony_scenario"]["right_errors"]["median_pct"][1] > 30
    np.testing.assert_allclose(first["right_errors"]["p95_pct"],
                               second["right_errors"]["p95_pct"], atol=.001)


@pytest.mark.slow
def test_real_sony_triplet_reproduces_saved_measurements():
    directory = os.getenv("FLEXCOLOR_SONY_RGB_LIGHT_FIXTURES")
    if not directory or not all((Path(directory) / p).is_file() for p in bands._HASHES):
        pytest.skip("set FLEXCOLOR_SONY_RGB_LIGHT_FIXTURES to the pinned Sony sample folder")
    settings = os.getenv("FC_UNPAIRED_SETTINGS")
    result = bands.report(directory, settings)
    if settings is None:
        expected = json.loads(json.dumps(SAVED))
        del expected["nominal_span"]["generic_sony_scenario"]
    else:
        expected = SAVED
    assert result == expected
