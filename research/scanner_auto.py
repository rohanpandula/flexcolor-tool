"""Predict one Auto click on a supported direct scanner 3F.

The current record supplies the active setup, controls and scanner crop.
Only black and white levels are remeasured. Use --out for an optional
full-frame tone preview, in original orientation, without any ICC conversion.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import struct

import numpy as np

from flexcolor.auto_levels import auto_levels
from flexcolor.auto_negative import _crop, _render, _save_new
from flexcolor.scanner_fff import read_scanner_fff
from flexcolor.selected_graph import selected_curve_graph
from research.auto_presets import controls

AXES = ("CropLeft", "CropTop", "CropRight", "CropBottom")


def frame_cm(width, height, resolution):
    if type(resolution) not in (float, int) or not 0 < resolution <= 100000:
        raise ValueError("invalid document resolution")
    return tuple(float(np.float32(2.54 * v / resolution)) for v in (width, height))


def bounds(shape, frame, crop):
    h, w = shape[:2]
    x, y, r, b = (float(np.float32(v)) for v in crop)
    fw, fh = frame
    if not np.isfinite([x, y, r, b, fw, fh]).all() or min(fw, fh) <= 0:
        raise ValueError("invalid frame or crop dimensions")
    if x == r or y == b:
        return (0, 0, w, h)
    if not (0 <= x < r and 0 <= y < b):
        raise ValueError("expected an ordered scanner crop")
    sx, sy = float(np.float32(w / fw)), float(np.float32(h / fh))
    left, top = int(x * sx), int(y * sy)
    width, height = min(w - left, int((r - x) * sx)), min(h - top, int((b - y) * sy))
    if min(width, height) < 3:
        raise ValueError(
            "Auto requires at least 3 by 3 preview pixels. The original settings are unchanged"
        )
    return (left, top, width, height)


def synchronized(previous, channels, choose):
    """Synchronize a master to display precision only when its bin changes."""
    if (
        not isinstance(previous, list)
        or len(previous) != 4
        or any(type(v) is not int or not 0 <= v <= 16383 for v in previous)
    ):
        raise ValueError("expected four RGB14 endpoint fields")
    master = previous[0]
    target = choose(channels) >> 6
    return [master if master >> 6 == target else target << 6, *channels]


def decide(rgb14, correction):
    """Measure an already selected scanner preview area in scanner coordinates."""
    film = correction["FilmType"]
    gray = correction["Gray"]
    if type(film) is not int or film not in (0, 1, 2):
        raise ValueError("unsupported film type")
    if (
        not isinstance(gray, list)
        or len(gray) != 4
        or any(type(v) is not int or not 0 <= v <= 255 for v in gray)
    ):
        raise ValueError("expected a master and three Gray inputs")
    if correction.get("ApplyHistogram") is not True:
        raise ValueError("expected an enabled histogram")
    options = controls(correction)
    lv = auto_levels(
        rgb14,
        method="spatial",
        negative=bool(film),
        enhanced_shadow=correction["EnhancedShadow"],
        **options,
    )
    s = synchronized(correction["Shadow"], lv.shadow, min)
    h = synchronized(correction["Highlight"], lv.highlight, max)
    return dict(
        shadow=s,
        highlight=h,
        gray=gray.copy(),
        gray_target=sum(gray[1:]) // 3 if film else None,
        display=[v >> 6 for v in (*lv.shadow, *lv.highlight)],
        controls=options,
        enhanced_shadow=correction["EnhancedShadow"],
    )


def input_plane(scan):
    raw = (scan.acquisition or {}).get("raw", b"")
    if len(raw) not in (49, 63) or raw[0] not in (3, 4):
        raise ValueError("expected a direct scanner acquisition record")
    device, model = struct.unpack_from(">hh", raw, 2)
    if device != 0:
        raise ValueError("expected a device 0 scanner file")
    if (
        scan.preview_rgb16 is None
        or len(scan._ifds) < 3
        or 340 in scan._ifds[2]
        or max(scan.preview_rgb16.shape[:2]) > 1000
    ):
        raise ValueError(
            "expected a direct unscaled RGB16 IFD2 preview with no tag 340"
        )
    unit = scan._ifds[0].get(296)
    if not unit or unit[:2] != (3, 1) or unit[2][:2] != b"\x00\x01":
        raise ValueError("only TIFF resolution unit 1 is verified")
    return scan.preview_rgb16 >> 2, model


def replay(scan, index=None, whole=False):
    data, model = input_plane(scan)
    if index is None:
        index = scan.current_ix
    if (
        type(index) is not int
        or not scan.all_settings
        or not 0 <= index < len(scan.all_settings)
    ):
        raise ValueError("invalid 3F history index")
    item = scan.all_settings[index]
    c = item["ImageCorrection"]
    d = item["ImageDescription"]
    frame = frame_cm(scan.width, scan.height, d["Resolution"])
    crop = [0] * 4 if whole else [d[k] for k in AXES]
    rect = bounds(data.shape, frame, crop)
    result = decide(_crop(data, rect), c)
    return dict(
        index=index,
        device=0,
        model=model,
        preview_wh=list(data.shape[1::-1]),
        method="spatial",
        frame_cm=frame,
        crop_cm=crop,
        meter_xywh=rect,
        film_type=c["FilmType"],
        before={k: c[k] for k in ("Shadow", "Gray", "Highlight")},
        gamma=c["Gamma"],
        **result,
    )


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument(
        "--record", type=int, help="zero-based saved record. Default is CurrentIx"
    )
    p.add_argument(
        "--whole-frame", action="store_true", help="meter the entire preview"
    )
    p.add_argument(
        "-o", "--out", type=Path, help="new PNG or TIFF for a negative tone preview"
    )
    args = p.parse_args(argv)
    try:
        if args.out and (
            args.out.suffix.lower() not in {".png", ".tif", ".tiff"}
            or os.path.lexists(args.out)
        ):
            raise ValueError("choose a new .png or .tif path")
        s = read_scanner_fff(args.file, validate_14bit=False)
        r = replay(s, args.record, args.whole_frame)
        if args.out:
            c = s.all_settings[r["index"]]["ImageCorrection"]
            if c["FilmType"] not in (1, 2):
                raise ValueError("positive files support measurement only")
            updated = dict(c, Shadow=r["shadow"], Highlight=r["highlight"])
            image = _render(
                s.pixels_u14, selected_curve_graph(updated), c["FilmType"] == 2
            )
            _save_new(args.out, image)
        print(
            json.dumps(
                dict(r, saved=bool(args.out), exact_export=False),
                allow_nan=False,
                indent=2,
            )
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        OverflowError,
        OSError,
        RuntimeError,
        IndexError,
        struct.error,
    ) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
