"""Estimate a possible effective X5 chart response from existing measurements.

A spectrophotometer measured the Velvia Set 9 slides. The X5 ICC supplies
only XYZ and encoded device values for its own separate chart. Use the
slides as a spectral prior, and check the method on unseen slide 5.
Nothing here supplies raw scanner RGB or determines the X5 lamp on its own.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
from itertools import combinations_with_replacement
import json
from pathlib import Path
import struct

import numpy as np

from flexcolor import x5_chart, x5_response
from research.extract_wolf import ARCHIVES, NM, extract
from research.unpaired_spectra import _d50
from research.x5_chart_check import _errors

OTHER_SHA = "6f6d7cf9fe0d2208817b7a12ee35b91f9bcfe5b332de27f67b6221b0ad10968a"
D50 = np.array([.9642, 1., .8249])
VISIBLE = (NM >= 400) & (NM <= 710)


def profiles(icc):
    """Pair charts by every ID, patch name, absolute XYZ, Lab and white."""
    x5 = x5_chart._tags(icc)
    with Path(icc).with_name("Flextight_X1_848_646.icc").open("rb") as file:
        data = file.read(113189)
    if hashlib.sha256(data).hexdigest() != OTHER_SHA:
        raise ValueError("unexpected X1/848/646 ICC")
    count, = struct.unpack_from(">I", data, 128)
    other = {key: data[i:i+n] for key, i, n in struct.iter_unpack(">4sII", data[132:132+12*count])}
    fields = ("XYZ_X", "XYZ_Y", "XYZ_Z", "LAB_L", "LAB_A", "LAB_B")
    ids, cie = x5_chart._samples(x5[b"CIED"], fields)
    ids2, cie2 = x5_chart._samples(other[b"CIED"], fields)
    if ids != ids2 or not np.array_equal(cie, cie2) or x5[b"wtpt"] != other[b"wtpt"]:
        raise ValueError("unmatched chart references")
    return x5_chart._chart(x5), x5_chart._chart(other)


def _polynomial(rgb):
    terms = [t for d in range(4) for t in combinations_with_replacement(range(3), d)]
    return np.column_stack([np.prod(rgb[:, t], axis=1) for t in terms])


def transfer(previous, current, train, test):
    """Cross-check the profiles. This needs actual 848 chart RGB at inference."""
    x = _polynomial(previous)
    coeff, _, rank, _ = np.linalg.lstsq(x[train], (current-previous)[train], rcond=None)
    if rank != x.shape[1]:
        raise ValueError("insufficient colors to compare scanners")
    estimate = previous[test] + x[test] @ coeff
    return {"same_rgb": _errors(previous[test], current[test]),
            "cubic_delta": _errors(estimate, current[test])}


def infer(xyz, library, cie):
    """Use nearby log spectra as a prior, then solve in three dye directions.

    The principal components of log transmission describe variation within
    this particular library. The recovered spectrum is one possible input
    color. Matching three tristimulus values does not imply spectral identity.
    """
    from scipy.spatial import cKDTree

    if (not np.all((library > 0) & (library <= 1)) or len(library) < 8
            or not np.all(np.isfinite(xyz) & (xyz > 0))):
        raise ValueError("need positive XYZ and at least 8 transmission spectra in (0, 1]")
    target = xyz / D50
    distances, indices = cKDTree(np.log(library @ cie)).query(np.log(target), k=8)
    w = 1/(distances + 1e-5)**2
    logs = np.log(library)
    s = np.exp(np.einsum("nij,ni->nj", logs[indices], w/w.sum(axis=1, keepdims=True)))
    basis = np.linalg.svd(logs-logs.mean(axis=0), full_matrices=False)[2][:3]
    for _ in range(12):
        signals = s @ cie
        err = np.log(target/signals)
        if np.max(abs(err)) < 1e-10:
            break
        jac = np.einsum("ij,jk,lj->ikl", s, cie, basis) / signals[:, :, None]
        update = (np.linalg.pinv(jac) @ err[:, :, None])[:, :, 0] @ basis
        s = np.clip(s*np.exp(np.clip(update, -.5, .5)), 1e-7, 1)
    if np.max(abs((s @ cie)/target-1)) > 1e-6:
        raise ValueError("chart reconstruction failed to reproduce XYZ")
    return s


@dataclass(frozen=True)
class Effective:
    weights: np.ndarray
    gamma: np.ndarray

    def predict(self, spectra):
        return (spectra[:, VISIBLE] @ self.weights.T) ** (1/self.gamma)

    def summary(self):
        bins = NM[VISIBLE]
        return {
            "effective_peak_nm": bins[self.weights.argmax(axis=1)].tolist(),
            "effective_centroids_nm": (self.weights @ bins/self.weights.sum(axis=1)).round(2).tolist(),
            "gamma": self.gamma.round(6).tolist(),
        }


def fit(spectra, rgb, smooth=1.):
    """Fit encoded channel = (transmission dot nonnegative weights)^(1/gamma)."""
    from scipy.optimize import least_squares

    bands = spectra[:, VISIBLE]
    nm = NM[VISIBLE]
    if (not np.all(np.isfinite(bands) & (bands > 0) & (bands <= 1))
            or rgb.shape != (len(bands), 3) or not np.all((rgb >= 0) & (rgb <= 1))):
        raise ValueError("invalid spectra or encoded RGB")
    eye = np.eye(len(nm)+1)
    penalty = smooth*np.vstack((np.diff(eye[:-1], 2, axis=0), eye[[0, -2]]))

    def channel(center, response):
        def residual(x):
            return np.r_[(bands @ x[:-1])**(1/x[-1]) - response, penalty @ x]

        def jacobian(x):
            v = bands @ x[:-1]
            a = v**(1/x[-1])
            jac = np.column_stack((bands * (a/v/x[-1])[:, None], -a*np.log(v)/x[-1]**2))
            return np.vstack((jac, penalty))

        initial = np.exp(-.5*((nm-center)/28)**2)
        params = least_squares(residual, np.r_[initial/initial.sum(), 2.], jacobian,
                               bounds=(np.r_[np.zeros(len(nm)), 1.], np.r_[np.ones(len(nm)), 3.]))
        if not params.success:
            raise ValueError("spectral fit did not converge")
        return params.x

    params = np.array([channel(c, r) for c, r in zip((610, 530, 460), rgb.T)])
    return Effective(params[:, :-1], params[:, -1])


def report(icc, folder):
    x5, older = profiles(icc)
    train, test = x5.split(x5_chart._TEST_ROWS)
    data = extract(folder)
    cie = _d50()[:, 2:-1].T
    spectra, xyz, rgb = (data[k] for k in ("transmission", "xyz", "rgb"))
    held = data["slide"] == 5
    if np.any(data["rail_fraction"]):
        raise ValueError("clipped reference sample")
    # The 848 measurements are edited TIFFs. Keep them out of the X5 fit.
    chart_848 = x5_response._fit(older, train)
    direct = fit(spectra[~held], rgb[~held])
    inferred = infer(xyz[held], spectra[~held], cie)
    # For each training slide, estimate from only the other training slides.
    reconstructed = np.empty_like(spectra)
    for i in range(1, 5):
        sel = data["slide"] == i
        reconstructed[sel] = infer(xyz[sel], spectra[~(held | sel)], cie)
    blind = fit(reconstructed[~held], rgb[~held])
    hct = infer(x5.xyz*x5.white, spectra[~held], cie)
    estimates = {}
    for smoothing in (.2, 1., 10.):
        model = fit(hct[train], x5.device[train], smoothing)
        entry = model.summary()
        entry["x5_heldout"] = _errors(model.predict(hct[test]), x5.device[test])
        if smoothing == 1.:
            entry["weights_rgb_by_nm"] = model.weights.round(9).tolist()
        estimates[str(smoothing)] = entry
    return {
        "limits": "X5 profiling colors only. Fitted weights include unknown optics, exposure and processing. No raw negative response. The 848 exports are separate.",
        "x5_sha256": x5_chart.X5_SHA256, "other_sha256": OTHER_SHA, "set9": ARCHIVES,
        "matched_chart_patches": len(x5.xyz), "chart_train": int(train.sum()),
        "heldout_rows": x5_chart._TEST_ROWS,
        "profile_transfer": transfer(older.device, x5.device, train, test),
        "set9_validation": {
            "train": "Slides 1 to 4. The prior uses only their transmission spectra.",
            "test": "Slide 5, measured spectra and downscaled 16-bit Flextight 848 TIFF. Mixed XMP labels across the five slides.",
            "cgt_d50_xyz_rms": round(float(np.sqrt(np.mean((spectra @ cie * D50 - xyz)**2))), 7),
            "slide5_spectrum_rms_fraction": round(float(np.sqrt(np.mean((inferred-spectra[held])**2))), 6),
            "slide5_reconstruction_p99_absolute_fraction": round(float(np.percentile(abs(inferred-spectra[held]), 99)), 6),
            "848_profile_vs_export": _errors(chart_848.predict(xyz[held]/older.white), rgb[held]),
            "848_fit_measured_spectra_vs_export": _errors(direct.predict(spectra[held]), rgb[held]),
            "848_fit_inferred_spectra_vs_export": _errors(blind.predict(spectra[held]), rgb[held]),
        },
        "x5_assumption": "HCT-layout colors given Velvia-like spectra. No source spectra are supplied by this ICC. Unclipped values. Vary second difference penalty and endpoint damping.",
        "wavelengths_nm": NM[VISIBLE].tolist(),
        "sensitivity_by_smoothing": estimates,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("icc", type=Path)
    parser.add_argument("folder", type=Path, help="Local Set 9 archive directory")
    print(json.dumps(report(**vars(parser.parse_args())), allow_nan=False, indent=2))
