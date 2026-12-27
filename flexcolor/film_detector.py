"""Model the live scanner's color film detector on one prepared RGB14 area.

The observed capture path uses two-code bins over [120, 15000). Selection of
the sensor area, calibration and horizontal median filtering happen upstream.
The automatic vote distinguishes positive from color negative. A forced film
type in the user's settings can override it.
"""

from dataclasses import dataclass
import math

import numpy as np


_RGB = tuple[int, int, int]
_START, _STOP, _STEP = 120, 15000, 2
_BINS = (_STOP - _START) // _STEP


@dataclass(frozen=True)
class FilmDetection:
    """The two angles are in low, high order and truncated to whole degrees.

    Film type 1 means color negative, 0 means positive. When evidence fails,
    film_type, minimum and maximum are None. Low, high and votes remain
    available for diagnostics, including fallback values for sparse channels.
    """

    film_type: int | None
    low: _RGB
    high: _RGB
    minimum: _RGB | None
    maximum: _RGB | None
    valid_counts: _RGB
    angles: tuple[int, int]
    votes: int


def _f32(x):
    # Match a single-precision store, then promote for the next operation.
    return float(np.float32(x))


def _angle(rgb, reference):
    # 0x70277C80. Rounding the two lengths and the intermediate projection
    # independently can move a point across one of the integer thresholds.
    def length(v):
        return _f32(math.sqrt(_f32(sum(x * x for x in v))))

    projection = _f32(sum(x * y for x, y in zip(rgb, reference)) / length(rgb))
    cosine = _f32(projection / length(reference))
    # Exactly aligned RGB vectors can round to one float32 step above 1.
    radians = _f32(math.acos(min(1.0, cosine)))
    return int(radians * 90.0 / math.acos(0.0))


def _channel(samples):
    # 0x70384090. Bound the integer conversion scratch space on large scans.
    histogram = np.zeros(_BINS, dtype=np.int64)
    rows = max(1, 1_000_000 // samples.shape[1])
    for y in range(0, samples.shape[0], rows):
        block = samples[y:y + rows].astype(np.intp, copy=False)
        counts = np.bincount(block.ravel(), minlength=16384)
        histogram += counts[_START:_STOP].reshape(_BINS, _STEP).sum(axis=1)
    cumulative = histogram.cumsum()
    valid = int(cumulative[-1])

    def edge(permille):
        # 0x703842B0. With enough samples the loop advances one bin after
        # reaching the requested rank. Sparse channels use the scale itself.
        fraction = _f32(permille / 1000)
        if valid > samples.size // 30:
            rank = max(1, int(fraction * valid))
            index = int(cumulative.searchsorted(rank, side="left")) + 1
        else:
            index = int((_BINS - 1) * fraction)
        return _START + _STEP * index

    return valid, edge(0), edge(50), edge(950), edge(1000)


def detect_film(prepared_rgb14: np.ndarray) -> FilmDetection:
    """Measure one nonempty H×W×3 RGB14 area after scanner preprocessing."""
    pixels = np.asarray(prepared_rgb14)
    if (pixels.ndim != 3 or pixels.shape[2] != 3 or not pixels.size
            or pixels.dtype.kind not in "iu" or pixels.min() < 0 or pixels.max() > 16383):
        raise ValueError("expected nonempty integer RGB pixels in [0, 16383]")
    total = pixels.shape[0] * pixels.shape[1]
    if total > 0x7FFFFFFF:
        raise ValueError("area exceeds the detector's signed rank range")
    channels = [_channel(pixels[..., c]) for c in range(3)]
    counts, minimum, low, high, maximum = zip(*channels)

    # 0x70277900. These two reference vectors are specific to the detector.
    a = _angle(low, (1000, 400, 200))
    b = _angle(high, (1000, 525, 275))
    votes = sum((
        a < 8, b < 10, a + b < 18, a + b < 9,
        800 < low[0] < 12000, 300 < low[1] < 8000, 250 < low[2] < 5000,
        high[1] < 8000, high[2] < 5000,
    ))
    # 0x70277B52 checks the in-range percentage separately from the rank
    # fallback. A single usable channel suffices for this check.
    eligible = b < 90 and any(_f32(_f32(n * 100) / total) > 3.3 for n in counts)
    return FilmDetection(
        film_type=int(votes > 3) if eligible else None,
        low=low, high=high,
        minimum=minimum if eligible else None,
        maximum=maximum if eligible else None,
        valid_counts=counts, angles=(a, b), votes=votes,
    )
