"""One RGB14 line through the 4.8.9.1 crop classifier (0x70277490).

Inputs are the prepared samples and caller state, before assembling a frame.
A border vote does not by itself identify a clear patch of negative film.
"""

from dataclasses import dataclass
from operator import index

import numpy as np

from flexcolor.film_detector import _angle


@dataclass(frozen=True)
class BorderLine:
    border: bool
    mean: tuple[int, int, int]
    last_border: int
    left: int
    right: int
    angle: int | None


def _edge(line, threshold, mid):
    # 70278040, 702781F0. In each direction search outward from the
    # midpoint for ten consecutive white pixels, then back towards center.
    if mid >= 10:
        white = (line[:mid] > 15000).all(axis=1)
        ends = np.flatnonzero(
            np.lib.stride_tricks.sliding_window_view(white, 10).all(1)
        )
        start = int(ends[-1]) if ends.size else 0
    else:
        start = 0
    runs, sums = [0] * 3, [0] * 3
    for i in range(start, len(line)):
        for c, v in enumerate(line[i]):
            if threshold < v < 15000:
                runs[c] += 1
                sums[c] += int(v)
            else:
                runs[c] = sums[c] = 0
        if max(runs) >= 8 and sum(sums) >= 1000:
            return i
    return len(line) - 1


def classify_line(
    line, *, scale_d0, mode_f9, flag, line_index, last_border, start=0, width=None
):
    """Return a line vote, RGB means, updated state and detector diagnostics.

    Supply the physical scale field +D0, mode byte +F9, second argument flag,
    current line +48 and previous strong-border line +50. Edges are absolute
    offsets in the original line. The angular test is skipped on early rejects.
    """
    data = np.asarray(line)
    start = index(start)
    if data.ndim != 2:
        raise ValueError("expected a two-dimensional RGB14 line")
    width = len(data) - start if width is None else index(width)
    line_index, last_border = index(line_index), index(last_border)
    if (
        data.shape[1] != 3
        or data.dtype.kind not in "iu"
        or not 0 <= start < start + width <= len(data) <= 21845
        or data.min() < 0
        or data.max() > 16383
        or not 0 < scale_d0 <= np.finfo(np.float32).max
    ):
        raise ValueError("expected an RGB14 line, in-bounds span and positive scale")

    data = data[start : start + width]
    threshold = 60 if mode_f9 else 120
    left = _edge(data, threshold, width // 2)
    right = width - _edge(data[::-1], threshold, width - width // 2)
    span = right - left
    early = span < float(np.float32(scale_d0)) / 25
    if not early:
        white = np.count_nonzero((data[left:right] >= 15000).all(axis=1))
        early = white > span // 30

    # Clamp the detected ends separately, then inset and shorten the window.
    low = min(left, width // 8)
    high = max(right, (7 * width) // 8)
    offset = low + width // 16
    n = high - low - width // 8
    pixels = data[offset : offset + n].astype(np.float64)
    sums = pixels.sum(axis=0)
    mean = tuple(int(s / n) for s in sums)
    angle = None
    border = True
    if not early:
        variance = ((pixels * pixels).sum(axis=0) - sums * sums / n) / n
        sigma = np.sqrt(np.maximum(0.0, variance))
        cv = [100.0 * float(s) / max(750, v) for s, v in zip(sigma, mean)]
        angle = _angle(mean, (1000, 525, 275)) if any(mean) else 0
        floor = 70 if mode_f9 else 120
        if angle < 9 and mean[0] > 4000:
            strong = sum(cv) < 12
        else:
            smooth = max(cv) < 2 or max(sigma) < 15
            dim = sum(v // 3 for v in mean) <= 2 * floor
            strong = smooth and ((not flag and angle <= 27) or dim)
        if strong:
            last_border = line_index
        recent = line_index - last_border < 5 and sum(cv) < 8
        border = bool(max(mean) < floor or strong or recent)
    return BorderLine(border, mean, last_border, start + left, start + right, angle)
