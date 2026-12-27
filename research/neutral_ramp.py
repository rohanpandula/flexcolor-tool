"""Test a two-point relative XYZ power fit against simulated transmissions.

Run python3 -m research.neutral_ramp <local.fprc> <Sony.dcp> <X5.icc>.
The optional colour-science dependency and curves are as in unpaired_spectra.
Only the input RGB base and gains come from a camera frame. Neither the
synthetic density ramp nor the X5 chart predictions are scanner measurements.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from flexcolor.unpaired import read_sony_matrix
from flexcolor.x5_chart import load_chart
from research.unpaired_spectra import _NM, _d50, _settings


_BASE_RGB = np.array([0.266498804, 0.320355535, 0.119539179])
_GAINS = np.array([2.556640625, 1.0, 1.6650390625])
_FACTORS = np.r_[1:10, 11:21] / 10


def _bands():
    centers = np.array([450, 540, 630])
    g = np.exp(-0.5 * ((_NM - centers[:, None]) / 35) ** 2)
    return np.vstack((g, 1 - g))


def _score(reference, before, after):
    """All inputs are normalized, encoded chart RGB, one patch per row."""
    if not all(np.all((0 < a) & (a < 1)) for a in (reference, before, after)):
        raise ValueError("chart prediction outside the open unit interval")
    error = 255 * (np.stack((before, after)) - reference)
    patch_sse = np.sum(error**2, axis=-1)
    rmse = np.sqrt(np.mean(error**2, axis=(1, 2)))
    worst = np.max(abs(error), axis=(1, 2))
    return {
        "patches": len(reference),
        "improved": int(np.sum(patch_sse[1] < patch_sse[0])),
        "rmse_before": round(float(rmse[0]), 5),
        "rmse_after": round(float(rmse[1]), 5),
        "max_before": round(float(worst[0]), 5),
        "max_after": round(float(worst[1]), 5),
    }


def report(settings, dcp, icc):
    camera, base, mid = _settings(settings)
    cie = _d50()
    chart = load_chart(icc)
    xyz0 = cie @ base
    matrix = read_sony_matrix(dcp, 5500) * _GAINS * _BASE_RGB
    matrix *= (xyz0 / matrix.sum(axis=1))[:, None]

    def estimate(transmission):
        return ((transmission @ camera.T) / (camera @ base)) @ matrix.T

    power = np.log((cie @ mid) / xyz0) / np.log(estimate(mid) / xyz0)
    if not np.all(np.isfinite(power) & (power > 0)):
        raise ValueError("invalid modeled midtone for the power fit")

    def evaluate(samples):
        samples = samples.reshape(-1, len(base))
        original = estimate(samples)
        corrected = xyz0 * (original / xyz0) ** power
        return _score(chart.predict(samples @ cie.T), chart.predict(original),
                      chart.predict(corrected))

    # The fitted t = 0 and t = 1 spectra are never scored. The six extra
    # absorption shapes are chosen independently of the sensor and DCP.
    ramp = base * (mid / base) ** _FACTORS[:, None]
    colored = {od: ramp[:, None, :] * 10 ** (-od * _bands()) for od in (0.12, 0.30, 0.60)}
    return {
        "scope": "Generic Sony + Skier, observed clear-film RGB and gains, a7CR DCP at 5500 K. Target is the X5 chart model applied to D50 spectral XYZ.",
        "limits": "Simulations reuse the fitted base and mid spectra. No independent film, measured scanner output or final positive error bound.",
        "fit": "Scale XYZ to the base. Fit a power per relative axis at the midtone. Test density factors 0.1 to 2 in steps of 0.1 excluding 1.",
        "perturbations": "Extra optical density in Gaussian bands at 450, 540, 630 nm and their complements, sigma 35 nm. The 630 nm subset is included in the 0.30 total.",
        "units": "Unrounded predicted chart codes on 0–255. RMSE pools all channels. Max is worst absolute channel error. Improved counts lower RGB squared error.",
        "power_xyz": power.round(8).tolist(),
        "neutral": evaluate(ramp),
        "colored": {f"{od:.2f}": evaluate(samples) for od, samples in colored.items()},
        "subset_630nm_0.30": evaluate(colored[0.30][:, 2]),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("settings", "dcp", "icc"):
        parser.add_argument(field, type=Path)
    result = report(**vars(parser.parse_args()))
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
