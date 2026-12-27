"""Benchmark the inverse X5 chart model and separately audit the ICC lookup table.

Run with python3 -m research.x5_chart_check /path/to/Flextight_X5_949.icc
All errors compare against the original profile's own chart measurements.
"""

import argparse
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np

from flexcolor import x5_chart as x5
from flexcolor.iccapply import MFT2


def _errors(prediction, actual):
    error = np.abs(prediction - actual) * 255
    return {
        "patches": len(actual),
        "rmse_rgb8": round(float(np.sqrt(np.mean(error ** 2))), 5),
        "median_absolute_rgb8": round(float(np.median(error)), 5),
        "p95_absolute_rgb8": round(float(np.percentile(error, 95)), 5),
        "max_absolute_rgb8": round(float(error.max()), 5),
    }


def _candidates(chart, train, test):
    """Identical fit and test masks for every candidate, including gamma fitting."""
    model = x5._fit(chart, train)
    features = x5._features(chart.xyz)
    for name, n, power in (
        ("matrix_linear", 3, 1.0),
        ("matrix_gamma2", 3, 2.0),
        ("matrix_ramp", 3, model.gamma),
        ("root6_gamma2", 6, 2.0),
    ):
        coef = x5._fit_coefficients(features[train, :n], chart.device[train] ** power)
        yield name, np.clip(features[test, :n] @ coef, 0, 1) ** (1 / power)
    unconstrained = np.linalg.lstsq(features[train], chart.device[train] ** model.gamma, rcond=None)[0]
    yield "root6_ramp_free_white", np.clip(features[test] @ unconstrained, 0, 1) ** (1 / model.gamma)
    yield "root6_ramp", model.predict(chart.xyz[test])


def _cross_validation(chart, eligible):
    """Five row groups within training data. Remove repeated XYZ at each split."""
    predictions = {}
    rows = sorted(set(chart.rows[eligible]))
    groups = ["".join(rows[k::5]) for k in range(5)]
    for group in groups:
        fit, test = chart.split(group)
        fit &= eligible
        test &= eligible
        for name, estimate in _candidates(chart, fit, test):
            if name not in predictions:
                predictions[name] = np.full_like(chart.device, np.nan)
            predictions[name][test] = estimate
    return {
        "row_groups": groups,
        "errors": {k: _errors(v[eligible], chart.device[eligible]) for k, v in predictions.items()},
    }


def _lookup(tag):
    """Vectorized trilinear evaluation of this profile's identity-matrix LUT16."""
    table = MFT2(tag, 0)
    if not np.array_equal(table.matrix, np.eye(3)):
        raise ValueError("unexpected ICC LUT matrix")
    grid = table.grid
    cells = np.asarray(table.clut, dtype=float).reshape(grid, grid, grid, 3)
    inputs = np.asarray(table.in_table) / 65535
    outputs = np.asarray(table.out_table) / 65535

    def curves(values, tables):
        domain = np.linspace(0, 1, tables.shape[1])
        return np.column_stack([np.interp(v, domain, curve) for v, curve in zip(values.T, tables)])

    def evaluate(device):
        coords = curves(device, inputs) * (grid - 1)
        base = np.minimum(coords.astype(int), grid - 2)
        frac = coords - base
        interpolated = np.zeros_like(coords)
        for corner in itertools.product((0, 1), repeat=3):
            weights = np.prod(np.where(corner, frac, 1 - frac), axis=1)
            interpolated += cells[tuple((base + corner).T)] * weights[:, None]
        codes = curves(interpolated / 65535, outputs) * 65535
        # ICC v2 Lab uses 0..65280 for L* and 256 units per a*, b* step.
        return codes * [100 / 65280, 1 / 256, 1 / 256] - [0, 128, 128]

    return evaluate


def _lab(xyz):
    q = xyz / [0.9642, 1.0, 0.8249]
    x, y, z = np.where(q > (6 / 29)**3, np.cbrt(q), q * (29 / 6)**2 / 3 + 4 / 29).T
    return np.column_stack((116 * y - 16, 500 * (x - y), 200 * (y - z)))


