#!/usr/bin/env python3
"""Exact green-phase port of FlexColor 4.8.9's 0x70562740.

The captured X5/949 object has fixed thresholds.  The center classifier and
the native family-12 outside-center repair are implemented here; a row-major
driver composes those with the separately verified low-flag predicate.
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


def _values(window: Sequence[Sequence[int]], offsets) -> list[int]:
    return [window[3 + y][3 + x] for x, y in offsets]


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
    """Exact ``trunc(mean - 2*population_sigma) >= 0`` without floats."""
    count = len(values)
    total = sum(values)
    variance_numerator = count * sum(value * value for value in values) - total * total
    return 4 * variance_numerator < (total + count) ** 2


def _stats(values: Sequence[int], robust: bool):
    original = [value for value in values if value or not robust]
    if not original:
        return None
    if robust:
        # Native initializes both high slots from samples[0], then visits that
        # sample again.  Preserve the resulting first-sample duplication bug.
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
    first_high = math.trunc(0.9 * high) or 1900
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


def _trim_nonzero(values: Sequence[float]) -> list[float]:
    used = sorted(value for value in values if value != 0.0)
    if len(used) > 3:
        used = used[1:-1]
    return used


def _float_sum(values: Sequence[float]) -> float:
    """Binary64 left fold; unlike Python 3.12+ ``sum``, native is not compensated."""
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
    """Classifier score from native 0x70564F4B..0x705660F3."""
    col_mean = _trim_mean(_values(window, COL6))
    row_mean = _trim_mean(_values(window, ROW6))
    floor = 1.0 / 65535.0
    col_scale = candidate / (col_mean if col_mean >= 1.0 else floor)
    row_scale = candidate / (row_mean if row_mean >= 1.0 else floor)

    nw, north, ne, west, east, sw, south, se = _values(
        window, IMMEDIATE8,
    )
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
    # Native runs two four-item loops (even slots, then odd slots), so the
    # accumulation order is observable at binary64 precision.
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
        max_intercept = max(
            max_intercept, x_values[index] - intercept_delta,
        )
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
            # Captured +7c/+24 are 1/0: native selects the intercept arm and
            # suppresses the negative correlation contribution.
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
    if center <= ring[4]:
        return True
    return not hard or center >= math.trunc(5.0 * common[1])


def correct_green_center(
    window: Sequence[Sequence[int]], phase: int
) -> tuple[bool, int] | None:
    """Return ``(native_writes_center, value)`` or ``None`` if unsupported.

    ``window`` is exactly 7x7 and ``phase`` is the native center phase (1 or
    2).  The result is specialized to the captured FlexColor X5/949 object.
    """
    if phase not in (1, 2):
        raise ValueError("green phase must be 1 or 2")
    if len(window) != 7 or any(len(row) != 7 for row in window):
        raise ValueError("window must be 7x7")
    if any(not isinstance(value, int) or not 0 <= value <= 65535
           for row in window for value in row):
        raise ValueError("samples must be uint16 integers")

    center = window[3][3]
    diagonal = _values(window, DIAGONAL4)

    if center == 0:
        axial = _values(window, AXIAL4)
        if min(axial) < 950:
            return False, center
        if sum(value == 0 for value in _values(
            window, HORIZONTAL2 + VERTICAL2,
        )) > 2:
            return False, center
        estimator = axial + diagonal
        if not _confidence(estimator) or not _directional_gate(window):
            return False, center
        return True, sum(estimator) // 8

    left2 = window[3][1]
    if not (left2 < center and center > 819):
        # Exact low-flag handling lives in prototype_green_lowflag.py.
        return None

    estimator = _values(window, RING8) + diagonal
    zero_count = sum(
        window[3 + y][3 + x] == 0
        for y in range(-2, 3)
        for x in range(-2, 3)
    )
    common = _stats(estimator, zero_count > 0)
    if common is None or not _high_common_gate(center, common):
        return False, center

    diagonal_stats = _stats(diagonal, zero_count > 0)
    if diagonal_stats is None:
        return None
    if center <= diagonal_stats[4]:
        if not _high_directional_gate(window, zero_count > 0):
            return False, center
        return True, math.trunc(common[1])

    # Native's direct high/cluster path.  The 23,405 threshold is object +B0.
    if diagonal_stats[1] > 23405.0:
        return False, center
    horizontal = _values(window, HORIZONTAL2)
    vertical = _values(window, VERTICAL2)
    zero_directions = (min(horizontal) == 0) + (min(vertical) == 0)
    if zero_directions:
        multiplier = 5 - zero_count
        mean, sigma = diagonal_stats[1:3]
        thresholds = (
            math.trunc(diagonal_stats[4] + multiplier * sigma),
            math.trunc(mean + multiplier * sigma),
            math.trunc(mean),
        )
        if all(center > threshold for threshold in thresholds):
            replacement = [value for value in estimator if value]
            if not replacement:
                return None
            replacement.sort()
            if len(replacement) > 3:
                replacement = replacement[1:-1]
            return True, _round_half_down(replacement)

    if not _long_high_accepts(window, center, common, diagonal_stats):
        return False, center
    return True, math.trunc(common[1])


def _direct_family12_path(window: Sequence[Sequence[int]]) -> bool:
    center = window[3][3]
    if not (center and window[3][1] < center and center > 819):
        return False
    estimator = _values(window, RING8) + _values(window, DIAGONAL4)
    zero_count = sum(
        window[3 + y][3 + x] == 0
        for y in range(-2, 3)
        for x in range(-2, 3)
    )
    common = _stats(estimator, zero_count > 0)
    diagonal = _stats(_values(window, DIAGONAL4), zero_count > 0)
    if common is None or diagonal is None:
        return False
    if not _high_common_gate(center, common) or center <= diagonal[4]:
        return False
    if diagonal[1] > 23405.0:
        return False
    horizontal = _values(window, HORIZONTAL2)
    vertical = _values(window, VERTICAL2)
    if not ((min(horizontal) == 0) + (min(vertical) == 0)):
        return False
    multiplier = 5 - zero_count
    mean, sigma = diagonal[1:3]
    return (
        center > math.trunc(diagonal[4] + multiplier * sigma)
        and center > math.trunc(mean + multiplier * sigma)
        and center > math.trunc(mean)
    )


def _plane_values(
    pixels: Sequence[Sequence[int]], x: int, y: int, offsets,
) -> list[int]:
    return [pixels[y + dy][x + dx] for dx, dy in offsets]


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


def correct_green_plane(
    pixels: list[list[int]], phase0: int = 0,
) -> None:
    """Apply native phase-1/2 correction in-place and row-major.

    The function intentionally leaves phase 0/3 centers to the companion
    port.  Its three-pixel border, phase equation, and family-12 write order
    are native-identical.
    """
    if not 0 <= phase0 <= 3:
        raise ValueError("phase0 must be in 0..3")
    height = len(pixels)
    width = len(pixels[0]) if height else 0
    if width < 7 or height < 7 or any(len(row) != width for row in pixels):
        raise ValueError("pixels must be a rectangular plane at least 7x7")
    if any(not isinstance(value, int) or not 0 <= value <= 65535
           for row in pixels for value in row):
        raise ValueError("samples must be uint16 integers")

    from research.prototype_green_lowflag import green_lowflag_center

    for y in range(3, height - 3):
        for x in range(3, width - 3):
            phase = (phase0 + (x & 1) - 2 * (y & 1)) & 3
            if phase not in (1, 2):
                continue
            window = [
                pixels[row][x - 3:x + 4]
                for row in range(y - 3, y + 4)
            ]
            direct = _direct_family12_path(window)
            result = correct_green_center(window, phase)
            if result is None:
                value = green_lowflag_center(pixels, x, y, phase0)
                if value is None:
                    raise AssertionError("green low-flag routing mismatch")
                pixels[y][x] = value
                continue
            writes, value = result
            if not writes:
                continue
            if not direct:
                pixels[y][x] = value
                continue

            zero_count = sum(
                pixels[y + dy][x + dx] == 0
                for dy in range(-2, 3)
                for dx in range(-2, 3)
            )
            pixels[y][x] = value
            for dx, dy in ((-1, 0), (1, 0), (0, 1), (0, -1)):
                if pixels[y + dy][x + dx] == 0:
                    pixels[y + dy][x + dx] = _family8_replacement(
                        pixels, x + dx, y + dy, zero_count,
                    )


def _self_check() -> None:
    window = [[10000] * 7 for _ in range(7)]
    window[3][3] = 0
    assert correct_green_center(window, 1) == (True, 10000)
    window[3][1] = 949
    assert correct_green_center(window, 2) == (False, 0)
    # Exact confidence boundary: mean 801, sigma 401 rejects at -1.
    for x, y in AXIAL4:
        window[3 + y][3 + x] = 1202
    for x, y in DIAGONAL4:
        window[3 + y][3 + x] = 400
    for x, y in ((-2, -2), (2, -2), (-2, 2), (2, 2)):
        window[3 + y][3 + x] = 0
    assert correct_green_center(window, 1) == (False, 0)
    for x, y in AXIAL4:
        window[3 + y][3 + x] = 1201
    assert correct_green_center(window, 2) == (True, 800)

    window = [[10000] * 7 for _ in range(7)]
    window[3][3] = 50000
    assert correct_green_center(window, 1) == (True, 10000)


def _differential(dll: str, capture: str, cases: int, seed: int) -> None:
    from unicorn import UC_HOOK_MEM_WRITE
    from unicorn.x86_const import UC_X86_REG_EIP

    from research.emulate_pixel_correction import (
        PIXELS,
        PixelCorrectionOracle,
        capture_state,
    )

    obj, descriptor, _, _ = capture_state(capture)
    obj, descriptor = bytearray(obj), bytearray(descriptor)
    for offset, value in ((4, 7), (8, 7), (0x74, 14)):
        struct.pack_into("<I", obj, offset, value)
    for offset, value in ((8, 7), (0xC, 7), (0x18, 14)):
        struct.pack_into("<I", descriptor, offset, value)

    oracle = PixelCorrectionOracle(dll)
    writes: list[int] = []

    def record_write(uc, _access, address, size, _value, _data):
        if address <= PIXELS + 48 < address + size:
            writes.append(uc.reg_read(UC_X86_REG_EIP))

    oracle.uc.hook_add(UC_HOOK_MEM_WRITE, record_write)
    rng = random.Random(seed)
    boundaries = (0, 1, 818, 819, 820, 949, 950, 1899, 1900,
                  1901, 8191, 32768, 65534, 65535)

    checked = skipped = 0
    for phase in (1, 2):
        struct.pack_into("<I", descriptor, 0x24, (phase + 1) & 3)
        for case in range(cases):
            flat = [
                rng.choice(boundaries) if case >= cases // 2 and rng.random() < .5
                else rng.randrange(65536)
                for _ in range(49)
            ]
            family = case % 3
            if family == 0:
                flat[24] = 0
            else:
                center = rng.randrange(20000, 65536)
                flat[24] = center
                flat[22] = rng.randrange(center)
                if family == 2:
                    # Exercise c <= original max(D4) after robust trimming.
                    flat[23] = 0
                    flat[rng.choice((16, 18, 30, 32))] = rng.randrange(
                        center, 65536,
                    )
            window = [flat[row:row + 7] for row in range(0, 49, 7)]
            expected = correct_green_center(window, phase)
            if expected is None:
                skipped += 1
                continue

            writes.clear()
            output, _ = oracle.run(obj, descriptor, struct.pack("<49H", *flat))
            native = struct.unpack_from("<H", output, 48)[0]
            native_wrote = bool(writes)
            if expected != (native_wrote, native):
                raise AssertionError(
                    f"phase={phase} case={case}: python={expected}, "
                    f"native={(native_wrote, native)}, writes={list(map(hex, writes))}, "
                    f"window={window}"
                )
            checked += 1
    print(
        f"supported green-center differences: 0/{checked}; "
        f"explicitly unsupported: {skipped}"
    )


def _plane_differential(
    dll: str, capture: str, cases: int, seed: int,
) -> None:
    """Compare complete buffers while native's phase-0/3 sites are inert."""
    from research.emulate_pixel_correction import (
        PixelCorrectionOracle,
        capture_state,
    )

    base_object, base_descriptor, _, _ = capture_state(capture)
    oracle = PixelCorrectionOracle(dll)
    rng = random.Random(seed)
    boundaries = (0, 1, 818, 819, 820, 949, 950, 1899, 1900,
                  1901, 8191, 32768, 65534, 65535)

    def native(plane: Sequence[Sequence[int]], phase0: int) -> list[list[int]]:
        height, width = len(plane), len(plane[0])
        obj, descriptor = bytearray(base_object), bytearray(base_descriptor)
        for offset, value in ((4, width), (8, height), (0x74, 2 * width)):
            struct.pack_into("<I", obj, offset, value)
        for offset, value in (
            (8, width), (0xC, height), (0x18, 2 * width), (0x24, phase0),
        ):
            struct.pack_into("<I", descriptor, offset, value)
        packed = struct.pack(
            f"<{width * height}H", *(value for row in plane for value in row),
        )
        output, _ = oracle.run(obj, descriptor, packed)
        return [
            list(struct.unpack_from(f"<{width}H", output, 2 * width * y))
            for y in range(height)
        ]

    # This exercises multiple centers and native row-major feedback. Phase
    # 0/3 samples stay at 10,000, making their native same-phase prefilter
    # inert so a full-buffer comparison isolates the phase-1/2 port.
    for case in range(cases):
        phase0 = case & 3
        width = 7 + rng.randrange(10)
        height = 7 + rng.randrange(10)
        plane = []
        for y in range(height):
            row = []
            for x in range(width):
                phase = (phase0 + (x & 1) - 2 * (y & 1)) & 3
                if phase in (1, 2):
                    value = (
                        rng.choice(boundaries)
                        if rng.random() < 0.35 else rng.randrange(65536)
                    )
                else:
                    value = 10000
                row.append(value)
            plane.append(row)
        expected = [row[:] for row in plane]
        correct_green_plane(expected, phase0)
        actual = native(plane, phase0)
        if expected != actual:
            differences = [
                (x, y, expected[y][x], actual[y][x])
                for y in range(height) for x in range(width)
                if expected[y][x] != actual[y][x]
            ]
            raise AssertionError(
                f"whole-plane case={case}, phase0={phase0}: "
                f"differences={differences[:10]}, plane={plane}"
            )

    # A 7x7 descriptor has one center. All four repaired neighbors lie on
    # its border, permitting a full-buffer check of center,L,R,D,U writes.
    direct_checked = attempts = 0
    while direct_checked < cases:
        attempts += 1
        if attempts > 100 * max(cases, 1):
            raise AssertionError("could not synthesize family-12 cases")
        plane = [[rng.randrange(1, 30001) for _ in range(7)] for _ in range(7)]
        plane[3][3] = rng.randrange(45000, 65536)
        for x, y in ((2, 3), (4, 3), (3, 4), (3, 2)):
            plane[y][x] = 0
        if not _direct_family12_path(plane):
            continue
        phase0 = 2 + (direct_checked & 1)
        expected = [row[:] for row in plane]
        correct_green_plane(expected, phase0)
        actual = native(plane, phase0)
        if expected != actual:
            differences = [
                (x, y, expected[y][x], actual[y][x])
                for y in range(7) for x in range(7)
                if expected[y][x] != actual[y][x]
            ]
            raise AssertionError(
                f"family-12 case={direct_checked}: "
                f"differences={differences}, plane={plane}"
            )
        direct_checked += 1

    print(
        f"whole-plane differences: 0/{cases}; "
        f"family-12 full-buffer differences: 0/{direct_checked}"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dll")
    parser.add_argument("--capture")
    parser.add_argument("--cases", type=int, default=2000)
    parser.add_argument("--plane-cases", type=int, default=0)
    parser.add_argument("--seed", type=int, default=0x562740)
    args = parser.parse_args()
    _self_check()
    if args.dll or args.capture:
        if not args.dll or not args.capture:
            parser.error("--dll and --capture must be supplied together")
        _differential(args.dll, args.capture, args.cases, args.seed)
        if args.plane_cases:
            _plane_differential(
                args.dll, args.capture, args.plane_cases, args.seed ^ 0xFACE,
            )


if __name__ == "__main__":
    main()
