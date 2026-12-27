"""Controls for the optional, independently scaled X5 chart regression."""

from itertools import combinations_with_replacement
import json
import os
from pathlib import Path

import numpy as np
import pytest

from flexcolor import x5_chart as chart
from flexcolor import x5_response as response
from research.x5_response_check import check


REPORT = json.loads(Path(__file__).with_name("research").joinpath("x5_response_check.json").read_text())


@pytest.fixture(scope="module")
def synthetic():
    rng = np.random.default_rng(54)
    xyz = rng.uniform(.15, .97, (384, 3)) ** 3
    ramp = np.arange(len(xyz)) < 64
    xyz[ramp] = np.linspace(.01, .95, 64)[:, None]
    source = chart._Chart(xyz, np.sqrt(xyz), np.ones(3), np.array(["A"] * len(xyz)), ramp)
    return response._fit(source, np.ones(len(xyz), dtype=bool)), xyz


def test_features_and_exact_quadratic_control(synthetic):
    model, xyz = synthetic
    u = np.power(xyz, .25)
    terms = (term for d in (2, 3, 4) for term in combinations_with_replacement(range(3), d))
    expected = np.column_stack([np.prod(u[:, term], axis=1) for term in terms])
    np.testing.assert_allclose(response._features(xyz), expected, atol=1e-15)
    raw, w = model.evaluate(xyz)
    np.testing.assert_allclose(raw, np.sqrt(xyz), atol=2e-12)
    np.testing.assert_array_equal(w, np.ones(len(xyz)))
    assert not model.transform.flags.writeable


def test_black_white_and_low_ray_are_continuous(synthetic):
    model, _ = synthetic
    for v in (0., 1.):
        np.testing.assert_array_equal(model.unbounded([v]*3), [v]*3)
    toe = response._TOE * np.array([1., .8, .7])
    levels = np.array([0., .04, .25, .999999999, 1.])[:, None]
    colors = model.unbounded(levels * toe)
    np.testing.assert_allclose(colors, np.sqrt(levels) * colors[-1], atol=1e-12)
    np.testing.assert_allclose(model.predict(toe * 1.000000001), colors[-1], atol=1e-9)


def test_highlight_and_zero_channel_extrapolation_use_old_fit(synthetic):
    model, _ = synthetic
    xyz = np.array([[0, 1, 0], [.9, .9, 1.1], [0, 0, 0], [80, 150, 30]])
    assert np.all(model.support(xyz) == 0)
    np.testing.assert_allclose(model.unbounded(xyz), model.fallback.predict(xyz))
    weights = model.support(np.linspace(1., 1.05, 6)[:, None] * np.ones(3))
    assert 0 < weights[2] < 1
    assert weights[-1] == 0


@pytest.mark.parametrize("bad", [
    [True, False, False], [.1, np.nan, .2], [.2, .7, np.inf], [.5, -.001, 1],
    [0, 1, 2, 3], [0, 1], 1, ["a", "b", "c"], [1, 1j, 0],
])
def test_invalid_values_rejected(synthetic, bad):
    with pytest.raises(ValueError):
        synthetic[0].evaluate(bad)


def test_shapes_and_noncontiguous_blocks(synthetic, monkeypatch):
    model, points = synthetic
    image = points.reshape(24, 16, 3)[:, ::-1]
    original = image.copy()
    expected, weight = model.evaluate(image)
    monkeypatch.setattr(response, "_BLOCK", 7)
    np.testing.assert_allclose(model.predict(image), np.clip(expected, 0, 1), atol=1e-12)
    np.testing.assert_allclose(model.support(image), weight, atol=1e-12)
    np.testing.assert_array_equal(image, original)
    assert weight.shape == (24, 16)
    assert model.predict(np.empty((0, 3))).shape == (0, 3)


def test_bad_chart_and_unrecognized_profile(tmp_path):
    source = chart._Chart(np.ones((64, 3)), np.ones((64, 3)), None, None, None)
    with pytest.raises(ValueError, match="rank deficient"):
        response._fit(source, np.ones(64, bool))
    path = tmp_path / "X5.icc"
    path.write_bytes(b"unverified")
    with pytest.raises(ValueError, match="SHA-256"):
        response.load_response(path)


def test_audit_distinguishes_interpolation_from_extrapolation():
    assert REPORT["training"] == 419 and REPORT["heldout"] == 108
    errors = REPORT["heldout_errors"]
    assert errors["guarded"]["rmse_rgb8"] < 1 < errors["old_root6"]["rmse_rgb8"]
    minimum = REPORT["neutral_minimum_rgb8_steps_on_16384_squared_intervals"]
    assert min(minimum["guarded_minimum_step"]) > 0
    assert min(minimum["quartic_with_first_degree_terms_minimum_step"]) < 0
    assert REPORT["chart_rays"]["falling_steps_below_minus_0.000001"] == 0
    assert REPORT["stress_rays"]["falling_steps_below_minus_0.000001"] > 0


def test_original_profile_and_report():
    if "FLEXCOLOR_RE" not in os.environ:
        pytest.skip("set FLEXCOLOR_RE for the pinned local X5 profile")
    path = Path(os.environ["FLEXCOLOR_RE"]) / "Flextight_X5_949.icc"
    assert check(path) == REPORT
    model = response.load_response(path)
    chart_data = chart._chart(chart._tags(path))
    _, test = chart_data.split("DINS")
    predicted = model.predict(chart_data.xyz[test])
    errors = 255 * np.abs(predicted - chart_data.device[test])
    assert np.sqrt(np.mean(errors**2)) == pytest.approx(.78793, abs=1e-5)
    assert np.max(errors) < 3
    assert not np.array_equal(model.unbounded(chart_data.xyz), model.predict(chart_data.xyz))
