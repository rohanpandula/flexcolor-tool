"""Estimate camera-by-light response ratios from cached rgb_validation.frame_tiles records.

Run python3 -m research.fit_rgb_groups high-coverage.json. Only aggregate data
leave the private inventory. Inputs are separate RGB exposures through material
in the gate. These ratios do not specify wavelengths or absolute channel gains.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

import numpy as np


SONY = "sony ilce-7cr"
FUJI = "fujifilm gfx100 ii"
OFF = ~np.eye(3, dtype=bool)
# Exploratory cut chosen after looking at this archive. The two Sony clusters
# are separated by a gap in maximum absolute deviation from 2.5 to 6.1 pp.
LIMIT = .05


def weights(matrix):
    """Least squares per light with equal weight per Bayer site, two greens."""
    m = np.asarray(matrix, float)
    if (m.shape != (3, 3) or not np.all((m > 0) & (m <= 1))
            or not np.array_equal(np.diag(m), np.ones(3))):
        raise ValueError("expected a normalized three-light matrix")
    weighted = m * np.array([[1], [2], [1]])
    return weighted / (weighted*m).sum(axis=0)


def _read(records):
    models = {}
    paths, measurements = set(), set()
    for record in records:
        m = record["measurement"]
        camera = m["camera"]
        if camera not in (SONY, FUJI) or m["measured_order"] != "RGB":
            raise ValueError("expected RGB exposures from a supported camera")
        total, usable = m["center_tiles"], m["usable_tiles"]
        if record["check"] != "full RAW tiles" or not 0 < usable <= total <= 2 * usable:
            raise ValueError("expected full RAW measurement with at least half the center usable")
        matrix = np.asarray(m["channels_by_light"], dtype=float)
        signal = np.asarray(m["center_diagonal"], dtype=float)
        if (matrix.shape != (3, 3) or signal.shape != (3,)
                or not np.array_equal(matrix.diagonal(), np.ones(3))
                or not np.all((matrix[OFF] >= 0) & (matrix[OFF] < 1))
                or not np.all((signal > 0) & (signal <= 1))):
            raise ValueError("expected normalized response matrix and positive center signals")
        for color in "RGB":
            path = record["rgb"][color]
            if not path or path in paths:
                raise ValueError("missing or repeated exposure")
            paths.add(path)
        key = (camera, *matrix[OFF], *signal)
        if key in measurements:
            raise ValueError("repeated measurement")
        measurements.add(key)

        group = record["group"].lower()
        if "flat" in group or "flat" in record["description"].lower():
            label = "flat"
        elif "test" in group:
            label = "test"
        else:
            label = "candidate"
        # Split by capture day across all Sony sources, including named rolls
        # and timing groups from the same day. The Fuji roll has no day labels.
        if camera == SONY:
            day = re.search(r"\b\d{4}-\d\d-\d\d\b", group)
            if day is None:
                raise ValueError("need a capture day for Sony grouping")
            block = day.group()
        else:
            block = (int(record["frame"]) - 1) // 9
        models.setdefault(camera, []).append((matrix, signal, label, block))
    if not models:
        raise ValueError("empty inventory")
    return models


def _select(x):
    distance = np.max(abs(x - np.median(x, axis=0)), axis=(1, 2))
    keep = distance <= LIMIT
    if keep.sum() < 2:
        raise ValueError("insufficient consistent groups for a response fit")
    return keep


def _trial(x, signal):
    """Robust per-column trend with reciprocal signal, as for an additive pedestal.

    The median ratios and center levels use different tile masks. This is a
    predictive check for dependence on brightness, not a physical black offset.
    """
    inverse = 1 / signal
    i, j = np.triu_indices(len(x), 1)
    slopes = np.zeros((3, 3))
    for c in range(3):
        delta = inverse[i, c] - inverse[j, c]
        use = abs(delta) > 1e-4
        if use.any():
            change = x[i[use], :, c] - x[j[use], :, c]
            slopes[:, c] = np.median(change / delta[use, None], axis=0)
    base = np.median(x - slopes * inverse[:, None, :], axis=0)
    low, high = np.percentile(inverse, [5, 95], axis=0)
    return base, slopes, low, high


def _predict(trial, signal):
    base, slopes, low, high = trial
    return base + slopes * np.clip(1 / signal, low, high)[:, None, :]


def _error(observed, predicted):
    return 100 * np.mean(abs(observed - predicted)[:, OFF], axis=1)


def _summary(error):
    return {key: round(float(val), 5) for key, val in zip(
        ("mean", "median", "p95", "max"),
        [error.mean(), *np.percentile(error, [50, 95, 100])])}


def _array(x):
    return x.round(8).tolist()


def _validate(x, signal, blocks):
    if len(set(blocks)) < 2:
        raise ValueError("need at least two blocks for validation")
    sizes, estimates = [], []
    errors = {key: [] for key in ("mean", "median", "screened_median", "inverse_signal_trial")}
    for block in sorted(set(blocks)):
        test = blocks == block
        train = x[~test]
        keep = _select(train)
        estimate = np.median(train[keep], axis=0)
        trend = _trial(train[keep], signal[~test][keep])
        predictions = {
            "mean": train.mean(axis=0),
            "median": np.median(train, axis=0),
            "screened_median": estimate,
            "inverse_signal_trial": _predict(trend, signal[test]),
        }
        sizes.append(int(test.sum()))
        estimates.append(estimate)
        for key, predicted in predictions.items():
            # No filtering of a validation frame based on its own residual.
            errors[key].append(_error(x[test], predicted))
    return {
        "fold_n": sizes,
        "frame_mae_pp": {key: _summary(np.concatenate(values)) for key, values in errors.items()},
        "fold_mean_mae_pp": {key: [round(float(e.mean()), 5) for e in values]
                             for key, values in errors.items()},
        "screened_matrix_fold_range": _array(np.ptp(estimates, axis=0)),
    }


def _camera(camera, rows):
    matrices, signals, labels, blocks = map(np.asarray, zip(*rows))
    candidates = labels == "candidate"
    x, signal = matrices[candidates], signals[candidates]
    if not len(x):
        raise ValueError("need candidate captures")
    keep = _select(x)
    fitted = x[keep]
    matrix = np.median(fitted, axis=0)
    trial = _trial(fitted, signal[keep])
    excluded = {}
    for label in ("flat", "test", "response_outlier"):
        if label == "response_outlier":
            group, levels = x[~keep], signal[~keep]
        else:
            group, levels = matrices[labels == label], signals[labels == label]
        if len(group):
            excluded[label] = {
                "n": len(group),
                "matrix_median": _array(np.median(group, axis=0)),
                "frame_mae_pp": _summary(_error(group, matrix)),
                "trial_frame_mae_pp": _summary(_error(group, _predict(trial, levels))),
            }
    return {
        "n": len(rows), "fit_n": len(fitted), "matrix": _array(matrix),
        "condition_2": round(float(np.linalg.cond(matrix)), 5),
        "fit_p05": _array(np.percentile(fitted, 5, axis=0)),
        "fit_p95": _array(np.percentile(fitted, 95, axis=0)),
        "all_matrix_median": _array(np.median(matrices, axis=0)),
        "all_frame_mae_pp": _summary(_error(matrices, matrix)),
        "excluded": excluded,
        "validation": {
            "split": "capture day" if camera == SONY else "consecutive nine-frame blocks of one roll",
            **_validate(x, signal, blocks[candidates]),
        },
        "inverse_signal_trial": dict(zip(("base", "slope", "inverse_min", "inverse_max"),
                                         map(_array, trial))),
    }


def fit(records):
    """Fit the archived cameras separately. Never use validation ratios in fold training."""
    groups = _read(records)
    cameras = {camera: _camera(camera, rows) for camera, rows in sorted(groups.items())}
    if len(cameras) == 2:
        # This deliberately wrong profile has seen none of the target files.
        for camera, other in [(SONY, FUJI), (FUJI, SONY)]:
            x = np.stack([m for m, _, label, _ in groups[camera] if label == "candidate"])
            baseline = _error(x, np.array(cameras[other]["matrix"]))
            cameras[camera]["validation"]["other_camera_mae_pp"] = _summary(baseline)
    return {
        "scope": "Relative camera RGB rows by separate RGB light columns, normalized to diagonal 1. Includes film, optics and light. No scanner or broadband calibration.",
        "fit": "Component medians excluding labeled flats/tests and groups with any ratio farther than 5 pp from the candidate median. Exploratory cutoff chosen on this archive.",
        "validation": "Refit inside each fold. Score every unlabeled group once, including outliers. A frame MAE is the mean absolute error of six off-diagonal ratios in percentage points. Repeated scenes possible.",
        "dispersion": "fit_p05 and fit_p95 are group percentiles. Fold range is max minus min across training fits. Neither measures uncertainty on new film stocks.",
        "inverse_signal_trial": "Exploratory base + slope * clip(1 / center_diagonal, inverse_min, inverse_max) by column. Center levels are from the entire center, including tiles excluded for ratio fitting.",
        "cameras": cameras,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    args = parser.parse_args()
    print(json.dumps(fit(json.loads(args.inventory.read_text())), indent=2, allow_nan=False))
