"""Hide each light's dominant camera channel and predict it from the other two.

Reproduce from the private high-coverage inventory and original RAW files:

    python3 -m research.rgb_tile_check high-coverage.json tiles --build-cache

Omit --build-cache to use only existing tiles. Cache files are private and
indexed by the zero-based inventory position. No images or digests are exported.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

import numpy as np

from research import fit_rgb_groups as groups
from research.rgb_validation import frame_tiles, read_tiles


def _build(path, row):
    exposures = [read_tiles(Path(row["rgb"][color])) for color in "RGB"]
    measured, signals = frame_tiles(exposures)
    if measured != row["measurement"]:
        raise ValueError("RAW measurement differs from inventory")
    hashes = []
    for tiles, clipped, _ in exposures:
        digest = hashlib.sha256(tiles.astype("<f8").tobytes())
        digest.update(clipped.tobytes())
        hashes.append(digest.hexdigest())
    # Only publish a complete cache entry. A failed read can be retried.
    partial = path.with_suffix(".partial.npz")
    np.savez(partial, signals=signals, hashes=hashes)
    partial.replace(path)


def _load(path, measurement, seen):
    with np.load(path, allow_pickle=False) as cache:
        signals, hashes = cache["signals"], cache["hashes"]
    if hashes.shape != (3,) or any(not re.fullmatch("[0-9a-f]{64}", str(h)) for h in hashes):
        raise ValueError("expected three SHA-256 exposure digests")
    if len(set(hashes)) != 3 or seen.intersection(hashes):
        raise ValueError("repeated exposure digest in tile cache")
    if (signals.shape != (measurement["usable_tiles"], 3, 3)
            or signals.dtype.kind != "f" or not np.isfinite(signals).all()):
        raise ValueError("expected matching count of finite 3x3 tiles")
    truth = signals.diagonal(axis1=1, axis2=2)
    if not np.all((truth > .01) & (truth < .90)):
        raise ValueError("invalid dominant signal for accepted tile")
    matrix = np.median(signals / truth[:, None, :], axis=0).round(8)
    if not np.array_equal(matrix, measurement["channels_by_light"]):
        raise ValueError("cached tile ratios differ from inventory")
    seen.update(hashes)
    return signals


def _project(observed, response):
    """Ordinary least squares, independently down each light column."""
    norm = np.sum(response**2, axis=0)
    if np.any(norm == 0):
        raise ValueError("cannot infer dominant channel without an off-channel signal")
    return np.sum(observed * response, axis=-2) / norm


def _adaptive(weak, trial):
    """Estimate frame brightness using only the two weaker channels per light.

    For dominant signal d, the fitted model predicts off-channel signal
    d * (base + slope * clip(1/d, low, high)). This is piecewise linear in d.
    Solve the bounded least squares problem on each segment and keep the
    segment with the smallest residual for each light. The weak center here
    uses accepted tiles, unlike the all-center medians available in training.
    """
    base, slope, low, high = trial
    center = np.median(weak, axis=0)
    lower, upper = 1 / high, 1 / low
    errors, responses = [], []
    for gradient, offset, left, right in (
        (base + slope * high, 0, 0, lower),
        (base, slope, lower, upper),
        (base + slope * low, 0, upper, np.inf),
    ):
        gradient = gradient * groups.OFF
        d = np.clip(_project(center - offset, gradient), left, right)
        errors.append(np.sum((gradient * d + offset - center)**2, axis=0))
        responses.append((base + slope / np.clip(d, lower, upper)) * groups.OFF)
    best = np.argmin(errors, axis=0)
    return np.stack(responses)[best, :, np.arange(3)].T


def _predict(weak, matrix, trial):
    """Input has an explicit zero at every withheld location."""
    if np.any(weak.diagonal(axis1=1, axis2=2)):
        raise ValueError("mask all three dominant channels before prediction")
    return {
        "constant": _project(weak, matrix * groups.OFF),
        "inverse_signal_trial": _project(weak, _adaptive(weak, trial)),
    }


def _score(signals, matrix, trial):
    estimates = _predict(signals * groups.OFF, matrix, trial)
    truth = signals.diagonal(axis1=1, axis2=2)
    estimates["projection_vs_dominant"] = (signals * groups.weights(matrix)).sum(axis=1)
    result = {}
    for name, estimated in estimates.items():
        error = abs(estimated / truth - 1) * 100
        result[name] = np.percentile(error, [50, 95, 100], axis=0)
    return result


def _disagreement(weak, matrix):
    """Flag if two independent weak-channel estimates disagree by over 20%."""
    if np.any(matrix[groups.OFF] <= 0):
        return True
    # Take medians of off-channel readings before forming any ratio.
    estimates = (np.median(weak, axis=0).T[groups.OFF] / matrix.T[groups.OFF]).reshape(3, 2)
    low, high = estimates.min(axis=1), estimates.max(axis=1)
    return bool(np.any((low <= 0) | (high > 1.20 * low)))


def _warning_check(scores, warnings):
    # A warning does not remove a test frame or change any prediction.
    warned = np.asarray(warnings)
    medians = np.stack([s["constant"][0] for s in scores])
    large = medians.max(axis=1) > 10
    return {
        "flagged": int(warned.sum()),
        "large_error": int(large.sum()),
        "missed": int((large & ~warned).sum()),
        "false_alarm": int((~large & warned).sum()),
        "unflagged_max_frame_median_pct": (
            medians[~warned].max(axis=0).round(5).tolist() if (~warned).any() else None
        ),
    }


def _summary(scores):
    out = {}
    for name in scores[0]:
        values = np.stack([s[name] for s in scores])
        typical, tail, worst = np.percentile(values[:, 0], [50, 95, 100], axis=0)
        out[name] = {
            "median_frame_median_pct": typical.round(5).tolist(),
            "p95_frame_median_pct": tail.round(5).tolist(),
            "max_frame_median_pct": worst.round(5).tolist(),
            "median_frame_p95_pct": np.median(values[:, 1], axis=0).round(5).tolist(),
            "max_tile_pct": values[:, 2].max(axis=0).round(5).tolist(),
        }
    return out


def _camera(rows, cache):
    matrices, signals, labels, blocks = map(np.asarray, zip(*rows))
    candidates = labels == "candidate"
    folds = sorted(set(blocks[candidates]))
    if len(folds) < 2:
        raise ValueError("need at least two blocks for validation")
    result = {}
    for label in sorted(set(labels)):
        scores, sizes, warnings = [], [], []
        tiles = 0
        # Labeled tests and flats are never in a training fold.
        for block in folds if label == "candidate" else [None]:
            test = labels == label
            if block is not None:
                test &= blocks == block
            train = candidates & ~test
            x, level = matrices[train], signals[train]
            keep = groups._select(x)
            matrix = np.median(x[keep], axis=0)
            trial = groups._trial(x[keep], level[keep])
            sizes.append(int(test.sum()))
            for index in np.flatnonzero(test):
                frame = cache[index]
                scores.append(_score(frame, matrix, trial))
                warnings.append(_disagreement(frame * groups.OFF, matrix))
                tiles += len(frame)
        result[label] = {
            "n": len(scores), "tiles": tiles, "fold_n": sizes,
            **_summary(scores), "warning_check": _warning_check(scores, warnings),
        }
    return result


def analyze(records, directory, build=False):
    models = groups._read(records)
    if build:
        directory.mkdir(parents=True, exist_ok=True)
    seen = set()
    cache = {camera: [] for camera in models}
    for index, record in enumerate(records):
        path = directory / f"{index}.npz"
        if build and not path.exists():
            _build(path, record)
        measurement = record["measurement"]
        cache[measurement["camera"]].append(_load(path, measurement, seen))
    return {
        "scope": "Per light R,G,B, predict the dominant channel of a real exposure from its other two channels by least squares. No scanner or synthetic sum.",
        "split": "Sony capture days and Fuji nine-frame blocks. Refit using screened training groups only. Keep all candidate test groups. Score flats and named tests separately.",
        "mask": "Dominant channels determine eligible tiles and check cache agreement. Constant and trial predictions see only off-channel signals. The trial uses accepted off-channel medians.",
        "projection_vs_dominant": "Separate consistency check. Project all four sites, including the dominant, onto the fitted response. Compare tile averages against direct dominant samples before spatial alignment. This is not a prediction error.",
        "error": "Absolute relative error in percent, in red, green, blue light order. Equal weight per frame after tile percentiles. Max tile covers all accepted tiles.",
        "warning_check": "Exploratory threshold chosen on this archive. Flag a nonpositive weak estimate or >20% disagreement between the two independent weak estimates of any light. Large error means any constant-model frame median >10%. No frames removed.",
        "exposure_hashes_checked": len(seen),
        "cameras": {camera: _camera(rows, cache[camera]) for camera, rows in sorted(models.items())},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--build-cache", action="store_true", help="read original RAWs for missing entries")
    args = parser.parse_args()
    print(json.dumps(analyze(json.loads(args.inventory.read_text()), args.directory, args.build_cache),
                     allow_nan=False, indent=2))
