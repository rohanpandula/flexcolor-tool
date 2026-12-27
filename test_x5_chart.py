"""Portable numerical tests, plus optional checks on the original local X5 ICC."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from flexcolor import x5_chart as x5
from flexcolor.iccapply import MFT2
from research import x5_chart_check as audit


REPORT = json.loads((Path(__file__).parent / "research/x5_chart_check.json").read_text())


@pytest.fixture
def profile():
    if "FLEXCOLOR_RE" not in os.environ:
        pytest.skip("set FLEXCOLOR_RE for the pinned local X5 ICC")
    return Path(os.environ["FLEXCOLOR_RE"]) / "Flextight_X5_949.icc"


def _synthetic():
    # Known, non-symmetric six-term model. Each column sums to one.
    matrix = np.array([[42, 7, 5], [16, 49, 6], [7, 9, 60],
                       [17, 8, 6], [10, 15, 14], [8, 12, 9]]) / 100.0
    powers = np.array([1.72, 2.0, 2.19])
    xyz = np.random.default_rng(248).uniform(0.01, 1, (96, 3))
    ramp = np.arange(len(xyz)) % 4 == 0
    xyz[ramp] = xyz[ramp, 1:2]
    rows = np.repeat(list("BCDEFGHIJKLM"), 8)
    x, y, z = xyz.T
    raw = np.stack([x, y, z, np.sqrt(x*y), np.sqrt(y*z), np.sqrt(x*z)], axis=1) @ matrix
    chart = x5._Chart(xyz, raw ** (1 / powers), np.ones(3), rows, ramp)
    return chart, matrix, powers


def test_known_model_and_noncontiguous_image_match_across_chunks(monkeypatch):
    chart, matrix, powers = _synthetic()
    train, _ = chart.split("DI")
    model = x5._fit(chart, train)
    np.testing.assert_allclose(model.gamma, powers, atol=1e-12)
    np.testing.assert_allclose(model.coefficients, matrix, atol=1e-12)
    image = chart.xyz.reshape(8, 12, 3)[:, ::-1]
    expected = chart.device.reshape(8, 12, 3)[:, ::-1]
    before = image.copy()
    monkeypatch.setattr(x5, "_BLOCK", 7)
    np.testing.assert_allclose(model.predict(image), expected, atol=1e-12)
    np.testing.assert_allclose(model.linear(image * 7), 7 * expected ** powers, atol=1e-12)
    np.testing.assert_array_equal(image, before)
    assert model.predict(np.empty((0, 3))).shape == (0, 3)
    assert not model.gamma.flags.writeable and not model.coefficients.flags.writeable


def test_unclipped_response_and_encoded_output_are_distinct():
    matrix = np.zeros((6, 3))
    matrix[:3] = [[2, -1, 0], [-1, 2, 0], [0, 0, 1]]
    model = x5.X5Chart(np.array([1.5, 1.8, 2.0]), matrix)
    np.testing.assert_array_equal(model.linear([1, 0, 0.25]), [2, -1, 0.25])
    np.testing.assert_array_equal(model.predict([1, 0, 0.25]), [1, 0, 0.5])
    np.testing.assert_array_equal(model.linear([2, 2, 2]), [2, 2, 2])
    np.testing.assert_array_equal(model.predict([0, 0, 0]), [0, 0, 0])
    for bad in (1, [1, 2], [1, 2, 3, 4], [1, 0, -0.1], [1, 0, np.inf],
                [0, np.nan, 0], [1j, 2, 3], ["1", "2", "3"], [True] * 3):
        with pytest.raises(ValueError, match="XYZ"):
            model.predict(bad)


def test_repeated_xyz_and_entire_test_rows_never_enter_fit():
    chart, _, _ = _synthetic()
    chart.xyz[1] = chart.xyz[16]
    train, test = chart.split("DI")
    assert test[16] and not test[1] and not train[1]
    assert not np.any(test & train)
    assert set(chart.rows[test]) == {"D", "I"}
    assert not set(map(tuple, chart.xyz[train])).intersection(map(tuple, chart.xyz[test]))
    original = x5._fit(chart, train)
    chart.device[~train] = 0.95
    altered = x5._fit(chart, train)
    np.testing.assert_array_equal(original.gamma, altered.gamma)
    np.testing.assert_array_equal(original.coefficients, altered.coefficients)


def test_constrained_solve_agrees_with_lagrange_multiplier_control():
    rng = np.random.default_rng(995)
    a = rng.uniform(size=(64, 6))
    b = rng.uniform(size=(64, 3))
    system = np.block([[a.T @ a, np.ones((6, 1))], [np.ones((1, 6)), np.zeros((1, 1))]])
    expected = np.linalg.solve(system, np.vstack((a.T @ b, np.ones((1, 3)))))[:6]
    actual = x5._fit_coefficients(a, b)
    np.testing.assert_allclose(actual, expected, atol=1e-12)
    np.testing.assert_allclose(actual.sum(axis=0), 1, atol=1e-12)
    with pytest.raises(ValueError, match="rank deficient"):
        x5._fit_coefficients(np.ones_like(a), b)


def test_wrong_or_missing_file_is_rejected_before_parsing(tmp_path):
    profile_path = tmp_path / "Flextight_X5_949.icc"
    with pytest.raises(FileNotFoundError):
        x5.load_chart(profile_path)
    for data in (b"", bytes(113192), bytes(113193)):
        profile_path.write_bytes(data)
        with pytest.raises(ValueError, match="SHA-256"):
            x5.load_chart(profile_path)


def test_evidence_keeps_in_sample_icc_separate_from_row_holdouts():
    assert REPORT["icc_sha256"] == x5.X5_SHA256
    assert REPORT["training"] + REPORT["removed_matching_xyz"] + 108 == REPORT["patches"] == 528
    assert set(REPORT["test_rows"]) == set(x5._TEST_ROWS)
    cross = REPORT["training_cross_validation"]
    for group in cross["row_groups"]:
        assert not set(group).intersection(x5._TEST_ROWS)
    for rows in (REPORT["test_errors"], cross["errors"]):
        loss = {k: v["rmse_rgb8"] for k, v in rows.items()}
        assert loss["root6_ramp_free_white"] < loss["root6_ramp"] < loss["root6_gamma2"]
        assert loss["root6_gamma2"] < loss["matrix_gamma2"] < loss["matrix_linear"]
    assert REPORT["test_errors"]["root6_ramp"]["patches"] == 108
    assert REPORT["original_icc_diagnostic"]["bounded_A2B1_inverse"]["patches"] == 528


def test_vectorized_lut_agrees_with_independent_scalar_interpolation(profile):
    tags = x5._tags(profile)
    rng = np.random.default_rng(845)
    points = np.vstack([np.zeros(3), np.ones(3), rng.uniform(size=(50, 3))])
    for name in (b"A2B0", b"A2B1"):
        tag = tags[name]
        table = MFT2(tag, 0)
        codes = np.array([table.apply(p * 65535) for p in points])
        expected = codes / [652.8, 256, 256] - [0, 128, 128]
        np.testing.assert_allclose(audit._lookup(tag)(points), expected, rtol=0, atol=1e-10)


def test_local_chart_reproduces_held_out_metrics_and_pinned_report(profile):
    model = x5.load_chart(profile)
    chart = x5._chart(x5._tags(profile))
    train, test = chart.split("DINS")
    assert train.sum() == 419 and test.sum() == 108
    assert (train & chart.ramp).sum() == 50 and (test & chart.ramp).sum() == 12
    np.testing.assert_allclose(model.gamma, [1.925, 1.771, 1.966], atol=1e-12)
    np.testing.assert_allclose(model.linear([1, 1, 1]), 1, rtol=0, atol=1e-13)
    estimated = model.predict(chart.xyz[test])
    rmse = np.sqrt(np.mean((estimated - chart.device[test])**2)) * 255
    assert rmse == pytest.approx(5.61596, abs=1e-5)
    assert audit.check(profile) == REPORT
