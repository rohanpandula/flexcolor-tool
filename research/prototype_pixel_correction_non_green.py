#!/usr/bin/env python3
"""Research port of FlexColor 4.8.9 CPixelCorrection phases 0 and 3.

This is specialized to the captured X5/949 runtime object used by scanner-FFF
rendering.  It intentionally remains separate from the production renderer
until its whole-plane differential is complete.
"""

from __future__ import annotations

import argparse
import math
import random
import struct
from collections.abc import Sequence


RING8 = (
    (-2, -2), (0, -2), (2, -2),
    (-2, 0), (2, 0),
    (-2, 2), (0, 2), (2, 2),
)
OUTER_CORNERS4 = ((-2, -2), (2, -2), (-2, 2), (2, 2))
AXIAL4 = ((0, -2), (-2, 0), (2, 0), (0, 2))
DIAGONAL4 = ((-1, -1), (1, -1), (-1, 1), (1, 1))
CROSS4 = ((-1, 0), (0, -1), (0, 1), (1, 0))
KNIGHT8 = (
    (-1, -2), (1, -2), (-2, -1), (2, -1),
    (-2, 1), (2, 1), (-1, 2), (1, 2),
)
INTERSTITIAL12 = (
    (-1, -2), (1, -2),
    (-2, -1), (0, -1), (2, -1),
    (-1, 0), (1, 0),
    (-2, 1), (0, 1), (2, 1),
    (-1, 2), (1, 2),
)

NEIGHBOR_THRESHOLD = 950
SIMILARITY_THRESHOLD = 1900
LOW_CENTER_THRESHOLD = 819
HARD_LIMIT = 23405
FALLBACK_LIMIT = 2730.0
EPSILON = 1.1920928955078125e-7
HALF_DOWN_EPSILON = 0.49999988079071045


def _values(window: Sequence[Sequence[int]], offsets) -> list[int]:
    return [window[3 + dy][3 + dx] for dx, dy in offsets]


