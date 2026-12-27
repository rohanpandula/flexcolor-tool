"""Check midtone estimates on independently metered Sony negatives, no scanner pairs."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from flexcolor.auto_negative import _balance, _crop, _tone_setup, auto_levels
from flexcolor.density import _project, read_station, TransmissionResponse
from flexcolor.film_rim import measure_film_rim
from flexcolor.input_adapters import load_raw_linear
from flexcolor.monotone_x5 import load_response
from flexcolor.unpaired import _base, _meter
from research.midtone_check import measure, tones


def analyze(frame, station, response):
    sample, base = frame
    codes, _ = _project(sample, base, station, response, None, (0, 0))
    levels = auto_levels(codes)
    mid = np.rint(16383*response.evaluate(station.target_mid[None])[0][0]).astype(int).tolist()
    args = SimpleNamespace(monochrome=False, keep_midtones=False, tone_profile=None,
                           density_x5=True, stock_midtones=False)
    _, balance = _balance(args, _tone_setup(None, False), levels, codes, codes, True, mid)
    return codes, dict(shadow_rgb14=list(levels.shadow), highlight_rgb14=list(levels.highlight),
                       meter_xywh_in_crop=[0, 0, codes.shape[1], codes.shape[0]], **balance)


def compare(path, chart, trial, response, stride, base_rect=None, detail=False, rim_color=None):
    source = load_raw_linear(path, fixed_scale=True)
    if source.metadata["camera_model"] != "sony ilce-7cr":
        raise ValueError("expected Sony A7CR")
    rim = measure_film_rim(source.pixels, rim_color)
    if rim is None and base_rect is None:
        return {"skip": "no automatic rim"}
    base = _base(source.pixels, None, base_rect, rim)[0]
    rect, _ = _meter(source.pixels, rim, True)
    frame = _crop(source.pixels, rect)[::stride, ::stride].copy(), base
    del source
    a, info = analyze(frame, chart, response)
    b, values = analyze(frame, trial, trial.response)
    if detail:
        return measure(a, b, [info, values], step=12)
    result = measure(a, b, [info, values], step=3)
    sqrt = TransmissionResponse(2., 1.)
    c, test = analyze(frame, replace(trial, response=sqrt), sqrt)
    alt = tones(c[::3, ::3], test, test["gray_rgb"], test["gray_target"])
    ref = tones(a[::3, ::3], info, info["gray_rgb"], info["gray_target"])
    luma = np.array([.2126, .7152, .0722])
    mid = (ref @ luma >= 64) & (ref @ luma < 192)
    return dict(targets=result["target_chart_trial"]+[test["gray_target"]],
                trial=result["trial"][2:4], linked=result["trial_with_chart_output_only"][2:4],
                sqrt_unit=[round(float(np.mean(abs((alt-ref)[mid] @ luma))), 4),
                           round(float(np.mean(abs(alt-ref)[mid])), 4)],
                darker=result["sum_of_effects"][1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("icc", type=Path)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--stride", type=int, default=10)
    parser.add_argument("--detail", action="store_true", help="all 16 swaps, every 12th metered pixel")
    parser.add_argument("--base-rect", type=int, nargs=4)
    parser.add_argument("--rim-color", type=float, nargs=2)
    args = parser.parse_args()
    if args.rim_color and args.base_rect:
        parser.error("choose either a roll reference or a rectangle")
    if args.base_rect and len(args.files) != 1:
        parser.error("manual rectangle requires one frame")
    if args.stride < 1:
        parser.error("use positive stride")
    chart = read_station(Path(__file__).with_name("sony_skier.json"))
    trial = read_station(Path(__file__).with_name("sony_transmission.json"))
    response = load_response(args.icc)
    for ix, path in enumerate(args.files):
        try:
            result = compare(path, chart, trial, response, args.stride, args.base_rect, args.detail, args.rim_color)
        except (OSError, ValueError):
            result = dict(skip="input or measurement rejected")
        print(json.dumps(dict(index=ix, metering_stride=args.stride,
                              approximate_metering=args.stride != 1, **result), allow_nan=False), flush=True)
