"""Check the neutral simulation, scoring and optional local reproduction."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from research import neutral_ramp as audit


SAVED = json.loads((Path(__file__).parent / "research/neutral_ramp.json").read_text())


def test_fit_points_are_excluded_and_extra_absorption_is_bounded():
    np.testing.assert_array_equal(np.rint(10 * audit._FACTORS), [*range(1, 10), *range(11, 21)])
    bands = audit._bands()
    np.testing.assert_allclose(bands[:3] + bands[3:], 1)
    np.testing.assert_array_equal(audit._NM[bands[:3].argmax(axis=1)], [450, 540, 630])
    assert np.all((bands >= 0) & (bands <= 1))


def test_score_uses_all_channels_and_counts_improved_patches():
    target = np.full((2, 3), 0.5)
    first = target + np.array([[3, 4, 0], [1, 0, 0]]) / 255
    second = target + np.array([[2, 2, 2], [3, 0, 0]]) / 255
    metrics = audit._score(target, first, second)
    assert metrics["patches"] == 2 and metrics["improved"] == 1
    assert metrics["max_before"] == 4 and metrics["max_after"] == 3
    assert metrics["rmse_before"] == round(np.sqrt(26/6), 5)
    assert metrics["rmse_after"] == round(np.sqrt(21/6), 5)
    with pytest.raises(ValueError, match="open unit interval"):
        audit._score(target, first, np.ones_like(second))


def test_saved_neutral_improvement_and_color_regression():
    ramp, red = SAVED["neutral"], SAVED["subset_630nm_0.30"]
    assert ramp["improved"] == ramp["patches"] == 19
    assert ramp["rmse_after"] < 0.6 < 4 < ramp["rmse_before"]
    total = SAVED["colored"]["0.30"]
    assert total["patches"] == 6 * 19 and total["improved"] == 73
    assert total["rmse_before"] > total["rmse_after"]
    assert total["max_before"] < total["max_after"]
    assert red["improved"] == 0 and red["rmse_before"] < red["rmse_after"]


@pytest.mark.slow
def test_local_neutral_ramp_reproduction():
    settings, dcp, directory = map(os.getenv, ("FC_UNPAIRED_SETTINGS", "FC_SONY_DCP", "FLEXCOLOR_RE"))
    if not all((settings, dcp, directory)):
        pytest.skip("set FC_UNPAIRED_SETTINGS, FC_SONY_DCP and FLEXCOLOR_RE for local reproduction")
    pytest.importorskip("colour")
    assert audit.report(settings, dcp, Path(directory) / "Flextight_X5_949.icc") == SAVED
