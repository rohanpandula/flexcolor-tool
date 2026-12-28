"""Offline replay of X5 / 949 line calibration in the archived R185 firmware.

See X5_TIMING.md. Requires actual calibration-line readings or an explicit
simulation. A negative, an ICC file and an image histogram cannot supply them.
All timing results use the scanner's count scale. No device access.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from operator import index

# Index by the one-based line mode minus one, in the X5 / 949 initialization path.
MIN_COUNT = (128, 64, 43, 32)
SCALE = (6, 6, 8, 10)
MAX_COUNT = 4095


def _integer(value: int, lower: int, upper: int) -> int:
    if isinstance(value, bool) or not lower <= index(value) <= upper:
        raise ValueError(f"Expected an integer from {lower} to {upper}, got {value!r}")
    return index(value)


def timing(mode: int, count: int) -> int:
    """Return the timing value reported for a line mode and integration count."""
    i = _integer(mode, 1, 4) - 1
    count = _integer(count, MIN_COUNT[i], MAX_COUNT)
    return (64 * count * SCALE[i]) // 10 + 11


def adaptive_count(mode: int, count: int, percent: int) -> int:
    """Positive AdaptiveLight only. Zero bypasses this entire adjustment."""
    t = timing(mode, count)
    percent = _integer(percent, 0, 255)
    if percent == 0:
        return count
    requested = t * (100 + percent) // 100
    # All possible positive requests for these modes exceed the UI range.
    i = index(mode) - 1
    result = (requested * 10 // SCALE[i] - 11) // 64
    return min(MAX_COUNT, max(MIN_COUNT[i], result))


def line_peak(samples: Iterable[int]) -> int:
    """Largest 14-bit reading from the selected interleaved 16-bit RGB span."""
    return max(_integer(s, 0, 65535) >> 2 for s in samples)


@dataclass(frozen=True)
class Calibration:
    count: int
    reported_timing: int
    passes: int
    error: int | None


def calibrate(
    mode: int,
    read_peak: Callable[[int], int],
    *,
    scale_percent: int = 0,
) -> Calibration:
    """Replay an enabled uninterrupted calibration using a 14-bit peak per count.

    The callback is called again on every iteration, including repeat counts.
    A missing or zero peak cannot determine the next count. The optional
    scale_percent is a separate firmware post-loop field, distinct from
    AdaptiveLight. Treat results with an error code as unsuccessful.
    """
    lower = MIN_COUNT[_integer(mode, 1, 4) - 1]
    scale_percent = _integer(scale_percent, 0, 1000)
    count = lower
    stable = 0
    error = None
    for iteration in range(1, 22):
        peak = _integer(read_peak(count), 1, 16383)
        if 14750 <= peak <= 15250:
            stable += 1
            if stable == 2:
                break
            continue
        stable = 0
        if peak >= 15783:
            count //= 2
        else:
            # Firmware stores the quotient in a 16-bit register before clipping.
            updated = (count * 15000 // peak) & 0xffff
            if updated == count and iteration > 1:
                updated = (updated + (1 if peak < 14750 else -1)) & 0xffff
            count = updated
        count = min(MAX_COUNT, max(lower, count))
        if count == MAX_COUNT and peak < 14750:
            error = 13
            break
        if count == lower and 15250 < peak < 15783:
            error = 12
            break
    if iteration > 20:
        error = 10
    if scale_percent:
        count = min(MAX_COUNT, max(lower, count * scale_percent // 100))
    return Calibration(count, timing(mode, count), iteration, error)


def dark_sample(samples: Iterable[int]) -> int:
    """Sixth lowest raw word in one channel's selected dark calibration span."""
    from heapq import nsmallest

    low = nsmallest(6, (_integer(s, 0, 65535) for s in samples))
    if len(low) < 6:
        raise ValueError("Dark calibration requires at least six samples per channel")
    return low[-1]


def dark_step(offset: int, sample: int) -> tuple[int, int | None]:
    """Return the next offset and optional error for a single dark channel."""
    offset = _integer(offset, 0, MAX_COUNT)
    sample = _integer(sample, 0, 65535)
    if sample > 500:
        offset -= (sample - 450) // 5
    elif sample < 400:
        offset += (450 - sample) // 5
    if offset < 0:
        return 0, 14
    if offset > MAX_COUNT:
        return MAX_COUNT, 15
    return offset, None


def host_limit_request(
    model: int, mode: int, reported_timing: int, *, shutter: int, preference: int = -1
) -> int | None:
    """Conditional host cap before window encoding. None means no new request.

    For models 15 (X5) and 12 (949) only. A returned value in the UI's
    special range up to 2000 cannot be treated as a direct time request.
    """
    if model not in (12, 15):
        raise ValueError("Expected X5 (15) or 949 (12)")
    mode = _integer(mode, 1, 4)
    reported_timing = _integer(reported_timing, 0, 0x7fffffff)
    preference = _integer(preference, -0x80000000, 0x7fffffff)
    if _integer(shutter, 0, 255) or preference == 0:
        return None
    ceiling = (8000 if model == 15 else 12000) if preference < 0 else preference
    limit = ceiling // mode
    return limit if 0 < limit < reported_timing else None
