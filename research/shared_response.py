"""Test the shared profile against one preserved 949 negative.

Run python3 -m research.shared_response ICC FFF. The reference spectra were
integrated previously in scanner_spectra, superia_check and inferred_station.
Their JSON results avoid needing the original slide library and sheet here.
All estimates on other densities or stocks assume the same scanner exposure.
"""
import argparse
import json
from pathlib import Path
import struct

import numpy as np

from flexcolor import monotone_x5, x5_chart
from flexcolor.icc import ICC
from flexcolor.inversion import apply_c519_rgb14_tail, c519_plain_rgb_luts
from flexcolor.scanner_fff import read_scanner_fff
from research.scanner_encoding import MAX14, parity
from research.scanner_spectra import D50
from research.superia_check import PLANE_SHA, observe
from research.x5_chart_check import _errors, _inverse, _lab, _lookup


def predict_rgb14(transmission, *, power, base_signal, base_rgb14, clip=True):
    """Predict floating RGB14 (clipped by default) from unit-integral effective transmissions.

    Calibrate to three codes on one base. Power is a hypothesis about
    acquisition. A single anchor cannot estimate that power independently.
    """
    signal, base, anchor = map(np.asarray, (transmission, base_signal, base_rgb14))
    if (signal.shape[-1:] != (3,) or base.shape != (3,) or anchor.shape != (3,)
            or any(v.dtype.kind not in "fiu" or not np.all(np.isfinite(v))
                   for v in (signal, base, anchor))
            or not np.all((signal >= 0) & (signal <= 1))
            or not np.all((base > 0) & (base <= 1))
            or not np.all((anchor > 0) & (anchor <= MAX14))
            or type(power) not in (int, float) or not 1 <= power <= 3):
        raise ValueError("expected RGB transmissions, nonzero base, RGB14 anchor and power in [1, 3]")
    with np.errstate(over="ignore"):
        values = anchor * (signal.astype(float) / base)**(1 / power)
        return np.minimum(MAX14, values) if clip else values


def _support(green):
    """Which green samples are impossible under a final integer square root?"""
    hist = np.bincount(green.ravel(), minlength=MAX14+1)
    ramp = np.sqrt(np.arange(MAX14+1) * float(MAX14))
    out = {}
    for name, op in (("floor", np.floor), ("nearest", np.rint)):
        allowed = np.zeros(MAX14+1, bool)
        allowed[op(ramp).astype(int)] = True
        out[name] = round(float(hist[~allowed].sum() / hist.sum()), 6)
    return out


def _source(fff, profile):
    measured, span = observe(fff)  # Verifies all plane bytes against the original.
    scan = read_scanner_fff(fff)
    version, _, device, model = struct.unpack_from(">BBhh", scan.acquisition["raw"])
    if (version not in (3, 4) or device != 0 or model != 12
            or scan.get_icc_profile_names()["InputProfile"]["Name"] != profile.description):
        raise ValueError("expected model 12 and the shared input profile name")
    green = scan.pixels_u14[..., 1]
    return measured, {
        "plane_sha256": PLANE_SHA, "model_id": model,
        "settings_variant_input_name": profile.description,
        "contains_exact_icc_bytes": profile.data in Path(fff).read_bytes(),
        "base_rgb14": measured.tolist(), "base_block_span_rgb14": span.tolist(),
        "green_parity_left_right": [parity(h) for h in np.array_split(green, 2, axis=1)],
        "green_fraction_outside_integer_sqrt_support": _support(green),
        "limits": "Two halves of one frame. Local odd/even preference near 4096 is consistent with a square-root stage. A final square root of integer 14-bit inputs alone cannot account for all green codes.",
    }


def _chart_check(data, model, train, test, lut):
    ramp = data.ramp & train
    gamma = x5_chart._fit_gamma(data.xyz[ramp, 1], data.device[ramp])
    r = data.ramp & test
    y = data.xyz[r, 1:2]
    alternatives = {
        "sqrt_y": np.sqrt(y), "root_2.2_y": y**(1/2.2),
        "fitted_power_y": y**(1/gamma), "monotone_xyz": model.predict(data.xyz[r]),
    }
    # The chart predictor expects per-axis white normalization. The ICC PCS
    # check uses a single media Y divisor, consistent with x5_chart_check.
    relative = data.xyz * data.white / data.white[1]
    delta = np.linalg.norm(lut(data.device) - _lab(relative), axis=1)
    return {
        "sha256": x5_chart.X5_SHA256, "training": int(train.sum()),
        "heldout_rows": x5_chart._TEST_ROWS,
        "heldout_monotone": _errors(model.predict(data.xyz[test]), data.device[test]),
        "near_neutral_training": int(ramp.sum()), "near_neutral_test": int(r.sum()),
        "near_neutral_fitted_power": gamma.round(3).tolist(),
        "near_neutral_test_rmse_rgb8": {
            k: round(float(np.sqrt(np.mean(((p - data.device[r])*255)**2))), 5)
            for k, p in alternatives.items()},
        "all_patches_a2b1_de76_p50_p95": np.percentile(delta, [50, 95]).round(4).tolist(),
        "limits": "ICC DevD versus media-relative CIED. Near-neutrals are slightly colored. A2B1 trilinear lookup uses the manufacturer's full profile, so its Lab check is internal and has no holdout.",
    }


