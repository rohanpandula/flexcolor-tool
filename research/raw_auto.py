"""Measure camera exposure before the standard FlexColor negative Auto path.

Estimate a linear scanner field, then use its square-root RGB14 codes without
fitting any print settings. Use only a verified same-roll index or recorded
Dock flat exposures. Never infer illumination from the brightest scene pixel.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np

from flexcolor.auto_negative import _crop, _render, _save_new, _tables, _tone_setup
from flexcolor.x5_chart import X5_SHA256
from research.auto_presets import read_controls
from research.film_meter import correct, discover
from research.rgb_capture import capture
from research.rgb_film import station
from research.rgb_preview import geometry, save_codes, scanner_measurement

TOP = 16383
LUMA = np.array([.2126, .7152, .0722])


def dock_record(paths):
    """Bind the three shots to the actual capture session, timings and active flat."""
    paths = [Path(p).expanduser().resolve(strict=True) for p in paths]
    folder = paths[0].parent
    cache = folder/"dock-cache"
    red = [p.name for p in paths if p.name.endswith("__seqR.ARW")]
    if (len(paths) != 3 or len(red) != 1 or len(set(paths)) != 3
            or any(p.parent != folder for p in paths) or cache.is_symlink()):
        raise ValueError("expected three distinct shots from one Sony Dock capture")
    key = red[0]
    try:
        roll = json.loads((cache/"roll.json").read_text())
        record = json.loads((cache/"dock-capture-light.json").read_text())[key]
        active = json.loads((cache/"dock-capture-ref.json").read_text())
        ref = record["reference_at_capture"]
        names = [Path(p).name for p in ref["flat_raw"]]
        recorded = roll["light"]["applied_us"][key]
        scan = np.asarray(record["applied_us"], float)
        flat = np.asarray(ref["flat_us"], float)
        if (set(roll["seq_triples"][key]) != {p.name for p in paths}
                or not active["session_id"] or active["session_id"] != record["session_id"]
                or names != [Path(p).name for p in active["flat_raw"]]
                or ref["flat_us"] != active["flat_us"] or ref["scan_us"] != active["scan_us"]
                or active["flat_camera"]["model"] != "ILCE-7CR"
                or roll["film_stock"] != "kodak-ultramax-400"
                or scan.shape != (3,) or flat.shape != (3,)
                or not np.all(np.isfinite([scan, flat]) & (np.array([scan, flat]) > 0))
                or scan.tolist() != [recorded[k] for k in "rgb"]):
            raise ValueError("inconsistent Dock capture, film, light or active reference")
    except (KeyError, AttributeError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("missing or invalid Dock light record") from exc
    return [folder/"flatfield"/name for name in names], scan/flat


def reference(paths, camera, flat, roll_index=None):
    if roll_index is not None:
        from research.roll_reference import reference as roll_reference

        base, info = roll_reference(*roll_index, camera, flat)
        return "roll", base, info
    if camera != "sony ilce-7cr" or not flat:
        raise ValueError("need a matching Sony Dock reference or an indexed roll with measured edges")
    from research.air_reference import measure

    files, ratios = dock_record(paths)
    air, info = measure(files, ratios)
    return "air", air, info


def field(stack, *, stock, calibration, crop=None, saturated=None, gains=None,
          registration=None, white_line=False):
    """Return pre-offset scanner counts, with no adjustments to scene tones."""
    data = json.loads(Path(__file__).with_name("kodak_station.json").read_text())
    if (data["scanner_profile_sha256"] != X5_SHA256 or data["offset"] != 35
            or not data["candidate_sha256"] or stock not in data["stocks"]):
        raise ValueError("unknown scanner trial or film")
    model = station(data["stocks"][stock])
    kind, levels, report = calibration
    levels = np.asarray(levels, float)
    if (kind not in ("roll", "air") or levels.shape != (3,)
            or not np.all(np.isfinite(levels) & (levels > 0))):
        raise ValueError("invalid camera reference")
    if kind == "air":
        if gains is None or stock != "ultramax":
            raise ValueError("Dock exposure needs its original gain maps and stock setting")
        # Relate absolute transmission to the nominal stock used to train the
        # OD polynomial. Keep any actual mask difference in the observation.
        nominal = levels * model.camera_base
    else:
        if report["flat"] != (gains is not None):
            raise ValueError("roll and frame used different flat fields")
        nominal = levels
    if gains is not None and registration is None:
        raise ValueError("missing flat-field registration")
    base, area = geometry(stack, None, crop, saturated, measured_base=nominal)
    area.update(base_source=("air multiplied by nominal mask, no edge measurement" if kind == "air"
                             else "other frames on the same roll"),
                calibration=report, flat_field_applied=gains is not None)
    corrected = correct(stack, gains, registration) if gains is not None else stack
    region = _crop(corrected, area["output_xywh"])
    gain = (np.array(data["base_rgb14"])**2/TOP-35)/np.array(data["base_signal"])
    if white_line:
        gain = np.full(3, 17406.)
    signal = np.empty(region.shape, dtype=np.float64)
    count = 0
    for start in range(0, len(signal), 32):
        rows = slice(start, start+32)
        projected, limited = model.project(region[rows]/base)
        signal[rows] = projected*gain
        count += int(limited.sum())
    info = dict(exact=False, physical_x5_calibration=False, camera_reference=kind,
                scanner="KLI-8023 trial with " + ("equal integration white line" if white_line else "949 anchor"),
                film_assumption=model.label, linear_gain=gain.tolist(), linear_offset_assumed=35,
                assumed_effective_nm=data["effective_centers_nm_assumed"], power=2.,
                aligned_wh=list(stack.shape[1::-1]), geometry=area, density_limited_pixels=count)
    if saturated is not None:
        info["output_near_saturation"] = int(_crop(saturated, area["output_xywh"]).sum())
    return signal, info


def encode(signal):
    codes = np.empty(signal.shape, dtype=np.uint16)
    for i in range(0, len(codes), 64):
        block = signal[i:i+64]
        if not np.isfinite(block).all() or np.any(block < 0):
            raise ValueError("invalid scanner signal")
        codes[i:i+64] = np.rint(np.sqrt(TOP*np.minimum(TOP, block+35))).astype(np.uint16)
    return codes


def standard(profile):
    """Require the identity gradations and original standard Auto settings."""
    setup = _tone_setup(profile, False)
    controls = read_controls(profile)
    if (setup["Gamma"] != 2 or setup["Gray"] != [128, 94, 92, 90]
            or setup.get("EnhancedShadow", False) or not setup.get("ApplyCurves", True)
            or len(setup["Gradations"]) != 7
            or any([(p["X"], p["Y"]) for p in c["Points"]] != [(0, 0), (255, 255)]
                   for c in setup["Gradations"])
            or controls != dict(auto_shadow=0, auto_highlight=0, remove_cast_shadow=True, remove_cast_highlight=True)):
        raise ValueError("use the unchanged Negative RGB standard setup")
    return setup, controls


def auto(codes, area, profile, *, render=False, bound_signal=None):
    from dataclasses import asdict

    setup, controls = standard(profile)
    x, y, w, h = area["meter_xywh"]
    ox, oy, ow, oh = area["output_xywh"]
    if codes.shape != (oh, ow, 3) or codes.dtype != np.uint16 or codes.max() > TOP:
        raise ValueError("expected aligned RGB14 scanner estimate")
    meter = x-ox, y-oy, w, h
    sampling = np.s_[::max(1, h//400), ::max(1, w//400)]
    sample = _crop(codes, meter)[sampling]
    measured, simulation = scanner_measurement(codes, meter, controls)
    tables = _tables(setup, measured)
    stats = dict(scanner_auto=simulation, endpoints=asdict(measured), gray=setup["Gray"],
                 gamma=setup["Gamma"], custom_curves=False, stored_levels_used=False,
                 median_y_preview=round(float(np.median(_render(sample, tables, False) @ LUMA)), 3))
    if bound_signal is not None:
        from research.exposure_envelope import ceiling, GAIN, MAX_OFFSET

        if bound_signal.shape != codes.shape or not np.array_equal(encode(bound_signal), codes):
            raise ValueError("inconsistent linear field")
        upper = ceiling(bound_signal, simulation["reduction"], simulation["preview_meter_xywh"],
                        _crop(bound_signal, meter)[sampling])
        stats["sensitivity"] = dict(gain_range=list(GAIN), pedestal_range=[0, MAX_OFFSET],
                                    median_y_upper=round(float(np.median(upper @ LUMA)), 5))
    return _render(codes, tables, False) if render else None, stats


def main(argv=None, *, roll_index=None, profile=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("raw", nargs=3, type=Path)
    p.add_argument("--standard", type=Path, default=profile, help="installed Negative RGB standard XML")
    p.add_argument("--white-line", action="store_true", help="test 17406 white at equal integration")
    p.add_argument("--bounds", action="store_true", help="include exposure-only brightness upper bound")
    p.add_argument("--crop", nargs=4, type=int, metavar=("X", "Y", "W", "H"))
    p.add_argument("--rotate", type=int, choices=(0, 90, 180, 270), default=0)
    destination = p.add_mutually_exclusive_group()
    destination.add_argument("--codes-out", type=Path, help="save unshifted RGB14 estimate before Auto")
    destination.add_argument("-o", "--out", type=Path, help="save standard Auto RGB8 preview")
    a = p.parse_args(argv)
    if a.codes_out and (a.rotate or a.bounds):
        p.error("rotation and brightness bounds require a positive preview")
    if not a.codes_out and not a.standard:
        p.error("choose the original Negative RGB standard XML with --standard")
    path = a.codes_out or a.out
    if path and (os.path.lexists(path) or path.suffix.lower() not in
                 ((".tif", ".tiff") if a.codes_out else (".png", ".tif", ".tiff"))):
        p.error("choose a new output filename with a supported extension")
    try:
        if not a.codes_out:
            standard(a.standard)
        stack, capture_info, mask = capture(a.raw)
        camera = capture_info["camera"]
        maps = discover(a.raw, camera)
        calibration = reference(a.raw, camera, maps is not None, roll_index)
        signal, info = field(stack, stock="ultramax" if camera == "sony ilce-7cr" else "pro-image",
                             calibration=calibration, crop=a.crop, saturated=mask, gains=maps,
                             registration=capture_info["registration"], white_line=a.white_line)
        del stack
        codes = encode(signal)
        info.update(capture=capture_info, rotate=a.rotate, saved=path is not None,
                    rail_max_rgb14=np.count_nonzero(codes == TOP, axis=(0, 1)).tolist())
        if a.codes_out:
            save_codes(a.codes_out, codes, info)
            info["tone_processing"] = "skipped before Auto"
        else:
            out, stats = auto(codes, info["geometry"], a.standard, render=bool(a.out),
                              bound_signal=signal if a.bounds else None)
            info.update(stats)
            if a.out:
                _save_new(a.out, np.rot90(out, -a.rotate//90))
        print(json.dumps(info, indent=2, allow_nan=False))
    except (ValueError, OSError, ImportError, RuntimeError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
