"""Test and fit the A7CR proxy against the Skier chart using local files only.

This experiment reads the original Weta ILCE-7RM4 response table, a vendor
plot and a local UltraMax settings file. No measured A7CR white or X5 scan
is inferred. See SPECTRAL_EVIDENCE.md for provenance and limitations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from flexcolor.density import read_station
from research.fit_density import fit, preset
from research.sample_skier import CHART_SHA256, sample_chart
from research.sony_bands import _WAVELENGTHS
from research.unpaired_spectra import _NM, _curves, _normalized

SONY_SHA256 = "2e2efe8ca7b92ba65e54029e751d8e363ba1e40dec513fd8d65f9357bc592033"
GRID = np.arange(380, 781, 5)
LABEL = "ILCE-7CR proxy from Weta A7R IV / digitized Skier Sunray Box 3 / Kodak UltraMax 400 (400 GC)"


def sony_table(path):
    with Path(path).open("rb") as stream:
        data = stream.read(65537)
    if hashlib.sha256(data).hexdigest() != SONY_SHA256:
        raise ValueError("unexpected Weta Sony ILCE-7RM4 response table")
    bands = json.loads(data)["spectral_data"]["data"]["main"]
    return np.array([bands[str(i)] for i in GRID]).T


def weights(sensor, lamp):
    """Evaluate linearly interpolated film at 5 nm before integrating.

    Fold the interpolation into the combined weights on the original 10 nm
    grid, so the downstream film fitter need not resample either device.
    """
    if (sensor.shape != (3, len(GRID)) or lamp.shape != GRID.shape
            or not np.isfinite(sensor).all() or not np.isfinite(lamp).all()
            or np.any(sensor < 0) or np.any(lamp < 0)):
        raise ValueError("invalid sensor or lamp on 380 to 780 nm grid")
    interp = np.stack([np.interp(GRID, _NM, col) for col in np.eye(len(_NM))], axis=1)
    return (sensor * lamp) @ interp


def _band_check(sensor, nm, measured):
    ratios = np.array([np.interp(_WAVELENGTHS, nm, curve) for curve in sensor])
    ratios /= np.diag(ratios).copy()
    mask = ~np.eye(3, dtype=bool)
    return {
        "channels_by_lights": ratios.round(7).tolist(),
        "mean_abs_error_percentage_points": {
            side: round(float(np.mean(abs((ratios - measured[key])[mask]))) * 100, 5)
            for side, key in (("left", "left_response"), ("right", "right_response_diagnostic"))
        },
    }


def _lamp_check(samples, nm):
    import colour

    observer = colour.MSDS_CMFS["CIE 1931 2 Degree Standard Observer"].copy()
    observer.align(colour.SpectralShape(int(nm[0]), int(nm[-1]), int(nm[1] - nm[0])))
    xyz = samples @ observer.values
    uv = colour.UCS_to_uv(colour.XYZ_to_UCS(xyz))
    cct, duv = colour.temperature.uv_to_CCT_Ohno2013(uv)
    return {"peak_nm": int(nm[samples.argmax()]), "estimated_kelvin": round(float(cct)),
            "estimated_duv": round(float(duv), 5)}


def _roll_check(folder, reference):
    """Count settings associated with raw files. Never treat a preset as EXIF."""
    raw = sorted(Path(folder).glob("*.ARW"))
    matched = complete = missing = invalid = 0
    for frame in raw:
        side = frame.with_suffix(".fprc")
        if not side.is_file():
            missing += 1
            continue
        with side.open("rb") as f:
            data = f.read(2**20 + 1)
        try:
            lamp = _curves(data, b"spectralDistribution")
        except ValueError:
            invalid += 1
            continue
        if (len(data) <= 2**20 and data.count(b"dnameuSkier Sunray Copy Box") == 1
                and np.array_equal(lamp, reference)):
            matched += 1
            if data.count(b"Kodak UltraMax 400 (400 GC)") == data.count(b"dnamekSony Camera") == 1:
                complete += 1
    return {"arw": len(raw), "identical_skier": matched, "including_sony_and_ultramax": complete,
            "missing": missing, "unreadable_curve": invalid}


def station(sony, chart, settings, roll=None):
    _, base, mid = preset(settings)
    data = Path(settings).read_bytes()
    original = _curves(data, b"spectralDistribution")
    generic = _curves(data, b"spectralSensitivities", 3)
    measured = json.loads(Path(__file__).with_name("sony_bands.json").read_text())["nominal_span"]
    sensor = sony_table(sony)
    lamp = sample_chart(chart, GRID)
    w = weights(sensor, lamp)
    model = fit(_normalized(w), base, mid, LABEL)
    nm = GRID[::2]
    a = lamp[::2] / lamp[::2].max()
    b = original[2:-1] / original[2:-1].max()

    def through_base(matrix):
        v = matrix @ base
        return (v[[0, 2]] / v[1]).round(7).tolist()

    diagnostic = {
        "scope": "An alternative preview. No direct measurement of the individual A7CR, copy light or X5.",
        "sony_sha256": SONY_SHA256, "skier_sha256": CHART_SHA256,
        "sony_peak_nm": GRID[sensor.argmax(axis=1)].tolist(),
        "band_model": "One Sony negative, assumed impulses with unknown true spectra. Six off-diagonal ratios.",
        "assumed_nm": _WAVELENGTHS,
        "generic_sony": _band_check(generic, _NM, measured),
        "weta_proxy": _band_check(sensor, GRID, measured),
        "lamp_comparison": {
            "scope": "41 samples at 380 to 780 nm, peak normalized separately. May share a source.",
            "correlation": round(float(np.corrcoef(a, b)[0, 1]), 7),
            "rms_pct_peak": round(float(np.sqrt(np.mean((a-b)**2))) * 100, 5),
            "worst_pct_peak": round(float(np.max(abs(a-b))) * 100, 5),
            "plot": _lamp_check(a, nm), "sidecar": _lamp_check(b, nm),
            "plot_finer": _lamp_check(sample_chart(chart, np.arange(380, 781)), np.arange(380, 781)),
        },
        "predicted_base_rg_bg": {
            "generic_sidecar": through_base(generic * original),
            "proxy_chart": through_base(w),
            "proxy_sidecar": through_base(weights(sensor, np.interp(GRID, _NM, original))),
            "limits": "Assumes relative channel gains, lamp, dye spectrum, lens and film base. No fitting to rim values.",
        },
    }
    if roll is not None:
        diagnostic["settings_count"] = _roll_check(roll, original)
    return model, diagnostic


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sony", type=Path)
    parser.add_argument("chart", type=Path)
    parser.add_argument("settings", type=Path)
    parser.add_argument("--roll", type=Path)
    parser.add_argument("-o", "--output", type=Path, help="New JSON station file")
    args = parser.parse_args()
    model, report = station(args.sony, args.chart, args.settings, args.roll)
    if args.output is not None:
        if args.output.suffix.lower() != ".json":
            parser.error("choose a new JSON filename")
        contents = json.dumps(model, allow_nan=False, indent=2) + "\n"
        with TemporaryDirectory() as folder:
            temp = Path(folder) / "station.json"
            temp.write_text(contents)
            read_station(temp)
        with args.output.open("x") as handle:
            handle.write(contents)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