def _read(name):
    return json.loads(Path(__file__).with_name(name + ".json").read_text())


def _negative_check(measured, chart, model, lut):
    ref = _read("superia_check")
    trial = _read("inferred_station")
    spectra = _read("scanner_spectra")
    other = _read("sony_transmission")
    if (ref["rgb14_plane_sha256"] != PLANE_SHA
            or not np.array_equal(trial["observed_rgb14"], measured)
            or spectra["x5_sha256"] != x5_chart.X5_SHA256
            or other["scanner_sha256"] != x5_chart.X5_SHA256):
        raise ValueError("inconsistent saved scanner references")
    fit = spectra["sensitivity_by_smoothing"]["1.0"]
    linear_gain = np.array(fit["weights_rgb_by_nm"]).sum(axis=1)
    gamma = np.array(fit["gamma"])
    base = np.array(trial["base_signal"])
    # Undo the 1.0 trial's 14-bit scale. Its stored mid has 0.1-code precision.
    mid = np.array(trial["trial_powers"]["1.0"]["predicted_mid_rgb14_no_reference"]) / MAX14
    signals = np.stack([base, mid, other["transmission_base"], other["transmission_mid"]])
    scaled = signals * linear_gain
    codes = {
        "icc_effective": scaled**(1/gamma) * MAX14,
        "icc_gain_sqrt": np.sqrt(scaled) * MAX14,
        "icc_gain_2.2": scaled**(1/2.2) * MAX14,
        "previous_red_anchor_2.2": signals**(1/other["power"]) * other["gain"] * MAX14,
    }
    for p in (2., 2.2):
        codes[f"base_anchor_{p}"] = predict_rgb14(
            signals, power=p, base_signal=base, base_rgb14=measured)
    # Feed the very same synthetic mid samples through one fixed negative tail.
    # Its native outer curve squares the input. This is no proof of capture gamma.
    tail = c519_plain_rgb_luts(2.2)
    models = {}
    for key, values in codes.items():
        rounded = np.rint(np.clip(values, 0, MAX14)).astype(np.uint16)
        out = apply_c519_rgb14_tail(rounded[None, [1, 3]], tail)[0] >> 6
        models[key] = {
            "superia_base_error_pct": (100*(values[0]/measured - 1)).round(3).tolist(),
            "superia_base_mid_rgb14": rounded[:2].tolist(),
            "ultramax_base_mid_rgb14": rounded[2:].tolist(),
            "trial_mid_rgb8_superia_ultramax": out.tolist(),
        }

    absolute = np.array(ref["xyz_relative_base_mid"][:1]) * D50
    target = absolute / chart.white[1]
    inverse, residual = _inverse(lut, target)
    observed = measured[None, :] / MAX14
    candidates = {
        "949_as_device": observed,
        "949_squared_then_chart_power": observed**(2/gamma),
        "monotone_from_reference_xyz": model.predict(absolute / chart.white),
        "effective_from_reference_spectrum": codes["icc_effective"][:1]/MAX14,
    }
    return {
        "base_signal": base.tolist(), "chart_linear_gain": linear_gain.round(9).tolist(),
        "chart_power": gamma.tolist(),
        "anchored_gain_2": (measured / MAX14 / np.sqrt(base)).round(9).tolist(),
        "a2b1_superia_reference_lab": _lab(target)[0].round(4).tolist(),
        "a2b1_inverse_superia_device8": (inverse[0] * 255).round(3).tolist(),
        "a2b1_inverse_residual_de76": round(float(residual[0]), 5),
        "a2b1_superia_de76": {k: round(float(np.linalg.norm(
            lut(rgb) - _lab(target))), 4) for k, rgb in candidates.items()},
        "models": models,
        "method": "Use unit-integral effective transmissions and multiply by the sums of the chart weights before testing powers. Base-anchor trials instead match all three 949 channels by construction. Trial RGB8 assumes corrected codes and the plain C519 negative tail at Gamma 2.2 with no Auto.",
        "limits": "Exploratory choices after viewing the same 949 base. The sheet and roll can differ. Only the 949 base was measured. Midtones and UltraMax are predictions with no target. No X5 negative, raw-to-ICC transform or camera pairing was verified.",
    }


def check(icc, fff):
    tags = x5_chart._tags(icc)
    profile = ICC(icc)
    measured, source = _source(fff, profile)
    data = x5_chart._chart(tags)
    train, test = data.split(x5_chart._TEST_ROWS)
    model = monotone_x5._fit(data, train)
    # ICC.1:2022 legacy PCS encoding, Tables 42–43
    # https://archive.color.org/specification/ICC.1-2022-05.pdf#page=68
    lut = _lookup(tags[b"A2B1"])
    return {"scanner_949": source, "chart": _chart_check(data, model, train, test, lut),
            "spectral": _negative_check(measured, data, model, lut)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("icc", type=Path)
    parser.add_argument("fff", type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.icc, args.fff), indent=2, allow_nan=False))
