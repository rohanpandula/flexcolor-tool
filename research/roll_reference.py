"""Estimate relative clear-film RGB from other frames of a known roll."""
import csv
from pathlib import Path

import numpy as np


# The private meter index has two named, gain-corrected Sony rolls and one
# uncorrected Fuji roll. A day folder is insufficient to identify one roll.
_GROUPS = {
    "Sony named 2026-12-07-01": ("sony ilce-7cr", True),
    "Sony named 2026-12-07-02": ("sony ilce-7cr", True),
    "Fuji Pro Image 100": ("fujifilm gfx100 ii", False),
}
_MULTI = "multiple agreeing edges"
_SINGLE = "single edge, unconfirmed"
_STATUS = "Automatic base status"
_FLAT = "Relative flat fields applied"
_RGB = tuple("Per-light " + c for c in "RGB")
_REQUIRED = {"Set", "Camera", "Group", _STATUS, _FLAT, *_RGB}


def _read(index):
    rows = {}
    try:
        with Path(index).open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f, strict=True)
            fields = reader.fieldnames or []
            if len(set(fields)) != len(fields) or not _REQUIRED.issubset(fields):
                raise ValueError("expected a film meter index with unique column names")
            for row in reader:
                if None in row or None in row.values():
                    raise ValueError("incomplete or extra columns in film meter index")
                key = int(row["Set"])
                if key <= 0 or key in rows:
                    raise ValueError("invalid or duplicate set in film meter index")
                rows[key] = row
    except (csv.Error, OSError, UnicodeError) as exc:
        raise ValueError("cannot read film meter index") from exc
    return rows


def reference(index, target, camera, flat):
    """Return a leave-one-out base and diagnostics in the input's signal space.

    Each eligible frame contributes one measured RGB triple. Thresholds are
    empirical checks on these rolls, not independent bounds on accuracy.
    A fallback row has no measured base, so its flat flag records *non-use*.
    """
    if type(target) is not int or target < 1 or type(flat) is not bool:
        raise ValueError("expected a positive set number and a Boolean flat flag")
    rows = _read(index)
    if target not in rows:
        raise ValueError("target set missing from film meter index")
    selected = rows.pop(target)
    group = selected["Group"]
    if group not in _GROUPS:
        raise ValueError("roll reference requires a named Sony roll or Fuji Pro Image 100")
    if _GROUPS[group] != (camera, flat) or selected["Camera"] != camera:
        raise ValueError("camera or flat-field correction does not match the roll")
    if selected[_STATUS] not in (_SINGLE, _MULTI, "fallback"):
        raise ValueError("target failed capture checks or is outside the film meter sample")
    expected = "yes" if flat else "no"
    if selected[_STATUS] != "fallback" and selected[_FLAT] != expected:
        raise ValueError("target flat-field correction does not match the roll")

    donors = []
    for key, row in rows.items():
        if row["Group"] != group or row[_STATUS] not in (_SINGLE, _MULTI):
            continue
        if row["Camera"] != camera or row[_FLAT] != expected:
            raise ValueError("inconsistent camera or flat-field correction among roll donors")
        rgb = [float(row[c]) for c in _RGB]
        if not all(.01 < x < .98 for x in rgb):
            raise ValueError("invalid film meter RGB estimate")
        donors.append((key, row[_STATUS], rgb))

    n = len(donors)
    if n < 5:
        raise ValueError("need at least five other measured film edges on this roll")
    logs = np.log2([d[2] for d in donors])
    center = np.median(logs, axis=0)
    # A bad measurement in one channel disqualifies the whole RGB sample.
    keep = np.max(np.abs(logs-center), axis=1) <= 1/16
    count = int(keep.sum())
    if count < 5 or count * 4 < n * 3:
        raise ValueError("too few consistent film edges on this roll")
    center = np.median(logs[keep], axis=0)
    deviation = np.abs(logs[keep]-center)
    mad = np.median(deviation, axis=0)
    if mad.max() > .025 or deviation.max() > 1/16:
        raise ValueError("roll reference spread is too large")
    multiple = sum(status == _MULTI for (_, status, _), ok in zip(donors, keep) if ok)
    return np.exp2(center), dict(
        evidence="other frames on the same roll, estimated clear film",
        group=group, target_set=target, camera=camera, flat=flat,
        candidates=n, inliers=count, rejected=n-count,
        multiple_edges=multiple, single_edges=count-multiple,
        rejected_sets=sorted(k for (k, _, _), ok in zip(donors, keep) if not ok),
        mad_stops=mad.tolist(), max_abs_stops=deviation.max(axis=0).tolist(),
    )
