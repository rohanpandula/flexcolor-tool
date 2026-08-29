"""Exact scanner-mosaic preprocessing specialized to the captured X5 setup."""

from __future__ import annotations

import math
from collections.abc import Sequence
from fractions import Fraction


__all__ = ("correct_green_plane", "correct_pixel_plane")

RING8 = (
    (-2, -2), (0, -2), (2, -2),
    (-2, 0), (2, 0),
    (-2, 2), (0, 2), (2, 2),
)
DIAGONAL4 = ((-1, -1), (1, -1), (-1, 1), (1, 1))
AXIAL4 = ((0, -2), (-2, 0), (2, 0), (0, 2))
HORIZONTAL2 = ((-1, 0), (1, 0))
VERTICAL2 = ((0, -1), (0, 1))
HORIZONTAL_K4 = ((-2, -1), (2, -1), (-2, 1), (2, 1))
VERTICAL_K4 = ((-1, -2), (1, -2), (-1, 2), (1, 2))
ROW6 = ((-2, -1), (0, -1), (2, -1), (-2, 1), (0, 1), (2, 1))
COL6 = ((-1, -2), (1, -2), (-1, 0), (1, 0), (-1, 2), (1, 2))
IMMEDIATE8 = (
    (-1, -1), (0, -1), (1, -1), (-1, 0),
    (1, 0), (-1, 1), (0, 1), (1, 1),
)

ISOLATION = 1900
LOWFLAG_LIMIT = 819
MAX_FACTOR = Fraction.from_float(0.9)
MEAN_LOW_FACTOR = Fraction.from_float(2.0 / 7.0)


def _values(window: Sequence[Sequence[int]], offsets) -> list[int]:
    return [window[3 + y][3 + x] for x, y in offsets]


def _plane_values(
    pixels: Sequence[Sequence[int]], x: int, y: int, offsets,
) -> list[int]:
    return [pixels[y + dy][x + dx] for dx, dy in offsets]


def _directional_gate(window: Sequence[Sequence[int]]) -> bool:
    ring = _values(window, RING8)
    diagonal = _values(window, DIAGONAL4)
    horizontal = _values(window, HORIZONTAL2)
    vertical = _values(window, VERTICAL2)
    horizontal_k = _values(window, HORIZONTAL_K4)
    vertical_k = _values(window, VERTICAL_K4)
    return (
        min(diagonal) >= min(ring)
        or 2 * sum(diagonal) >= sum(ring)
        or min(vertical) >= min(horizontal_k)
        or min(horizontal) >= min(vertical_k)
        or 2 * sum(vertical) >= sum(horizontal_k)
        or 2 * sum(horizontal) >= sum(vertical_k)
    )


def _confidence(values: Sequence[int]) -> bool:
    count = len(values)
    total = sum(values)
    variance_numerator = count * sum(value * value for value in values) - total * total
    return 4 * variance_numerator < (total + count) ** 2


def _stats(values: Sequence[int], robust: bool):
    original = [value for value in values if value or not robust]
    if not original:
        return None
    if robust:
        high1 = high2 = values[0]
        low1 = low2 = 65535
        for value in values:
            if not value:
                continue
            if high1 < value:
                high2, high1 = high1, value
            elif high2 < value:
                high2 = value
            if low1 > value:
                low2, low1 = low1, value
            elif low2 > value:
                low2 = value
        compare_low, compare_high = low1, high1
        used = sorted(original)
        if len(used) > 3:
            used = used[1:-1]
            compare_low, compare_high = low2, high2
    else:
        used = list(original)
        compare_low, compare_high = min(used), max(used)
    count = len(used)
    total = sum(used)
    mean = total / count
    variance = sum(value * value for value in used) / count - mean * mean
    sigma = math.sqrt(max(variance, 0.0))
    return used, mean, sigma, compare_low, compare_high


