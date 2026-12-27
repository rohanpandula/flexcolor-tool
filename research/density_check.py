"""Compare camera density models against a simulated target with a fixed X5 chart."""

import argparse
import json
from pathlib import Path

import numpy as np

from flexcolor.density import read_station
from flexcolor.unpaired import read_sony_matrix
from flexcolor.x5_response import load_response
from research.fit_density import band_samples, preset, smooth_samples
from research.neutral_ramp import _bands, _BASE_RGB, _FACTORS, _GAINS
from research.unpaired_spectra import _NM, _d50, _normalized


def report(settings, dcp, icc):
    import colour

    source = Path(__file__).with_name("ultramax_station.json")
    model = read_station(source)
    cam, base, mid = preset(settings)
    cie, chart = _d50(), load_response(icc)
    if not np.allclose(cam @ base, model.camera_base, rtol=1e-7):
        raise ValueError("different lamp, film or camera reference")
    original = read_sony_matrix(dcp, 5500) * _GAINS * _BASE_RGB
    original *= (model.xyz_base / original.sum(axis=1))[:, None]
    power = np.log(model.xyz_mid / model.xyz_base) / np.log(
        (original @ model.camera_mid_ratio) / model.xyz_base)

    def evaluate(spectra, sensor=cam):
        ratio = (spectra @ sensor.T) / (sensor @ base)
        ideal = chart.predict(spectra @ cie.T)
        reference = ratio @ original.T
        corrected = model.xyz_base * (reference/model.xyz_base)**power
        fitted, limited = model.xyz(ratio)
        scores = {}
        for name, result in [("dcp", reference), ("power", corrected), ("density", fitted)]:
            error = 255 * (chart.predict(result) - ideal)
            scores[name] = {
                "rms": round(float(np.sqrt(np.mean(error**2))), 5),
                "max_abs": round(float(np.max(abs(error))), 5),
            }
        return {"samples": len(ratio), "limited": int(limited.sum()), **scores}

    # The reflectance curves here serve as varied synthetic absorbers only.
    chart_shapes = colour.SDS_COLOURCHECKERS["BabelColor Average"].values()
    filters = np.stack([np.interp(_NM, v.wavelengths, v.values) for v in chart_shapes])
    rng = np.random.default_rng(66889)
    neutral = base*(mid/base)**_FACTORS[:, None]
    extra = neutral[:, None, :] * 10**(-.30*_bands())
    split = band_samples(rng, 500, base, mid, [462, 540, 645], [42, 31, 55])
    color = (filters[:, None, :] * neutral[None, ::3, :]).reshape(-1, len(_NM))
    broad = smooth_samples(rng, 500, base, mid)
    shifted = _normalized(np.stack([np.interp(_NM+10, _NM, v, left=0, right=0) for v in cam]))
    return {
        "scope": "Synthetic transmission, no paired frames. Target and predictions use the same guarded X5 chart model. Errors are component levels out of 255.",
        "limits": "Shapes and model assumptions were explored during development. The neutral and band cases share the fitted film base and mid spectrum. Reflectance curves stand in for absorbers. Shift is an illustrative sensitivity test.",
        "training": "3000 smooth perturbations and 600 soft band mixtures. Zero intercept and exact mid constraint.",
        "neutral": evaluate(neutral),
        "extra_od": evaluate(extra.reshape(-1, len(_NM))),
        "red_subset": evaluate(extra[:, 2]),
        "soft_bands": evaluate(split),
        "smooth": evaluate(broad),
        "reflectance_filters": evaluate(color),
        "reflectance_filters_10nm_mismatch": evaluate(color, shifted),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ("settings", "dcp", "icc"):
        parser.add_argument(label, type=Path)
    print(json.dumps(report(**vars(parser.parse_args())), indent=2, allow_nan=False))
