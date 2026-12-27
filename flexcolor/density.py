"""Estimate XYZ or scanner transmission from relative camera density for one modeled film and station.

Camera, light and film responses enter through a station file fitted from
spectra. Rendering never uses a matching scanner frame or an Adobe look.
"""

from dataclasses import dataclass
from pathlib import Path
import hashlib
import json

import numpy as np

from .inversion import MAX_RGB14
from .x5_chart import X5_SHA256


FORMAT = "sony-relative-density-v1"
TRANSMISSION = "sony-inferred-x5-transmission-v1"


@dataclass(frozen=True)
class TransmissionResponse:
    """A common trial encoding after independent spectral integration."""

    exponent: float
    gain: float

    def evaluate(self, signals):
        return self.gain * signals**(1/self.exponent), np.ones(signals.shape[:-1])


def features(d):
    r, g, b = d.T
    return np.column_stack((r, g, b, r*g, g*b, r*b, r*r, g*g, b*b))


@dataclass(frozen=True)
class DensityModel:
    label: str
    digest: str
    camera_base: np.ndarray
    camera_mid_ratio: np.ndarray

    def project(self, ratio):
        """Evaluate in relative OD, preserving black and limiting extrapolation."""
        rgb = np.asarray(ratio, dtype=float)
        if rgb.shape[-1:] != (3,) or not np.all(np.isfinite(rgb) & (rgb >= 0)):
            raise ValueError("expected finite nonnegative camera ratios")
        rgb = rgb.reshape(-1, 3)
        # Below 1% transmission use a proportional continuation along the
        # same color ray. Keep the polynomial in its intended density range.
        peak = rgb.max(axis=1, keepdims=True)
        scale = np.minimum(1., peak / .01)
        relative = rgb / np.where(scale > 0, scale, 1.)
        d = -np.log10(np.clip(relative, .01, 1.6))
        center = d.mean(axis=1, keepdims=True)
        spread = np.ptp(d, axis=1, keepdims=True)
        bounded = center + (d - center) * (.65 / np.maximum(.65, spread))
        mapped = np.einsum("ij,jk->ik", features(bounded), self.coefficients)
        signals = self.target_base * 10 ** (-np.clip(mapped, -.25, 4.)) * scale
        limit = ((spread[:, 0] > .65) | np.any((relative < .01) | (relative > 1.6), axis=1)
                 | (scale[:, 0] < 1.) | np.any((mapped < -.25) | (mapped > 4.), axis=1))
        return signals.reshape(np.shape(ratio)), limit.reshape(np.shape(ratio)[:-1])


@dataclass(frozen=True)
class Station(DensityModel):
    """Original profile workflow with a D50-relative XYZ target."""

    xyz_base: np.ndarray
    xyz_mid: np.ndarray
    coefficients: np.ndarray
    xyz = DensityModel.project

    @property
    def target_base(self):
        return self.xyz_base

    @property
    def target_mid(self):
        return self.xyz_mid


@dataclass(frozen=True)
class TransmissionStation(DensityModel):
    target_base: np.ndarray
    target_mid: np.ndarray
    coefficients: np.ndarray
    response: TransmissionResponse


