"""Compare HutchColor transparency references against the shared X5/949 ICC.

Local, read-only. Supply the original ICC and a directory of ZIPs named
F45T__4001.zip etc. Names encode the original folder (F or K, format, T).
Do not extract any member to disk. Compare by patch ID, never by row order.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

import numpy as np

from flexcolor import x5_chart

ARCHIVE = "http://www.hutchcolor.com/HCT_data_files/"
FIELDS = ("XYZ_X", "XYZ_Y", "XYZ_Z", "LAB_L", "LAB_A", "LAB_B")
ARCHIVE_NAME = r"([FK](?:35|45|67)T)__([0-9]+(?:-[0-9]+)?(?:\.txt)?\.zip)"


def profile(path):
    rows, data = x5_chart._samples(x5_chart._tags(path)[b"CIED"], FIELDS)
    keys = [name for _, name in rows]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate profile keys")
    return keys, data


def parse(data, keys):
    lines = [s.strip().split() for s in data.decode("latin1").splitlines() if s.strip()]
    header = [s[0].upper() for s in lines]

    def get(name):
        return " ".join(lines[header.index(name)][1:]) if name in header else ""

    # Some older files in transmission directories have no type or say OTHER.
    # Keep their labels in the count and compare the numbers independently.
    if get("MEDIA_TYPE").upper() not in ("TRANSMISSION", "OTHER", ""):
        raise ValueError("expected transparency data")
    if (
        header.count("BEGIN_DATA_FORMAT") != 1
        or header.count("BEGIN_DATA") != 1
        or header.count("END_DATA") != 1
    ):
        raise ValueError("expected one data section")
    names = lines[header.index("BEGIN_DATA_FORMAT") + 1]
    if names != ["SAMPLE_ID", *FIELDS]:
        raise ValueError("unexpected color fields")
    values = {}
    for row in lines[header.index("BEGIN_DATA") + 1 : header.index("END_DATA")]:
        if len(row) != 7 or not re.fullmatch("[A-V][0-9]{1,2}", row[0]):
            raise ValueError("malformed sample")
        key = row[0][0] + str(int(row[0][1:]))
        if key in values:
            raise ValueError("repeated sample ID")
        values[key] = row[1:]
    if len(keys) != 528 or set(values) != set(keys):
        raise ValueError("different patch ID set")
    measured = np.array([values[k] for k in keys], dtype=float)
    if not np.isfinite(measured).all():
        raise ValueError("nonfinite measurements")
    return measured, {
        field: get(field)
        for field in (
            "MEDIA_MANUFACTURER",
            "MEDIA_CODE",
            "MEDIA_TYPE",
            "MEDIA_SIZE",
            "YEAR",
            "MONTH",
            "DAY",
        )
    }


def reference(path, keys):
    if not re.fullmatch(ARCHIVE_NAME, path.name):
        raise ValueError("unexpected archive name")
    with path.open("rb") as handle:
        data = handle.read(600001)
    if len(data) > 600000:
        raise ValueError("oversize archive")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        choices = [
            q
            for q in z.infolist()
            if not q.filename.startswith("__")
            and not q.is_dir()
            and not q.flag_bits & 1
            and 8000 < q.file_size < 500000
        ]
        if len(choices) != 1:
            raise ValueError("missing or ambiguous measurement file")
        raw = z.read(choices[0])
    measured, meta = parse(raw, keys)
    return measured, dict(
        meta,
        archive_sha256=hashlib.sha256(data).hexdigest(),
        url=ARCHIVE + path.name.replace("__", "/"),
    )


def regenerate(lab):
    """Reproduce CIED from HutchColor Lab. This is an empirical recipe."""
    # Format first. np.round uses a fast scaled algorithm that disagrees on ties.
    rounded = np.array([[float(f"{v:.2f}") for v in row] for row in lab])
    light, a, b = rounded.T
    y = (light + 16) / 116
    f = np.column_stack((y + a / 500, y, y - b / 200))
    linear = np.where(f > 6 / 29, f**3, 3 * (6 / 29) ** 2 * (f - 4 / 29))
    xyz = np.round(linear * [96.42, 100.0, 82.49], 2)
    return np.column_stack((xyz, rounded))


def compare(icc, directory):
    keys, target = profile(icc)
    matches, failed = [], []
    names = sorted(
        f for f in Path(directory).glob("*.zip") if re.fullmatch(ARCHIVE_NAME, f.name)
    )
    for path in names:
        try:
            measured, meta = reference(path, keys)
        except (ValueError, zipfile.BadZipFile, OSError, IndexError) as exc:
            failed.append([path.name, str(exc)[:80]])
            continue
        diff = abs(measured - target)
        close = diff <= 0.00500001
        equal = regenerate(measured[:, 3:]) == target
        matches.append(
            dict(
                **meta,
                xyz_max_error=round(float(diff[:, :3].max()), 6),
                lab_max_error=round(float(diff[:, 3:].max()), 6),
                xyz_rmse=round(float(np.sqrt(np.mean(diff[:, :3] ** 2))), 7),
                lab_rmse=round(float(np.sqrt(np.mean(diff[:, 3:] ** 2))), 7),
                xyz_matching_patches=int(close[:, :3].all(axis=1).sum()),
                lab_matching_patches=int(close[:, 3:].all(axis=1).sum()),
                direct_fields_within_half_unit=int(close.sum()),
                regenerated_lab_exact=int(equal[:, 3:].sum()),
                regenerated_xyz_exact=int(equal[:, :3].sum()),
                regenerated_patches_exact=int(equal.all(axis=1).sum()),
            )
        )
    if not matches:
        raise ValueError("no usable transparencies")
    ranked = sorted(matches, key=lambda m: (m["xyz_rmse"], m["lab_rmse"]))
    return dict(
        profile_sha256=x5_chart.X5_SHA256,
        n_zip=len(names),
        compared=len(matches),
        sources_by_media=dict(
            Counter(m["MEDIA_MANUFACTURER"] + " " + m["MEDIA_CODE"] for m in matches)
        ),
        rejected=failed,
        patch_count=len(keys),
        fields_per_patch=list(FIELDS),
        media_type_counts=dict(
            Counter(m["MEDIA_TYPE"] or "unspecified" for m in matches)
        ),
        regeneration="Round Lab to two decimals using Python format. Invert CIELAB with white (96.42, 100, 82.49), rounding XYZ to two decimals. Compare all six fields by ID with strict equality.",
        regenerated_all_exact=[
            m["url"] for m in matches if m["regenerated_patches_exact"] == len(keys)
        ],
        direct_rule="Per field absolute difference at most 0.005 plus 1e-8 to allow half-step rounding of the ICC's two decimal places.",
        direct_xyz_only=[
            m["url"] for m in matches if m["xyz_matching_patches"] == len(keys)
        ],
        five_closest_xyz=ranked[:5],
        best_lab=min(matches, key=lambda m: m["lab_rmse"])["url"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.profile, args.directory), allow_nan=False, indent=2))
