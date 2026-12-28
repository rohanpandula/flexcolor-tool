"""Unit tests and optional regeneration with the private 949 sample."""
import json
import os
from pathlib import Path

import numpy as np
import pytest

from research import shared_response as response


HERE = Path(response.__file__).parent
REPORT = json.loads((HERE / "shared_response.json").read_text())


def test_anchor_preserves_shape_extremes_and_density_law():
    base = np.array([.4, .2, .1])
    codes = np.array([14000, 10000, 7000])
    sample = np.stack([np.zeros(3), base/4, base, np.ones(3)])
    image = sample[None, ::-1]
    result = response.predict_rgb14(image, power=2, base_signal=base, base_rgb14=codes)
    assert result.shape == image.shape
    np.testing.assert_allclose(result[0], [np.full(3, 16383), codes, codes/2, np.zeros(3)])
    np.testing.assert_array_equal(image[0, 2], base/4)


@pytest.mark.parametrize("changes", [
    {"transmission": [0, 1]}, {"transmission": [-.1, .2, .3]},
    {"transmission": [0, np.nan, 0]}, {"transmission": [1j, 0, 1]},
    {"base_signal": [0, .1, .2]}, {"base_signal": [1.1, .5, .1]},
    {"base_rgb14": [100, 0, 500]}, {"base_rgb14": [1, 2, 16384]},
    {"power": True}, {"power": 0}, {"power": np.nan},
])
def test_invalid_signal_or_anchor(changes):
    args = dict(transmission=[.1]*3, power=2., base_signal=[.2]*3, base_rgb14=[1000]*3)
    with pytest.raises(ValueError):
        response.predict_rgb14(**(args | changes))


def test_integer_sqrt_control():
    values = np.arange(16384)
    ramp = 16383 * np.sqrt(values/16383)
    for op, key in [(np.floor, "floor"), (np.rint, "nearest")]:
        assert response._support(op(ramp).astype(int))[key] == 0
    assert response._support(values)["floor"] > .2


def test_anchoring_does_not_resolve_power():
    spec = REPORT["spectral"]
    models = spec["models"]
    measured = REPORT["scanner_949"]["base_rgb14"]
    for p in (2., 2.2):
        trial = models[f"base_anchor_{p}"]
        assert trial["superia_base_mid_rgb14"][0] == measured
        assert trial["superia_base_error_pct"] == [0]*3
    a, b = (models[k]["trial_mid_rgb8_superia_ultramax"] for k in
            ("base_anchor_2.0", "base_anchor_2.2"))
    assert np.all(np.array(a) > b)
    base = np.array(spec["base_signal"])
    np.testing.assert_allclose(np.sqrt(base)*spec["anchored_gain_2"]*16383, measured)
    chart_only = np.sqrt(base * spec["chart_linear_gain"]) * 16383
    np.testing.assert_array_equal(np.rint(chart_only), models["icc_gain_sqrt"]["superia_base_mid_rgb14"][0])
    assert np.max(abs(chart_only / measured - 1)) < .03


def test_profile_check_matches_original_chart_convention():
    previous = json.loads((HERE / "x5_chart_check.json").read_text())
    expected = previous["original_icc_diagnostic"]["forward_median_delta_e76"]["A2B1"]
    assert REPORT["chart"]["all_patches_a2b1_de76_p50_p95"][0] == pytest.approx(expected, abs=.00005)
    assert REPORT["spectral"]["a2b1_superia_de76"]["949_as_device"] > 10
    assert REPORT["spectral"]["a2b1_inverse_residual_de76"] < .001


def test_regenerate_with_preserved_949_and_shared_icc():
    if not os.getenv("FLEXCOLOR_RE") or not os.getenv("FC_SUPERIA_SAMPLE"):
        pytest.skip("set FLEXCOLOR_RE and FC_SUPERIA_SAMPLE to reproduce the report")
    profile = Path(os.environ["FLEXCOLOR_RE"]) / "Flextight_X5_949.icc"
    assert response.check(profile, os.environ["FC_SUPERIA_SAMPLE"]) == REPORT
