"""Fit a film-specific relative camera density model from spectra.

Use either a trusted local UltraMax preset or a CSV with measured spectra.
The fitted quadratic is an estimate, never a measured camera to X5 mapping.
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from flexcolor.density import FORMAT, features
from research.unpaired_spectra import _NM, _d50, _normalized, _settings


HEADER = ("nm", "red", "green", "blue", "light", "base_od", "mid_od")


def measured(path):
    """Effective sensor channels, source power, absolute optical densities."""
    with Path(path).open("r", encoding="utf8", newline="") as handle:
        rows = csv.reader(handle)
        if tuple(next(rows, ())) != HEADER:
            raise ValueError("expected CSV columns " + ",".join(HEADER))
        data = np.asarray(list(rows), dtype=float)
    if (data.shape != (44, 7) or not np.array_equal(data[:, 0], _NM)
            or not np.isfinite(data).all() or np.any(data < 0)
            or np.any(data[:, 5:] > 8) or np.any(data[:, 1:5] > 1e12)):
        raise ValueError("expected nonnegative finite spectra on 360..790 nm in 10 nm steps")
    return (_normalized(data[:, 1:4].T * data[:, 4]), 10**-data[:, 5], 10**-data[:, 6])


def preset(path):
    with Path(path).open("rb") as handle:
        data = handle.read(2**20+1)
    if data.count(b"Kodak UltraMax 400 (400 GC)") != 1:
        raise ValueError("expected the Kodak UltraMax 400 (400 GC) film preset")
    return _settings(path)


def smooth_samples(rng, n, base, mid):
    centers = rng.uniform(390, 700, (n, 4, 1))
    widths = rng.uniform(24, 90, (n, 4, 1))
    extra = np.exp(-.5*((_NM - centers)/widths)**2)
    ramps = base * (mid/base)**rng.uniform(0, 1.7, (n, 1))
    return ramps * 10**-np.sum(rng.uniform(0, .6, (n, 4, 1)) * extra, axis=1)


def band_samples(rng, n, base, mid, centers, widths):
    shapes = np.exp(-.5*((_NM - np.array(centers)[:, None])/np.array(widths)[:, None])**2)
    shapes /= shapes.sum(axis=0, keepdims=True)
    return base * (mid/base)**(rng.uniform(0, 2, (n, 3)) @ shapes)


def fit(camera, base, mid, label):
    return _fit_target(camera, base, mid, label, _d50())


def _fit_target(camera, base, mid, label, cie):
    """Fit in the requested three-channel observer space."""
    if not (np.all((0 < mid) & (mid <= base) & (base <= 1)) and np.linalg.matrix_rank(camera) == 3):
        raise ValueError("require a darker neutral and three independent channels")
    rng = np.random.default_rng(712971)
    train = np.vstack([smooth_samples(rng, 3000, base, mid),
                       band_samples(rng, 600, base, mid, [450, 535, 655], [40, 35, 50])])
    camera_base = camera @ base
    xyz_base = cie @ base
    camera_ratio = camera @ mid / camera_base
    xyz_mid = cie @ mid
    x = features(-np.log10(train @ camera.T / camera_base))
    y = -np.log10(train @ cie.T / xyz_base)
    # No intercept fixes clear film. Solve in the subspace orthogonal to
    # the known midtone row so its prediction also stays exact.
    anchor = features(-np.log10(camera_ratio[None, :]))
    target = -np.log10(xyz_mid[None, :] / xyz_base)
    if np.min(camera_ratio) < .01 or np.linalg.norm(anchor) < 1e-5:
        raise ValueError("invalid base or midtone reference")
    basis = np.linalg.qr(anchor.T, mode="complete")[0][:, 1:]
    coeff = anchor.T @ target / (anchor @ anchor.T)
    solution, _, rank, _ = np.linalg.lstsq(x @ basis, y - x @ coeff, rcond=None)
    if rank < 8:
        raise ValueError("insufficient spectral variation for a density fit")
    coeff += basis @ solution
    return {
        "format": FORMAT, "label": label, "camera_base": camera_base.round(11).tolist(),
        "camera_mid_ratio": camera_ratio.round(11).tolist(),
        "xyz_base": xyz_base.round(11).tolist(), "xyz_mid": xyz_mid.round(11).tolist(),
        "coefficients": coeff.round(11).tolist(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--preset")
    source.add_argument("--csv")
    parser.add_argument("--label")
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    if args.preset:
        data = preset(args.preset)
        label = "Generic Sony / Skier Sunray / Kodak UltraMax 400 (400 GC) preset"
    else:
        data = measured(args.csv)
        label = args.label or "User-supplied response and film spectra"
    if args.output.suffix.lower() != ".json" or not 1 <= len(label) <= 150:
        parser.error("choose a new JSON file and a short label")
    model = fit(*data, label)
    encoded = json.dumps(model, allow_nan=False, indent=2) + "\n"
    from flexcolor.density import read_station
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as scratch:
        test = Path(scratch) / "station.json"
        test.write_text(encoded)
        read_station(test)
    with args.output.open("x", encoding="utf8") as handle:
        handle.write(encoded)


if __name__ == "__main__":
    main()
