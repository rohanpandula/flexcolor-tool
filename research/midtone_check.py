"""Compare two modeled negative conversions while holding tone controls fixed.

Measure the same spatial sample in every pass. Changing the output of Gray
alone is a preview intervention, not a recovered FlexColor decision.
"""
import argparse
import json
from itertools import product
from math import comb
from pathlib import Path

import numpy as np

from flexcolor.auto_negative import _crop, _tone_setup
from flexcolor.selected_graph import selected_curve_graph


def tones(codes, levels, inputs, target):
    dark, light = levels["shadow_rgb14"], levels["highlight_rgb14"]
    fields = dict(_tone_setup(None, False), Shadow=[min(dark), *dark],
                  Highlight=[max(light), *light], Gray=[128, *inputs])
    tables = selected_curve_graph(fields, gray_output=(target,) * 3)
    return (tables[np.arange(3), codes] >> 6).astype(float)


def measure(chart, trial, info, step=12):
    """The path index order is projected codes, endpoints, Gray inputs, Gray output."""
    if info[0].get("crop_xywh") != info[1].get("crop_xywh"):
        raise ValueError("expected matching source crops")
    for raster in (chart, trial):
        if (raster.ndim != 3 or raster.shape[-1] != 3 or raster.dtype.kind not in "iu"
                or not raster.size or raster.min() < 0 or raster.max() > 16383):
            raise ValueError("expected three channels of RGB14 integer codes")
    if step < 1 or chart.shape != trial.shape or info[0]["meter_xywh_in_crop"] != info[1]["meter_xywh_in_crop"]:
        raise ValueError("expected matching rasters and metering rectangles")
    codes = [_crop(c, info[0]["meter_xywh_in_crop"])[::step, ::step] for c in (chart, trial)]
    gray = [r["gray_rgb"] for r in info]
    target = [r["gray_target"] for r in info]
    reference = tones(codes[0], info[0], gray[0], target[0])
    weights = np.array([.2126, .7152, .0722])
    level = reference @ weights
    mid = (level >= 64) & (level < 192)
    if not mid.any():
        raise ValueError("no reference midtones")
    def summary(rgb):
        y = rgb @ weights
        return np.array([y.mean(), y[mid].mean(), np.mean(abs(y[mid] - level[mid])),
                         np.mean(abs(rgb[mid] - reference[mid])), np.mean((rgb == 255) | (rgb == 0))*100])
    rows = {}
    for idx in product(range(2), repeat=4):
        p, e, i, o = idx
        rows[idx] = summary(tones(codes[p], info[e], gray[i], target[o]))
    names = ("projection", "endpoints", "gray_inputs", "gray_target")
    effects = {}
    # Average the marginal effect of each swap over all 24 possible orders.
    for j, name in enumerate(names):
        effect = sum((rows[k[:j]+(1,)+k[j+1:]]-rows[k])/(4*comb(3, sum(k)))
                     for k in rows if k[j] == 0)
        effects[name] = effect[:2].round(4).tolist()
    deltas = rows[(1,)*4] - rows[(0,)*4]
    if not np.allclose(np.sum(list(effects.values()), axis=0), deltas[:2], atol=.00021):
        raise ValueError("contributions did not sum")
    return {
        "step": step, "sampled": int(level.size), "chart_midtone_pixels": int(mid.sum()),
        "gray_chart_trial": gray, "target_chart_trial": target,
        "columns": ["mean_Yprime", "mean_mid_Yprime", "mid_Yprime_MAE", "mid_RGB_MAE", "rail_component_pct"],
        "chart": rows[(0,)*4].round(4).tolist(), "trial": rows[(1,)*4].round(4).tolist(),
        "trial_with_chart_output_only": rows[1,1,1,0].round(4).tolist(),
        "trial_without_scene": summary(tones(codes[1], info[1], info[1]["scene_balance"]["stock_gray_rgb"],
                                         sum(info[1]["scene_balance"]["stock_gray_rgb"])//3)).round(4).tolist(),
        "effects_mean_and_mid": effects, "sum_of_effects": deltas[:2].round(4).tolist(),
        "grouped_effect_projection_and_levels": (rows[1,1,0,0]-rows[(0,)*4])[:2].round(4).tolist(),
        "then_gray_inputs": (rows[1,1,1,0]-rows[1,1,0,0])[:2].round(4).tolist(),
        "then_gray_target": (rows[1,1,1,1]-rows[1,1,1,0])[:2].round(4).tolist(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chart", type=Path, help="RGB14 .npy with matching .json report")
    parser.add_argument("trial", type=Path)
    args = parser.parse_args()
    paths = [args.chart, args.trial]
    reports = [json.loads(path.with_suffix(".json").read_text()) for path in paths]
    print(json.dumps(measure(*(np.load(p, mmap_mode="r") for p in paths), reports), indent=2))
