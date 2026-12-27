"""Compare archived scanner Gray and Gradations fields to installed settings.

Run python3 -m research.gray_provenance with the handoff environment or
--profiles, --public-samples and --genuine. Read-only, no rendered output.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from typing import NamedTuple

from flexcolor.profiles import image_setting, load_profile
from flexcolor.scanner_fff import read_scanner_fff
from research.auto_level_histories import PUBLIC


class Fields(NamedTuple):
    film: int
    gray: tuple
    curves: tuple
    shadow: tuple
    highlight: tuple


def _digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as data:
        for chunk in iter(lambda: data.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fields(c):
    """Include every channel, the master slots and the full ordered point lists."""
    film, gray = c["FilmType"], tuple(c["Gray"])
    shadow, highlight = tuple(c["Shadow"]), tuple(c["Highlight"])
    curves = tuple(json.dumps(g, sort_keys=True, allow_nan=False) for g in c["Gradations"])
    if (type(film) is not int or film not in (0, 1, 2) or len(curves) != 7
            or any(len(v) != 4 or any(type(x) is not int for x in v)
                   for v in (gray, shadow, highlight))):
        raise ValueError("expected FilmType, four-slot Gray and endpoints, seven Gradations")
    return Fields(film, gray, curves, shadow, highlight)


def _summary(rows):
    return {
        "files": len(rows),
        "distinct_files": len({digest for digest, _ in rows}),
        "gray_master_128": sum(c["Gray"][0] == 128 for _, c in rows),
        "distinct_rgb_triplets": len({tuple(c["Gray"][1:]) for _, c in rows}),
        "equal_rgb": sum(len(set(c["Gray"][1:])) == 1 for _, c in rows),
        "both_cast_flags_on": sum(c["RemoveCastShadow"] is True and
                                  c["RemoveCastHighlight"] is True for _, c in rows),
        "both_auto_percentages_zero": sum(c["AutoShadow"] == c["AutoHighlight"] == 0
                                          for _, c in rows),
        "auto_gray_key": sum("AutoGray" in c for _, c in rows),
    }


def _profiles(directory):
    rows, generic = [], []
    for path in sorted(directory.glob("*.xml*")):
        c = image_setting(load_profile(path))
        if not c:
            continue
        rows.append((_digest(path), c))
        if path.name.startswith(("Negative_RGB_", "Negative_CMYK_")):
            generic.append(tuple(c["Gray"]))
    if not rows:
        raise ValueError("no installed image settings found")
    evidence = {
        "sha256_of_sorted_hex_digests": hashlib.sha256(
            "".join(sorted(key for key, _ in rows)).encode("ascii")
        ).hexdigest(),
        "files": len(rows),
        "distinct_files": len(dict(rows)),
        "by_film_type": {str(t): _summary([(d, c) for d, c in rows if c["FilmType"] == t])
                         for t in (0, 1, 2)},
        "generic_negative_rgb_cmyk_files": len(generic),
        "generic_negative_distinct_gray": [list(g) for g in sorted(set(generic))],
    }
    # Report file-level counts above but count duplicate profile content once
    # when comparing against a record. Preserve independent profiles that happen
    # to agree on only the fields considered here.
    return evidence, {digest: _fields(c) for digest, c in rows}


def _matches(record, profiles):
    same_type = {d: v for d, v in profiles.items() if v.film == record.film}
    same_gray = {d: v for d, v in same_type.items() if v.gray == record.gray}
    matches = {
        "rgb_only": sum(v.gray[1:] == record.gray[1:] for v in same_type.values()),
        "gray": len(same_gray),
        "all_curves_only": sum(v.curves == record.curves for v in same_type.values()),
        "gray_and_master_curve": sum(v.curves[0] == record.curves[0] for v in same_gray.values()),
        "gray_and_channel_curves": sum(v.curves[1:] == record.curves[1:] for v in same_gray.values()),
        "gray_and_all_curves": sum(v.curves == record.curves for v in same_gray.values()),
        "gray_curves_and_endpoints": sum(v == record for v in same_gray.values()),
    }
    if len(same_gray) == 1:
        matches["unique_gray_profile_sha256"] = next(iter(same_gray))
    return matches


def _history(corrections, profiles):
    groups = {}
    for index, correction in enumerate(corrections):
        groups.setdefault(_fields(correction), []).append(index)
    if not groups or len({row.film for row in groups}) != 1:
        raise ValueError("expected one consistent film type per scanner history")
    film, _, initial, shadow, highlight = next(iter(groups))
    return {
        "film_type": film,
        "records": len(corrections),
        "distinct_gray": len({row.gray for row in groups}),
        "ev_1_temperature_0_tint_0": sum(
            (c.get("EV"), c.get("ColorTemperature"), c.get("Tint")) == (1, 0, 0)
            for c in corrections
        ),
        "groups": [
            {
                "indexes": indexes, "gray": list(row.gray),
                "changed_curve_slots": [i for i in range(7) if row.curves[i] != initial[i]],
                "endpoints_changed": (row.shadow, row.highlight) != (shadow, highlight),
                "matches": _matches(row, profiles),
            }
            for row, indexes in groups.items()
        ],
    }


def report(profiles, public_samples, genuine):
    inventory, candidates = _profiles(profiles)
    files, seen = {}, set()
    sources = {name: public_samples / name for name in PUBLIC}
    sources["genuine-base-mode0.fff"] = genuine
    for name, path in sources.items():
        digest = _digest(path)
        if digest in seen:
            continue
        seen.add(digest)
        scan = read_scanner_fff(path, load_ifd0_pixels=False)
        files[name] = {
            "sha256": digest,
            "ifd0_sha256": hashlib.sha256(scan.mapped_ifd0_u16()).hexdigest(),
            "selected_index": scan.current_ix,
            **_history([r["ImageCorrection"] for r in scan.all_settings], candidates),
        }
    return {
        "limits": "Saved values show agreement only. These histories do not identify an Auto event.",
        "units": "FilmType 0 positive, 1 color negative, 2 monochrome negative. Gray is master, R, G, B.",
        "comparison": "Count distinct same-type profiles by hash. rgb_only ignores the Gray master. Gradations slot 0 is master, 1 through 6 are channels.",
        "groups": "Group equal Gray, seven complete Gradations, Shadow and Highlight. Changes are relative to record zero.",
        "profiles": inventory,
        "distinct_files": len(files),
        "distinct_ifd0_strips": len({s["ifd0_sha256"] for s in files.values()}),
        "history_records": sum(s["records"] for s in files.values()),
        "files": files,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    root = os.environ.get("FC_ORACLE_ROOT")
    parser.add_argument("--profiles", type=Path, default=os.environ.get("FLEXCOLOR_RE"))
    parser.add_argument("--public-samples", type=Path, default=os.environ.get(
        "FC_PUBLIC_SAMPLES", Path(root) / "public-samples" if root else None,
    ))
    parser.add_argument("--genuine", type=Path, default=(
        Path(root) / "rgb-fff-fixtures/genuine-base-mode0.fff" if root else None
    ))
    args = parser.parse_args()
    if None in vars(args).values():
        parser.error("supply --profiles, --public-samples and --genuine or the handoff environment")
    data = json.dumps(report(**vars(args)), indent=2, allow_nan=False)
    print(re.sub(r"\[[\s\d,]+\]", lambda m: json.dumps(json.loads(m[0])), data))
