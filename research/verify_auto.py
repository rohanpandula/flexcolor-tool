"""Compare recovered Auto calculations with the original arithmetic, offline."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import os

import numpy as np

from flexcolor.profiles import load_profile, image_setting
from flexcolor.scanner_fff import read_scanner_fff
from research.auto_level_histories import PUBLIC, sha256
from research.auto_level_regions import INSTALLER_SHA256
from research.native_auto import NativeAuto
from research.scanner_auto import replay, input_plane, decide, synchronized
from flexcolor.auto_levels import auto_levels
from research.auto_presets import controls


def verify(predicted, observed, device=0):
    for name in ["shadow", "highlight", "display", "gray"]:
        if list(observed[name]) != predicted[name]:
            raise AssertionError((name, predicted[name], observed[name]))
    if observed["line_buffers"] != (4 if device == 0 else 0):
        raise AssertionError("unexpected branch")
    allowed = set(range(0x11E6, 0x11EE)) | set(range(0x53E, 0x546))
    if "meter_xywh" in predicted and observed["meter_xywh"] != tuple(
        predicted["meter_xywh"]
    ):
        raise AssertionError(("crop", observed["meter_xywh"], predicted["meter_xywh"]))
    required = set(range(0x11E8, 0x11EE)) | set(range(0x540, 0x546))
    if not required <= set(observed["writes"]) <= allowed:
        raise AssertionError("unexpected correction write")
    if predicted["gray_target"] is not None:
        expected = [(k, predicted["gray_target"]) for k in predicted["gray"][1:]]
        if observed["points"] != expected:
            raise AssertionError((observed["points"], expected))


def archive(oracle, files):
    cases = {}
    for f in files:
        scan = read_scanner_fff(f, validate_14bit=False)
        data, model = input_plane(scan)
        outputs = []
        for i, item in enumerate(scan.all_settings):
            actual = replay(scan, i)
            c = item["ImageCorrection"]
            check = oracle.measure(
                data, c, crop=actual["crop_cm"], frame=actual["frame_cm"]
            )
            verify(actual, check)
            outputs.append(
                [
                    i,
                    actual["meter_xywh"],
                    check["shadow"],
                    check["highlight"],
                    check["gray"],
                    actual["gray_target"],
                ]
            )
        cases[f.name] = dict(
            sha256=sha256(f),
            model=model,
            preview_wh=list(data.shape[1::-1]),
            records=len(outputs),
            unique_meter_rectangles=len(set(r[1] for r in outputs)),
            negative_gray_constructions=sum(r[-1] is not None for r in outputs),
            decisions_sha256=hashlib.sha256(json.dumps(outputs).encode()).hexdigest(),
            selected=outputs[scan.current_ix],
        )
    return cases


def challenge(oracle, profiles):
    # Fix the extreme patches and change only the large middle field.
    scenes = []
    for middle in ([4800, 4000, 3100], [6900, 3200, 1600], [3500, 5200, 2800]):
        a = np.empty((21, 37, 3), dtype=np.uint16)
        a[:] = middle
        a[:, :5] = [11900, 8200, 6200]
        a[:, -5:] = [2200, 1800, 1120]
        scenes.append(a)
    standard = image_setting(load_profile(profiles / "Negative_RGB_standard.xml"))
    predictions = []
    outputs = []
    setups = []
    for path in sorted(profiles.glob("*.xml*")):
        c = image_setting(load_profile(path))
        if c and c.get("FilmType") == 1:
            setups.append(c)
    for c in setups:
        for a in scenes:
            pred = decide(a, c)
            observed = oracle.measure(a, c)
            verify(pred, observed)
            predictions.append(
                tuple(observed["shadow"][1:] + observed["highlight"][1:])
            )
            outputs.append(tuple(observed["gray"][1:]))
    cases = Counter()
    rng = np.random.default_rng(4062)
    # Independent sweeps of changed percentages, cast and shadow controls,
    # edge presence, quantization boundaries and unequal starting masters.
    for device in (0, 1):
        for i in range(128):
            w, h = [
                (15, 12),
                (16, 11),
                (27, 13),
                (25, 5),
                (10, 10),
                (7, 14),
                (31, 7),
                (9, 12),
            ][i % 8]
            a = rng.integers(800, 11400, size=(h, w, 3), dtype=np.uint16)
            lo, hi = [
                (0, 0),
                (-1, 5),
                (3, -1),
                (-2, -2),
                (6, 7),
                (-8, 1),
                (9, -5),
                (1, 0),
            ][(i // 2) % 8]
            c = dict(
                standard,
                AutoShadow=lo,
                AutoHighlight=hi,
                EnhancedShadow=bool(i % 2),
                RemoveCastHighlight=bool(i & 16),
                RemoveCastShadow=bool(i & 32),
                Gray=[128, *rng.integers(1, 255, 3).tolist()],
            )
            if device == 0:
                pred = decide(a, c)
            else:
                lv = auto_levels(
                    a,
                    method="histogram",
                    enhanced_shadow=c["EnhancedShadow"],
                    **controls(c),
                )
                pred = dict(
                    shadow=synchronized(c["Shadow"], lv.shadow, min),
                    highlight=synchronized(c["Highlight"], lv.highlight, max),
                    gray=c["Gray"],
                    gray_target=sum(c["Gray"][1:]) // 3,
                    display=[v >> 6 for v in (*lv.shadow, *lv.highlight)],
                )
            if i & 64:
                c["Shadow"] = [(pred["shadow"][0] & ~63) + 3, *c["Shadow"][1:]]
                c["Highlight"] = [(pred["highlight"][0] & ~63) + 4, *c["Highlight"][1:]]
                pred["shadow"][0] = c["Shadow"][0]
                pred["highlight"][0] = c["Highlight"][0]
            observed = oracle.measure(a, c, device)
            verify(pred, observed, device)
            cases["histogram" if device else "spatial"] += 1
    examples = []
    for name, img in [
        ("baseline", scenes[0]),
        ("warm", scenes[1]),
        ("cool", scenes[2]),
        ("brighter_edge_removed", scenes[0][:, :-5]),
    ]:
        q = oracle.measure(img, standard)
        examples.append(
            dict(
                label=name,
                shadow=q["shadow"],
                highlight=q["highlight"],
                gray=q["gray"],
                target=q["points"][0][1],
            )
        )
    return dict(
        setups=len(setups),
        scenes_each=len(scenes),
        comparisons=len(predictions),
        unique_six_endpoints=len(set(predictions)),
        unique_gray_inputs=len(set(outputs)),
        examples=examples,
        additional_control_trials=dict(cases),
    )


def report(oracle, profiles, scans):
    return dict(
        source=INSTALLER_SHA256,
        scope="Original Auto event arithmetic from 0x7016F2F7 to before control redraw at 0x7016EB0D, then negative Gray constructor. Stop on any mismatch or unexpected writes to the correction record.",
        supplied="Decoded RGB14 IFD2, geometry getters, correction fields, exact-integer default negative lookup, line storage. For device 1 only, supply already accumulated bins. No hardware, Win32 window, ICC correction, historical action inference or final image export.",
        verification="Matched all archived crop rectangles, all six unrounded endpoints, both master values, six display bytes and four Gray fields, plus three input/output control points on negatives. Checked required and permitted correction writes, Gamma, and the image description containing Exposure 12 and AdaptiveLight 0.",
        archive_key="index, metered XYWH, shadows, highlights, Gray, common negative target",
        files=scans,
        archive_decisions=sum(f["records"] for f in scans.values()),
        archive_negatives=sum(f["negative_gray_constructions"] for f in scans.values()),
        controlled=challenge(oracle, profiles),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profiles", type=Path, default=os.getenv("FLEXCOLOR_RE"))
    p.add_argument(
        "--public-samples", type=Path, default=os.getenv("FC_PUBLIC_SAMPLES")
    )
    p.add_argument("--genuine", type=Path, default=os.getenv("FC_SUPERIA_SAMPLE"))
    args = p.parse_args()
    if None in vars(args).values():
        p.error("provide --profiles, --public-samples and --genuine")
    oracle = NativeAuto(args.profiles / "FlexColor.dll")
    files = [args.public_samples / key for key in PUBLIC] + [args.genuine]
    print(
        json.dumps(
            report(oracle, args.profiles, archive(oracle, files)),
            allow_nan=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
