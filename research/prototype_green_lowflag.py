#!/usr/bin/env python3
"""Exact recovered green/nonzero low-flag branch of native 0x70562740.

The implementation is deliberately center-local.  ``None`` means that the
pixel belongs to another, still-unported native branch; an integer is the
exact result for this branch, whether changed or unchanged.

Pass a pristine FlexColor.dll and a two-record 0x70562740 capture to run a
deterministic differential check against the offline Unicorn oracle.  Wine is
not used.
"""

from __future__ import annotations

import argparse
from fractions import Fraction
import random
import struct
from typing import Sequence


RADIUS2 = (
    (-2, -2), (0, -2), (2, -2), (-2, 0),
    (2, 0), (-2, 2), (0, 2), (2, 2),
)
DIAGONALS = ((-1, -1), (1, -1), (-1, 1), (1, 1))
KNIGHTS_H = ((-2, -1), (2, -1), (-2, 1), (2, 1))
KNIGHTS_V = ((-1, -2), (1, -2), (-1, 2), (1, 2))

# Runtime values from the proven X5/949 object.  The native setup derives
# 1900 by saturating its object-dependent threshold, then derives 950 and 819.
ISOLATION = 1900
LOWFLAG_LIMIT = 819
MAX_FACTOR = Fraction.from_float(0.9)
MEAN_LOW_FACTOR = Fraction.from_float(2.0 / 7.0)


def _values(
    pixels: Sequence[Sequence[int]], x: int, y: int,
    offsets: Sequence[tuple[int, int]],
) -> list[int]:
    return [int(pixels[y + dy][x + dx]) for dx, dy in offsets]


def _floor_fraction_product(value: int, factor: Fraction) -> int:
    return value * factor.numerator // factor.denominator


def _sigma_gate(total: int, square_total: int, count: int, center: int) -> bool:
    """Test c <= trunc(mu-3*sigma) or c >= trunc(mu+4*sigma).

    Squared integer comparisons avoid an approximate demosaic-style float
    tolerance.  ``variance_numerator`` is ``count**2 * sigma**2``.
    """
    variance_numerator = count * square_total - total * total

    low = total - count * center
    if low >= 0 and low * low >= 9 * variance_numerator:
        return True

    high = count * (center + 1) - total
    return high > 0 and high * high > 16 * variance_numerator


def green_lowflag_center(
    pixels: Sequence[Sequence[int]], x: int, y: int, phase0: int = 0,
) -> int | None:
    """Return native output for one green, nonzero, low-flag center.

    The caller must supply the current in-place plane and scan row-major, as
    native code does.  Coordinates need a two-pixel stencil; the native outer
    loop itself uses a three-pixel border.
    """
    center = int(pixels[y][x])
    phase = (phase0 + (x & 1) - 2 * (y & 1)) & 3
    if center == 0 or phase not in (1, 2):
        return None

    left2 = int(pixels[y][x - 2])
    if center > left2 and center > LOWFLAG_LIMIT:
        return None

    radius2 = _values(pixels, x, y, RADIUS2)
    diagonals = _values(pixels, x, y, DIAGONALS)
    samples = radius2 + diagonals
    if any(abs(center - value) < ISOLATION for value in samples):
        return center

    count = len(samples)
    total = sum(samples)
    square_total = sum(value * value for value in samples)
    minimum, maximum = min(samples), max(samples)

    high1 = _floor_fraction_product(maximum, MAX_FACTOR) or ISOLATION
    if center > minimum // 2 and center < high1:
        return center

    low2 = _floor_fraction_product(total, MEAN_LOW_FACTOR / count)
    high2 = 3 * total // count
    if center > low2 and center < high2:
        return center

    if not _sigma_gate(total, square_total, count, center):
        return center

    # Under the captured constants, a low-flag candidate with center above
    # every immediate diagonal cannot survive all three gates above.  Native's
    # large c>max(diagonals) block is therefore unreachable for this family.
    if center > max(diagonals):
        return center

    horizontal = _values(pixels, x, y, ((-1, 0), (1, 0)))
    vertical = _values(pixels, x, y, ((0, -1), (0, 1)))
    knights_h = _values(pixels, x, y, KNIGHTS_H)
    knights_v = _values(pixels, x, y, KNIGHTS_V)
    accepted = (
        min(diagonals) >= min(radius2)
        or 2 * sum(diagonals) >= sum(radius2)
        or min(vertical) >= min(knights_h)
        or min(horizontal) >= min(knights_v)
        or 2 * sum(vertical) >= sum(knights_h)
        or 2 * sum(horizontal) >= sum(knights_v)
    )
    return total // count if accepted else center


def _seven_by_seven(
    flat: Sequence[int], stride: int, center_x: int, center_y: int,
) -> list[list[int]]:
    return [
        [flat[(center_y + dy) * stride + center_x + dx] for dx in range(-3, 4)]
        for dy in range(-3, 4)
    ]


def verify(dll: str, capture: str, cases: int) -> None:
    from research.emulate_pixel_correction import (  # reference-only import
        PixelCorrectionOracle,
        capture_state,
    )

    obj, descriptor, captured_pixels, _ = capture_state(capture)
    obj, descriptor = bytearray(obj), bytearray(descriptor)
    for offset, value in ((4, 7), (0x74, 14)):
        struct.pack_into("<i", obj, offset, value)
    # Center (3,3) has parity phase 3; offset 3 preserves source phase 2.
    for offset, value in ((8, 7), (0xC, 7), (0x18, 14), (0x24, 3)):
        struct.pack_into("<i", descriptor, offset, value)

    oracle = PixelCorrectionOracle(dll)

    captured = struct.unpack("<4032H", captured_pixels)
    known = _seven_by_seven(captured, 72, 56, 37)
    actual = green_lowflag_center(known, 3, 3, phase0=3)
    native, _ = oracle.run(
        obj, descriptor, struct.pack("<49H", *(v for row in known for v in row)),
    )
    native_center = struct.unpack("<49H", native)[24]
    if (actual, native_center) != (51152, 51152):
        raise AssertionError(f"known seed: Python {actual}, native {native_center}")

    rng = random.Random(0x70562740)
    checked = changed = 0
    while checked < cases:
        patch = [
            [0 if rng.random() < 0.1 else rng.randrange(1, 65536) for _ in range(7)]
            for _ in range(7)
        ]
        patch[3][3] = rng.randrange(1, 30001)
        phase0 = 2 + (checked & 1)  # local center alternates phase 1 / phase 2
        struct.pack_into("<i", descriptor, 0x24, phase0)
        expected = green_lowflag_center(patch, 3, 3, phase0=phase0)
        if expected is None:
            continue
        native, _ = oracle.run(
            obj,
            descriptor,
            struct.pack("<49H", *(v for row in patch for v in row)),
        )
        native_center = struct.unpack("<49H", native)[24]
        if native_center != expected:
            raise AssertionError(
                f"case {checked}: Python {expected}, native {native_center}, patch={patch}"
            )
        changed += expected != patch[3][3]
        checked += 1
    print(
        f"green low-flag differential: 0/{cases + 1} differences; "
        f"{changed + 1} repaired centers"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dll")
    parser.add_argument("capture")
    parser.add_argument("--cases", type=int, default=5000)
    args = parser.parse_args()
    verify(args.dll, args.capture, args.cases)


if __name__ == "__main__":
    main()