def read_station(path):
    with Path(path).open("rb") as stream:
        data = stream.read(16385)
    if len(data) > 16384:
        raise ValueError("station file too large")
    try:
        obj = json.loads(data)
        if (not isinstance(obj, dict) or obj.get("format") not in (FORMAT, TRANSMISSION)
                or not isinstance(obj.get("label"), str) or not 1 <= len(obj["label"]) <= 150):
            raise ValueError("expected a relative Sony density model")
        vectors = []
        direct = obj["format"] == TRANSMISSION
        prefix = "transmission" if direct else "xyz"
        if direct:
            power, gain = obj["power"], obj["gain"]
            if (obj["scanner_sha256"] != X5_SHA256 or type(power) not in (int, float)
                    or type(gain) not in (int, float) or not 1 <= power <= 3 or not .5 <= gain <= 2):
                raise ValueError("invalid experimental transmission encoding")
        for key in ("camera_base", "camera_mid_ratio", prefix+"_base", prefix+"_mid"):
            v = np.asarray(obj[key])
            if v.shape != (3,) or v.dtype.kind not in "fiu" or not np.all((v > .0001) & (v < 1)):
                raise ValueError(f"invalid {key} in station model")
            vectors.append(v.astype(float))
        coeff = np.asarray(obj["coefficients"])
        if coeff.shape != (9, 3) or coeff.dtype.kind not in "fiu" or not np.all(abs(coeff) < 20):
            raise ValueError("invalid density coefficients")
    except (KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("invalid station model") from exc
    fields = (obj["label"], hashlib.sha256(data).hexdigest(), *vectors, coeff)
    if direct:
        station = TransmissionStation(*fields, TransmissionResponse(power, gain))
    else:
        station = Station(*fields)
    estimate, limited = station.project(station.camera_mid_ratio)
    if limited or np.any(station.target_mid >= station.target_base) or not np.allclose(
            estimate, station.target_mid, atol=1e-7, rtol=0):
        raise ValueError("inconsistent midtone in station model")
    return station


def _project(pixels, base, station, chart, gate, offset):
    result = np.empty(pixels.shape, dtype=np.uint16)
    below = np.zeros(3, dtype=np.int64)
    above = below.copy()
    low_rail, high_rail = below.copy(), below.copy()
    limited = blended = 0
    step = max(1, 131072 // pixels.shape[1])
    for i in range(0, len(pixels), step):
        block = pixels[i:i+step]
        if gate is not None:
            block = gate.correct(block, offset[0], offset[1] + i)
        signals, constrained = station.project(block / base)
        encoded, weight = chart.evaluate(signals)
        below += np.count_nonzero(encoded < 0, axis=(0, 1))
        above += np.count_nonzero(encoded > 1, axis=(0, 1))
        limited += int(constrained.sum())
        blended += int(np.count_nonzero(weight < 1))
        result[i:i+step] = np.rint(MAX_RGB14 * np.clip(encoded, 0, 1)).astype(np.uint16)
        low_rail += np.count_nonzero(result[i:i+step] == 0, axis=(0, 1))
        high_rail += np.count_nonzero(result[i:i+step] == MAX_RGB14, axis=(0, 1))
    return result, {
        "rail_zero_rgb14": low_rail.tolist(), "rail_max_rgb14": high_rail.tolist(),
        "density_limited_pixels": limited, "chart_blend_pixels": blended,
        "below_zero_samples_rgb": below.tolist(), "above_max_samples_rgb": above.tolist(),
    }


def estimate(source, crop, station, chart, args):
    from .film_rim import measure_film_rim
    from .gate import load_gate
    from .unpaired import _base, _meter

    meta = source.metadata
    if (source.space != "camera-native" or meta.get("adapter") != "rawpy-linear"
            or meta.get("camera_model") != "sony ilce-7cr"):
        raise ValueError("density estimation requires a Sony ILCE-7CR camera-native ARW")
    gate = None
    if args.white_gate is not None:
        if args.film_base is not None:
            raise ValueError("choose a film-base patch with coordinates for gate correction")
        gate = load_gate(args.white_gate, args.image, source.pixels.shape[:2])
        if gate.settings.get("decoder levels") != meta.get("decoder_levels"):
            raise ValueError("empty gate and source differ in decoder levels")
    rim = measure_film_rim(source.pixels, args.rim_color)
    if gate is not None and args.base_rect is None and rim is None:
        raise ValueError("no reliable clear-film rim. Supply --base-rect on blank film")
    raw_base, rect, origin = _base(source.pixels, args.film_base, args.base_rect, rim)
    base = raw_base
    transmission = residual = None
    if gate is not None:
        x, y, w, h = rect
        if w*h > 1_000_000:
            raise ValueError("choose a clear gate-corrected patch of at most one megapixel")
        base = np.median(gate.correct(source.pixels[y:y+h, x:x+w], x, y), axis=(0, 1))
        transmission = base / gate.center
        residual = -np.log10(transmission / station.camera_base)
        if np.any(transmission >= 1) or np.max(np.abs(residual)) > .10:
            raise ValueError("empty gate and measured film base disagree with the film/light model")
    direct = isinstance(station, TransmissionStation)
    if direct != isinstance(chart, TransmissionResponse) or (direct and chart != station.response):
        raise ValueError("station and encoding do not agree")
    predicted = chart.evaluate(np.array([station.target_base, station.target_mid]))[0]
    if not np.all((0 < predicted[1]) & (predicted[1] < predicted[0]) & (predicted[0] < 1)):
        raise ValueError("station anchors outside the usable X5 chart response")
    clear, mid = np.rint(predicted * MAX_RGB14).astype(int).tolist()
    area, center_meter = _meter(crop, rim, not args.crop and not args.whole_frame)
    codes, counts = _project(crop, base, station, chart, gate, (args.crop or [0, 0])[:2])
    inferred_light = raw_base / station.camera_base
    return codes, area, {
        "physical_calibration": False, "camera_model": meta["camera_model"],
        "preprocessing_revision": meta["preprocessing_revision"],
        "decoder_black_white": meta.get("decoder_levels"),
        "station": station.label, "station_sha256": station.digest,
        "scanner_profile_sha256": X5_SHA256,
        **({"inferred_transmission": {"power": chart.exponent, "gain": chart.gain,
            "limits": "Experimental effective response. Encoding has no independent validation."}}
           if direct else {}),
        **({"chart_response": "monotone ray interpolation, bounded before RGB14 scaling"}
           if args.monotone_x5 else {}),
        "base_source": origin, "base_xywh": rect, "camera_film_base_rgb": raw_base.tolist(),
        "base_rg_bg": (raw_base[[0, 2]] / raw_base[1]).tolist(),
        "center_meter_fallback": center_meter, "rim_evidence": rim.evidence if rim else None,
        "predicted_base_rgb14": clear, "predicted_mid_rgb14": mid,
        "modeled_base_transmission": station.camera_base.tolist(),
        "implied_gate_rgb_at_patch": inferred_light.tolist() if gate is None else None,
        "implied_gate_out_of_range": bool(np.any(inferred_light >= 1)) if gate is None else None,
        "measured_base_transmission": None if gate is None else transmission.tolist(),
        "observed_minus_model_od": None if gate is None else residual.tolist(),
        "white_gate": None if gate is None else gate.report(),
        "limits": ("Inferred scanner transmission. No verified negative transfer." if direct else
                   "Estimated film, camera and X5 chart response. No verified negative transfer."),
        **counts,
    }


def refine_gray(analysis, anchor, render):
    """Recheck the stock Gray against three separate tone intervals.

    This is a scene heuristic. A dominant subject or colored lighting can
    bias it, so retain the starting Gray and a way to select it explicitly.
    """
    h, w = analysis.shape[:2]
    sample = analysis[::max(1, h//500), ::max(1, w//500)]
    origin = np.asarray(anchor)
    gray = origin.copy()
    report = {"stock_gray_rgb": origin.tolist(), "passes": []}
    for _ in range(3):
        colors = render(sample, gray.tolist()).reshape(-1, 3) / 64
        light = colors.mean(axis=1)
        chroma = colors-light[:, None]
        keep = np.ptp(colors, axis=1) < 64
        medians = []
        for low in (65, 105, 145):
            valid = keep & (light > low) & (light < low+40)
            if int(valid.sum()) < max(32, len(light)//100):
                return origin.tolist(), dict(report, reason="too few candidates across all three tones")
            medians.append(np.median(chroma[valid], axis=0))
        if np.max(np.ptp(medians, axis=0)) > 12:
            return origin.tolist(), dict(report, reason="tone intervals disagree")
        delta = np.median(medians, axis=0)
        move = delta - delta.mean()
        report["passes"].append(move.round(4).tolist())
        nxt = np.rint(gray+move).astype(int)
        if np.any(abs(nxt - origin) > 24) or not np.all((nxt > 0) & (nxt < 255)):
            return origin.tolist(), dict(report, reason="correction exceeds safe preview range")
        if np.array_equal(nxt, gray):
            break
        gray = nxt
    return gray.tolist(), dict(report, reason="consistent across three tones")