def _high_common_gate(center: int, stats) -> bool:
    _used, mean, sigma, low, high = stats
    first_high = math.trunc(0.9 * high) or ISOLATION
    if not (center <= low // 2 or center >= first_high):
        return False
    if not (
        center <= math.trunc((2.0 / 7.0) * mean)
        or center >= math.trunc(3.0 * mean)
    ):
        return False
    return (
        center <= math.trunc(mean - 3.0 * sigma)
        or center >= math.trunc(mean + 4.0 * sigma)
    )


def _high_directional_gate(window: Sequence[Sequence[int]], robust: bool) -> bool:
    diagonal = _stats(_values(window, DIAGONAL4), robust)
    ring = _stats(_values(window, RING8), robust)
    horizontal_k = _stats(_values(window, HORIZONTAL_K4), robust)
    vertical_k = _stats(_values(window, VERTICAL_K4), robust)
    if None in (diagonal, ring, horizontal_k, vertical_k):
        return False
    horizontal = _values(window, HORIZONTAL2)
    vertical = _values(window, VERTICAL2)
    return (
        diagonal[3] >= ring[3]
        or diagonal[1] >= ring[1]
        or min(vertical) >= horizontal_k[3]
        or min(horizontal) >= vertical_k[3]
        or sum(vertical) // 2 >= horizontal_k[1]
        or sum(horizontal) // 2 >= vertical_k[1]
    )


def _round_half_down(values: Sequence[int]) -> int:
    count = len(values)
    return (2 * sum(values) + count - 1) // (2 * count)


def _float_sum(values: Sequence[float]) -> float:
    total = 0.0
    for value in values:
        total += value
    return total


def _trim_mean(values: Sequence[float]) -> float:
    used = [value for value in values if value != 0.0]
    if not used:
        return 0.0
    total = _float_sum(used)
    count = len(used)
    if count > 3:
        total -= min(used) + max(used)
        count -= 2
    return total / count


def _trim_stats(values: Sequence[float]) -> tuple[float, float]:
    used = [value for value in values if value != 0.0]
    if not used:
        return 0.0, 0.0
    total = _float_sum(used)
    square_total = _float_sum([value * value for value in used])
    count = len(used)
    if count > 3:
        low, high = min(used), max(used)
        total -= low + high
        square_total -= low * low + high * high
        count -= 2
    mean = total / count
    sigma = math.sqrt(max(square_total / count - mean * mean, 0.0))
    return mean, sigma


def _pearson(left: Sequence[float], right: Sequence[float]) -> float:
    count = len(left)
    left_mean = _float_sum(left) / count
    right_mean = _float_sum(right) / count
    left_variance = max(
        _float_sum([value * value for value in left]) / count
        - left_mean * left_mean,
        0.0,
    )
    right_variance = max(
        _float_sum([value * value for value in right]) / count
        - right_mean * right_mean,
        0.0,
    )
    denominator = math.sqrt(left_variance * right_variance)
    if denominator == 0.0:
        return 0.0
    covariance = (
        _float_sum([a * b for a, b in zip(left, right)]) / count
        - left_mean * right_mean
    )
    return covariance / denominator


def _long_score(window: Sequence[Sequence[int]], candidate: int) -> float:
    col_mean = _trim_mean(_values(window, COL6))
    row_mean = _trim_mean(_values(window, ROW6))
    floor = 1.0 / 65535.0
    col_scale = candidate / (col_mean if col_mean >= 1.0 else floor)
    row_scale = candidate / (row_mean if row_mean >= 1.0 else floor)

    nw, north, ne, west, east, sw, south, se = _values(window, IMMEDIATE8)
    x_values = [
        float(nw), north * row_scale, float(ne), west * col_scale,
        east * col_scale, float(sw), south * row_scale, float(se),
        float(nw), float(ne), float(nw), float(ne),
        float(sw), float(se), float(sw), float(se),
    ]
    nw2, north2, ne2, west2, east2, sw2, south2, _se2 = _values(
        window, RING8,
    )
    kv = _values(window, VERTICAL_K4)
    kh = _values(window, HORIZONTAL_K4)
    y_values = [
        float(nw2), float(north2), float(ne2), float(west2),
        float(east2), float(sw2), float(south2), float(east2),
        kv[0] * col_scale, kv[1] * col_scale,
        kh[0] * row_scale, kh[1] * row_scale,
        kh[2] * row_scale, kh[3] * row_scale,
        kv[2] * col_scale, kv[3] * col_scale,
    ]

    x_mean, x_sigma = _trim_stats(x_values[:8])
    y_mean, y_sigma = _trim_stats(y_values)
    sigma_sum = x_sigma + y_sigma
    z_score = ((x_mean - y_mean) / sigma_sum) if sigma_sum else 0.0
    correlation = _pearson(x_values, y_values)

    residual_total = 0.0
    max_difference = 0.0
    max_intercept = 1.0
    root_two = math.sqrt(2.0)
    inverse_root_two = 1.0 / root_two
    for index in (0, 2, 4, 6, 1, 3, 5, 7):
        if y_values[index] < 1.0:
            continue
        difference = y_values[index] - x_values[index]
        residual_term = (
            inverse_root_two * difference if not index & 1 else difference
        )
        residual_total += residual_term
        max_difference = max(max_difference, -difference)
        intercept_delta = (
            root_two * residual_term if not index & 1 else residual_term
        )
        max_intercept = max(max_intercept, x_values[index] - intercept_delta)
    residual = residual_total * 0.125
    divisor = (root_two + 1.0) * 0.5

    x_zeros = sum(value == 0.0 for value in x_values[:8])
    y_zeros = sum(value == 0.0 for value in y_values)
    if not x_zeros and not y_zeros:
        z_squared = z_score * z_score
        weighted_residual = 5.0 * residual
        weighted_residual *= z_squared
        weighted_residual /= divisor
        base0 = x_mean - weighted_residual
        if base0 > 23405.0:
            return 65535.0
        term = 9.0 * z_squared
        if correlation <= 0.0:
            base = max_intercept
        else:
            term += 10.0 * correlation
            base = max(base0, max_intercept)
        cap = max(
            2.0 * max_difference,
            max_difference + sigma_sum,
            abs(z_score) * 50.0,
            2730.0,
            sigma_sum,
        )
        extra = min(cap, 10.0 * term * x_mean)
        return extra + max(base, max_intercept)

    base0 = x_mean - residual * z_score / divisor
    base = max(base0, x_mean + sigma_sum)
    term = (correlation + 2.0) * 0.25
    cap = max(sigma_sum, abs(z_score) * 50.0, 2730.0)
    extra = min(cap, 10.0 * term * x_mean)
    return base + extra


def _long_high_accepts(
    window: Sequence[Sequence[int]], center: int, common, diagonal,
) -> bool:
    estimator = _values(window, RING8) + _values(window, DIAGONAL4)
    used = [value for value in estimator if value]
    if len(used) > 3:
        used = sorted(used)[1:-1]
    if not used:
        return False
    candidate = _round_half_down(used)
    if center < _long_score(window, candidate):
        return False

    robust = any(
        window[3 + y][3 + x] == 0
        for y in range(-2, 3) for x in range(-2, 3)
    )
    ring = _stats(_values(window, RING8), robust)
    horizontal_k = _stats(_values(window, HORIZONTAL_K4), robust)
    vertical_k = _stats(_values(window, VERTICAL_K4), robust)
    if None in (ring, horizontal_k, vertical_k):
        return center >= math.trunc(5.0 * common[1])

    if center <= ring[4]:
        return True
    ring_limit = min(math.trunc(0.66 * ring[4]), 23405)
    horizontal = _values(window, HORIZONTAL2)
    vertical = _values(window, VERTICAL2)
    hard = (
        diagonal[4] <= ring_limit
        or diagonal[1] <= ring[1]
        or min(horizontal) + max(horizontal) + min(vertical) + max(vertical) <= 4
        or max(vertical) <= horizontal_k[4]
        or max(horizontal) <= vertical_k[4]
        or sum(vertical) // 2 <= horizontal_k[1]
        or sum(horizontal) // 2 <= vertical_k[1]
    )
    return not hard or center >= math.trunc(5.0 * common[1])


def _green_center_decision(
    window: Sequence[Sequence[int]],
) -> tuple[bool, int, bool] | None:
    center = window[3][3]
    diagonal = _values(window, DIAGONAL4)

    if center == 0:
        axial = _values(window, AXIAL4)
        if min(axial) < 950:
            return False, center, False
        if sum(value == 0 for value in _values(
            window, HORIZONTAL2 + VERTICAL2,
        )) > 2:
            return False, center, False
        estimator = axial + diagonal
        if not _confidence(estimator) or not _directional_gate(window):
            return False, center, False
        return True, sum(estimator) // 8, False

    left2 = window[3][1]
    if not (left2 < center and center > LOWFLAG_LIMIT):
        return None

    estimator = _values(window, RING8) + diagonal
    zero_count = sum(
        window[3 + y][3 + x] == 0
        for y in range(-2, 3) for x in range(-2, 3)
    )
    common = _stats(estimator, zero_count > 0)
    if common is None or not _high_common_gate(center, common):
        return False, center, False

    diagonal_stats = _stats(diagonal, zero_count > 0)
    if diagonal_stats is None:
        return False, center, False
    if center <= diagonal_stats[4]:
        if not _high_directional_gate(window, zero_count > 0):
            return False, center, False
        return True, math.trunc(common[1]), False

    if diagonal_stats[1] > 23405.0:
        return False, center, False
    horizontal = _values(window, HORIZONTAL2)
    vertical = _values(window, VERTICAL2)
    if (min(horizontal) == 0) + (min(vertical) == 0):
        multiplier = 5 - zero_count
        mean, sigma = diagonal_stats[1:3]
        if (
            center > math.trunc(diagonal_stats[4] + multiplier * sigma)
            and center > math.trunc(mean + multiplier * sigma)
            and center > math.trunc(mean)
        ):
            replacement = sorted(value for value in estimator if value)
            if len(replacement) > 3:
                replacement = replacement[1:-1]
            if not replacement:
                return False, center, False
            return True, _round_half_down(replacement), True

    if not _long_high_accepts(window, center, common, diagonal_stats):
        return False, center, False
    return True, math.trunc(common[1]), False


def _sigma_gate(total: int, square_total: int, count: int, center: int) -> bool:
    variance_numerator = count * square_total - total * total
    low = total - count * center
    if low >= 0 and low * low >= 9 * variance_numerator:
        return True
    high = count * (center + 1) - total
    return high > 0 and high * high > 16 * variance_numerator


def _lowflag_value(pixels: Sequence[Sequence[int]], x: int, y: int) -> int:
    center = pixels[y][x]
    radius2 = _plane_values(pixels, x, y, RING8)
    diagonals = _plane_values(pixels, x, y, DIAGONAL4)
    samples = radius2 + diagonals
    if any(abs(center - value) < ISOLATION for value in samples):
        return center

    count = len(samples)
    total = sum(samples)
    square_total = sum(value * value for value in samples)
    minimum, maximum = min(samples), max(samples)
    high1 = maximum * MAX_FACTOR.numerator // MAX_FACTOR.denominator or ISOLATION
    if center > minimum // 2 and center < high1:
        return center
    low2 = (
        total * MEAN_LOW_FACTOR.numerator
        // (count * MEAN_LOW_FACTOR.denominator)
    )
    if center > low2 and center < 3 * total // count:
        return center
    if not _sigma_gate(total, square_total, count, center):
        return center
    if center > max(diagonals):
        return center

    horizontal = _plane_values(pixels, x, y, HORIZONTAL2)
    vertical = _plane_values(pixels, x, y, VERTICAL2)
    horizontal_k = _plane_values(pixels, x, y, HORIZONTAL_K4)
    vertical_k = _plane_values(pixels, x, y, VERTICAL_K4)
    accepted = (
        min(diagonals) >= min(radius2)
        or 2 * sum(diagonals) >= sum(radius2)
        or min(vertical) >= min(horizontal_k)
        or min(horizontal) >= min(vertical_k)
        or 2 * sum(vertical) >= sum(horizontal_k)
        or 2 * sum(horizontal) >= sum(vertical_k)
    )
    return total // count if accepted else center


def _clip8(values: Sequence[int]) -> float:
    original = [value for value in values if value]
    if not original:
        return 0.0
    work = list(original)
    if len(work) > 2:
        work.remove(max(work))
    mean = sum(work) / len(work)
    sigma = math.sqrt(max(
        sum(value * value for value in work) / len(work) - mean * mean,
        0.0,
    ))
    if len(work) <= 3:
        return mean
    limit = mean + 1.5 * sigma
    selected = [value for value in original if value <= limit]
    return sum(selected) / len(selected)


def _family8_replacement(
    pixels: Sequence[Sequence[int]], x: int, y: int, zero_count: int,
) -> int:
    ring = _plane_values(pixels, x, y, RING8)
    value = _clip8(ring) if zero_count > 2 else _trim_mean(ring)
    return math.trunc(value)


def _correct_green_at(
    pixels: list[list[int]], x: int, y: int, phase0: int,
) -> None:
    phase = (phase0 + (x & 1) - 2 * (y & 1)) & 3
    if phase not in (1, 2):
        return
    window = [pixels[row][x - 3:x + 4] for row in range(y - 3, y + 4)]
    decision = _green_center_decision(window)
    if decision is None:
        pixels[y][x] = _lowflag_value(pixels, x, y)
        return
    writes, value, family12 = decision
    if not writes:
        return
    if not family12:
        pixels[y][x] = value
        return

    zero_count = sum(
        window[3 + dy][3 + dx] == 0
        for dy in range(-2, 3) for dx in range(-2, 3)
    )
    pixels[y][x] = value
    for dx, dy in ((-1, 0), (1, 0), (0, 1), (0, -1)):
        if pixels[y + dy][x + dx] == 0:
            pixels[y + dy][x + dx] = _family8_replacement(
                pixels, x + dx, y + dy, zero_count,
            )


def correct_green_plane(pixels: list[list[int]], phase0: int = 0) -> None:
    """Apply exact native phase-1/2 correction in-place and row-major."""
    if not 0 <= phase0 <= 3:
        raise ValueError("phase0 must be in 0..3")
    height = len(pixels)
    width = len(pixels[0]) if height else 0
    if width < 7 or height < 7 or any(len(row) != width for row in pixels):
        raise ValueError("pixels must be a rectangular plane at least 7x7")
    if any(not isinstance(value, int) or not 0 <= value <= 65535
           for row in pixels for value in row):
        raise ValueError("samples must be uint16 integers")
    for y in range(3, height - 3):
        for x in range(3, width - 3):
            _correct_green_at(pixels, x, y, phase0)


# Phase-0/3 correction.  These helpers intentionally retain the native
# family-8 naming and arithmetic separately from the phase-1/2 engine above:
# the two paths look similar but use different stencils, robust statistics,
# and long-score equations.
_NG_OUTER_CORNERS4 = ((-2, -2), (2, -2), (-2, 2), (2, 2))
_NG_CROSS4 = ((-1, 0), (0, -1), (0, 1), (1, 0))
_NG_KNIGHT8 = (
    (-1, -2), (1, -2), (-2, -1), (2, -1),
    (-2, 1), (2, 1), (-1, 2), (1, 2),
)
_NG_INTERSTITIAL12 = (
    (-1, -2), (1, -2),
    (-2, -1), (0, -1), (2, -1),
    (-1, 0), (1, 0),
    (-2, 1), (0, 1), (2, 1),
    (-1, 2), (1, 2),
)
_NG_NEIGHBOR_THRESHOLD = 950
_NG_SIMILARITY_THRESHOLD = 1900
_NG_LOW_CENTER_THRESHOLD = 819
_NG_HARD_LIMIT = 23405
_NG_FALLBACK_LIMIT = 2730.0
_NG_EPSILON = 1.1920928955078125e-7
_NG_HALF_DOWN_EPSILON = 0.49999988079071045


def _ng_population(values: Sequence[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    mean = sum(values) / len(values)
    variance = sum(value * value for value in values) / len(values) - mean * mean
    return mean, math.sqrt(max(variance, 0.0))


def _ng_trim_nonzero(values: Sequence[float]) -> list[float]:
    used = [value for value in values if value != 0.0]
    if len(used) > 3:
        used.remove(min(used))
        used.remove(max(used))
    return used


def _ng_trim_mean(values: Sequence[float]) -> float:
    used = _ng_trim_nonzero(values)
    return sum(used) / len(used) if used else 0.0


def _ng_clip8(values: Sequence[int]) -> float:
    original = [value for value in values if value]
    work = list(original)
    if len(work) > 2:
        work.remove(max(work))
    if not work:
        return 0.0
    mean, sigma = _ng_population(work)
    if len(work) <= 3:
        return mean
    selected = [value for value in original if value <= mean + 1.5 * sigma]
    return sum(selected) / len(selected)


def _ng_common_stats(
    window: Sequence[Sequence[int]], bright: bool,
) -> tuple[float, float, int, int] | None:
    values = _values(window, RING8)
    zero25 = any(
        window[y][x] == 0
        for y in range(1, 6) for x in range(1, 6)
    )
    robust = bright and zero25
    if robust:
        if any(value == 0 for value in values):
            nw, north, ne, west, east, sw, south, _se = values
            values = [nw, north, ne, west, east, sw, south, ne]
        nonzero = [value for value in values if value]
        used = _ng_trim_nonzero(values)
    else:
        used = list(values)
    if not used:
        return None
    mean, sigma = _ng_population(used)
    if not robust or len(nonzero) <= 3:
        return mean, sigma, min(used), max(used)

    high = values[0]
    second_high = values[0]
    low = 65535
    second_low = 65535
    for value in values:
        if value == 0:
            continue
        if high < value:
            second_high, high = high, value
        elif second_high < value:
            second_high = value
        if low > value:
            second_low, low = low, value
        elif second_low > value:
            second_low = value
    return mean, sigma, second_low, second_high


def _ng_common_gate(
    window: Sequence[Sequence[int]], center: int,
) -> tuple[bool, bool, tuple[float, float, int, int] | None]:
    left2 = window[3][1]
    bright = left2 < center and center > _NG_LOW_CENTER_THRESHOLD
    if not bright and abs(center - left2) < _NG_NEIGHBOR_THRESHOLD:
        return False, bright, None
    ring = _values(window, RING8)
    if not bright and any(
        abs(center - value) < _NG_SIMILARITY_THRESHOLD for value in ring
    ):
        return False, bright, None
    stats = _ng_common_stats(window, bright)
    if stats is None:
        return False, bright, None
    mean, sigma, low, high = stats
    high_gate = math.trunc(0.9 * high) or _NG_SIMILARITY_THRESHOLD
    if not (center <= low // 2 or center >= high_gate):
        return False, bright, stats
    if not (
        center <= math.trunc((2.0 / 7.0) * mean)
        or center >= math.trunc(3.0 * mean)
    ):
        return False, bright, stats
    if not (
        center <= math.trunc(mean - 3.0 * sigma)
        or center >= math.trunc(mean + 4.0 * sigma)
    ):
        return False, bright, stats
    return True, bright, stats


def _ng_direction_group_stats(
    values: Sequence[int], *, remove_zeros: bool, trim_extrema: bool,
) -> tuple[list[int], float, int, int] | None:
    used = [value for value in values if value or not remove_zeros]
    if trim_extrema and len(used) > 3:
        used.remove(min(used))
        used.remove(max(used))
    if not used:
        return None
    return used, sum(used) / len(used), min(used), max(used)


def _ng_direction_stats(window: Sequence[Sequence[int]], bright: bool):
    cross_values = _values(window, _NG_CROSS4)
    zero25 = any(
        window[y][x] == 0
        for y in range(1, 6) for x in range(1, 6)
    )
    cross_zeros = sum(value == 0 for value in cross_values)
    cross = _ng_direction_group_stats(
        cross_values, remove_zeros=bright, trim_extrema=False,
    )
    knight = _ng_direction_group_stats(
        _values(window, _NG_KNIGHT8),
        remove_zeros=bright,
        trim_extrema=bright and cross_zeros > 0,
    )
    corners = _ng_direction_group_stats(
        _values(window, _NG_OUTER_CORNERS4),
        remove_zeros=bright,
        trim_extrema=bright and zero25,
    )
    if cross is None or knight is None or corners is None:
        return None
    return cross, knight, corners


def _ng_pearson(left: Sequence[float], right: Sequence[float]) -> float:
    left_mean, left_sigma = _ng_population(left)
    right_mean, right_sigma = _ng_population(right)
    left_variance = left_sigma * left_sigma
    right_variance = right_sigma * right_sigma
    if left_variance < _NG_EPSILON or right_variance < _NG_EPSILON:
        return (
            1.0
            if left_variance < _NG_EPSILON and right_variance < _NG_EPSILON
            else 0.0
        )
    covariance = (
        sum(a * b for a, b in zip(left, right)) / len(left)
        - left_mean * right_mean
    )
    return max(-1.0, min(1.0, covariance / (left_sigma * right_sigma)))


def _ng_trim_stats(
    values: Sequence[float],
) -> tuple[float, float, float, float, int]:
    zeros = sum(value == 0.0 for value in values)
    used = _ng_trim_nonzero(values)
    if not used:
        return 0.0, 0.0, 0.0, 0.0, zeros
    mean, sigma = _ng_population(used)
    return mean, sigma, min(used), max(used), zeros


def _ng_high_stats(
    values: Sequence[float],
) -> tuple[float, float, float, float, int]:
    used = [value for value in values if value != 0.0]
    zeros = len(values) - len(used)
    if not used:
        return 0.0, -1.0, 0.0, 0.0, zeros
    mean, sigma = _ng_population(used)
    limit = mean + (3.0 if not zeros else 2.0) * sigma
    if len(used) >= 4 and max(used) > limit:
        used.remove(max(used))
        zeros += 1
        mean, sigma = _ng_population(used)
    return mean, sigma, min(used), max(used), zeros


def _ng_long_arrays(
    window: Sequence[Sequence[int]], candidate: int,
) -> tuple[list[float], list[float], float]:
    interstitial_mean = _ng_trim_mean(_values(window, _NG_INTERSTITIAL12))
    diagonal_mean = _ng_trim_mean(_values(window, DIAGONAL4))
    candidate_denominator = float(candidate) if candidate >= 1 else 1.0 / 65535.0
    diagonal_denominator = (
        diagonal_mean if diagonal_mean >= 1.0 else 1.0 / 65535.0
    )
    radius_scale = interstitial_mean / candidate_denominator
    diagonal_scale = interstitial_mean / diagonal_denominator

    nw, north, ne, west, east, sw, south, se = _values(
        window,
        ((-1, -1), (0, -1), (1, -1), (-1, 0),
         (1, 0), (-1, 1), (0, 1), (1, 1)),
    )
    x_values = [
        nw * diagonal_scale, float(north), ne * diagonal_scale,
        float(west), float(east), sw * diagonal_scale, float(south),
        se * diagonal_scale,
        nw * diagonal_scale, ne * diagonal_scale,
        nw * diagonal_scale, ne * diagonal_scale,
        sw * diagonal_scale, se * diagonal_scale,
        sw * diagonal_scale, se * diagonal_scale,
    ]
    nw2, north2, ne2, west2, east2, sw2, south2, _se2 = _values(
        window, RING8,
    )
    y_values = [
        nw2 * radius_scale, north2 * radius_scale, ne2 * radius_scale,
        west2 * radius_scale, east2 * radius_scale, sw2 * radius_scale,
        south2 * radius_scale, east2 * radius_scale,
        *(float(value) for value in _values(window, _NG_KNIGHT8)),
    ]
    return x_values, y_values, radius_scale


def _ng_residual_low(
    x_values: Sequence[float], y_values: Sequence[float],
) -> tuple[float, float]:
    total = 0.0
    minimum_intercept = 65535.0
    root_two = math.sqrt(2.0)
    for index in range(8):
        if x_values[index] == 0.0:
            continue
        difference = y_values[index] - x_values[index]
        total += difference / root_two if not index & 1 else difference
        minimum_intercept = min(
            minimum_intercept, 2.0 * x_values[index] - y_values[index],
        )
    return total * 0.125, minimum_intercept


def _ng_residual_high(
    x_values: Sequence[float], y_values: Sequence[float],
) -> tuple[float, float, float]:
    total = 0.0
    maximum_difference = 0.0
    maximum_intercept = 1.0
    root_two = math.sqrt(2.0)
    for index in range(8):
        if y_values[index] < 1.0:
            continue
        difference = y_values[index] - x_values[index]
        total += difference / root_two if not index & 1 else difference
        maximum_difference = max(maximum_difference, -difference)
        maximum_intercept = max(
            maximum_intercept, 2.0 * x_values[index] - y_values[index],
        )
    return total * 0.125, maximum_difference, maximum_intercept


def _ng_long_score(
    window: Sequence[Sequence[int]], *, high: bool, zero_center: bool = False,
) -> float:
    ring = _values(window, RING8)
    zero25 = sum(
        window[y][x] == 0
        for y in range(1, 6) for x in range(1, 6)
    )
    estimate = (
        _ng_trim_mean(ring)
        if zero_center or zero25 <= 2
        else _ng_clip8(ring)
    )
    candidate = math.trunc(estimate) & 0xFFFF
    x_values, y_values, radius_scale = _ng_long_arrays(window, candidate)
    correlation = _ng_pearson(x_values, y_values)
    stats = _ng_high_stats if high else _ng_trim_stats
    x_mean, x_sigma, _x_min, x_max, x_zeros = stats(x_values[:8])
    y_mean, y_sigma, y_min, _y_max, _y_zeros = stats(y_values)
    sigma_sum = x_sigma + y_sigma
    z_score = (
        math.nan if sigma_sum == 0.0
        else (x_mean - y_mean) / sigma_sum
    )
    divisor = (math.sqrt(2.0) + 1.0) * 0.5

    if high:
        residual, max_difference, max_intercept = _ng_residual_high(
            x_values, y_values,
        )
        if x_zeros:
            base = max(
                x_mean - residual * z_score / divisor,
                x_mean + sigma_sum,
            )
            cap = max(
                abs(z_score) * 50.0, _NG_FALLBACK_LIMIT, sigma_sum, 0.0,
            )
            extra = min(cap, 2.5 * (correlation + 2.0) * x_mean)
            spread = max(sigma_sum, x_max - y_min)
            extra = min(extra, 4.0 * spread, base)
            return (base + extra) / radius_scale

        base0 = x_mean - 5.0 * residual * z_score * z_score / divisor
        if base0 > _NG_HARD_LIMIT:
            return 65535.0
        term = 9.0 * z_score * z_score
        if correlation > 0.0:
            term += 10.0 * correlation
            base = max(base0, max_intercept)
        else:
            base = max(max_intercept, 2.0 * x_mean)
        cap = max(
            2.0 * max_difference,
            max_difference + sigma_sum,
            abs(z_score) * 50.0,
            _NG_FALLBACK_LIMIT,
            sigma_sum,
        )
        extra = min(cap, 10.0 * term * x_mean)
        return (extra + max(base, x_max)) / radius_scale

    residual, min_intercept = _ng_residual_low(x_values, y_values)
    if x_zeros:
        base = min(
            x_mean - residual * z_score / divisor,
            x_mean - sigma_sum,
        )
        term = 0.25 * (correlation + 2.0)
    else:
        base0 = x_mean - 5.0 * residual * z_score * z_score / divisor
        term = 9.0 * z_score * z_score
        if correlation > 0.0:
            term += 10.0 * correlation
            base = min(base0, min_intercept)
        else:
            base = min(0.5 * x_mean, -min_intercept)
    numerator = base - 10.0 * term * x_mean if base >= 96.0 else base
    return numerator / radius_scale


def _ng_zero_accepts(window: Sequence[Sequence[int]]) -> bool:
    axial = _values(window, AXIAL4)
    if min(axial) < _NG_NEIGHBOR_THRESHOLD:
        return False
    if sum(value == 0 for value in _values(window, _NG_CROSS4)) > 2:
        return False
    if not _confidence(axial):
        return False

    common_mean = sum(axial) / 4.0
    directions = _ng_direction_stats(window, bright=False)
    if directions is None:
        return False
    cross, knight, corners = directions
    if 0 > math.trunc(0.5 * corners[2]):
        return False
    if (
        cross[2] < knight[2]
        and cross[1] < knight[1]
        and math.trunc(3.0 * corners[1]) > common_mean
        and 0 < cross[2]
    ):
        return False
    score = _ng_long_score(window, high=False, zero_center=True)
    # E417 rejects only an ordered center > score result; NaN is accepted.
    return not (0 > score)


def _ng_high_accepts(
    window: Sequence[Sequence[int]], center: int,
    common: tuple[float, float, int, int], directions,
) -> tuple[bool, int, bool]:
    cross, knight, corners = directions
    if cross[1] > _NG_HARD_LIMIT:
        return False, center, False
    cross_zeros = sum(value == 0 for value in _values(window, _NG_CROSS4))
    if cross_zeros:
        multiplier = 5 - cross_zeros
        mean, sigma, _low, high = common
        if (
            center > math.trunc(mean + multiplier * sigma)
            and center > math.trunc(high + multiplier * sigma)
        ):
            zero25 = sum(
                window[y][x] == 0
                for y in range(1, 6) for x in range(1, 6)
            )
            ring = _values(window, RING8)
            value = (
                _ng_clip8(ring) if zero25 > 2 else _ng_trim_mean(ring)
            )
            return True, math.trunc(value), True

    if center < _ng_long_score(window, high=True):
        return False, center, False
    common_mean = common[0]
    direct = (
        center <= corners[3]
        or center <= math.trunc(0.5 * cross[2])
    )
    hard = (
        cross[3] <= min(math.trunc(0.66 * knight[3]), _NG_HARD_LIMIT)
        or knight[1] >= cross[1]
        or common_mean <= math.trunc(0.66 * corners[1])
    )
    if not direct and hard and center < math.trunc(5.0 * common_mean):
        return False, center, False
    return True, math.trunc(common_mean), False


def _ng_low_accepts(
    window: Sequence[Sequence[int]], center: int,
    common: tuple[float, float, int, int], directions,
) -> bool:
    cross, knight, corners = directions
    if center > math.trunc(0.5 * corners[2]):
        return False
    if (
        cross[2] < knight[2]
        and cross[1] < knight[1]
        and math.trunc(3.0 * corners[1]) > common[0]
        and center < cross[2]
    ):
        return False
    score = _ng_long_score(window, high=False)
    # 69AAE has the same unordered-accepting x87 comparison as E417.
    return not (center > score)


def _non_green_center_decision(
    window: Sequence[Sequence[int]],
) -> tuple[bool, int, bool]:
    center = window[3][3]
    if center == 0:
        if not _ng_zero_accepts(window):
            return False, center, False
        return True, sum(_values(window, AXIAL4)) // 4, False

    passed, bright, common = _ng_common_gate(window, center)
    if not passed or common is None:
        return False, center, False
    directions = _ng_direction_stats(window, bright)
    if directions is None:
        return False, center, False
    if center > common[3]:
        return _ng_high_accepts(window, center, common, directions)
    if not _ng_low_accepts(window, center, common, directions):
        return False, center, False
    return True, math.trunc(common[0]), False


def _correct_non_green_at(pixels: list[list[int]], x: int, y: int) -> None:
    window = [pixels[row][x - 3:x + 4] for row in range(y - 3, y + 4)]
    writes, value, family12 = _non_green_center_decision(window)
    if not writes:
        return
    pixels[y][x] = value
    if not family12:
        return
    for dx, dy in ((-1, 0), (1, 0), (0, 1), (0, -1)):
        if pixels[y + dy][x + dx] == 0:
            estimator = _plane_values(
                pixels, x + dx, y + dy, RING8 + DIAGONAL4,
            )
            pixels[y + dy][x + dx] = math.trunc(
                _ng_trim_mean(estimator) + _NG_HALF_DOWN_EPSILON,
            )


def correct_pixel_plane(pixels: list[list[int]], phase0: int = 0) -> None:
    """Apply native X5 pixel correction in-place in x-fast row-major order."""
    if not 0 <= phase0 <= 3:
        raise ValueError("phase0 must be in 0..3")
    height = len(pixels)
    width = len(pixels[0]) if height else 0
    if width < 7 or height < 7 or any(len(row) != width for row in pixels):
        raise ValueError("pixels must be a rectangular plane at least 7x7")
    if any(not isinstance(value, int) or not 0 <= value <= 65535
           for row in pixels for value in row):
        raise ValueError("samples must be uint16 integers")

    for y in range(3, height - 3):
        for x in range(3, width - 3):
            phase = (phase0 + (x & 1) - 2 * (y & 1)) & 3
            if phase in (1, 2):
                _correct_green_at(pixels, x, y, phase0)
            else:
                _correct_non_green_at(pixels, x, y)
