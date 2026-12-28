"""Upper bound for standard negative previews under independent scanner gains.

Applies to the candidate linear field, ordinary square-root encoding, the
4x/8x reduction and ordinary 3x3 scanner Auto. No rendering settings are fitted.
"""
from __future__ import annotations

import numpy as np

from flexcolor import inversion as inv
from flexcolor.auto_negative import _crop

TOP = 16383
MAX_OFFSET = 128
GAIN = (1/16, 2.)


def window_extrema(signal, factor, rect):
    """Min/max of linear means covering complete preview windows."""
    a = np.asarray(signal)
    if (a.ndim != 3 or a.shape[2] != 3 or a.dtype.kind != "f" or
            not np.isfinite(a).all() or a.min() < 0 or a.max() > 1e6):
        raise ValueError("expected finite nonnegative RGB scanner signal counts")
    if type(factor) is not int or factor not in (4, 8):
        raise ValueError("expected preview reduction 4 or 8")
    h, w = np.array(a.shape[:2])//factor
    if min(h, w) < 3:
        raise ValueError("need at least one complete 3x3 preview window")
    blocks = a[:h*factor, :w*factor].reshape(h, factor, w, factor, 3)
    means = _crop(blocks.mean(axis=(1, 3), dtype=np.float64), rect)
    rows = means[:, :-2] + means[:, 1:-1] + means[:, 2:]
    avg = (rows[:-2] + rows[1:-1] + rows[2:])/9
    return avg.min(axis=(0, 1)), avg.max(axis=(0, 1))


def _standard_child():
    gray = (94, 92, 90)
    lut = inv._c519_single_point_lut
    global_tone = lut(*inv._C519_GLOBAL_NEGATIVE_POINT)
    children = [lut(g, 92)[lut(*p)[global_tone]]
                for p, g in zip(inv._C519_CHANNEL_NEGATIVE_POINTS, gray)]
    # Allow for nonmonotone children. The final rising-slope limiter can
    # only decrease a value. At the upper endpoint the host can bypass them.
    upper = np.maximum.accumulate(children, axis=1)
    upper[:, -1] = TOP
    return upper


def _transfer(x):
    return TOP * (1 - np.clip(x/TOP, 0., 1.))**5


def ceiling(signal, factor, rect, sample, *, intervals=1024):
    """Bound each sampled RGB8 component across all gains and offsets.

    signal and sample use pre-offset linear counts at nominal exposure.
    rect is the Auto measurement rectangle in reduced preview coordinates.
    The sample can be any set of pixels from that same linear field.
    """
    if type(intervals) is not int or not 1 <= intervals <= 8192:
        raise ValueError("invalid number of exposure intervals")
    low, high = window_extrema(signal, factor, rect)
    pixels = np.asarray(sample)
    if (pixels.ndim < 2 or pixels.shape[-1] != 3 or pixels.size == 0 or
            not np.isfinite(pixels).all() or np.min(pixels) < 0):
        raise ValueError("expected nonnegative samples")
    # Factor out (1 - pedestal/TOP)^5. After division, the effective gain
    # is g/(1 - pedestal/TOP). Two counts cover square-root rounding and
    # five cover three integer truncations after scaling. See RAW_AUTO.md.
    grid = np.geomspace(GAIN[0], GAIN[1]/(1-MAX_OFFSET/TOP), intervals+1)
    child = _standard_child()
    result = np.empty(pixels.shape, dtype=np.uint8)
    for channel in range(3):
        bins, index = np.unique(np.floor(pixels[..., channel]), return_inverse=True)
        peak = np.zeros(len(bins))
        for chunk in range(0, intervals, 32):
            left = grid[chunk:chunk+32][:intervals-chunk, None]
            right = grid[chunk+1:chunk+33, None]
            # Lower bounds for both endpoints via convexity. Decreasing
            # either endpoint can only raise the normalized pixel.
            shadow = np.maximum(0., _transfer(right*high[channel]+2) - 5)
            bright = np.maximum(0., _transfer(right*low[channel]+2) - 5)
            numerator = _transfer(left*bins-2) + .001 - shadow
            span = bright - shadow
            ratio = np.divide(numerator, span, out=np.ones_like(numerator), where=span > 0)
            peak = np.maximum(peak, ratio.max(axis=0))
        # Include the host float32 normalization before the truncation.
        code = np.minimum(TOP, np.ceil(TOP*np.minimum(1., peak)+.01)).astype(int)
        result[..., channel] = (child[channel, code] >> 6)[index].reshape(pixels.shape[:-1])
    return result
