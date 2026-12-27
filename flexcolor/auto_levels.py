"""Crop measurements for the two recovered FlexColor Auto Levels branches.

This is a numerical model of the ordinary three-channel path. Device routing,
the source raster and any acquisition transforms have to be selected upstream.
See research/AUTO_LEVELS.md for applicability and counterexamples.
"""

from dataclasses import dataclass

import numpy as np

from .inversion import MAX_RGB14, _c519_outer_negative_lut


@dataclass(frozen=True)
class Levels:
    """Three RGB endpoints on each side, in the pre-histogram 14-bit domain."""

    shadow: tuple[int, int, int]
    highlight: tuple[int, int, int]


def _spatial(mapped):
    # 0x702DA910, 0x702DADB0, 0x702DADF0. Both divisions truncate.
    # Each intermediate sum is at most 3 * 16383 and fits in uint16.
    rows = (mapped[:, :-2] + mapped[:, 1:-1] + mapped[:, 2:]) // 3
    boxes = (rows[:-2] + rows[1:-1] + rows[2:]) // 3
    return boxes.min(axis=(0, 1)), boxes.max(axis=(0, 1))


def _histogram_edge(counts, percent, *, low):
    # 0x702AF300 stores the fraction as float32 before multiplying by
    # the pixel count. Walk until the cumulative count *exceeds* the rank.
    fraction = np.float32(0.008 if percent == 0 else max(0, percent) / 100)
    rank = int(int(counts.sum()) * float(fraction))
    bins = counts if low else counts[::-1]
    index = int(np.searchsorted(bins.cumsum(), rank, side="right"))
    return (index if low else 255 - index) << 6


def _measure(rgb14, table, method, shadow, highlight):
    height, width, _ = rgb14.shape
    if method == "histogram":
        counts = np.zeros((3, 256), dtype=np.int64)
    else:
        low = np.full(3, MAX_RGB14, dtype=np.int64)
        high = np.zeros(3, dtype=np.int64)
    # Bound peak scratch memory for large scans. Each valid 3x3 window
    # starts in exactly one strip, including the last two rows of a strip.
    step = max(1, 1_000_000 // width)
    overlap = 2 if method == "spatial" else 0
    for start in range(0, height - overlap, step):
        mapped = table[rgb14[start:start + step + overlap]]
        if method == "histogram":
            for c in range(3):
                counts[c] += np.bincount((mapped[..., c] >> 6).ravel(), minlength=256)
        else:
            a, b = _spatial(mapped)
            low = np.minimum(low, a)
            high = np.maximum(high, b)
    if method == "histogram":
        low = [_histogram_edge(row, shadow, low=True) for row in counts]
        high = [_histogram_edge(row, highlight, low=False) for row in counts]
    return list(map(int, low)), list(map(int, high))


def auto_levels(
    rgb14: np.ndarray, *, method: str = "spatial",
    auto_shadow: int = 0, auto_highlight: int = 0,
    remove_cast_shadow: bool = True, remove_cast_highlight: bool = True,
    enhanced_shadow: bool = False, negative: bool = True,
) -> Levels:
    """Measure one already-cropped scanner raster. No saved anchors are read.

    Spatial mode uses smoothed extrema. Histogram mode uses 256 bins with
    independent low/high tail fractions. Positive identity mapping is provided
    for historical controls. Refuse unusable spans instead of making up levels.
    """
    if method not in ("spatial", "histogram"):
        raise ValueError("method must be spatial or histogram")
    if any(type(v) is not bool for v in (
        remove_cast_shadow, remove_cast_highlight, enhanced_shadow, negative,
    )):
        raise ValueError("Auto Levels switches must be Boolean")
    if not negative and enhanced_shadow:
        raise ValueError("EnhancedShadow requires a negative")
    if any(type(p) is not int or not -100 <= p < 100 for p in (auto_shadow, auto_highlight)):
        raise ValueError("Auto percentages must be integers between -100 and 99")
    source = np.asarray(rgb14)
    if (source.ndim != 3 or source.shape[2] != 3 or min(source.shape[:2]) < 3
            or source.dtype.kind not in "ui" or source.min() < 0 or source.max() > MAX_RGB14):
        raise ValueError("expected at least 3x3 integer RGB pixels in [0, 16383]")
    table = (_c519_outer_negative_lut(enhanced_shadow=enhanced_shadow)
             if negative else np.arange(MAX_RGB14 + 1, dtype=np.uint16))
    low, high = _measure(source, table, method, auto_shadow, auto_highlight)

    # 0x702DBFCA..0x702DC142. Both offsets use the original shared or
    # per-channel span. Signed integer division truncates toward zero.
    if not remove_cast_shadow:
        low = [min(low)] * 3
    if not remove_cast_highlight:
        high = [max(high)] * 3
    for i, (a, b) in enumerate(zip(low, high)):
        if method == "spatial" or auto_shadow < -1:
            low[i] = max(0, a + int((b - a) * auto_shadow / 100))
        if method == "spatial" or auto_highlight < -1:
            high[i] = min(MAX_RGB14, b - int((b - a) * auto_highlight / 100))
        if a >= b or low[i] >= high[i]:
            raise ValueError(
                f"no usable {'RGB'[i]} channel span. Try a wider crop or less clipping"
            )
    return Levels(tuple(low), tuple(high))
