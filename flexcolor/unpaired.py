"""Unpaired a7CR estimate through two independent color profiles.

The X5 profile's device codes describe a profiling chart. Treating them
as the scanner's pre-inversion RGB14 is a hypothesis, never an exact mode.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import struct

import numpy as np

from .film_rim import measure_film_rim
from .inversion import MAX_RGB14, estimate_film_base
from .transmission_preview import metering_area
from .x5_chart import X5_SHA256, load_chart


SONY_DCP_SHA256 = "6f8d9e51c027e2a6bb3c2efc0bb56452d54ff214b84a497eb29ed7e9b901a3fa"
# The red median in the independently measured Superia clear-film area.
# One scalar fixes exposure only. Green and blue are predicted from the DCP.
REFERENCE_RED = 10640


def read_sony_matrix(path, kelvin):
    """Interpolate the two D50 forward matrices in the measured DCP build."""
    if not 2856 <= kelvin <= 6504:
        raise ValueError("--light-k must be between the profile anchors 2856 and 6504")
    with Path(path).open("rb") as handle:
        data = handle.read(120698 + 1)
    if hashlib.sha256(data).hexdigest() != SONY_DCP_SHA256:
        raise ValueError("expected the Sony ILCE-7CR Adobe Standard DCP (SHA-256 mismatch)")
    # The pinned standalone DCP is an IIRC directory, without image strips.
    offset, = struct.unpack_from("<I", data, 4)
    count, = struct.unpack_from("<H", data, offset)
    entries = {tag: (kind, n, value) for tag, kind, n, value in
               struct.iter_unpack("<HHII", data[offset+2:offset+2+12*count])}
    if entries[50778] != (3, 1, 17) or entries[50779] != (3, 1, 21):
        raise ValueError("expected A and D65 camera illuminants")

    def forward(tag):
        kind, n, start = entries[tag]
        if (kind, n) != (10, 9):
            raise ValueError("expected a 3 by 3 DCP ForwardMatrix")
        values = np.frombuffer(data, dtype="<i4", count=18, offset=start).reshape(9, 2)
        return (values[:, 0] / values[:, 1]).reshape(3, 3)

    weight = (1/kelvin - 1/6504) / (1/2856 - 1/6504)
    matrix = weight * forward(50964) + (1 - weight) * forward(50965)
    # XYZ here is relative to each D50 white component, as in x5_chart.
    return matrix / matrix.sum(axis=1, keepdims=True)


def _film_reference(xyz, label):
    xyz = np.asarray(xyz, dtype=np.float64)
    if xyz.shape != (3,) or not np.all((0 < xyz) & (xyz <= 1)):
        raise ValueError(f"{label} requires three relative XYZ values in (0, 1]")
    return xyz


def _base(source, film_base, rect, rim):
    if film_base is not None:
        origin = "provided RGB"
        values = np.asarray(film_base, dtype=np.float64)
    else:
        origin = "provided rectangle" if rect is not None else "automatic film rim"
        if rect is None:
            if rim is None:
                raise ValueError(
                    "no reliable clear-film rim. Supply --base-rect on blank film "
                    "or --film-base with measured linear RGB for this exposure"
                )
            rect = rim.patch
        values = estimate_film_base(source, rect=rect)
        x, y, w, h = rect
        patch = source[y:y+h, x:x+w]
        if patch.min() <= 0 or patch.max() >= 1:
            raise ValueError("film-base rectangle contains clipped samples")
    if values.shape != (3,) or not np.all((0 < values) & (values < 1)):
        raise ValueError("expected three unclipped linear camera base values in (0, 1)")
    return values, rect, origin


def _codes(linear, gamma):
    return np.rint(MAX_RGB14 * np.clip(linear, 0, 1)**(1 / gamma)).astype(np.uint16)


def _project(pixels, matrix, chart, reference=None, powers=None):
    """Keep the full linear input through the fit and bound temporary arrays."""
    result = np.empty(pixels.shape, dtype=np.uint16)
    below = np.zeros(3, dtype=np.int64)
    above = below.copy()
    step = max(1, 262144 // pixels.shape[1])
    for y in range(0, len(pixels), step):
        xyz = np.einsum("...j,ij->...i", pixels[y:y+step], matrix)
        if powers is not None:
            xyz = reference * (xyz / reference) ** powers
        linear = chart.linear(xyz)
        below += np.count_nonzero(linear < 0, axis=(0, 1))
        above += np.count_nonzero(linear > 1, axis=(0, 1))
        result[y:y+step] = _codes(linear, chart.gamma)
    return result, below.tolist(), above.tolist()


def _meter(crop, rim, auto_area):
    area = (0, 0, crop.shape[1], crop.shape[0])
    center_meter = False
    if auto_area:
        measured = metering_area(crop)
        if measured == area:
            # A missed side may be opaque holder, transparent film or part
            # of the photograph. Keep the outer tenth out of the statistics
            # unless the caller selects a crop or explicitly meters it all.
            _, _, width, height = area
            dx, dy = width // 10, height // 10
            area = dx, dy, width - 2*dx, height - 2*dy
            center_meter = True
        else:
            area = measured
        if rim is not None:
            # The older meter needs three sides. Independently confirmed
            # film strips are enough to exclude those particular edges.
            x, y, w, h = area
            left, top, right, bottom = rim.bounds
            x0, y0 = max(left, x), max(top, y)
            area = x0, y0, min(right, x+w) - x0, min(bottom, y+h) - y0
    return area, center_meter


def estimate_x5(source, crop, forward, chart, args):
    """Estimate one frame, never construct or publish a measured rig file."""
    metadata = source.metadata
    if (source.space != "camera-native" or metadata.get("adapter") != "rawpy-linear"
            or metadata.get("camera_model") != "sony ilce-7cr"):
        raise ValueError("unpaired X5 requires a Sony ILCE-7CR camera-native ARW")
    gains = np.array(metadata.get("as_shot_gains_rgb"), dtype=np.float64, copy=True)
    if gains.shape != (3,) or not np.all(np.isfinite(gains) & (gains > 0)):
        raise ValueError("missing or invalid as-shot Sony white balance")
    gains /= gains[1]
    auto_area = not args.crop and not args.whole_frame
    rim = None
    if auto_area or (args.film_base is None and args.base_rect is None):
        rim = measure_film_rim(source.pixels, args.rim_color)
    base, rect, origin = _base(source.pixels, args.film_base, args.base_rect, rim)
    matrix = forward * gains
    before = matrix @ base
    mid_codes = powers = target = None
    if args.film_base_xyz is None:
        # The camera exposure does not determine scanner exposure. Fix one
        # scale after color conversion, using the chart's homogeneity.
        red = chart.linear(before)[0]
        if red <= 0:
            raise ValueError("no usable red response at clear film")
        matrix *= (REFERENCE_RED / MAX_RGB14)**chart.gamma[0] / red
        reference = "red anchored at 10640 from a separate Superia scan"
    else:
        target = _film_reference(args.film_base_xyz, "--film-base-xyz")
        matrix *= (target / before)[:, None]
        reference = "provided D50-relative film-base XYZ"
        if args.film_mid_xyz is not None:
            mid = _film_reference(args.film_mid_xyz, "--film-mid-xyz")
            if np.any(mid >= target):
                raise ValueError("film midtone must be darker than clear film on all axes")
            response = chart.linear(mid)
            if not np.all((response > 0) & (response < chart.linear(target))):
                raise ValueError("film midtone falls outside the usable chart response")
            mid_codes = _codes(response, chart.gamma).tolist()
            if args.film_mid_ratio is not None:
                ratio = np.asarray(args.film_mid_ratio, dtype=float)
                if ratio.shape != (3,) or not np.all((ratio > 0) & (ratio < 1)):
                    raise ValueError("--film-mid-ratio requires three channel ratios in (0, 1)")
                # Match two points per axis in optical density. Black stays
                # black and clear film stays fixed. This is a stock assumption.
                estimated = matrix @ (base * ratio)
                powers = np.log(mid / target) / np.log(estimated / target)
                if not np.all((powers >= 0.5) & (powers <= 2)):
                    raise ValueError("inconsistent film references require extreme density scaling")
    clear = chart.linear(matrix @ base)
    if not np.all((clear > 0) & (clear < 1)):
        raise ValueError("profile estimate clips clear film. Check the base and white balance")
    area, center_meter = _meter(crop, rim, auto_area)
    codes, below, above = _project(crop, matrix, chart, target, powers)
    return codes, area, {
        "physical_calibration": False, "camera_model": metadata["camera_model"],
        "preprocessing_revision": metadata["preprocessing_revision"],
        "camera_profile_sha256": SONY_DCP_SHA256, "scanner_profile_sha256": X5_SHA256,
        "as_shot_gains_rgb": gains.tolist(), "assumed_light_k": args.light_k or 5500,
        "base_source": origin, "base_xywh": rect, "camera_film_base_rgb": base.tolist(),
        "base_rg_bg": (base[[0, 2]] / base[1]).tolist(),
        "center_meter_fallback": center_meter,
        "rim_evidence": rim.evidence if rim is not None else None,
        "reference_rg_bg": args.rim_color,
        "exposure_reference": reference, "base_xyz_relative": (matrix @ base).tolist(),
        "predicted_base_rgb14": _codes(clear, chart.gamma).tolist(),
        "mid_xyz_relative": args.film_mid_xyz, "predicted_mid_rgb14": mid_codes,
        "camera_mid_over_base": args.film_mid_ratio,
        "density_scale_xyz": None if powers is None else powers.tolist(),
        "below_zero_samples_rgb": below, "above_max_samples_rgb": above,
        "limits": "Camera profile and X5 chart estimate only. No matched scan or negative calibration.",
    }


def unpaired_profiles(args):
    if args.chart_midtones is not None and (args.density_x5 is None or args.tone_profile):
        raise ValueError("--chart-midtones requires a transmission station and plain tone")
    if args.monotone_x5 and args.density_x5 is None:
        raise ValueError("--monotone-x5 requires --density-x5")
    if args.stock_midtones and (args.density_x5 is None or args.tone_profile):
        raise ValueError("--stock-midtones requires --density-x5 without a tone donor")
    if args.white_gate == "":
        raise ValueError("--white-gate requires an empty holder ARW path")
    if args.white_gate is not None and args.density_x5 is None:
        raise ValueError("--white-gate requires --density-x5")
    if args.unpaired_x5 is None and args.density_x5 is None:
        if any(v is not None for v in (args.film_mid_xyz, args.film_base_xyz,
                                       args.film_mid_ratio, args.light_k, args.rim_color)):
            raise ValueError("film references and --light-k require --unpaired-x5")
        return None
    if args.rim_color is not None and (args.film_base is not None or args.base_rect is not None):
        raise ValueError("--rim-color cannot be combined with a manual base")
    if any(v is not None for v in (args.rig_id, args.x5_calibration,
                                    args.linear_preprocessing_revision)):
        raise ValueError("unpaired estimates cannot be combined with measured rig options")
    if (Path(args.image).suffix.lower() != ".arw" or args.input_space is not None
            or args.monochrome or args.use_fff_preview or args.method == "capture"):
        raise ValueError("unpaired estimation requires a single color ARW with spatial or histogram levels")
    if args.density_x5 is not None:
        from .density import TransmissionStation, read_station
        if any(v is not None for v in (args.film_base_xyz, args.film_mid_xyz,
                                       args.film_mid_ratio, args.light_k)):
            raise ValueError("--density-x5 uses its own film references and lamp")
        if args.white_gate and args.film_base is not None:
            raise ValueError("--white-gate requires a film-base patch with coordinates")
        model, icc = args.density_x5
        station = read_station(model)
        if args.chart_midtones is not None and not isinstance(station, TransmissionStation):
            raise ValueError("--chart-midtones requires a transmission station")
        if isinstance(station, TransmissionStation):
            if args.monotone_x5:
                raise ValueError("--monotone-x5 requires an XYZ station")
            from .x5_chart import _tags
            _tags(icc)  # verify the profile used to derive the supplied response
            return station, station.response
        if args.monotone_x5:
            from .monotone_x5 import load_response
        else:
            from .x5_response import load_response
        return station, load_response(icc)
    if args.film_mid_xyz is not None and args.film_base_xyz is None:
        raise ValueError("--film-mid-xyz requires --film-base-xyz from the same reference")
    if args.film_mid_ratio is not None and args.film_mid_xyz is None:
        raise ValueError("--film-mid-ratio requires --film-mid-xyz for the same reference")
    dcp, icc = args.unpaired_x5
    return read_sony_matrix(dcp, 5500 if args.light_k is None else args.light_k), load_chart(icc)