def _population(values: Sequence[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    mean = sum(values) / len(values)
    variance = sum(value * value for value in values) / len(values) - mean * mean
    return mean, math.sqrt(max(variance, 0.0))


def _trim_nonzero(values: Sequence[float]) -> list[float]:
    used = [value for value in values if value != 0.0]
    if len(used) > 3:
        used.remove(min(used))
        used.remove(max(used))
    return used


def _trim_mean(values: Sequence[float]) -> float:
    used = _trim_nonzero(values)
    return sum(used) / len(used) if used else 0.0


def _clip8(values: Sequence[int]) -> float:
    """Native family-8 clipped mean used only by the nonzero retry."""
    original = [value for value in values if value]
    work = list(original)
    if len(work) > 2:
        work.remove(max(work))
    if not work:
        return 0.0
    mean, sigma = _population(work)
    if len(work) <= 3:
        return mean
    selected = [value for value in original if value <= mean + 1.5 * sigma]
    return sum(selected) / len(selected)


def _common_stats(
    window: Sequence[Sequence[int]], center: int, bright: bool,
) -> tuple[float, float, int, int] | None:
    values = _values(window, RING8)
    zero25 = any(
        window[y][x] == 0
        for y in range(1, 6) for x in range(1, 6)
    )
    robust = bright and zero25
    if robust:
        # 0x70563xxx retry bug: if RING8 itself contains a zero, native
        # duplicates NE2 and omits SE2 before rejecting zeros/extrema.
        if any(value == 0 for value in values):
            nw, north, ne, west, east, sw, south, _se = values
            values = [nw, north, ne, west, east, sw, south, ne]
        nonzero = [value for value in values if value]
        used = _trim_nonzero(values)
    else:
        used = list(values)
    if not used:
        return None
    mean, sigma = _population(used)
    if not robust or len(nonzero) <= 3:
        return mean, sigma, min(used), max(used)

    # The robust helper retains runner-up extrema for later threshold and
    # high/low routing, but seeds both maxima from element zero.  Therefore a
    # first-element global maximum remains ``second_high`` (62C3B..62C96).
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


def _common_gate(
    window: Sequence[Sequence[int]], center: int,
) -> tuple[bool, bool, tuple[float, float, int, int] | None]:
    left2 = window[3][1]
    bright = left2 < center and center > LOW_CENTER_THRESHOLD
    if not bright and abs(center - left2) < NEIGHBOR_THRESHOLD:
        return False, bright, None
    ring = _values(window, RING8)
    if not bright and any(
        abs(center - value) < SIMILARITY_THRESHOLD for value in ring
    ):
        return False, bright, None
    stats = _common_stats(window, center, bright)
    if stats is None:
        return False, bright, None
    mean, sigma, low, high = stats
    high_gate = math.trunc(0.9 * high) or SIMILARITY_THRESHOLD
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


def _zero_confidence(values: Sequence[int]) -> bool:
    """Exact 69E72 condition: trunc(mean - 2*population_sigma) >= 0."""
    count = len(values)
    total = sum(values)
    variance_numerator = count * sum(value * value for value in values) - total * total
    # Truncation toward zero accepts every value strictly greater than -1.
    return 4 * variance_numerator < (total + count) ** 2


def _direction_group_stats(
    values: Sequence[int], *, remove_zeros: bool, trim_extrema: bool,
) -> tuple[list[int], float, int, int] | None:
    used = [value for value in values if value or not remove_zeros]
    if trim_extrema and len(used) > 3:
        used.remove(min(used))
        used.remove(max(used))
    if not used:
        return None
    return used, sum(used) / len(used), min(used), max(used)


def _direction_stats(
    window: Sequence[Sequence[int]], bright: bool,
) -> tuple[
    tuple[list[int], float, int, int],
    tuple[list[int], float, int, int],
    tuple[list[int], float, int, int],
] | None:
    cross_values = _values(window, CROSS4)
    zero25 = any(
        window[y][x] == 0
        for y in range(1, 6) for x in range(1, 6)
    )
    cross_zeros = sum(value == 0 for value in cross_values)
    cross = _direction_group_stats(
        cross_values, remove_zeros=bright, trim_extrema=False,
    )
    knight = _direction_group_stats(
        _values(window, KNIGHT8),
        remove_zeros=bright,
        trim_extrema=bright and cross_zeros > 0,
    )
    corners = _direction_group_stats(
        _values(window, OUTER_CORNERS4),
        remove_zeros=bright,
        trim_extrema=bright and zero25,
    )
    if cross is None or knight is None or corners is None:
        return None
    return cross, knight, corners


def _pearson(left: Sequence[float], right: Sequence[float]) -> float:
    left_mean, left_sigma = _population(left)
    right_mean, right_sigma = _population(right)
    left_variance = left_sigma * left_sigma
    right_variance = right_sigma * right_sigma
    if left_variance < EPSILON or right_variance < EPSILON:
        return 1.0 if left_variance < EPSILON and right_variance < EPSILON else 0.0
    covariance = (
        sum(a * b for a, b in zip(left, right)) / len(left)
        - left_mean * right_mean
    )
    return max(-1.0, min(1.0, covariance / (left_sigma * right_sigma)))


def _trim_stats(values: Sequence[float]) -> tuple[float, float, float, float, int]:
    zeros = sum(value == 0.0 for value in values)
    used = _trim_nonzero(values)
    if not used:
        return 0.0, 0.0, 0.0, 0.0, zeros
    mean, sigma = _population(used)
    return mean, sigma, min(used), max(used), zeros


def _high_stats(values: Sequence[float]) -> tuple[float, float, float, float, int]:
    used = [value for value in values if value != 0.0]
    zeros = len(values) - len(used)
    if not used:
        return 0.0, -1.0, 0.0, 0.0, zeros
    mean, sigma = _population(used)
    if len(used) >= 4 and max(used) > mean + (3.0 if not zeros else 2.0) * sigma:
        used.remove(max(used))
        zeros += 1
        mean, sigma = _population(used)
    return mean, sigma, min(used), max(used), zeros


def _long_arrays(
    window: Sequence[Sequence[int]], candidate: int,
) -> tuple[list[float], list[float], float]:
    interstitial_mean = _trim_mean(_values(window, INTERSTITIAL12))
    diagonal_mean = _trim_mean(_values(window, DIAGONAL4))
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
    knights = _values(window, KNIGHT8)
    y_values = [
        nw2 * radius_scale, north2 * radius_scale, ne2 * radius_scale,
        west2 * radius_scale, east2 * radius_scale, sw2 * radius_scale,
        south2 * radius_scale,
        # Native indexing bug at 0x7056DAxx duplicates E2 and omits SE2.
        east2 * radius_scale,
        *(float(value) for value in knights),
    ]
    return x_values, y_values, radius_scale


def _residual_low(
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


def _residual_high(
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


def _long_score(
    window: Sequence[Sequence[int]], *, high: bool, zero_center: bool = False,
) -> float:
    ring = _values(window, RING8)
    zero25 = sum(
        window[y][x] == 0
        for y in range(1, 6) for x in range(1, 6)
    )
    # Literal zero enters a distinct D51D copy and always trims.  Nonzero
    # family-8 uses the clipped estimator only when the fixed 5x5 count > 2.
    estimate = _trim_mean(ring) if zero_center or zero25 <= 2 else _clip8(ring)
    candidate = math.trunc(estimate) & 0xFFFF
    x_values, y_values, radius_scale = _long_arrays(window, candidate)
    correlation = _pearson(x_values, y_values)
    stats = _high_stats if high else _trim_stats
    x_mean, x_sigma, x_min, x_max, x_zeros = stats(x_values[:8])
    y_mean, y_sigma, y_min, _y_max, _y_zeros = stats(y_values)
    sigma_sum = x_sigma + y_sigma
    if sigma_sum == 0.0:
        z_score = math.nan
    else:
        z_score = (x_mean - y_mean) / sigma_sum
    divisor = (math.sqrt(2.0) + 1.0) * 0.5

    if high:
        residual, max_difference, max_intercept = _residual_high(
            x_values, y_values,
        )
        if x_zeros:
            base = max(
                x_mean - residual * z_score / divisor,
                x_mean + sigma_sum,
            )
            cap = max(abs(z_score) * 50.0, FALLBACK_LIMIT, sigma_sum, 0.0)
            extra = min(cap, 2.5 * (correlation + 2.0) * x_mean)
            spread = max(sigma_sum, x_max - y_min)
            extra = min(extra, 4.0 * spread, base)
            return (base + extra) / radius_scale

        base0 = x_mean - 5.0 * residual * z_score * z_score / divisor
        if base0 > HARD_LIMIT:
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
            FALLBACK_LIMIT,
            sigma_sum,
        )
        extra = min(cap, 10.0 * term * x_mean)
        return (extra + max(base, x_max)) / radius_scale

    residual, min_intercept = _residual_low(x_values, y_values)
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


def _zero_accepts(window: Sequence[Sequence[int]]) -> bool:
    axial = _values(window, AXIAL4)
    if min(axial) < NEIGHBOR_THRESHOLD:
        return False
    if sum(value == 0 for value in _values(window, CROSS4)) > 2:
        return False
    if not _zero_confidence(axial):
        return False

    common_mean = sum(axial) / 4.0
    directions = _direction_stats(window, bright=False)
    if directions is None:
        return False
    cross, knight, corners = directions
    center = 0
    if center > math.trunc(0.5 * corners[2]):
        return False
    if (
        cross[2] < knight[2]
        and cross[1] < knight[1]
        and math.trunc(3.0 * corners[1]) > common_mean
        and center < cross[2]
    ):
        return False
    score = _long_score(window, high=False, zero_center=True)
    # E417 compares center to score and rejects only when the ordered result
    # is center > score.  An unordered x87 result (NaN) therefore accepts.
    return not (center > score)


def _high_accepts(
    window: Sequence[Sequence[int]], center: int,
    common: tuple[float, float, int, int],
    directions,
) -> tuple[bool, int, bool]:
    cross, knight, corners = directions
    if cross[1] > HARD_LIMIT:
        return False, center, False
    cross_zeros = sum(value == 0 for value in _values(window, CROSS4))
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
            value = _clip8(ring) if zero25 > 2 else _trim_mean(ring)
            return True, math.trunc(value), True

    if center < _long_score(window, high=True):
        return False, center, False
    common_mean = common[0]
    direct = (
        center <= corners[3]
        or center <= math.trunc(0.5 * cross[2])
    )
    hard = (
        cross[3] <= min(math.trunc(0.66 * knight[3]), HARD_LIMIT)
        or knight[1] >= cross[1]
        or common_mean <= math.trunc(0.66 * corners[1])
    )
    if not direct and hard and center < math.trunc(5.0 * common_mean):
        return False, center, False
    return True, math.trunc(common_mean), False


def _low_accepts(
    window: Sequence[Sequence[int]], center: int,
    common: tuple[float, float, int, int],
    directions,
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
    score = _long_score(window, high=False)
    # 69AAE uses the same unordered-accepting x87 comparison as E417.
    return not (center > score)


def correct_non_green_center(
    window: Sequence[Sequence[int]], phase: int,
) -> tuple[bool, int, bool]:
    """Return ``(write_center, value, use_family8_multiwrite)``.

    ``window`` is a live 7x7 view around a phase-0/3 center.  The third
    result identifies the only route that can also repair L/R/D/U zeros.
    """
    if phase not in (0, 3):
        raise ValueError("non-green phase must be 0 or 3")
    if len(window) != 7 or any(len(row) != 7 for row in window):
        raise ValueError("window must be 7x7")
    if any(
        not isinstance(value, int) or not 0 <= value <= 65535
        for row in window for value in row
    ):
        raise ValueError("samples must be uint16 integers")

    center = window[3][3]
    if center == 0:
        if not _zero_accepts(window):
            return False, center, False
        return True, sum(_values(window, AXIAL4)) // 4, False

    passed, bright, common = _common_gate(window, center)
    if not passed or common is None:
        return False, center, False
    directions = _direction_stats(window, bright)
    if directions is None:
        return False, center, False
    if center > common[3]:
        return _high_accepts(window, center, common, directions)
    if not _low_accepts(window, center, common, directions):
        return False, center, False
    return True, math.trunc(common[0]), False


def _plane_values(
    pixels: Sequence[Sequence[int]], x: int, y: int, offsets,
) -> list[int]:
    return [pixels[y + dy][x + dx] for dx, dy in offsets]


def _round_family12(values: Sequence[int]) -> int:
    return math.trunc(_trim_mean(values) + HALF_DOWN_EPSILON)


def correct_non_green_plane(
    pixels: list[list[int]], phase0: int = 0,
) -> None:
    """Apply native phase-0/3 correction in-place, x-fast row-major."""
    if not 0 <= phase0 <= 3:
        raise ValueError("phase0 must be in 0..3")
    height = len(pixels)
    width = len(pixels[0]) if height else 0
    if width < 7 or height < 7 or any(len(row) != width for row in pixels):
        raise ValueError("pixels must be a rectangular plane at least 7x7")
    if any(
        not isinstance(value, int) or not 0 <= value <= 65535
        for row in pixels for value in row
    ):
        raise ValueError("samples must be uint16 integers")

    for y in range(3, height - 3):
        for x in range(3, width - 3):
            phase = (phase0 + (x & 1) - 2 * (y & 1)) & 3
            if phase not in (0, 3):
                continue
            window = [
                pixels[row][x - 3:x + 4]
                for row in range(y - 3, y + 4)
            ]
            write, value, multiwrite = correct_non_green_center(window, phase)
            if not write:
                continue
            pixels[y][x] = value
            if not multiwrite:
                continue
            # 0x70566BF7 then 66DEF/66FEC/671FE/6741D: C,L,R,D,U.
            for dx, dy in ((-1, 0), (1, 0), (0, 1), (0, -1)):
                if pixels[y + dy][x + dx] == 0:
                    estimator = _plane_values(
                        pixels, x + dx, y + dy, RING8 + DIAGONAL4,
                    )
                    pixels[y + dy][x + dx] = _round_family12(estimator)


def _differential(dll: str, capture: str, cases: int, seed: int) -> None:
    from unicorn import UC_HOOK_MEM_WRITE
    from unicorn.x86_const import UC_X86_REG_EIP

    from research.emulate_pixel_correction import (
        PIXELS,
        PixelCorrectionOracle,
        capture_state,
    )

    base_object, base_descriptor, _, _ = capture_state(capture)
    obj, descriptor = bytearray(base_object), bytearray(base_descriptor)
    for offset, value in ((4, 7), (8, 7), (0x74, 14)):
        struct.pack_into("<I", obj, offset, value)
    for offset, value in ((8, 7), (0xC, 7), (0x18, 14)):
        struct.pack_into("<I", descriptor, offset, value)
    oracle = PixelCorrectionOracle(dll)
    writes: list[int] = []

    def record(uc, _access, address, size, _value, _data):
        if address <= PIXELS + 48 < address + size:
            writes.append(uc.reg_read(UC_X86_REG_EIP))

    oracle.uc.hook_add(UC_HOOK_MEM_WRITE, record)
    rng = random.Random(seed)
    boundaries = (
        0, 1, 818, 819, 820, 949, 950, 1899, 1900, 1901,
        8191, 23405, 32768, 65534, 65535,
    )
    checked = 0
    for phase in (0, 3):
        struct.pack_into("<I", descriptor, 0x24, (phase + 1) & 3)
        for case in range(cases):
            flat = [
                rng.choice(boundaries)
                if case >= cases // 2 and rng.random() < 0.45
                else rng.randrange(65536)
                for _ in range(49)
            ]
            if case == 0:
                # Captured phase-3 regression: zero variance makes the long
                # score NaN, which native accepts as an unordered comparison.
                flat = [1024] * 49
                flat[24] = 0
            elif case % 4 == 0:
                flat[24] = 0
            elif case % 4 == 1:
                center = rng.randrange(2000, 65536)
                flat[24] = center
                flat[22] = rng.randrange(center)
            if case % 16 == 2:
                # Deterministically reach the family-8 fast route, including
                # its in-place L/R/D/U zero repairs.
                base = rng.randrange(5000, 10001)
                flat = [base] * 49
                flat[24] = 60000
                for index in rng.sample((23, 17, 31, 25), rng.randrange(1, 4)):
                    flat[index] = 0
            writes.clear()
            window = [flat[row:row + 7] for row in range(0, 49, 7)]
            expected = correct_non_green_center(window, phase)
            output, _ = oracle.run(obj, descriptor, struct.pack("<49H", *flat))
            actual = struct.unpack_from("<H", output, 48)[0]
            native_wrote = bool(writes)
            if expected[:2] != (native_wrote, actual):
                raise AssertionError(
                    f"phase={phase} case={case}: python={expected}, "
                    f"native={(native_wrote, actual)}, writes={list(map(hex, writes))}, "
                    f"window={window}"
                )
            predicted_plane = [row[:] for row in window]
            correct_non_green_plane(predicted_plane, (phase + 1) & 3)
            predicted_output = struct.pack(
                "<49H", *(value for row in predicted_plane for value in row),
            )
            if predicted_output != output:
                differences = [
                    (index, want, got)
                    for index, (want, got) in enumerate(zip(
                        struct.unpack("<49H", predicted_output),
                        struct.unpack("<49H", output),
                    ))
                    if want != got
                ]
                raise AssertionError(
                    f"phase={phase} case={case}: full-plane differences="
                    f"{differences}; python={expected}; writes="
                    f"{list(map(hex, writes))}; window={window}"
                )
            checked += 1
    print(f"non-green center differences: 0/{checked}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dll")
    parser.add_argument("--capture")
    parser.add_argument("--cases", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=0xF440)
    args = parser.parse_args()
    if args.dll or args.capture:
        if not args.dll or not args.capture:
            parser.error("--dll and --capture must be supplied together")
        _differential(args.dll, args.capture, args.cases, args.seed)


if __name__ == "__main__":
    main()