def _inverse(evaluate, xyz):
    """Bounded Gauss-Newton check, initialized only from reference luminance."""
    target = _lab(xyz)
    d = np.repeat(np.sqrt(xyz[:, 1:2]), 3, axis=1).clip(0, 1)
    delta = 1e-4
    for _ in range(14):
        residual = evaluate(d) - target
        jac = np.stack([(evaluate(d + h) - evaluate(d - h)) / (2 * delta)
                        for h in np.eye(3) * delta], axis=2)
        transposed = jac.transpose(0, 2, 1)
        step = np.linalg.solve(transposed @ jac + np.eye(3) * 1e-4,
                               transposed @ residual[..., None])[..., 0]
        trials = np.clip(d - step * np.array([1, 0.5, 0.25, 0.125, 0])[:, None, None], 0, 1)
        error = np.linalg.norm(evaluate(trials.reshape(-1, 3)).reshape(trials.shape) - target, axis=2)
        d = trials[error.argmin(axis=0), np.arange(len(d))]
    return d, np.linalg.norm(evaluate(d) - target, axis=1)


def _icc_check(tags, chart):
    # Relative PCS scales absolute XYZ by media white Y. This is distinct
    # from the model's componentwise normalization for a unit white input.
    relative = chart.xyz * chart.white / chart.white[1]
    lab = _lab(relative)
    forward = {}
    for name in ("A2B0", "A2B1"):
        evaluate = _lookup(tags[name.encode()])
        error = np.linalg.norm(evaluate(chart.device) - lab, axis=1)
        forward[name] = round(float(np.median(error)), 5)
    codes, residual = _inverse(_lookup(tags[b"A2B1"]), relative)
    return {
        "scope": "The original ICC had access to the chart. This diagnostic has no holdout.",
        "forward_median_delta_e76": forward,
        "bounded_A2B1_inverse": _errors(codes, chart.device),
        "inverse_at_boundary_patches": int(np.any((codes == 0) | (codes == 1), axis=1).sum()),
        "inverse_residual_over_0.001_delta_e76": int((residual > 0.001).sum()),
        "inverse_residual_over_1_delta_e76": int((residual > 1).sum()),
    }


def check(path):
    tags = x5._tags(path)
    chart = x5._chart(tags)
    train, test = chart.split(x5._TEST_ROWS)
    model = x5._fit(chart, train)
    linear = model.linear(chart.xyz[test])
    ramp = test & chart.ramp
    colors = test & ~chart.ramp
    return {
        "scope": "Estimates encoded device RGB for the original chart. No Sony exposure, negative film, sensor spectrum or physical transmission was measured.",
        "icc_sha256": x5.X5_SHA256,
        "tags_sha256": {k: hashlib.sha256(tags[k.encode()]).hexdigest()
                        for k in ("DevD", "CIED", "wtpt", "A2B0", "A2B1")},
        "normalization": "CIED XYZ / 100 / media white per channel. DevD RGB / 255.",
        "model": "Homogeneous X, Y, Z, sqrt(XY), sqrt(YZ), sqrt(XZ). Unit white constrained.",
        "patches": len(chart.xyz),
        "training": int(train.sum()),
        "training_ramp": int((chart.ramp & train).sum()),
        "removed_matching_xyz": int((~(train | test)).sum()),
        "ramp": "Columns 26 through 28 of B through V, omitting held-out and repeated test XYZ during fitting.",
        "gamma": model.gamma.round(3).tolist(),
        "training_cross_validation": _cross_validation(chart, train),
        "test_rows": x5._TEST_ROWS,
        "test_errors": {k: _errors(v, chart.device[test]) for k, v in _candidates(chart, train, test)},
        "test_non_ramp": _errors(model.predict(chart.xyz[colors]), chart.device[colors]),
        "test_ramp": _errors(model.predict(chart.xyz[ramp]), chart.device[ramp]),
        "test_ramp_power_only": {
            str(g): _errors(chart.xyz[ramp, 1:2] ** (1 / g), chart.device[ramp])
            for g in (1.0, 1.8, 2.0, 2.2)
        },
        "test_clipped_components": int(((linear < 0) | (linear > 1)).sum()),
        "original_icc_diagnostic": _icc_check(tags, chart),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    print(json.dumps(check(parser.parse_args().profile), indent=2, allow_nan=False))
