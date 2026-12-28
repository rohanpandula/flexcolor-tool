"""Audit saved legacy endpoint bytes against measured 3F previews, offline.

This reader is specific to the four pinned files. Parse B4C5 without using
C519 to find any fields. C519 then supplies the saved crop and Auto controls
and is compared independently to the decoded bytes. No record labels Auto.
"""

import argparse
import json
import os
from pathlib import Path
import re
import struct

import numpy as np

from flexcolor.scanner_fff import read_scanner_fff
from research.auto_level_histories import CROP, PUBLIC, controls, measure, sha256

METHODS = ("spatial", "histogram")


def decode(data):
    """Return the selected index and (Gamma, byte offset, 12 bytes) per record."""
    if not data or len(data) < 8:
        raise ValueError("missing legacy settings")
    selected, count = struct.unpack_from(">II", data)
    if not 0 <= selected < count <= 100:
        raise ValueError("unexpected record count or selection")
    pos, result = 8, []
    for _ in range(count):
        size = int.from_bytes(data[pos : pos + 4], "big")
        pos += 4
        if not 48 <= size <= len(data) - pos:
            raise ValueError("invalid legacy record length")
        record = data[pos : pos + size]
        # Version, terminated name, empty Info, flags and two date records.
        j = record.index(b"\x00", 1) + 1
        if (
            record[0] != 1
            or j + 36 > size
            or record[j : j + 9] != bytes(8) + b"\x09"
            or record[j + 35] != 11
        ):
            raise ValueError("unexpected record layout")
        j += 36
        for _ in range(7):
            if j + 5 > size or record[j : j + 3] != b"\x00\x03\x01":
                raise ValueError("unexpected curve marker")
            points = struct.unpack_from(">H", record, j + 3)[0]
            if not 2 <= points <= 256:
                raise ValueError("invalid curve length")
            j += 7 + 6 * points
        if j + 18 > size or record[j : j + 2] != bytes(2):
            raise ValueError("invalid settings after curves")
        gamma = struct.unpack_from(">f", record, j + 2)[0]
        result.append((gamma, pos + j + 6, record[j + 6 : j + 18]))
        pos += size
    return selected, result


def legacy_fields(triplets):
    if len(triplets) != 12:
        raise ValueError("expected four legacy triplets")
    return {
        "Shadow": [x << 6 for x in triplets[::3]],
        "Gray": list(triplets[1::3]),
        "Highlight": [x << 6 for x in triplets[2::3]],
    }


def check(path, pinned):
    if sha256(path) != pinned["sha256"]:
        raise ValueError("expected the archived scanner fixture")
    scan = read_scanner_fff(path, validate_14bit=False)
    ix, rows = decode(scan.legacy_settings)
    history = scan.all_settings
    if ix != scan.current_ix or len(rows) != len(history):
        raise ValueError("history selection or length differs")
    crops = [tuple(r["ImageDescription"][k] for k in CROP) for r in history]
    frame = max(
        ((r, b) for left, top, r, b in crops if left == top == 0 and r and b),
        key=lambda size: size[0] * size[1],
        default=None,
    )
    preview = scan.preview_rgb16 >> 2
    samples, predictions, cache = [], {m: [] for m in METHODS}, {}
    for i, (gamma, offset, raw) in enumerate(rows):
        c = history[i]["ImageCorrection"]
        fields = legacy_fields(raw)
        if float(np.float32(c["Gamma"])) != gamma or any(fields[k] != c[k] for k in fields):
            raise ValueError(f"legacy and XML disagree at record {i}")
        settings = controls(c)
        key = (crops[i], tuple(settings.items()))
        if key not in cache:
            cache[key] = measure(preview, crops[i], frame, settings)
        estimate = cache[key]
        # Ignore master and Gray when scoring endpoints. Each score has six channels.
        observed = [*raw[3::3], *raw[5::3]]
        samples.append(
            dict(
                index=i,
                offset=offset,
                saved_rgb8=observed,
                gray_rgb8=list(raw[4::3]),
                xywh=estimate["xywh"],
            )
        )
        for method in METHODS:
            predictions[method].append(estimate[method])

    actual = np.array([s["saved_rgb8"] for s in samples])
    methods = {}
    detail = {0}
    for method in METHODS:
        values = np.array(predictions[method])
        diff = abs((values >> 6) - actual)
        closest = np.flatnonzero(diff.sum(axis=1) == diff.sum(axis=1).min()).tolist()
        matches = np.flatnonzero((diff == 0).all(axis=1)).tolist()
        detail.update(closest[:1])
        detail.update(matches)
        methods[method] = dict(
            closest_indexes=closest,
            exact_byte_indexes=matches,
            exact_channels=int((diff == 0).sum()),
            exact_rgb14_indexes=np.flatnonzero((values == (actual << 6)).all(axis=1)).tolist(),
        )
    for i in sorted(detail):
        for method in METHODS:
            predicted = [int(x) for x in predictions[method][i]]
            samples[i][method + "_rgb14"] = predicted
            samples[i][method + "_minus_saved_bytes"] = [
                (x >> 6) - int(y) for x, y in zip(predicted, actual[i])
            ]
        if i:
            samples[i]["previous_gray_rgb8"] = samples[i - 1]["gray_rgb8"]
    return dict(
        sha256=pinned["sha256"],
        records=len(rows),
        selected=ix,
        methods=methods,
        examples=[samples[i] for i in sorted(detail)],
    )


def report(public, genuine):
    pins = json.loads(Path(__file__).with_name("auto_level_histories.json").read_text())["files"]
    paths = {name: Path(public) / name for name in PUBLIC}
    paths["genuine-base-mode0.fff"] = Path(genuine)
    files = {name: check(path, pins[name]) for name, path in paths.items()}
    counts = {}
    for method in METHODS:
        results = [f["methods"][method] for f in files.values()]
        counts[method + "_exact_channels"] = sum(r["exact_channels"] for r in results)
        for kind in ("exact_byte", "exact_rgb14"):
            counts[f"{method}_{kind}_records"] = sum(len(r[kind + "_indexes"]) for r in results)
    return dict(
        scope="Four archived scans. Histories can repeat. No record identifies Auto. No inference of rounding in the live program.",
        layout="B4C5 length-delimited records parsed independently. Float32 Gamma followed by master, R, G, B byte triplets of shadow, gray, highlight. In C519 the endpoints equal 64 times these bytes and Gray is unchanged.",
        test="Use C519 crop and controls, estimated frame dimensions and stored RGB16 preview shifted right two. Score RGB shadows then highlights. Byte scores shift predictions right six. Closest by sum of absolute byte errors. Include index 0, first closest and all exact matches.",
        checked_records=sum(f["records"] for f in files.values()),
        **counts,
        files=files,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", default=os.getenv("FC_PUBLIC_SAMPLES"))
    parser.add_argument("--genuine", default=os.getenv("FC_SUPERIA_SAMPLE"))
    args = parser.parse_args()
    if not args.public or not args.genuine:
        parser.error("supply --public and --genuine")
    text = json.dumps(report(args.public, args.genuine), indent=2, allow_nan=False)
    print(
        re.sub(
            r"\[[-\d,\s]+\]",
            lambda m: " ".join(m[0].split()).replace("[ ", "[").replace(" ]", "]"),
            text,
        )
    )
