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

from .auto_input import load_auto_input, load_detector_preview
from .auto_levels import auto_levels
from .capture_levels import capture_levels, prepare_detector_rows
from .film_detector import detect_film
from .inversion import MAX_RGB14, map_rgb14_luts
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
        ic = image_setting(load_profile(path))
        if type(ic.get("FilmType")) is not int or ic["FilmType"] != film:
            raise ValueError(f"expected a FilmType {film} negative tone profile")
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


def _tables(setup, levels):
    fields = dict(setup, Shadow=[min(levels.shadow), *levels.shadow],
                  Highlight=[max(levels.highlight), *levels.highlight])
    try:
        return selected_curve_graph(fields)
    except (AttributeError, IndexError, KeyError, TypeError, OverflowError) as exc:
        raise ValueError("invalid tone profile fields") from exc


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


def run_auto_negative(args):
    """Analyze the chosen area and optionally save one cropped positive preview."""
    output = Path(args.out) if args.out else None
    if output is not None:
        if output.suffix.lower() not in (".png", ".tif", ".tiff"):
            raise ValueError("preview output must be a new .png, .tif or .tiff")
        if os.path.lexists(output):
            raise ValueError(f"output already exists, choose another filename ({output})")
    original, source = load_auto_input(
        args.image, input_space=args.input_space, monochrome=args.monochrome,
    )
    pixels = _crop(original, args.crop)
    transmission = source in ("linear-rgb", "camera-native")
    if (args.whole_frame or args.keep_midtones) and not transmission:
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
    area = (0, 0, pixels.shape[1], pixels.shape[0])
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
            fh, fw = original.shape[:2]
            ph, pw = reduced.shape[:2]
            rect = x * pw // fw, y * ph // fh, w * pw // fw, h * ph // fh
            if min(rect[2:]) < 3:
                raise ValueError("crop too small in the scanner preview, use full resolution")
        analysis = _crop(reduced, rect)
    controls = dict(
        auto_shadow=args.auto_shadow, auto_highlight=args.auto_highlight,
        remove_cast_shadow=not args.keep_shadow_cast,
        remove_cast_highlight=not args.keep_highlight_cast,
    )
    detector = None
    if args.method == "capture":
        # Estimated input to the pre-scan detector, never used as proof of
        # film class or to override the explicitly requested negative mode.
        detector = _simulate_detector(analysis)
        levels = capture_levels(detector, negative=True, **controls)
    else:
        levels = auto_levels(analysis, method=args.method,
                             enhanced_shadow=setup.get("EnhancedShadow", False), **controls)
    tables = _tables(setup, levels)
    gray = None
    if shared and not args.monochrome and not args.keep_midtones:
        gray = estimate_gray(analysis, tables)
        if gray is not None:
            setup["Gray"] = gray
            tables = _tables(setup, levels)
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
        "midtone_estimated": gray is not None, "rotation_clockwise": args.rotate,
        "tone_profile": args.tone_profile or "plain", "gamma": setup["Gamma"],
        "gray_rgb": setup["Gray"][1:], "enhanced_shadow": setup.get("EnhancedShadow", False),
        "mapping": "uncalibrated transmission estimate" if base else "direct scanner codes",
        "estimated_clear_rgb": base, "output": str(output) if output else None,
    }
    if output is not None:
        preview = _render(pixels, tables, args.monochrome)
        _save_new(output, np.rot90(preview, -(args.rotate // 90)))
    print(json.dumps(report, indent=2))
