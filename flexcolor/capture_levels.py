"""Separate film-detection and level-setting calculations for scanner capture."""

from math import sqrt

import numpy as np

from .auto_levels import Levels
from .film_detector import FilmDetection
from .inversion import MAX_RGB14


def prepare_detector_rows(linear14: np.ndarray) -> np.ndarray:
    """Five-wide horizontal medians with replicated valid edge medians.

    Assumes the row has already received any device offset and gain correction.
    The ordinary median path is at 0x70278CB0. Operate on strips to bound
    the temporary array produced by selecting the middle value.
    """
    data = np.asarray(linear14)
    if (data.ndim != 3 or data.shape[2] != 3 or not data.size or data.shape[1] < 5
            or data.dtype.kind not in "iu" or data.min() < 0 or data.max() > MAX_RGB14):
        raise ValueError("detector needs integer RGB14 with at least five columns")
    out = np.empty(data.shape, dtype=np.uint16)
    step = max(1, 500_000 // data.shape[1])
    for y in range(0, len(data), step):
        strip = out[y:y+step]
        windows = np.lib.stride_tricks.sliding_window_view(data[y:y+step], 5, axis=1)
        strip[:, 2:-2] = np.partition(windows, 2, axis=-1)[..., 2]
        strip[:, :2] = strip[:, 2:3]
        strip[:, -2:] = strip[:, -3:-2]
    return out


def capture_levels(
    detection: FilmDetection, *, negative: bool, auto_shadow: int = 0,
    auto_highlight: int = 0, remove_cast_shadow: bool = True,
    remove_cast_highlight: bool = True,
) -> Levels:
    """Convert detector extrema to endpoints after automatic or forced film choice.

    This is the distinct 0x702D87A0 route. Here positive percentages move
    endpoints before cast sharing and negative percentages have no effect.
    """
    if any(type(v) is not bool for v in (negative, remove_cast_shadow, remove_cast_highlight)):
        raise ValueError("capture switches must be Boolean")
    if any(type(p) is not int or not -128 <= p <= 127 for p in (auto_shadow, auto_highlight)):
        raise ValueError("capture percentages must be signed bytes")
    if detection.minimum is None or detection.maximum is None:
        raise ValueError("insufficient valid detector samples")
    low, high = [], []
    for a, b in zip(detection.minimum, detection.maximum):
        if not 0 <= a <= b <= MAX_RGB14:
            raise ValueError("no usable detector span")
        if negative:
            lo = int(MAX_RGB14 * (1 - b / MAX_RGB14)**5)
            hi = int(MAX_RGB14 * (1 - a / MAX_RGB14)**5)
        else:
            lo, hi = (int(MAX_RGB14 * sqrt(v / MAX_RGB14)) for v in (a, b))
        length = hi - lo
        low.append(lo + min(100, max(0, auto_shadow)) * length // 100)
        high.append(hi - min(100, max(0, auto_highlight)) * length // 100)
    if not remove_cast_shadow:
        low = [min(low)] * 3
    if not remove_cast_highlight:
        high = [max(high)] * 3
    if any(a >= b for a, b in zip(low, high)):
        raise ValueError("unusable capture levels, reduce clipping or change crop")
    return Levels(tuple(low), tuple(high))
