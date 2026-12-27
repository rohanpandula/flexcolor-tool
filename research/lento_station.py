"""Check saved Sony/Lento empty-gate profiles without a matching scanner scan.

Run python3 -m research.lento_station /path/to/flatfield with the adjacent
station_flats.json. Nothing here applies a profile to a photograph.

The local NegPy capture implementation (scripts/headless_scan.py, flat command)
keeps one matching channel per exposure in c41. BWHITE keeps the three channels
of a single white exposure. infrastructure/capture/raw_demosaic.py uses linear
sensor RGB with unity white balance, a fixed calibrated ceiling and no rotation.
scripts/headless_pipeline.py bake_station_flat saves a reduced sensor-layout
check copy and the separately computed multiplicative spatial gain map.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class Station:
    reference: np.ndarray
    gain: np.ndarray
    settings: dict
    check: np.ndarray


_CAMERA = "ILCE-7CR"
_DOCK = "Lento Dock 35 (fw 1.0.264)"
_MODES = {
    "c41": ("RGB", "1/15", [220, 100, 20], ""),
    "bw": ("W", "1/30", None, " [BWHITE]"),
}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _settings(entry, mode):
    bands, shutter, levels, suffix = _MODES[mode]
    key = f"{_CAMERA} | f/8 | {_DOCK}{suffix}"
    checks = entry.get("black_level_checks")
    _require(entry.get("station_key") == key and entry.get("camera") == _CAMERA
             and entry.get("dock") == _DOCK and entry.get("aperture") == "f/8"
             and entry.get("mode") == mode and entry.get("iso") == "100"
             and entry.get("shutter") == shutter, "unexpected camera, dock or exposure")
    # In BWHITE mode set_color(w=...) ignores the per-LED RGB commands.
    # The station metadata records no value for the actual white LED level.
    _require(levels is None or entry.get("levels") == levels, "unexpected RGB settings")
    _require(entry.get("black_subtracted_verified") is True
             and isinstance(checks, list) and len(checks) == len(bands),
             "incomplete station black-level checks")
    for letter, row in zip(bands, checks):
        _require(Path(row["path"]).stem == f"flat_{letter}"
                 and row.get("black_subtracted_verified") is True
                 and row.get("black_level_per_channel") == [512] * 4
                 and row.get("white_level") == 16380
                 and row.get("camera_white_level_per_channel") == [15360] * 4
                 and 512 < row["raw_p01"] < row["raw_p99"] < 15360,
                 "inconsistent station channel order, levels or calibration range")
    return dict(camera=_CAMERA, aperture="f/8", dock=_DOCK, mode=mode,
                shutter=shutter, iso=100, levels=levels.copy() if levels else None,
                black=512, white=16380, camera_white=15360)


def load_station(folder, mode):
    """Read one of the two documented stations. Accept its parent or flatfield folder.

    Validate the saved settings and gain checksum. This checks consistency of
    the saved files only. No serial, lens, current exposure, physical alignment
    or independently authenticated reference is available from this format.
    """
    _require(mode in _MODES, "station mode must be c41 or bw")
    folder = Path(folder)
    if (folder / "station_flats.json").is_file():
        folder = folder / "flatfield"
    manifest = json.loads((folder.parent / "station_flats.json").read_text(encoding="utf-8"))
    _require(manifest.get("version") == 1, "unsupported station manifest version")
    key = f"{_CAMERA} | f/8 | {_DOCK}{_MODES[mode][-1]}"
    try:
        entry = manifest["stations"][key]
        settings = _settings(entry, mode)
        # Only consult the local sibling file. Never follow recorded absolute paths.
        name = Path(entry["gain_path"]).name
        _require(name.endswith(".npz"), "expected a local NPZ profile")
        with np.load(folder / name, allow_pickle=False) as saved:
            _require(str(saved["layout"]) == "sensor" and str(saved["name"]) == key,
                     "station name or layout mismatch")
            gain, reference, check = saved["gain"], saved["reference"], saved["check"]
            _require(gain.dtype == np.float32 and gain.shape == (171, 256, 3)
                     and list(gain.shape) == entry["gain_shape"]
                     and reference.dtype == np.float16 and reference.shape == (341, 512, 3)
                     and check.shape == (4,) and check.dtype == np.float64,
                     "unexpected station array shapes or types")
            digest = hashlib.blake2b(gain.tobytes(), digest_size=8).hexdigest()
            _require(str(saved["token"]) == digest == entry["token"],
                     "station gain checksum mismatch")
            ev = entry["evenness"]
            _require(np.isfinite(check).all() and check[3] == 0 and ev["clipped"] is False
                     and np.allclose(check[:3], [ev["low"], ev["high"], ev["color"]],
                                     rtol=0, atol=0.0000051),
                     "station self-check is inconsistent or flagged clipping")
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("missing or malformed station metadata") from error

    reference = reference.astype(np.float32)
    _require(np.all((gain >= .25) & (gain <= 4)) and np.all((reference > 0) & (reference < .98)),
             "invalid gain or clipped reference")
    for array in (gain, reference, check):
        array.setflags(write=False)
    station = Station(reference, gain, settings, check)
    mask = _lit(reference)
    _require(mask.mean() >= .90, "insufficient illuminated area")
    corrected = reference * cv2.resize(gain, (512, 341), interpolation=cv2.INTER_LINEAR)
    _require(_spread(corrected[mask]).max() < .06, "gain does not flatten its reference")
    return station


def _lit(reference):
    # Our conservative check uses all channels, independent of NegPy's luma mask.
    return np.all(reference > .5 * np.median(reference, axis=(0, 1)), axis=2)


def flat_at(station, shape):
    """Return an interpolated empty-gate signal and mask for uncropped sensor RGB.

    shape is (height, width) or (height, width, 3) before active-crop trimming.
    Use matching full-visible coordinates. Only the shape ratio is recoverable
    from the check copy. Invalid pixels must be excluded from division. Do not
    also apply the gain when dividing by this spatially varying reference.
    """
    h, w = shape[:2]
    _require(len(shape) in (2, 3) and (len(shape) == 2 or shape[2] == 3)
             and h > 0 and w > 0 and abs(h / w * 512 - 341) <= .51,
             "expected uncropped, unrotated 3:2 sensor layout")
    reference = station.reference
    valid = _lit(reference)
    signal = cv2.resize(reference, (w, h), interpolation=cv2.INTER_LINEAR)
    # Reject interpolation across carrier boundaries.
    weight = cv2.resize(valid.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
    return signal, weight >= 1 - 1e-6


def _spread(samples):
    samples = samples.astype(np.float64, copy=False)
    relative = np.percentile(samples, [1, 99], axis=0) / np.median(samples, axis=0) - 1
    return np.abs(relative).max(axis=0)


def _summary(station, other):
    a = station.reference
    mask = _lit(a)
    before = a[mask]
    after = (a * cv2.resize(station.gain, (512, 341), interpolation=cv2.INTER_LINEAR))[mask]
    # Hold out this capture and use only the spatial shape from the other
    # light mode. This says nothing about their absolute exposure or spectra.
    cross = (a * cv2.resize(other.gain, (512, 341), interpolation=cv2.INTER_LINEAR))[mask]
    med = np.median(before.astype(float), axis=0)
    return {
        "settings": station.settings,
        "fraction_used": round(float(mask.mean()), 6),
        "median_rgb": med.round(7).tolist(),
        "median_rg_bg": (med[[0, 2]] / med[1]).round(6).tolist(),
        "gain_min_max": np.round([float(station.gain.min()), float(station.gain.max())], 6).tolist(),
        "raw_spread_pct": (100 * _spread(before)).round(3).tolist(),
        "corrected_spread_pct": (100 * _spread(after)).round(3).tolist(),
        "other_mode_gain_spread_pct": (100 * _spread(cross)).round(3).tolist(),
        "saved_clip_flag": bool(station.check[3]),
    }


def report(folder):
    rgb = load_station(folder, "c41")
    white = load_station(folder, "bw")
    # The recorded frame has the same calibrated ceiling and black level.
    # Its native red-site median independently checks the demosaiced result.
    red = (4470 - 512) / (15360 - 512)
    gate_max = float(white.reference[..., 0].max())
    return {
        "scope": "Spatial checks of reduced empty-gate references from one Sony and Lento setup. No scanner data.",
        "definition": "Per channel, the larger absolute deviation of P1 and P99 from its median, in percent. All channels must exceed half their own full-field median.",
        "c41": _summary(rgb, white),
        "bw": _summary(white, rgb),
        "cross_check": "The other mode gain comes from a separate capture. Only relative spatial falloff is compared.",
        "roll_2_check": {
            "measurement": "Frame 070 at ISO 100, f/8, 1/30 s. Median of 3136 red photosites at active x=9405 y=3070 w=64 h=196.",
            "raw_red_median": 4470,
            "normalized_red": round(red, 7),
            "white_gate_red_max": round(gate_max, 7),
            "film_red_over_white_gate_peak": round(red/gate_max, 5),
            "decision": "Reject this unscaled BWHITE reference for that frame. Film transmits more recorded red than the empty gate. This does not identify the lamp.",
        },
        "interpretation": "c41 keeps one matching sensor channel from each of three separate lights. Its ratios are exposure-dependent. bw is one broadband white capture. Its LED setting was not saved.",
        "limits": "Reduced copies cannot verify individual photosite clipping, absolute spectra, exposure stability, crop alignment or the lens. Each own-gain test shares its source capture. Roll 2 has no verified link to this dock or these light settings. Do not apply by camera model alone.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(report(parser.parse_args().folder), indent=2, allow_nan=False))
