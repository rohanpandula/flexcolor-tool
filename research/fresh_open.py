"""Compare fresh Scan 3F with loading a saved color negative on fixed pixels.

The supplied scanner preview or camera estimate stands in for the live buffer.
This does not select a holder, emulate a physical prescan or recover an X5.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path

import numpy as np

from flexcolor.auto_negative import _crop, _render, _save_new
from flexcolor.capture_levels import capture_levels, prepare_detector_rows
from flexcolor.film_detector import detect_film
from flexcolor.profiles import image_setting, load_profile
from flexcolor.scanner_fff import read_scanner_fff
from flexcolor.selected_graph import selected_curve_graph
from research.auto_presets import controls
from research.preview_reduction import reduce_rgb14
from research.raw_auto import LUMA, standard
from research.scan_crop import auto_trim, crop_from_trims
from research.scanner_auto import AXES, bounds, decide, frame_cm, input_plane


@dataclass
class Case:
    preview: np.ndarray
    frame: tuple
    crop: tuple
    sample: np.ndarray
    info: dict
    saved: dict | None = None
    full: np.ndarray | None = None

    def rect(self):
        return bounds(self.preview.shape, self.frame, self.crop)

    def meter(self):
        return _crop(self.preview, self.rect())


def read_case(path, index=None):
    """Read an existing scanner record or a technical TIFF from raw_auto."""
    if path.suffix.lower() == ".fff":
        scan = read_scanner_fff(path, validate_14bit=False)
        preview, model = input_plane(scan)
        i = scan.current_ix if index is None else index
        if (
            type(i) is not int
            or not scan.all_settings
            or not 0 <= i < len(scan.all_settings)
        ):
            raise ValueError("invalid history index")
        record = scan.all_settings[i]
        d, c = record["ImageDescription"], record["ImageCorrection"]
        if c["FilmType"] != 1:
            raise ValueError("expected a color negative history record")
        frame = frame_cm(scan.width, scan.height, d["Resolution"])
        crop = tuple(d[key] for key in AXES)
        sample = _crop(preview, bounds(preview.shape, frame, crop))
        info = dict(
            model=model,
            default_record=scan.current_ix,
            record=i,
            source="scanner IFD2",
            full_wh=[scan.width, scan.height],
            resolution=d["Resolution"],
            sample="meter area of embedded preview",
        )
        return Case(preview, frame, crop, sample, info, c, scan.pixels_u14)
    if index is not None or path.suffix.lower() not in (".tif", ".tiff"):
        raise ValueError(
            "expected a scanner .fff or estimated unrotated RGB14 .tif without history"
        )
    import tifffile

    with tifffile.TiffFile(path) as t:
        metadata = json.loads(t.pages[0].description)
        if (
            len(t.pages) != 1
            or metadata.get("range") != [0, 16383]
            or metadata.get("orientation") != "aligned, before display rotation"
            or metadata.get("power") != 2
        ):
            raise ValueError(
                "expected an estimated RGB14 TIFF from raw_auto --codes-out"
            )
    pixels = tifffile.memmap(path, mode="r")
    g = metadata["geometry"]
    ox, oy, width, height = g["output_xywh"]
    x, y, w, h = g["meter_xywh"]
    if (
        pixels.shape != (height, width, 3)
        or pixels.dtype != np.uint16
        or any(type(k) is not int for k in (ox, oy, width, height, x, y, w, h))
    ):
        raise ValueError("invalid RGB14 TIFF geometry")
    x, y = x - ox, y - oy
    sample = _crop(pixels, (x, y, w, h))[:: max(1, h // 400), :: max(1, w // 400)]
    crop = (
        (0, 0, 0, 0) if (x, y, w, h) == (0, 0, width, height) else (x, y, x + w, y + h)
    )
    factor = 8 if max(width, height) > 3200 else 4
    info = dict(
        source="estimated RGB14",
        full_wh=[width, height],
        resolution=300,
        reduction_assumed=factor,
        sample="grid in original meter area",
        pedestal_assumed=metadata.get("offset"),
    )
    return Case(
        reduce_rgb14(pixels, factor), (width, height), crop, sample, info, full=pixels
    )


def factory(path):
    standard(path)
    c = image_setting(load_profile(path))
    if c["Shadow"] != [448, 448, 4352, 8832] or c["Highlight"] != [
        15232,
        11072,
        14336,
        15232,
    ]:
        raise ValueError("expected original standard shadow and highlight limits")
    return c


def scan_record(pixels, setup, enabled):
    """Predict the last Auto Levels gate on an already selected meter area."""
    if type(enabled) is not bool or setup["FilmType"] != 1:
        raise ValueError("expected Scan 3F Auto Levels on or off and a color negative")
    if not enabled:
        return dict(setup)
    r = decide(pixels, setup)
    s, h = r["shadow"][1:], r["highlight"][1:]
    return dict(setup, Shadow=[min(s), *s], Highlight=[max(h), *h])


def early_proxy(meter, setup, pedestal):
    """Sensitivity test only. Actual detector input predates the saved raster."""
    if type(pedestal) is not int or pedestal not in (0, 35):
        raise ValueError("expected pedestal 0 or 35")
    linear = np.maximum(0, meter.astype(np.int32) ** 2 // 16383 - pedestal)
    d = detect_film(prepare_detector_rows(linear))
    diagnostic = dict(
        detector=asdict(d),
        pedestal_removed=pedestal,
        assumed="square reduced RGB14, same area, force color negative",
    )
    try:
        levels = capture_levels(d, negative=True, **controls(setup))
    except ValueError as error:
        diagnostic["unavailable"] = str(error)
        return diagnostic, None
    return diagnostic, dict(
        setup,
        Shadow=[min(levels.shadow), *levels.shadow],
        Highlight=[max(levels.highlight), *levels.highlight],
    )


def score(sample, correction):
    tables = selected_curve_graph(correction)
    rendered = _render(sample, tables, False)
    return dict(
        shadow=correction["Shadow"],
        highlight=correction["Highlight"],
        gray=correction["Gray"],
        gamma=correction["Gamma"],
        median_y=round(float(np.median(rendered @ LUMA)), 3),
        median_rgb=np.median(rendered, axis=(0, 1)).tolist(),
    )


def scan_area(case, reference=(0, 0, 0)):
    """Prepare a candidate automatic meter on an otherwise unchanged image."""
    width, height = case.info["full_wh"]
    dpi = case.info["resolution"]
    frame = frame_cm(width, height, dpi)
    scale = int(case.preview.shape[1] * dpi / width)
    trims = auto_trim(case.preview, scale, reference)
    crop = crop_from_trims(
        case.preview.shape, trims, (2.54 * width / dpi, 2.54 * height / dpi)
    )
    rect = bounds(case.preview.shape, frame, crop)
    return dict(
        reference=reference,
        scale=scale,
        trims_ltrb=trims,
        crop_cm=crop,
        frame_cm=frame,
        meter_xywh=rect,
        bleed=0,
    )


def compare(
    case, setup, *, out=None, scan_crop=False, full_size=False, rotate=0, display=None
):
    if rotate not in (0, 90, 180, 270):
        raise ValueError("expected rotation of 0, 90, 180 or 270")
    if (full_size or rotate) and out is None:
        raise ValueError("full size and rotation require an output filename")
    meter = case.meter()
    fresh = scan_record(meter, setup, True)
    click = decide(meter, setup)
    ui = dict(setup, Shadow=click["shadow"], Highlight=click["highlight"])
    result = dict(
        **case.info,
        preview_wh=list(case.preview.shape[1::-1]),
        meter_xywh=case.rect(),
        physical_x5_calibration=False,
        tone_only=True,
        forced_film_type=1,
        scan_auto_off=score(case.sample, scan_record(meter, setup, False)),
        scan_auto_on=score(case.sample, fresh),
        standard_button_masters=[ui["Shadow"][0], ui["Highlight"][0]],
        button_vs_scan_lut_differences=int(
            np.count_nonzero(selected_curve_graph(ui) != selected_curve_graph(fresh))
        ),
    )
    # A wider measurement area, always evaluated on the original sample.
    try:
        whole = scan_record(case.preview, setup, True)
        result["scan_whole_preview"] = score(case.sample, whole)
    except ValueError as error:
        result["scan_whole_preview"] = dict(unavailable=str(error))
    chosen = fresh
    if scan_crop:
        area = scan_area(case)
        chosen = scan_record(_crop(case.preview, area["meter_xywh"]), setup, True)
        result["scan_auto_crop"] = dict(**area, **score(case.sample, chosen))
    if case.saved is not None:
        c = case.saved
        result["open_saved"] = score(case.sample, c)
        r = decide(meter, c)
        result["auto_after_open"] = score(
            case.sample, dict(c, Shadow=r["shadow"], Highlight=r["highlight"])
        )
    result["provisional_proxies"] = []
    if meter.shape[1] >= 5:
        for offset in (35, 0):
            diag, provisional = early_proxy(meter, setup, offset)
            if provisional is not None:
                diag["provisional"] = score(case.sample, provisional)
                after = scan_record(meter, provisional, True)
                diag["same_final_limits"] = all(
                    after[k] == fresh[k] for k in ("Shadow", "Highlight")
                )
            result["provisional_proxies"].append(diag)
    if display is not None:
        from research.display_rgb import transfer_stages

        view = (display.standard(case.sample, chosen) >> 8).astype("u1")
        result["tone_only"] = False
        result["srgb"] = dict(
            median_y=round(float(np.median(view @ LUMA)), 3),
            median_rgb=np.median(view, axis=(0, 1)).tolist(),
            meter="scan_auto_crop" if scan_crop else "scan_auto_on",
            input_profile="Flextight Input",
            output_profile="sRGB",
            saturation=15,
            sharpened=False,
            engine="Little CMS",
            engine_version=display.version,
            stages=transfer_stages(case.sample, chosen, view),
            native_export_verified=False,
        )
    if out is not None:
        if out.suffix.lower() not in (".tif", ".tiff", ".png"):
            raise ValueError("choose a new .png or .tif preview")
        source = case.full if full_size else case.preview
        if source is None:
            raise ValueError("missing full-size input")
        if display is None:
            rendered = _render(source, selected_curve_graph(chosen), False)
            _save_new(out, np.rot90(rendered, -rotate // 90))
        else:
            display.save_new(
                out, np.rot90(display.standard(source, chosen), -rotate // 90)
            )
        result["output"] = dict(
            full_size=full_size,
            clockwise=rotate,
            meter="scan_auto_crop" if scan_crop else "scan_auto_on",
        )
    return result


def main(argv=None):
    from contextlib import nullcontext

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument(
        "--record",
        type=int,
        help="zero-based history index, defaults to the marked record",
    )
    p.add_argument(
        "--profile",
        type=Path,
        default=Path(os.getenv("FLEXCOLOR_RE", ".")) / "Negative_RGB_standard.xml",
    )
    p.add_argument(
        "--scan-crop",
        action="store_true",
        help="test automatic borders and meter output with them, without trimming pixels",
    )
    p.add_argument(
        "--full-size",
        action="store_true",
        help="render the full raster instead of the reduced preview",
    )
    p.add_argument(
        "--rotate",
        type=int,
        choices=[0, 90, 180, 270],
        default=0,
        help="clockwise output rotation",
    )
    p.add_argument(
        "--srgb",
        action="store_true",
        help="include factory saturation and convert to tagged sRGB without sharpening (PNG8 or TIFF16)",
    )
    p.add_argument(
        "--out",
        type=Path,
        help="save a new PNG or TIFF with standard Scan 3F Auto (tone-only unless --srgb)",
    )
    args = p.parse_args(argv)
    try:
        if args.srgb:
            from research.display_rgb import display_transform

            transform = display_transform(args.profile.parent)
        else:
            transform = nullcontext()
        with transform as display:
            r = compare(
                read_case(args.source, args.record),
                factory(args.profile),
                out=args.out,
                scan_crop=args.scan_crop,
                full_size=args.full_size,
                rotate=args.rotate,
                display=display,
            )
        print(json.dumps(r, indent=2, allow_nan=False))
    except (
        ImportError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
    ) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
