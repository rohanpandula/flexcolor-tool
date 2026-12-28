"""Test one sensor hypothesis with one common optical spectrum on the shared chart.

This is a conditional fit to profiling data. Neither a part identification
nor a lamp measurement. The independent film base stays out of optimization.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import numpy as np
from scipy.optimize import least_squares

from flexcolor import x5_chart
from research import hct_match, hct_response, linex, rgb_film, superia_check
from research.scanner_spectra import Effective, NM, VISIBLE, fit, infer
from research.unpaired_spectra import _NM, _d50
from research.x5_chart_check import _errors

KODAK_SHA = "563648fc643ad97a243217f2c4e43825b309b9a9bd56308ad946be0c371f2263"
GRID = NM[VISIBLE]


def digitize(pdf):
    """Read Kodak KLI-8023 Rev 2.0 p6, RGB paths only. Return V/(µJ/cm²)."""
    with Path(pdf).open("rb") as fd:
        data = fd.read(365000)
    if hashlib.sha256(data).hexdigest() != KODAK_SHA:
        raise ValueError("expected Kodak KLI-8023 Rev 2.0")
    colors = ("rgb(100%, 0%, 0%)", "rgb(0.392151%, 100%, 0%)", "rgb(0%, 0%, 100%)")
    curves = {}
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / "sheet.pdf"
        svg = source.with_suffix(".svg")
        source.write_bytes(data)
        subprocess.run(["pdftocairo", "-f", "6", "-l", "6", "-svg", str(source), str(svg)], check=True)
        for path in ET.parse(svg).iter():
            d, color = path.get("d", ""), path.get("stroke")
            if color not in colors or d.count("L") < 49 or d.count("M") != 1:
                continue
            xy = np.array(d[1:].replace("L", " ").split(), float).reshape(-1, 2)
            # Paths in PDF points, y increases up. 350..900 in steps of 10.
            ticks = (xy[:, 0] - 144.179688) * 55 / (513.660156 - 144.179688)
            if (np.max(abs(ticks - np.rint(ticks))) > .04
                    or np.any(np.diff(ticks) < .9) or color in curves
                    or round(ticks[0]) != 0 or round(ticks[-1]) != 55):
                raise ValueError("unexpected graph grid")
            values = (xy[:, 1] - 474) * 35 / (660.300781 - 474)
            curves[color] = np.maximum(0, np.interp(GRID, 350+10*np.rint(ticks), values))
    if len(curves) != 3:
        raise ValueError("unexpected graph paths")
    return np.array([curves[c] for c in colors])


def constrained(ccd, spectra, rgb, smooth):
    """The same nonnegative lamp × optics curve feeds all three channels.

    Allow per-channel scale and profile power. Normalize each row of the
    effective response to separate gain from shape. Fix the otherwise
    arbitrary common scale by a unit-mean penalty.
    """
    s = spectra[:, VISIBLE]
    if (ccd.shape != (3, len(GRID)) or not np.all(np.isfinite(ccd) & (ccd >= 0))
            or np.any(ccd.sum(axis=1) <= 0) or rgb.shape != (len(s), 3)
            or not np.all(np.isfinite(s) & (s > 0) & (s <= 1))
            or not np.all((rgb >= 0) & (rgb <= 1)) or smooth <= 0):
        raise ValueError("invalid sensor, film, smoothing or device values")
    n = len(GRID)
    eye = np.eye(n + 6)
    penalty = np.vstack((smooth * np.diff(eye[:n], 2, axis=0), eye[:n].mean(axis=0)))

    def values(x):
        raw = ccd * x[:n]
        weights = raw/raw.sum(axis=1, keepdims=True)
        average = s @ weights.T
        v = average * x[n:n+3]
        return weights, average, v, v**(1/x[-3:])

    def residual(x):
        error = values(x)[-1] - rgb
        regularizer = penalty @ x
        regularizer[-1] -= 1.
        return np.r_[error.ravel(), regularizer]

    def jac(x):
        _, average, v, pred = values(x)
        g = x[-3:]
        a = pred / g
        derivative = a[:, :, None] * (s[:, None, :] / average[:, :, None] - 1) * (
            ccd / (ccd @ x[:n])[:, None])
        gain = (a / x[n:n+3])[:, :, None] * np.eye(3)
        exp = (-a * np.log(v) / g)[:, :, None] * np.eye(3)
        return np.vstack((np.concatenate((derivative, gain, exp), axis=2).reshape(-1, n+6), penalty))

    opt = least_squares(residual, np.r_[np.ones(n+3), [2.]*3], jac,
                        bounds=(np.r_[np.full(n+3, 1.e-9), np.ones(3)],
                                np.r_[np.full(n, np.inf), np.full(6, 3.)]))
    if not opt.success:
        raise ValueError("common illumination fit failed")
    x = opt.x
    return Effective(values(x)[0] * x[n:n+3, None], x[-3:]), x[:n]


def fixed(ccd, spectra, rgb):
    """No freedom to change spectral shape. Fit six profile parameters."""
    w = ccd / ccd.sum(axis=1, keepdims=True)
    signals = spectra[:, VISIBLE] @ w.T

    def residual(x):
        return ((signals*x[:3])**(1/x[3:]) - rgb).ravel()

    opt = least_squares(residual, [1., 1., 1., 2., 2., 2.],
                        bounds=([1e-9]*3+[1.]*3, [3.]*6))
    if not opt.success:
        raise ValueError("profile scale and power fit failed")
    return Effective(w*opt.x[:3, None], opt.x[3:])


def readout_check(weights, film, observed):
    """Use open light as white and unit exposure. No ICC power or gain."""
    signal = film @ (weights / weights.sum(axis=1, keepdims=True)).T
    prediction = np.sqrt(16383 * np.clip(17406 * signal + 35, 0, 16383))
    needed = (observed**2/16383 - 35) / (17406 * signal[0])
    mid = np.sqrt(16383 * (17406 * signal[1] * needed + 35))
    # A common multiplier changes all three channels in the same direction.
    # Minimize the worst relative error by balancing the two extreme errors.
    lo, hi = float(needed.min()), float(needed.max())
    for _ in range(60):
        gain = (lo+hi)/2
        y = np.sqrt(16383*np.clip(17406*signal[0]*gain+35, 0, 16383))
        error = y / observed - 1
        if error.max() + error.min() > 0:
            hi = gain
        else:
            lo = gain
    return dict(base_rgb14=prediction[0].round(1).tolist(),
                error_pct=(100*(prediction[0]/observed-1)).round(3).tolist(),
                channel_factors_required=needed.round(6).tolist(),
                best_common_factor=round(gain, 6),
                best_common_error_pct=(100*error).round(3).tolist(),
                anchored_mid_rgb14_unverified=mid.round(1).tolist())


def near_match(lib, names, weights):
    """Search measured slide spectra for a close pair in three-band data."""
    from scipy.spatial import cKDTree

    scanner = lib[:, VISIBLE] @ (weights/weights.sum(axis=1, keepdims=True)).T
    camera = lib @ rgb_film.bands()[:, 2:-1].T
    indices = cKDTree(np.log(camera)).query_pairs(.003, p=np.inf, output_type="ndarray")
    if not len(indices):
        return dict(pairs=0)
    differences = np.abs(np.diff(np.log(scanner[indices]), axis=1))
    i, j = indices[differences.max(axis=(1, 2)).argmax()]
    return dict(pairs=len(indices), patches=[names[i], names[j]],
                camera_pct=(100*(camera[i]/camera[j]-1)).round(5).tolist(),
                scanner_pct=(100*(scanner[i]/scanner[j]-1)).round(5).tolist())


def run(ccd, lamp, icc, target, folder, pdf, fff):
    curves = digitize(ccd)
    illumination_a4 = linex.spectrum(lamp, GRID)
    combination = curves * illumination_a4
    keys, table = hct_match.profile(icc)
    ref, meta = hct_match.reference(Path(target), keys)
    if (meta["archive_sha256"] != hct_response.HCT_SHA
            or not np.array_equal(hct_match.regenerate(ref[:, 3:]), table)):
        raise ValueError("expected the original HCT 4062")
    chart = x5_chart._chart(x5_chart._tags(icc))
    xyz = ref[:, :3]/100
    batches = {n: hct_response.read_batch(folder, n) for n in hct_response.BATCHES}
    lib = np.concatenate([s for _, s, _ in batches.values()])
    names = [n + "." + patch for n, (_, _, ids) in batches.items() for patch in ids]
    spectra = infer(xyz, lib, _d50()[:, 2:-1].T)
    film = superia_check.reference(pdf)[:, np.isin(_NM, GRID)]
    observed, _ = superia_check.observe(fff)
    trials = {}
    for name, test in (("DINS", np.isin(chart.rows, list(x5_chart._TEST_ROWS))),
                       ("near_neutral_strip", chart.ramp)):
        train = hct_response.split(test, xyz / chart.white, chart.xyz)
        training = (spectra[train], chart.device[train])
        entries = {}
        for strength in (None, .001, .01, .1, "A4_fixed", "A4_smooth_optics"):
            if strength is None:
                model, illumination = fit(*training), None
            elif strength == "A4_fixed":
                model, illumination = fixed(combination, *training), illumination_a4
            elif strength == "A4_smooth_optics":
                model, optical_shape = constrained(combination, *training, .1)
                illumination = optical_shape * illumination_a4
            else:
                model, illumination = constrained(curves, *training, strength)
            info = dict(**model.summary(), train_patches=int(train.sum()),
                        errors=_errors(model.predict(spectra[test]), chart.device[test]))
            if name == "DINS":
                info["base_check"] = hct_response.transfer(model, film, observed)
                info["open_white_test"] = readout_check(model.weights, film, observed)
                if strength == .01:
                    info["near_match"] = near_match(lib, names, model.weights)
                if illumination is not None:
                    info["common_shape"] = illumination.round(7).tolist()
            entries["independent" if strength is None else str(strength)] = info
        trials[name] = entries
    return dict(scope="Candidate only. HCT 4062 profile RGB from inferred RVP spectra. Shared optical factor and per-channel gain and power. Superia 949 base excluded from fit. No raw X5 observations.",
                sha256_kodak=KODAK_SHA, sha256_a4=linex.LINEX_SHA, profile=x5_chart.X5_SHA256, hct=hct_response.HCT_SHA,
                grid_nm=GRID.tolist(), kodak_typical_rgb=curves.round(5).tolist(),
                observed_949_base=observed.tolist(), trials=trials)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("ccd", "lamp", "icc", "target", "folder", "pdf", "fff"):
        p.add_argument(arg, type=Path)
    print(json.dumps(run(**vars(p.parse_args())), indent=2, allow_nan=False))
