"""Replay the four inward searches on a prepared RGB14 negative preview.

Use the initialized zero Bleed, no forced output format and a supplied or
absent transient RGB reference. Returned trims precede the conversion to
physical units, aspect adjustments and integer metering bounds.
"""

from __future__ import annotations

from math import sqrt

import numpy as np
from research.border_line import classify_line


def _side(rows, scale, reference):
    depth = len(rows)
    missed = last = 0
    previous = False
    for k, line in enumerate(rows[: depth // 2], 1):
        vote = classify_line(
            line,
            scale_d0=scale,
            mode_f9=False,
            flag=False,
            line_index=k,
            last_border=last,
        )
        last = vote.last_border
        border = vote.border
        if border and all(reference):
            norm = max(1000, sqrt(sum(v * v for v in reference)))
            delta = sqrt(sum((a - b) ** 2 for a, b in zip(vote.mean, reference)))
            border = np.float32(100 * delta / norm) < 5
        if not border:
            missed += 1
        elif previous:
            missed = 0
        previous = border
        if k > depth // 3 and missed >= 9:
            # Bleed=0 still subtracts one row (0.5 + 0.5, then truncate).
            return max(0, k - missed - 1)
    return 0


def auto_trim(preview, scale, reference=(0, 0, 0)):
    """Predict left, top, right and bottom exclusions, in preview pixels."""
    x = np.asarray(preview)
    if (
        x.ndim != 3
        or x.shape[2] != 3
        or x.dtype.kind not in "iu"
        or min(x.shape[:2]) < 20
        or max(x.shape[:2]) > 1024
        or x.min() < 0
        or x.max() > 16383
        or type(scale) is not int
        or not 0 < scale <= 65535
        or len(reference) != 3
        or any(type(v) is not int or not 0 <= v <= 16383 for v in reference)
    ):
        raise ValueError(
            "expected RGB14 preview 20..1024 pixels, a positive scale word and RGB14 reference"
        )
    linear = (x.astype(np.int32) ** 2 // 16383).astype(np.uint16)
    clockwise = np.rot90(linear, -1)
    return tuple(
        _side(rows, scale, reference)
        for rows in (clockwise, linear, clockwise[::-1], linear[::-1])
    )


def crop_from_trims(shape, trims, frame):
    """A physical crop estimate given the frame size and the pixel exclusions."""
    h, w = shape[:2]
    fw, fh = frame
    left, t, r, b = trims
    if min(trims) < 0 or left + r >= w or t + b >= h or min(frame) <= 0:
        raise ValueError("invalid frame or exclusions")
    return tuple(
        float(np.float32(v))
        for v in (left * fw / w, t * fh / h, (w - r) * fw / w, (h - b) * fh / h)
    )
