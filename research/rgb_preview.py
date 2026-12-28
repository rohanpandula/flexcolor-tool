"""Experimental preview for three single-color exposures of the same negative.

Select --auto-balance for a relative print or specify the film for scanner estimates. Omit output paths for a dry run. Use aligned
half-resolution coordinates before rotation for --base-rect and --crop.
An optional FlexColor setup supplies its tone settings, with fresh endpoints.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path

import numpy as np

from flexcolor.auto_levels import auto_levels
from flexcolor.auto_negative import _crop, _render, _save_new, _tables, _tone_setup
from flexcolor.density import _project
from flexcolor.transmission_preview import estimate_gray
from flexcolor.x5_chart import X5_SHA256
from research.rgb_capture import capture
from research.rgb_film import station
from research.shared_response import predict_rgb14


class Encoding:
    def __init__(self, power, rvp=None):
        data = json.loads(Path(__file__).with_name("shared_response.json").read_text())
        if data["chart"]["sha256"] != X5_SHA256:
            raise ValueError("unexpected scanner profile")
        base = data["spectral"]["base_signal"]
        measured = data["scanner_949"]["base_rgb14"]
        if rvp is not None:
            from research.hct_response import HCT_SHA
            if rvp["hct_sha256"] != HCT_SHA or measured != rvp["base_rgb14"]:
                raise ValueError("unexpected HCT reference or 949 base")
            base = rvp["base_signal"]
        self.params = dict(power=power, base_signal=base, base_rgb14=measured)
        self.offset = 0
        if rvp is not None and "candidate_sha256" in rvp:
            if power != 2. or rvp["offset"] != 35:
                raise ValueError("KLI-8023 trial uses a square root and a 35-count offset")
            self.offset = rvp["offset"]

    def evaluate(self, signals):
        coded = predict_rgb14(signals, clip=False, **self.params)
        if self.offset:
            # Estimate the mean signal, without pretending the recorded file
            # is an unfiltered LUT output. Preserve the three 949 base codes.
            ratio = signals / np.asarray(self.params["base_signal"])
            coded = np.sqrt(coded**2 + self.offset * 16383 * (1 - ratio))
        return coded/16383, np.ones(coded.shape[:-1])


def _strip(image, middle, saturated):
    """Find a sustained bright strip along one side, followed by darker film."""
    h, w = image.shape[:2]
    sample = image[:h//5, w//4:3*w//4:max(1, w//300)]
    line = np.median(sample, axis=1)
    brightness = np.min(line/middle, axis=1)
    peak = int(brightness.argmax())
    if brightness[peak] < 1.28 or peak >= h*.16:
        return None
    high = brightness >= .90*brightness[peak]
    start = int(np.flatnonzero(~high[:peak])[-1]+1) if not high[:peak].all() else 0
    if high[peak:].all():
        return None
    stop = int(peak+np.flatnonzero(~high[peak:])[0])
    width = stop-start
    if not max(5, h//500) <= width <= h*.075:
        return None
    inside = brightness[stop+h//120:stop+h//45]
    if not inside.size or np.median(inside) > .75*brightness[peak]:
        return None
    patch = sample[start+width//4:stop-width//4]
    if saturated is not None:
        mask = saturated[start+width//4:stop-width//4, w//4:3*w//4:max(1, w//300)]
        if np.mean(mask) > .05:
            return None
        patch = patch[~mask]
    base = np.median(patch.reshape(-1, 3), axis=0)
    if (not np.all((.01 < base) & (base < .97))
            or np.mean(np.all(abs(patch/base-1) < .14, axis=-1)) < .70):
        return None
    return base, stop + max(4, h//180)


def _holder(view):
    """Only complete a fourth side when a dark holder ends close to the image."""
    h, w = view.shape[:2]
    green = np.median(view[:h//5, w//4:3*w//4:max(1, w//150), 1], axis=1)
    visible = np.flatnonzero(green > .01)
    if not visible.size or not h//25 < visible[0] < h*.16:
        return None
    return int(visible[0]) + h//75


def _thin_holder(view):
    """Trim only a narrow opaque band with a sharp, sustained inner transition."""
    h, w = view.shape[:2]
    sample = view[:h//15, w//5:4*w//5:max(1, w//200)]
    dark = np.mean(np.all(sample < .009, axis=-1), axis=1) > .90
    stop = int(np.argmax(~dark))
    if not max(3, h//400) <= stop <= h//30:
        return 0
    if np.median(sample[stop+h//250:stop+h//100, :, 1]) < .03:
        return 0
    return stop + max(2, h//110)


def geometry(image, base_rect=None, crop=None, saturated=None, *, measured_base=None, framing_only=False):
    """Separate metering bounds from output and record any unverified base."""
    h, w = image.shape[:2]
    if min(h, w) < 64:
        raise ValueError("need at least 64 pixels on both sides")
    sample = image[::max(1, h//800), ::max(1, w//800)]
    middle = np.maximum(.001, np.median(sample, axis=(0, 1)))
    across = image.transpose(1, 0, 2)
    views = (image, image[::-1], across, across[::-1])
    flags = [None]*4 if saturated is None else (
        saturated, saturated[::-1], saturated.T, saturated.T[::-1])
    sides = [_strip(view, middle, flag) for view, flag in zip(views, flags)]
    bases = [s[0] for s in sides if s]
    supported = len(bases) >= 2 and np.max(np.max(bases, axis=0)/np.min(bases, axis=0)) < 1.16
    if crop:
        _crop(image, crop)
        meter = output = tuple(crop)
    elif supported:
        edges = [s[1] if s else _holder(view) if len(bases) == 3 else None
                 for s, view in zip(sides, views)]
        top, bottom, left, right = [x or int(n*.15) for x, n in zip(edges, [h, h, w, w])]
        meter = (left, top, w-left-right, h-top-bottom)
        output = meter if all(edges) else (0, 0, w, h)
    else:
        meter = (w//10, h//10, w-2*(w//10), h-2*(h//10))
        output = (0, 0, w, h)
    if not crop and output == (0, 0, w, h):
        top, bottom, left, right = map(_thin_holder, views)
        output = (left, top, w-left-right, h-top-bottom)
    if framing_only:
        if not supported and not crop:
            # Wider holders can cover more than the outer tenth on a 4:3 sensor.
            dx, dy = w//6, h//6
            meter = (dx, dy, w-2*dx, h-2*dy)
        return None, dict(meter_xywh=list(meter), output_xywh=list(output),
                          edge_matches=len(bases) if supported else 0)
    if measured_base is not None:
        base = measured_base
        origin = "metered film strips"
    elif base_rect:
        patch = _crop(image, base_rect)
        if patch.min() <= 0 or patch.max() >= 1 or (saturated is not None and _crop(saturated, base_rect).any()):
            raise ValueError("clipped film base rectangle")
        base = np.median(patch, axis=(0, 1))
        origin = "selected patch"
    elif supported:
        base = np.median(bases, axis=0)
        origin = "candidate film edges"
    else:
        if crop:
            region = _crop(image, crop)
            sample = region[::max(1, crop[3]//800), ::max(1, crop[2]//800)]
        if saturated is not None:
            region_flags = _crop(saturated, crop)
            rh, rw = region_flags.shape
            eligible = ~region_flags[::max(1, rh//800), ::max(1, rw//800)]
            if eligible.mean() < .5:
                raise ValueError("too few unclipped samples to estimate the film base")
            sample = sample[eligible]
        base = np.percentile(sample.reshape(-1, 3), 99.8, axis=0)
        origin = "image percentile, clear film unverified"
    if not np.all((base > .01) & (base < .98)):
        raise ValueError("no usable film base. Choose --base-rect on unclipped blank film")
    return np.asarray(base, float), {"base_source": origin, "base_rgb": base.tolist(),
        "base_rect": base_rect, "edge_matches": len(bases) if supported else 0,
        "meter_xywh": meter, "output_xywh": output}


def scanner_measurement(codes, meter, controls, enhanced=False, factor=None):
    """Simulate one device-0 preview. Coordinates refer to the aligned output."""
    from research.preview_reduction import reduce_rgb14
    from research.scanner_auto import bounds

    h, w = codes.shape[:2]
    # A heuristic based on available fixture sizes. Full-frame color
    # references verified only factors 4 and 8. Keep the override explicit.
    chosen = (8 if max(w, h) > 3200 else 4) if factor is None else factor
    small = reduce_rgb14(codes, chosen)
    x, y, width, height = meter
    if (x, y, width, height) == (0, 0, w, h):
        crop = (0, 0, 0, 0)
    else:
        crop = (x, y, x + width, y + height)
    rect = bounds(small.shape, (w, h), crop)
    measured = auto_levels(_crop(small, rect), method="spatial", enhanced_shadow=enhanced,
                           **controls)
    return measured, dict(method="spatial", controls=controls, reduction=chosen,
                          size_estimated=factor is None, preview_wh=list(small.shape[1::-1]),
                          preview_meter_xywh=list(rect),
                          display_rgb8=[v >> 6 for v in (*measured.shadow, *measured.highlight)])


def picture_preview(stack, *, saturated=None, crop=None, render=False, gains=None, registration=None):
    """Use the usual framing, with no estimate of clear film or scanner codes."""
    from research.film_meter import correct
    from research.scene_balance import balance

    if crop is not None:
        # Explicit framing must not inspect a strip outside the chosen picture.
        region = _crop(stack, crop)
        area = dict(meter_xywh=list(crop), output_xywh=list(crop), edge_matches=0)
    else:
        _, area = geometry(stack, saturated=saturated, framing_only=True)
        region = _crop(stack, area["output_xywh"])
    if gains is not None:
        if registration is None:
            raise ValueError("relative flat fields require registration")
        region = _crop(correct(stack, gains, registration), area["output_xywh"])
    x, y, w, h = area["meter_xywh"]
    ox, oy = area["output_xywh"][:2]
    flags = None if saturated is None else _crop(saturated, area["output_xywh"])
    pixels, report = balance(region, flags, render, meter=(x-ox, y-oy, w, h))
    return pixels, dict(report, geometry=area, flat_field_applied=gains is not None,
                        aligned_wh=list(stack.shape[1::-1]))


def preview(stack, *, stock, power=2., levels="histogram", balance="scene",
            base_rect=None, crop=None, render=False, saturated=None, lift=False,
            tone_profile=None, rvp=False, preview_factor=None, kodak=False,
            return_codes=False, film_meter=False, gains=None, registration=None,
            roll=None, fit_print=False):
    if fit_print and (return_codes or levels != "scanner"):
        raise ValueError("print fitting requires scanner Auto and a positive preview")
    if render and return_codes:
        raise ValueError("choose either a positive or estimated scanner codes")
    if kodak and rvp:
        raise ValueError("choose one scanner model")
    if return_codes:
        # A flat field may have no measurable endpoints. Ignore display
        # options entirely when the caller requests the pre-Auto plane.
        tone_profile = None
        levels = None
        preview_factor = None
    if levels == "scanner" and tone_profile is None:
        raise ValueError("scanner Auto requires a negative tone profile")
    if preview_factor is not None and levels != "scanner":
        raise ValueError("--preview-factor requires --scanner-auto")
    if tone_profile is not None and (lift or balance != "scene"):
        raise ValueError("use --tone-profile alone without --lift or --balance stock")
    donor = _tone_setup(tone_profile, False) if tone_profile is not None else None
    filename = "hct_station.json" if rvp else "rgb_film.json"
    if kodak:
        filename = "kodak_station.json"
    data = json.loads(Path(__file__).with_name(filename).read_text())
    if data["scanner_profile_sha256"] != X5_SHA256 or stock not in data["stocks"]:
        raise ValueError("unknown scanner or film")
    film = station(data["stocks"][stock])
    if kodak and (data.get("offset") != 35 or not data.get("candidate_sha256")):
        raise ValueError("missing trial sensor offset")
    response = Encoding(power, data if (rvp or kodak) else None)
    if roll is not None and (base_rect is not None or not film_meter):
        raise ValueError("choose the roll reference alone without a base patch")
    if gains is not None and (not film_meter or registration is None):
        raise ValueError("relative flat fields require the film meter and registration")
    if film_meter:
        from research.film_meter import correct, meter

        corrected = stack if gains is None else correct(stack, gains, registration)
        if roll is not None:
            measured_base, details = roll
            base, area = geometry(stack, None, crop, saturated, measured_base=measured_base)
            area["base_source"] = "other frames on this roll"
            stack = corrected
            active = True
        elif base_rect:
            # Validate sensor clipping before the relative gain. The corrected
            # clear patch can legitimately exceed the original sensor range.
            base, area = geometry(stack, base_rect, crop, saturated)
            if gains is not None:
                base = np.median(_crop(corrected, base_rect), axis=(0, 1)).astype(float)
                if not np.all(np.isfinite(base) & (base > .01)):
                    raise ValueError("no usable film base in corrected patch")
                area["base_rgb"] = base.tolist()
            stack = corrected
            details = dict(evidence="selected patch")
            active = True
        else:
            measured_base, details = meter(corrected, saturated)
            # Retain the same framing as the prior preview for comparison.
            base, area = geometry(stack, None, crop, saturated, measured_base=measured_base)
            active = measured_base is not None
            if active:
                stack = corrected
        area["film_meter"] = dict(
            **details, active=active, flat_field_applied=active and gains is not None,
            flat_field_available=gains is not None,
            status="relative film base only" if active else "unverified fallback to previous preview")
    else:
        base, area = geometry(stack, base_rect, crop, saturated)
    # Do not include the excluded holder and neighboring frame in clip counts.
    region = _crop(stack, area["output_xywh"])
    x, y, width, height = area["meter_xywh"]
    ox, oy = area["output_xywh"][:2]
    codes, counts = _project(region, base, film, response, None, (0, 0))
    if saturated is not None:
        counts["output_near_saturation"] = int(_crop(saturated, area["output_xywh"]).sum())
    source_info = dict(
        exact=False, physical_x5_calibration=False, film_assumption=film.label,
        scanner=("KLI-8023 trial, fitted common light, 949 base anchor" if kodak
                 else "HCT 4062, inferred Velvia RVP spectra, 949 base anchor" if rvp
                 else "inferred shared ICC response, 949 base anchor"),
        assumed_effective_nm=data["effective_centers_nm_assumed"],
        aligned_wh=list(stack.shape[1::-1]), geometry=area, power=power)
    if kodak:
        source_info.update(linear_offset_assumed=response.offset, sensor_confirmed=False)
    if return_codes:
        return codes, dict(**source_info, **counts, tone_processing="skipped before Auto")
    analysis = _crop(codes, (x-ox, y-oy, width, height))
    enhanced = donor.get("EnhancedShadow", False) if donor else False
    extra = {}
    if levels == "scanner":
        from research.auto_presets import read_controls

        measured, simulation = scanner_measurement(
            codes, (x-ox, y-oy, width, height), read_controls(tone_profile),
            enhanced=enhanced, factor=preview_factor)
        extra["scanner_auto"] = simulation
    else:
        measured = auto_levels(analysis, method=levels, enhanced_shadow=enhanced)
    setup = dict(_tone_setup(None, False), EnhancedShadow=enhanced)
    plain = _tables(setup, measured)
    mid = np.rint(response.evaluate(film.target_mid)[0]*16383).astype(int)
    stock_gray = (plain[np.arange(3), mid] >> 6).tolist()
    if donor is not None:
        # Keep the same measured endpoints and camera calibration. Only borrow
        # tone fields, and validate the full setup before indexing its Gray.
        setup = donor
        tables = _tables(setup, measured)
        gray, source = setup["Gray"][1:], "negative setup"
    elif balance == "stock":
        if min(stock_gray) < 1 or max(stock_gray) >= 255:
            raise ValueError("stock midpoint outside metered range. Use --balance scene")
        gray, source = stock_gray, "stock neutral"
    elif balance == "scene":
        auto = estimate_gray(analysis, plain)
        gray, source = (auto[1:], "scene estimate") if auto else ([128]*3, "no reliable scene gray")
    else:
        raise ValueError("unknown balance")
    target = sum(gray)//3
    if donor is None:
        tables = _tables(dict(setup, Gray=[128, *gray]), measured)
    sample = analysis[::max(1, height//400), ::max(1, width//400)]
    def brightness(lut):
        rgb = _render(sample, lut, False)
        return round(float(np.median(rgb @ np.array([.2126, .7152, .0722]))), 3)
    before = brightness(tables)
    # Optional display intervention. Keep endpoints and Gray inputs fixed.
    # Find the first moderate lift to a dark gray, preserving low-key scenes.
    gamma = setup["Gamma"]
    if lift and before < 64:
        for step in range(21, 36):
            gamma = step/10
            tables = _tables(dict(setup, Gamma=gamma, Gray=[128, *gray]), measured)
            if brightness(tables) >= 64:
                break
    if fit_print:
        from research.print_curves import fit

        # Same picture framing as --auto-balance. Preserve the original
        # scanner Auto area and all six of its endpoints.
        rect = (x-ox, y-oy, width, height)
        if not crop and not area["edge_matches"]:
            h, w = stack.shape[:2]
            rect = (w//6-ox, h//6-oy, w-2*(w//6), h-2*(h//6))
        mask = None if saturated is None else _crop(_crop(saturated, area["output_xywh"]), rect)
        tables, report = fit(_crop(region, rect), _crop(codes, rect), mask, setup, measured)
        gamma = report["fields"]["Gamma"]
        extra["print_fit"] = dict(report, meter_output_xywh=list(rect), preset_median_y=before)
    result = _render(codes, tables, False) if render else None
    return result, dict(**source_info,
                        levels_method=levels, endpoints=asdict(measured), gray_source=source,
                        gray_input=gray, gray_output=target, display_gamma=gamma, lift_requested=lift,
                        median_y_before_lift=before, median_y_preview=brightness(tables), stock_mid_rgb14=mid.tolist(),
                        stock_gray_input=stock_gray, **counts, **extra,
                        **({"tone_file": Path(tone_profile).name, "stored_levels_used": False,
                            "enhanced_shadow": enhanced}
                           if donor is not None else {}))


def save_codes(path, codes, info):
    """Publish a plain estimated RGB14 TIFF without overwriting any file."""
    from tempfile import NamedTemporaryFile
    import tifffile

    path = Path(path)
    if (path.suffix.lower() not in (".tif", ".tiff") or codes.ndim != 3
            or codes.shape[-1] != 3 or codes.dtype != np.uint16
            or not codes.size or codes.max() > 16383):
        raise ValueError("expected a TIFF path and nonempty uint16 RGB14 codes")
    description = json.dumps(dict(
        source="Estimated RGB14 from sequential camera negatives. No physical X5 calibration.",
        range=[0, 16383], orientation="aligned, before display rotation",
        **{k: info[k] for k in ("film_assumption", "scanner", "power", "geometry", "assumed_effective_nm")},
        offset=info.get("linear_offset_assumed", 0)), allow_nan=False)
    with NamedTemporaryFile(dir=path.parent, suffix=".tif") as tmp:
        tifffile.imwrite(tmp.name, codes, photometric="rgb", planarconfig="contig",
                         description=description, metadata=None)
        try:
            os.link(tmp.name, path)
        except FileExistsError as exc:
            raise ValueError("choose a new .tif path for estimated codes") from exc


def main(argv=None, *, roll_index=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path, nargs=3, help="R, G and B exposures in any order")
    p.add_argument("--film", choices=["pro-image", "ultramax"])
    p.add_argument("--film-meter", action="store_true",
                   help="meter clear strips and apply matching sibling Sony flat fields when available")
    p.add_argument("--lift", action="store_true", help="try a bounded gamma lift on very dark frames")
    scanner = p.add_mutually_exclusive_group()
    scanner.add_argument("--kli-8023", dest="kodak", action="store_true",
                         help="test the candidate Kodak sensor, fitted illumination and a 35-count offset")
    scanner.add_argument("--rvp", action="store_true",
                         help="try the alternative scanner model derived from HCT 4062 and Velvia RVP slides")
    p.add_argument("--power", type=float, choices=[2., 2.2], default=2.)
    meter = p.add_mutually_exclusive_group()
    meter.add_argument("--auto-balance", action="store_true",
                       help="make a relative print from picture density alone, without scanner simulation or --film")
    meter.add_argument("--levels", choices=["histogram", "spatial"], default="histogram")
    meter.add_argument("--scanner-auto", dest="levels", action="store_const", const="scanner",
                       help="simulate scanner Auto with the preset Gray, its Auto controls and a reduced preview")
    p.add_argument("--fit-print", action="store_true",
                   help="fit custom Gamma and three point curves after --scanner-auto, preserving Gray and Auto levels")
    p.add_argument("--preview-factor", type=int, choices=[4, 8],
                   help="force an estimated reduction for --scanner-auto")
    tone = p.add_mutually_exclusive_group()
    tone.add_argument("--balance", choices=["scene", "stock"], default="scene")
    tone.add_argument("--tone-profile", type=Path, metavar="FILE",
                      help="read Gray, gamma and curves from a FlexColor color negative setup or 3F. Recompute levels")
    p.add_argument("--base-rect", nargs=4, type=int, metavar=("X", "Y", "W", "H"))
    p.add_argument("--crop", nargs=4, type=int, metavar=("X", "Y", "W", "H"))
    p.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0, help="degrees clockwise")
    output = p.add_mutually_exclusive_group()
    output.add_argument("--codes-out", type=Path, help="new estimated RGB14 TIFF. Skips Auto and all display adjustments")
    output.add_argument("-o", "--out", type=Path, help="new PNG or TIFF, 8 bits per channel")
    args = p.parse_args(argv)
    if args.fit_print and (args.levels != "scanner" or args.codes_out):
        p.error("--fit-print needs --scanner-auto and a positive preview")
    if args.auto_balance:
        if (args.tone_profile or args.film_meter or args.base_rect or args.lift or args.kodak or args.rvp
                or args.power != 2. or args.codes_out or args.balance != "scene" or roll_index is not None
                or args.film is not None):
            p.error("--auto-balance takes only the three exposures, optional --crop, --rotate and --out")
    elif args.film is None:
        p.error("--film is required for scanner estimation")
    if roll_index is not None:
        if args.base_rect or args.film_meter:
            p.error("choose only one film reference")
        args.film_meter = True
    if args.kodak and args.power != 2.:
        p.error("--kli-8023 requires --power 2")
    if args.codes_out and args.rotate:
        p.error("--rotate is for positive previews. Estimated codes keep their aligned orientation")
    if args.codes_out and (args.codes_out.suffix.lower() not in (".tif", ".tiff")
                           or os.path.lexists(args.codes_out)):
        p.error("choose a new .tif path for estimated codes")
    if not args.codes_out and args.levels == "scanner" and args.tone_profile is None:
        p.error("--scanner-auto needs a color negative --tone-profile")
    if args.preview_factor is not None and args.levels != "scanner":
        p.error("--preview-factor requires --scanner-auto")
    if args.tone_profile is not None and args.lift:
        p.error("use --tone-profile without --lift")
    try:
        if args.out and (args.out.suffix.lower() not in (".png", ".tif", ".tiff")
                         or os.path.lexists(args.out)):
            raise ValueError("choose a new .png or .tif path")
        stack, report, saturated = capture(args.raw)
        gains = None
        if args.film_meter or args.auto_balance:
            from research.film_meter import discover

            gains = discover(args.raw, report["camera"])
        if args.auto_balance:
            pixels, info = picture_preview(stack, saturated=saturated, crop=args.crop, render=bool(args.out),
                                           gains=gains, registration=report.get("registration"))
        else:
            roll = None
            if roll_index is not None:
                from research.roll_reference import reference

                roll = reference(*roll_index, report["camera"], gains is not None)
            pixels, info = preview(stack, stock=args.film, power=args.power, levels=args.levels,
                                   balance=args.balance, base_rect=args.base_rect, crop=args.crop,
                                   render=bool(args.out), saturated=saturated, lift=args.lift,
                                   tone_profile=args.tone_profile, rvp=args.rvp,
                                   preview_factor=args.preview_factor, kodak=args.kodak,
                                   return_codes=bool(args.codes_out), film_meter=args.film_meter,
                                   gains=gains, registration=report.get("registration"), roll=roll,
                                   fit_print=args.fit_print)
        if args.film_meter:
            import sys

            reading = info["geometry"]["film_meter"]
            if not reading["active"]:
                print("No reliable clear strip. Reused the earlier estimate. "
                      "For a measured reference choose --base-rect on clear film.", file=sys.stderr)
            elif len(reading.get("used", [])) == 1:
                print("Only one candidate film edge. Check that it is clear film.", file=sys.stderr)
        if args.out:
            _save_new(args.out, np.rot90(pixels, -args.rotate//90))
        if args.codes_out:
            save_codes(args.codes_out, pixels, info)
            info["saved_format"] = "estimated RGB14 TIFF, aligned, before Auto"
        print(json.dumps(dict(info, capture=report, rotate=args.rotate, saved=bool(args.out or args.codes_out)),
                         allow_nan=False, indent=2))
    except (ValueError, OSError, ImportError, RuntimeError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
