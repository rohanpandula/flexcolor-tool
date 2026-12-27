"""Experimental, non-destructive automatic inversion. Never an exact render."""

from __future__ import annotations

from dataclasses import asdict
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.parsers.expat import ExpatError
import plistlib

import numpy as np

from .auto_input import (
    load_auto_input, load_detector_preview, load_linear_source, read_scanner_tone,
)
from .auto_levels import auto_levels
from .capture_levels import capture_levels, prepare_detector_rows
from .film_detector import detect_film
from .inversion import (
    MAX_RGB14, camera_to_x5_rgb14, estimate_film_base, load_x5_calibration,
    map_rgb14_luts, validate_x5_source,
)
from .transmission_preview import estimate_gray, metering_area, transmission_proxy
from .profiles import image_setting, load_profile
from .scanner_direct import _rgb14_to_gray14
from .selected_graph import selected_curve_graph


def _tone_setup(path, monochrome):
    film = 2 if monochrome else 1
    if path is None:
        identity = {"Points": [{"X": 0, "Y": 0}, {"X": 255, "Y": 255}]}
        return {"FilmType": film, "Gamma": 2.0, "Gray": [128] * 4,
                "Gradations": [identity] * 7}
    try:
        ic = (read_scanner_tone(path) if Path(path).suffix.lower() == ".fff"
              else image_setting(load_profile(path)))
        if type(ic.get("FilmType")) is not int or ic["FilmType"] != film:
            raise ValueError(f"expected a FilmType {film} negative tone profile")
        if ic.get("ApplyHistogram", True) is not True:
            raise ValueError("tone donor must have Histogram enabled to reuse its Gray and Gamma")
        # Import tone fields only. Never feed a profile's stored endpoints
        # into the measurement or silently import sharpening/color settings.
        setup = {k: ic[k] for k in ("FilmType", "Gamma", "Gray", "Gradations")}
        for field in ("ApplyCurves", "EnhancedShadow"):
            if field in ic:
                setup[field] = ic[field]
        return setup
    except (plistlib.InvalidFileException, ExpatError, AttributeError, KeyError,
            TypeError, OverflowError) as exc:
        raise ValueError("expected a FlexColor ImageSetting tone profile") from exc


def _crop(source, rect):
    if rect is None:
        return source
    x, y, w, h = rect
    if (min(x, y) < 0 or min(w, h) < 3
            or x + w > source.shape[1] or y + h > source.shape[0]):
        raise ValueError("crop must be at least 3x3 and inside the full-resolution image")
    return source[y:y + h, x:x + w]


def _load_for_preview(args):
    revision = args.linear_preprocessing_revision
    if args.x5_calibration is None:
        if any(x is not None for x in (args.rig_id, revision, args.film_base, args.base_rect)):
            raise ValueError("rig, preprocessing and film-base options require --x5-calibration")
        original, space = load_auto_input(
            args.image, input_space=args.input_space, monochrome=args.monochrome,
        )
        return _crop(original, args.crop), space, None, original.shape[:2]

    if args.input_space == "scanner-x5-rgb14" or Path(args.image).suffix.lower() == ".fff":
        raise ValueError("scanner input cannot take --x5-calibration")
    if not args.rig_id or not args.rig_id.strip():
        raise ValueError("--x5-calibration requires --rig-id")
    if args.film_base is None and args.base_rect is None:
        raise ValueError("--x5-calibration requires --film-base or --base-rect")
    calibration = load_x5_calibration(args.x5_calibration)
    source = load_linear_source(
        args.image, input_space=args.input_space, preprocessing_revision=revision,
    )
    validate_x5_source(source, calibration, args.rig_id)
    # Read clear film before cropping. The unexposed rim usually lies outside
    # the photograph. Preserve camera precision until conversion to scanner codes.
    base = (np.asarray(args.film_base, dtype=np.float32) if args.film_base is not None
            else estimate_film_base(source.pixels, rect=args.base_rect))
    if args.base_rect is not None:
        x, y, w, h = args.base_rect
        patch = source.pixels[y:y+h, x:x+w]
        if patch.min() <= 0 or patch.max() >= 1:
            raise ValueError("film-base rectangle contains clipped samples")
    if not np.all((base > 0) & (base < 1)):
        raise ValueError("measured camera film base must be unclipped and strictly inside (0, 1)")
    crop = _crop(source.pixels, args.crop)
    pixels = np.empty(crop.shape, dtype=np.uint16)
    for y in range(0, len(crop), 128):
        pixels[y:y + 128] = camera_to_x5_rgb14(crop[y:y + 128], base, calibration)
    return pixels, source.space, {
        "rig_id": calibration.rig_id,
        "camera_model": calibration.camera_model,
        "adapter": calibration.source_adapter,
        "preprocessing_revision": calibration.preprocessing_revision,
        "camera_film_base_rgb": base.tolist(),
        "base_xywh": args.base_rect,
        "x5_clear_base_rgb14": calibration.x5_clear_base_rgb14.tolist(),
    }, source.pixels.shape[:2]


def _tables(setup, levels, *, target=None):
    fields = dict(setup, Shadow=[min(levels.shadow), *levels.shadow],
                  Highlight=[max(levels.highlight), *levels.highlight])
    try:
        return selected_curve_graph(fields, gray_output=None if target is None else (target,) * 3)
    except (AttributeError, IndexError, KeyError, TypeError, OverflowError) as exc:
        raise ValueError("invalid tone profile fields") from exc


def _patch_rgb(patch, tables):
    # A single pixel follows the scanner picker directly. The median for a
    # larger area is our noise-robust extension. Map first, then drop six bits.
    mapped = map_rgb14_luts(patch, tables)
    return (np.median(mapped, axis=(0, 1)).astype(np.int32) >> 6).tolist()


def _balance(args, setup, levels, pixels, analysis, estimate, mid_codes=None, camera_ok=None):
    setup = setup.copy()
    method = "plain"
    if args.tone_profile:
        method = ("saved scanner tone" if Path(args.tone_profile).suffix.lower() == ".fff"
                  else "film setup")
    sample = None
    extra = {}
    if mid_codes is not None:
        baseline = _tables(dict(setup, Gray=[128] * 4), levels)
        rgb = (baseline[np.arange(3), mid_codes] >> 6).tolist()
        if min(rgb) == 0 or max(rgb) == 255:
            raise ValueError("film midtone reference clips at the measured levels. "
                             "Use --neutral-rect, --gray-rgb or --keep-midtones instead")
        method = "film midtone XYZ estimate"
        if args.density_x5 and not args.stock_midtones:
            from .density import refine_gray

            def preview(sample, gray):
                tables = _tables(dict(setup, Gray=[128, *gray]), levels)
                return map_rgb14_luts(sample, tables)

            chosen, info = refine_gray(analysis, rgb, preview)
            extra["scene_balance"] = info
            if chosen != rgb:
                method = "stock midpoint with scene estimate"
                rgb = chosen
        setup["Gray"] = [128, *rgb]
    elif args.neutral_rect or args.gray_rgb:
        if args.monochrome:
            raise ValueError("RGB balance requires a color negative")
        if args.neutral_rect:
            x, y, w, h = args.neutral_rect
            if args.crop:
                x -= args.crop[0]
                y -= args.crop[1]
            if (min(x, y) < 0 or min(w, h) < 1
                    or x + w > pixels.shape[1] or y + h > pixels.shape[0]):
                raise ValueError("neutral rectangle must be inside the selected image crop")
            patch = pixels[y:y+h, x:x+w]
            # Start with Gray reset, retaining the other tone settings. Sampling
            # an already corrected patch would compound a setup's Gray balance.
            baseline = _tables(dict(setup, Gray=[128] * 4), levels)
            # Keep whole RGB samples together. Even the median of a black
            # pixel and a white pixel would otherwise look like useful gray.
            mapped = map_rgb14_luts(patch, baseline) >> 6
            usable = ((mapped > 0) & (mapped < 255)).all(axis=2)
            if camera_ok is not None:
                usable &= camera_ok & ((patch > 0) & (patch < MAX_RGB14)).all(axis=2)
            if not usable.any():
                raise ValueError("neutral sample is clipped, choose a midtone")
            patch = patch[usable][None]
            rgb = _patch_rgb(patch, baseline)
            method = "neutral patch"
            sample = {
                "xywh": args.neutral_rect, "gray_reset_rgb8": rgb,
                "usable_pixels": int(usable.sum()), "excluded_pixels": int((~usable).sum()),
            }
        else:
            rgb = args.gray_rgb
            if min(rgb) < 1 or max(rgb) > 255:
                raise ValueError("--gray-rgb values must be between 1 and 255")
            method = "explicit RGB"
        setup["Gray"] = [128, *rgb]
    tables = _tables(setup, levels)
    if sample is not None:
        sample["after_rgb8"] = _patch_rgb(patch, tables)
    if estimate and not args.monochrome and not args.keep_midtones and method == "plain":
        estimated = estimate_gray(analysis, tables)
        if estimated is not None:
            method = "camera estimate"
            setup["Gray"] = estimated
            tables = _tables(setup, levels)
    rgb = setup["Gray"][1:]
    return tables, {
        "gray_source": method, "gray_rgb": rgb, "gray_target": sum(rgb) // 3,
        "midtone_estimated": method == "camera estimate" or mid_codes is not None,
        **extra,
        "neutral_patch": sample,
    }


def _render(pixels, tables, monochrome):
    shape = pixels.shape[:2] if monochrome else pixels.shape
    output = np.empty(shape, dtype=np.uint8)
    for y in range(0, len(pixels), 128):
        mapped = map_rgb14_luts(pixels[y:y + 128], tables)
        if monochrome:
            mapped = _rgb14_to_gray14(mapped)
        output[y:y + 128] = mapped >> 6
    return output


def _save_new(path, pixels):
    """Finish encoding before publishing, never replace a file or follow a link."""
    from PIL import Image

    fmt = "PNG" if path.suffix.lower() == ".png" else "TIFF"
    with NamedTemporaryFile(dir=path.parent, suffix=path.suffix) as tmp:
        Image.fromarray(pixels).save(tmp, format=fmt)
        tmp.flush()
        try:
            os.link(tmp.name, path)
        except FileExistsError as exc:
            raise ValueError(f"output already exists, choose another filename ({path})") from exc


def _simulate_detector(analysis):
    # Inverting a gamma of 2 is a hypothesis for pre-scan input. The
    # recovered detector operates on an earlier stage than the saved FFF.
    undo_gamma = (np.arange(MAX_RGB14 + 1, dtype=np.uint32)**2 // MAX_RGB14).astype(np.uint16)
    return detect_film(prepare_detector_rows(undo_gamma[analysis]))


def detect_preview(path):
    """Return a diagnostic only. No file, film setup or renderer is selected."""
    preview = load_detector_preview(path)
    d = _simulate_detector(preview)
    label = {0: "positive", 1: "color negative", None: "undetermined"}[d.film_type]
    print(json.dumps({
        "estimate": label, "exact": False,
        "input": "reduced scanner RGB16 with estimated gamma 2 removal",
        "limitations": "Color only. Black-and-white negatives can be labeled positive.",
        "preview_wh": [preview.shape[1], preview.shape[0]],
        "detector": asdict(d),
    }, indent=2))


def _chart_midpoint(args, linear, station, controls):
    """Borrow just one output value, computed on the same full-resolution frame."""
    from .density import Station, estimate, read_station
    from .monotone_x5 import load_response

    guide = read_station(args.chart_midtones)
    if (not isinstance(guide, Station)
            or not np.array_equal(guide.camera_base, station.camera_base)
            or not np.array_equal(guide.camera_mid_ratio, station.camera_mid_ratio)):
        raise ValueError("--chart-midtones requires an XYZ station with matching camera and film anchors")
    chart = load_response(args.density_x5[1])
    codes, area, meta = estimate(linear, _crop(linear.pixels, args.crop), guide, chart, args)
    analysis = _crop(codes, area)
    levels = auto_levels(analysis, method=args.method, **controls)
    _, balance = _balance(args, _tone_setup(None, False), levels, codes, analysis, True,
                          meta["predicted_mid_rgb14"])
    return {"method": "monotone chart on the same frame", "station_sha256": guide.digest,
            "gray_rgb": balance["gray_rgb"], "gray_target": balance["gray_target"],
            "meter_xywh_in_crop": list(area), "base_xywh": meta["base_xywh"]}


def run_auto_negative(args):
    """Analyze the chosen area and optionally save one cropped positive preview."""
    output = Path(args.out) if args.out else None
    if output is not None:
        if output.suffix.lower() not in (".png", ".tif", ".tiff"):
            raise ValueError("preview output must be a new .png, .tif or .tiff")
        if os.path.lexists(output):
            raise ValueError(f"output already exists, choose another filename ({output})")
    from .unpaired import estimate_x5, unpaired_profiles
    controls = dict(
        auto_shadow=args.auto_shadow, auto_highlight=args.auto_highlight,
        remove_cast_shadow=not args.keep_shadow_cast,
        remove_cast_highlight=not args.keep_highlight_cast,
    )
    profiles = unpaired_profiles(args)
    guide = None
    mid_codes = None
    camera_ok = None
    if profiles is not None:
        if args.density_x5 is not None:
            from .density import estimate as projector
            from .input_adapters import load_raw_linear
            linear = load_raw_linear(args.image, fixed_scale=True)
            if args.chart_midtones is not None:
                guide = _chart_midpoint(args, linear, profiles[0], controls)
        else:
            projector = estimate_x5
            linear = load_linear_source(args.image)
        source, original_hw = linear.space, linear.pixels.shape[:2]
        if args.neutral_rect:
            # The color matrix can hide clipping in a single sensor channel.
            x, y, w, h = args.neutral_rect
            raw_patch = linear.pixels[y:y+h, x:x+w]
            camera_ok = ((raw_patch > 0) & (raw_patch < 1)).all(axis=2)
            del raw_patch
        pixels, area, calibration = projector(
            linear, _crop(linear.pixels, args.crop), *profiles, args,
        )
        del linear
        mid_codes = calibration["predicted_mid_rgb14"]
        if args.density_x5 and (args.keep_midtones or args.gray_rgb or args.neutral_rect
                                or args.tone_profile):
            mid_codes = None
        transmission = False
    else:
        pixels, source, calibration, original_hw = _load_for_preview(args)
        transmission = calibration is None and source in ("linear-rgb", "camera-native")
        area = (0, 0, pixels.shape[1], pixels.shape[0])
    if (args.whole_frame or args.keep_midtones) and not transmission and profiles is None:
        raise ValueError("--whole-frame and --keep-midtones apply to uncalibrated input only")
    if args.keep_midtones and (args.tone_profile or args.monochrome):
        raise ValueError("--keep-midtones applies only to plain color transmission previews")
    if args.method == "capture" and transmission:
        raise ValueError("capture simulation requires scanner codes")
    if args.method == "capture" and any(
        not 0 <= value <= 100 for value in (args.auto_shadow, args.auto_highlight)
    ):
        raise ValueError("capture uses only nonnegative adjustments up to 100")
    # Unknown camera responses do not have the channel relationships assumed
    # by the scanner color curves. Use the same negative transfer on each
    # RGB channel unless a specific stock's tone settings are requested.
    shared = transmission and not args.tone_profile
    setup = _tone_setup(args.tone_profile, args.monochrome or shared)
    base = None
    if transmission:
        if not args.crop and not args.whole_frame:
            area = metering_area(pixels)
        pixels, base = transmission_proxy(pixels, area, shared=shared or args.monochrome)
    analysis = _crop(pixels, area)
    if args.use_fff_preview:
        if source != "scanner-fff":
            raise ValueError("--use-fff-preview requires a direct scanner FFF")
        reduced, _ = load_auto_input(
            args.image, analysis_preview=True, monochrome=args.monochrome,
        )
        rect = None
        if args.crop:
            x, y, w, h = args.crop
            fh, fw = original_hw
            ph, pw = reduced.shape[:2]
            rect = x * pw // fw, y * ph // fh, w * pw // fw, h * ph // fh
            if min(rect[2:]) < 3:
                raise ValueError("crop too small in the scanner preview, use full resolution")
        analysis = _crop(reduced, rect)
    detector = None
    if args.method == "capture":
        # Estimated input to the pre-scan detector, never used as proof of
        # film class or to override the explicitly requested negative mode.
        detector = _simulate_detector(analysis)
        levels = capture_levels(detector, negative=True, **controls)
    else:
        levels = auto_levels(analysis, method=args.method,
                             enhanced_shadow=setup.get("EnhancedShadow", False), **controls)
    tables, balance = _balance(
        args, setup, levels, pixels, analysis, shared or profiles is not None, mid_codes, camera_ok,
    )
    if guide is not None:
        if (guide["meter_xywh_in_crop"] != list(area)
                or guide["base_xywh"] != calibration["base_xywh"]):
            raise ValueError("chart and transmission measurements disagree on frame geometry")
        target = guide["gray_target"]
        tables = _tables(dict(setup, Gray=[128, *balance["gray_rgb"]]), levels, target=target)
        balance.update(chart_midtones=guide, unlinked_gray_target=balance["gray_target"],
                       gray_target=target)
    if (calibration and "inferred_transmission" in calibration
            and balance["gray_source"] == "film midtone XYZ estimate"):
        balance["gray_source"] = "film midtone transmission estimate"
    mapping = "direct scanner codes"
    if transmission:
        mapping = "uncalibrated transmission estimate"
    elif args.density_x5 is not None and "inferred_transmission" in calibration:
        mapping = "inferred X5 spectral transmission with experimental encoding"
    elif args.density_x5 is not None:
        mapping = "relative optical density and X5 chart estimate"
    elif profiles is not None:
        mapping = "unpaired DCP and X5 chart estimate"
    elif calibration:
        mapping = "fitted camera to scanner density model"
    report = {
        "status": "analyzed" if output is None else "preview written",
        "exact": False, "source": source,
        "film": "black and white" if args.monochrome else "color negative",
        "crop_xywh": args.crop or [0, 0, pixels.shape[1], pixels.shape[0]],
        "level_source": "FFF reduced RGB16" if args.use_fff_preview else "full resolution",
        "meter_xywh_in_crop": list(area),
        "analysis_wh": [analysis.shape[1], analysis.shape[0]],
        "method": args.method, "auto_shadow": args.auto_shadow,
        "auto_highlight": args.auto_highlight,
        "remove_cast_shadow": not args.keep_shadow_cast,
        "remove_cast_highlight": not args.keep_highlight_cast,
        "shadow_rgb14": levels.shadow, "highlight_rgb14": levels.highlight,
        "capture_detector_estimate": asdict(detector) if detector else None,
        "shared_negative_transfer": bool(shared or args.monochrome),
        **balance, "rotation_clockwise": args.rotate,
        "tone_profile": args.tone_profile or "plain", "gamma": setup["Gamma"],
        "enhanced_shadow": setup.get("EnhancedShadow", False),
        "mapping": mapping, "calibration": calibration,
        "estimated_clear_rgb": base, "output": str(output) if output else None,
    }
    if output is not None:
        preview = _render(pixels, tables, args.monochrome)
        _save_new(output, np.rot90(preview, -(args.rotate // 90)))
    print(json.dumps(report, indent=2))
