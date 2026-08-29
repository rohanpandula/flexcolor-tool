#!/usr/bin/env python3
"""Replay independently proven pieces of FlexColor's SSE2 gradient stage."""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

import numpy as np


WIDTH = 72
HEIGHT = 56
STRIDE = 512
ACTIVE_WIDTH = 40
ACTIVE_HEIGHT = 24
RECORD_SIZE = 0x1C000
FIELDS = (
    *range(0x04, 0x2C, 4),
    *range(0x44, 0x80, 4),
    *range(0xE8, 0x12C, 4),
)


def read_state(path: Path) -> tuple[bytes, bytes, dict[int, bytes]]:
    data = path.read_bytes()
    expected = 0x200 + 0x12C + len(FIELDS) * RECORD_SIZE
    if len(data) != expected:
        raise SystemExit(f"error: {path} has {len(data)} bytes; expected {expected}")
    fxsave = data[:0x200]
    header = data[0x200:0x32C]
    records = {
        field: data[0x32C + index * RECORD_SIZE:0x32C + (index + 1) * RECORD_SIZE]
        for index, field in enumerate(FIELDS)
    }
    if struct.unpack_from("<I", header)[0] != 0x7071A774:
        raise SystemExit("error: capture is not CGradientInterpolateSSE2")
    if struct.unpack_from("<II", header, 0x3C) != (STRIDE, STRIDE):
        raise SystemExit("error: unexpected CGradient strides")
    mxcsr = struct.unpack_from("<I", fxsave, 0x18)[0]
    if mxcsr & ~0x3F != 0x1F80:
        raise SystemExit(f"error: unsupported MXCSR controls 0x{mxcsr:08X}")
    return fxsave, header, records


def u16_plane(records: dict[int, bytes], field: int) -> np.ndarray:
    size = HEIGHT * STRIDE
    return np.frombuffer(records[field], dtype="<u2", count=size).reshape(HEIGHT, STRIDE)


def i16_plane(records: dict[int, bytes], field: int) -> np.ndarray:
    return u16_plane(records, field).view("<i2")


def f32_plane(records: dict[int, bytes], field: int) -> np.ndarray:
    size = HEIGHT * STRIDE
    return np.frombuffer(records[field], dtype="<f4", count=size).reshape(HEIGHT, STRIDE)


def pavgw(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return ((a.astype(np.uint32) + b.astype(np.uint32) + 1) >> 1).astype(np.uint16)


def replay_prefilters(source: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Replay 0x70583040 and 0x70582C60 for the 72x56 valid tile."""
    source = np.asarray(source, dtype=np.uint16)[:, :WIDTH]
    smooth = np.zeros((HEIGHT, STRIDE), dtype=np.uint16)
    vertical = pavgw(pavgw(source[1:-1], source[:-2]), pavgw(source[1:-1], source[2:]))
    left = np.pad(vertical[:, :-1], ((0, 0), (1, 0)))
    right = np.pad(vertical[:, 1:], ((0, 0), (0, 1)))
    smooth[1:-1, :WIDTH] = pavgw(pavgw(vertical, left), pavgw(vertical, right))

    residual = np.zeros((HEIGHT, STRIDE), dtype=np.int16)
    vertical = pavgw(smooth[1:-3, :WIDTH], smooth[3:-1, :WIDTH])
    left = np.pad(vertical[:, :-1], ((0, 0), (1, 0)))
    right = np.pad(vertical[:, 1:], ((0, 0), (0, 1)))
    estimate = pavgw(left, right) >> 1
    residual[2:-2, :WIDTH] = (
        (smooth[2:-2, :WIDTH] >> 1).astype(np.int32) - estimate.astype(np.int32)
    ).astype(np.int16)
    return smooth, residual


def fadd(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.add(a, b, dtype=np.float32)


def fsub(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.subtract(a, b, dtype=np.float32)


def fmul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.multiply(a, b, dtype=np.float32)


def fdiv(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.divide(a, b, dtype=np.float32)


def fabsdiff(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return fsub(np.maximum(a, b), np.minimum(a, b))


def _rcpps_bits(value: int) -> int:
    """Return the bit-exact SSE RCPPS result for one float32 bit pattern."""
    sign = value & 0x80000000
    exponent = (value >> 23) & 0xFF
    fraction = value & 0x7FFFFF
    if exponent == 0:
        return sign | 0x7F800000
    if exponent == 0xFF:
        return sign if fraction == 0 else sign | 0x7F800000 | fraction | 0x400000
    if exponent >= 253:
        return sign
    denominator = 4097 + 2 * (fraction >> 12)
    quotient = ((1 << 25) + denominator // 2) // denominator
    return sign | ((253 - exponent) << 23) | ((quotient - 4096) << 11)


def rcpps(value: np.ndarray) -> np.ndarray:
    source = np.asarray(value, dtype=np.float32)
    bits = np.fromiter(
        (_rcpps_bits(int(item)) for item in source.view(np.uint32).flat),
        dtype=np.uint32,
        count=source.size,
    ).reshape(source.shape)
    result = bits.view(np.float32)
    return result[()] if result.ndim == 0 else result


def zero_safe_rcpps(value: np.float32) -> np.float32:
    value = np.float32(value)
    zero = value == np.float32(0)
    reciprocal = rcpps(fadd(value, np.float32(1) if zero else np.float32(0)))
    return np.float32(0) if zero else reciprocal


def zero_safe_divide(numerator: np.float32, denominator: np.float32) -> np.float32:
    numerator, denominator = np.float32(numerator), np.float32(denominator)
    zero = denominator == np.float32(0)
    quotient = fdiv(
        numerator,
        fadd(denominator, np.float32(1) if zero else np.float32(0)),
    )
    return np.float32(0) if zero else quotient


def gradient_metric(t: float, u: float, center: float, d: float, b: float) -> np.float32:
    """Replay one lane of 0x7056E790."""
    t, u, center, d, b = map(np.float32, (t, u, center, d, b))
    top_sum = fadd(center, t)
    top_inverse = zero_safe_rcpps(top_sum)
    top_ratio = fmul(fadd(u, u), top_inverse)
    top_gradient = fmul(fsub(np.maximum(t, center), np.minimum(t, center)), top_inverse)

    bottom_sum = fadd(b, center)
    bottom_inverse = zero_safe_rcpps(bottom_sum)
    bottom_ratio = fmul(fadd(d, d), bottom_inverse)
    bottom_gradient = fmul(
        fsub(np.maximum(b, center), np.minimum(b, center)), bottom_inverse,
    )

    middle_sum = fadd(d, u)
    center_ratio = zero_safe_divide(middle_sum, fadd(center, center))
    middle_gradient = zero_safe_divide(
        fsub(np.maximum(u, d), np.minimum(u, d)), middle_sum,
    )
    gradient_sum = fadd(fadd(middle_gradient, top_gradient), bottom_gradient)
    numerator = fmul(fsub(gradient_sum, middle_gradient), center_ratio)
    ratio_sum = fadd(fadd(center_ratio, top_ratio), bottom_ratio)
    numerator = fadd(numerator, fmul(fsub(gradient_sum, top_gradient), top_ratio))
    numerator = fadd(numerator, fmul(fsub(gradient_sum, bottom_gradient), bottom_ratio))
    high = zero_safe_divide(fadd(gradient_sum, gradient_sum), numerator)
    low = zero_safe_divide(np.float32(3), ratio_sum)
    return high if np.float32(0.05) < gradient_sum else low


def replay_e790(source: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Replay 0x7056E790's compact horizontal and vertical metrics."""
    source = np.asarray(source, dtype=np.float32)
    horizontal = np.zeros((HEIGHT, STRIDE), dtype=np.float32)
    vertical = np.zeros((HEIGHT, STRIDE), dtype=np.float32)

    def pixel(y: int, x: int) -> np.float32:
        return source[y, x] if 0 <= x < WIDTH else np.float32(0)

    for y in range(2, 54, 2):
        for block_x in range(0, WIDTH, 8):
            for lane in range(4):
                output_x = block_x // 2 + lane
                x = block_x + 2 * lane + 1
                vertical[y, output_x] = gradient_metric(
                    source[y - 2, x], source[y - 1, x], source[y, x],
                    source[y + 1, x], source[y + 2, x],
                )
                horizontal[y, output_x] = gradient_metric(
                    pixel(y, x - 2), pixel(y, x - 1), pixel(y, x),
                    pixel(y, x + 1), pixel(y, x + 2),
                )

                x = block_x + 2 * lane
                vertical[y + 1, output_x] = gradient_metric(
                    source[y - 1, x], source[y, x], source[y + 1, x],
                    source[y + 2, x], source[y + 3, x],
                )
                horizontal[y + 1, output_x] = gradient_metric(
                    pixel(y + 1, x - 2), pixel(y + 1, x - 1), pixel(y + 1, x),
                    pixel(y + 1, x + 1), pixel(y + 1, x + 2),
                )
    return horizontal, vertical


def neighbor_clamp(source: np.ndarray, start: int, end: int, width: int) -> np.ndarray:
    """Replay 0x705721D0's immutable-source eight-neighbor clamp."""
    source = np.asarray(source, dtype=np.float32)
    output = source.copy()
    for y in range(start + 1, end - 1):
        for x in range(1, width - 1):
            neighbors = np.concatenate((
                source[y - 1, x - 1:x + 2],
                source[y, (x - 1, x + 1)],
                source[y + 1, x - 1:x + 2],
            ))
            output[y, x] = np.minimum(
                np.maximum(source[y, x], np.min(neighbors)), np.max(neighbors),
            )
    return output


def replay_phase_conversion(
    a: np.ndarray, b: np.ndarray, c: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Replay 0x7029FAC0 and slot0's 0x705721D0 neighbor clamp."""
    a = np.clip(a, np.float32(0), np.float32(65535))
    b = np.clip(b, np.float32(0), np.float32(65535))
    c = np.clip(c, np.float32(0), np.float32(65535))
    region = np.s_[8:48, 8:64]
    denominator = fadd(fadd(fadd(fadd(np.float32(1), c[region]), a[region]), a[region]), b[region])
    scale = fmul(rcpps(denominator), np.float32(32767))
    first = np.zeros((HEIGHT, STRIDE), dtype=np.float32)
    second = np.zeros((HEIGHT, STRIDE), dtype=np.float32)
    luminance = np.zeros((HEIGHT, STRIDE), dtype=np.float32)
    first[region] = fmul(fsub(c[region], a[region]), scale)
    second[region] = fmul(fsub(b[region], a[region]), scale)
    luminance[region] = fmul(denominator, np.float32(0.25))

    return neighbor_clamp(luminance, 8, 48, WIDTH), first, second


def replay_directional_fill(
    gradient: np.ndarray,
    source: np.ndarray,
    packed_directions: np.ndarray,
) -> np.ndarray:
    """Replay 0x702A3450/0x702A3D00 for one source plane."""
    gradient = np.asarray(gradient, dtype=np.float32)
    source = np.asarray(source, dtype=np.float32)
    packed_directions = np.asarray(packed_directions, dtype=np.uint16)
    output = source.copy()
    offsets = ((-1, 0), (1, 0), (0, -1), (0, 1))  # N, S, W, E
    pairs = ((0, 1), (2, 3), (0, 1), (2, 3), (0, 3), (1, 3), (1, 2), (2, 0))
    reciprocals = np.array(
        (0, 0x3F800000, 0x3F000000, 0x3EAAAAAB, 0x3E800000,
         0x3E4CCCCD, 0x3E2AAAAB, 0x3E124924, 0x3E000000),
        dtype=np.uint32,
    ).view(np.float32)

    targets = (
        ((y, x) for y in range(8, 48, 2) for x in range(9, 64, 2)),
        ((y, x) for y in range(9, 48, 2) for x in range(8, 64, 2)),
    )
    for parity_targets in targets:
        for y, x in parity_targets:
            center = gradient[y, x]
            neighbors = [gradient[y + dy, x + dx] for dy, dx in offsets]
            distances = [
                fadd(
                    np.float32(1),
                    fsub(np.maximum(center, neighbor), np.minimum(center, neighbor)),
                )
                for neighbor in neighbors
            ]
            candidates = []
            for first, second in pairs:
                denominator = fadd(
                    fadd(
                        fmul(distances[first], neighbors[second]),
                        fmul(distances[second], neighbors[first]),
                    ),
                    np.float32(1),
                )
                ratio = fdiv(center, denominator)
                candidates.append(fmul(
                    fadd(
                        fmul(distances[first], source[y + offsets[second][0], x + offsets[second][1]]),
                        fmul(distances[second], source[y + offsets[first][0], x + offsets[first][1]]),
                    ),
                    ratio,
                ))

            packed = int(packed_directions[y, x])
            mask, count = packed & 0xFF, packed >> 8
            if count != mask.bit_count() or not 1 <= count <= 8:
                raise SystemExit("error: malformed CGradient direction mask")
            total = np.float32(0)
            for bit, candidate in enumerate(candidates):
                if mask & 1 << bit:
                    total = fadd(total, candidate)
            output[y, x] = fmul(total, reciprocals[count])
    return output


def replay_diagonal_chroma(
    guide: np.ndarray,
    source: np.ndarray,
    packed_directions: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Replay 0x702AE330/0x702AE9D0 before the directional fill."""
    guide = np.asarray(guide, dtype=np.float32)
    source = np.asarray(source, dtype=np.float32)
    packed_directions = np.asarray(packed_directions, dtype=np.uint16)
    first = np.zeros((HEIGHT, STRIDE), dtype=np.float32)  # +F4
    second = np.zeros((HEIGHT, STRIDE), dtype=np.float32)  # +EC
    guide_flat, source_flat = guide.reshape(-1), source.reshape(-1)
    offsets = (-STRIDE - 1, -STRIDE + 1, STRIDE + 1, STRIDE - 1)  # UL, UR, DR, DL
    pairs = ((0, 1), (1, 2), (2, 3), (3, 0), (1, 3), (0, 2), (1, 3), (0, 2))
    reciprocals = np.array(
        (0, 0x3F800000, 0x3F000000, 0x3EAAAAAB, 0x3E800000,
         0x3E4CCCCD, 0x3E2AAAAB, 0x3E124924, 0x3E000000),
        dtype=np.uint32,
    ).view(np.float32)

    def interpolate(y: int, x: int) -> np.float32:
        index = y * STRIDE + x
        center = guide_flat[index]
        neighbors = [guide_flat[index + offset] for offset in offsets]
        values = [source_flat[index + offset] for offset in offsets]
        weights = [
            fadd(
                np.float32(1),
                fsub(np.maximum(center, neighbor), np.minimum(center, neighbor)),
            )
            for neighbor in neighbors
        ]
        candidates = []
        for a, b in pairs:
            denominator = fadd(
                fadd(fmul(weights[a], neighbors[b]), fmul(weights[b], neighbors[a])),
                np.float32(1),
            )
            ratio = fdiv(center, denominator)
            candidates.append(fmul(
                ratio,
                fadd(fmul(weights[a], values[b]), fmul(weights[b], values[a])),
            ))
        packed = int(packed_directions[y, x])
        mask, count = packed & 0xFF, packed >> 8
        if count != mask.bit_count() or not 1 <= count <= 8:
            raise SystemExit("error: malformed CGradient direction mask")
        total = np.float32(0)
        for bit, candidate in enumerate(candidates):
            if mask & 1 << bit:
                total = fadd(total, candidate)
        return fmul(total, reciprocals[count])

    for y in range(6, 50, 2):
        second[y, :WIDTH] = source[y, :WIDTH]
        for x in range(0, WIDTH, 2):
            first[y, x] = interpolate(y, x)
    for y in range(7, 50, 2):
        first[y, :WIDTH] = source[y, :WIDTH]
        for x in range(1, WIDTH, 2):
            second[y, x] = interpolate(y, x)
    return first, second


def replay_slot1_prefilter(source: np.ndarray, weighted: bool) -> np.ndarray:
    """Replay the interior written by 0x70582E10 or 0x70582AF0."""
    source = np.asarray(source, dtype=np.float32)
    output = np.zeros((HEIGHT, STRIDE), dtype=np.float32)
    up, center, down = source[8:46, :WIDTH], source[9:47, :WIDTH], source[10:48, :WIDTH]
    if weighted:
        vertical = fadd(fadd(fadd(up, center), center), down)
    else:
        vertical = fsub(
            fsub(fadd(fadd(center, up), down), np.maximum(np.maximum(up, down), center)),
            np.minimum(np.minimum(up, down), center),
        )
    left, middle, right = vertical[:, :-2], vertical[:, 1:-1], vertical[:, 2:]
    if weighted:
        horizontal = np.multiply(
            fadd(fadd(fadd(middle, left), middle), right),
            np.float32(0.0625),
            dtype=np.float32,
        )
    else:
        horizontal = fsub(
            fsub(
                fadd(fadd(middle, left), right),
                np.maximum(np.maximum(left, right), middle),
            ),
            np.minimum(np.minimum(left, right), middle),
        )
    output[9:47, 1:WIDTH - 1] = horizontal
    return output


def replay_f470(
    y_plane: np.ndarray,
    chroma0_plane: np.ndarray,
    chroma1_plane: np.ndarray,
    filtered_y: np.ndarray,
    filtered0: np.ndarray,
    filtered1: np.ndarray,
    directions: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Replay 0x7056F470 and its two following 0x705721D0 clamps."""
    one, zero = np.float32(1), np.float32(0)
    core = np.s_[10:46, 8:72]
    y = y_plane[core]
    chroma0 = chroma0_plane[core]
    chroma1 = chroma1_plane[core]

    def candidate(dy: int, dx: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        y_minus = filtered_y[10 - dy:46 - dy, 8 - dx:72 - dx]
        y_plus = filtered_y[10 + dy:46 + dy, 8 + dx:72 + dx]
        c0_minus = filtered0[10 - dy:46 - dy, 8 - dx:72 - dx]
        c0_plus = filtered0[10 + dy:46 + dy, 8 + dx:72 + dx]
        c1_minus = filtered1[10 - dy:46 - dy, 8 - dx:72 - dx]
        c1_plus = filtered1[10 + dy:46 + dy, 8 + dx:72 + dx]
        pivot = fadd(y, one)
        gradient_minus = fadd(
            fadd(fadd(fabsdiff(chroma0, c0_minus), fabsdiff(pivot, y_minus)),
                 fabsdiff(chroma1, c1_minus)),
            one,
        )
        gradient_plus = fadd(
            fadd(fadd(fabsdiff(chroma0, c0_plus), fabsdiff(pivot, y_plus)),
                 fabsdiff(chroma1, c1_plus)),
            one,
        )
        reciprocal = rcpps(fadd(gradient_plus, gradient_minus))
        interpolated_y = fmul(
            fadd(fmul(gradient_plus, y_minus), fmul(gradient_minus, y_plus)), reciprocal,
        )
        interpolated0 = fmul(
            fadd(fmul(gradient_plus, c0_minus), fmul(gradient_minus, c0_plus)), reciprocal,
        )
        interpolated1 = fmul(
            fadd(fmul(gradient_plus, c1_minus), fmul(gradient_minus, c1_plus)), reciprocal,
        )
        alpha = fdiv(fabsdiff(pivot, interpolated_y), fadd(interpolated_y, pivot))
        alpha = np.minimum(fadd(alpha, alpha), one)
        candidate0 = fadd(fmul(fsub(one, alpha), chroma0), fmul(alpha, interpolated0))
        candidate1 = fadd(fmul(fsub(one, alpha), chroma1), fmul(alpha, interpolated1))
        return candidate0, candidate1, alpha

    axes = (candidate(0, 1), candidate(1, 0), candidate(1, 1), candidate(1, -1))
    candidates = tuple(axes[index] for index in (0, 1, 0, 1, 2, 3, 2, 3))
    direction = np.asarray(directions, dtype=np.uint16)[core]
    sums = [np.zeros(direction.shape, dtype=np.float32) for _ in range(3)]
    for bit, values in enumerate(candidates):
        selected = (direction & 1 << bit) != 0
        for index in range(3):
            sums[index] = fadd(sums[index], np.where(selected, values[index], zero))

    normalizers = np.array(
        (0x3F800000, 0x3F000000, 0x3EAAAAAB, 0x3E800000,
         0x3E4CCCCD, 0x3E2AAAAB, 0x3E124924, 0x3E000000),
        dtype=np.uint32,
    ).view(np.float32)
    normalizer = normalizers[(direction >> 8) - 1]
    guided0, guided1 = fmul(sums[0], normalizer), fmul(sums[1], normalizer)
    confidence = fmul(fmul(sums[2], normalizer), np.float32(16384))

    minimum_alpha = axes[0][2]
    for axis in axes[1:]:
        minimum_alpha = np.minimum(minimum_alpha, axis[2])
    fade = fmul(minimum_alpha, np.float32(1 / 16384))
    fade = fmul(fade, filtered_y[core])
    fade = np.minimum(np.maximum(fsub(one, fade), zero), one)
    guided0, guided1 = fmul(fade, guided0), fmul(fade, guided1)
    fallback0, fallback1 = filtered0[core], filtered1[core]
    use_fallback = fadd(np.abs(fallback0), np.abs(fallback1)) < fadd(
        np.abs(guided0), np.abs(guided1),
    )

    output0, output1 = chroma0_plane.copy(), chroma1_plane.copy()
    output_confidence = np.zeros_like(chroma0_plane)
    output0[core] = np.where(use_fallback, fallback0, guided0)
    output1[core] = np.where(use_fallback, fallback1, guided1)
    output_confidence[core] = confidence
    return (
        neighbor_clamp(output0, 12, 44, WIDTH),
        neighbor_clamp(output1, 12, 44, WIDTH),
        output_confidence,
    )


def replay_f118(primary: np.ndarray, guide: np.ndarray) -> np.ndarray:
    """Replay 0x7056E610/0x7056E6D0's compact 36-float rows."""
    primary = np.asarray(primary, dtype=np.float32)
    guide = np.asarray(guide, dtype=np.float32)
    output = np.zeros((HEIGHT, STRIDE), dtype=np.float32)
    for y in range(3, 53):
        center = primary[y, :36]
        neighbor = primary[y, 1:37] if y & 1 else np.pad(primary[y, :35], (1, 0))
        above, below = guide[y - 1, :36], guide[y + 1, :36]
        total = fadd(fadd(fadd(center, above), neighbor), below)
        high = np.maximum(np.maximum(np.maximum(above, center), neighbor), below)
        low = np.minimum(np.minimum(np.minimum(above, center), neighbor), below)
        output[y, :36] = np.multiply(
            fsub(fsub(total, high), low), np.float32(0.5), dtype=np.float32,
        )
    return output


def wrap_i32(values: np.ndarray) -> np.ndarray:
    return values.astype(np.uint32).view(np.int32)


def trunc_div2(values: np.ndarray) -> np.ndarray:
    return np.where(values >= 0, values // 2, -((-values) // 2))


def convert_slot1_planes(
    luminance: np.ndarray, chroma0: np.ndarray, chroma1: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Replay slot1's CVTPS2DQ/packing loops for rows 12..43."""
    values = [
        np.rint(np.asarray(value, dtype=np.float32)).astype(np.int64)
        for value in (luminance, chroma0, chroma1)
    ]
    y = np.zeros((HEIGHT, STRIDE), dtype=np.uint16)
    y[12:44, :WIDTH] = (
        np.clip(values[0][12:44, :WIDTH] >> 1, 0, 32767) * 2
    ).astype(np.uint16)
    signed = []
    for value in values[1:]:
        plane = np.zeros((HEIGHT, STRIDE), dtype=np.int16)
        plane[12:44, :WIDTH] = np.clip(
            value[12:44, :WIDTH], -32768, 32767,
        ).astype(np.int16)
        signed.append(plane)
    return y, signed[0], signed[1]


def planar_to_rgb(y_plane: np.ndarray, cr_plane: np.ndarray, cb_plane: np.ndarray) -> np.ndarray:
    """Replay 0x702EE81F..0x702EE909 for the active 40x24 crop."""
    crop = np.s_[16:16 + ACTIVE_HEIGHT, 16:16 + ACTIVE_WIDTH]
    y = np.asarray(y_plane, dtype=np.uint16)[crop].astype(np.int64)
    cr = np.asarray(cr_plane, dtype=np.int16)[crop].astype(np.int64)
    cb = np.asarray(cb_plane, dtype=np.int16)[crop].astype(np.int64)
    half = y >> 1
    red = wrap_i32((3 * cr - cb + 0x8000) * half).astype(np.int64) >> 14
    blue = wrap_i32((3 * cb - cr + 0x8000) * half).astype(np.int64) >> 14
    green = trunc_div2(4 * y - red - blue)
    return np.stack((red, green, blue), axis=-1).clip(0, 65535).astype(np.uint16)


def compare(name: str, actual: np.ndarray, expected: np.ndarray) -> int:
    if actual.shape != expected.shape or actual.dtype != expected.dtype:
        raise SystemExit(
            f"error: {name} shape/type {actual.shape}/{actual.dtype} != "
            f"{expected.shape}/{expected.dtype}"
        )
    if np.issubdtype(actual.dtype, np.floating):
        different = int(np.count_nonzero(actual.view(np.uint32) != expected.view(np.uint32)))
        maximum = float(np.abs(actual.astype(np.float64) - expected).max(initial=0))
        maximum_text = f"{maximum:.9g}"
    else:
        delta = actual.astype(np.int64) - expected.astype(np.int64)
        different = int(np.count_nonzero(delta))
        maximum_text = str(int(np.abs(delta).max(initial=0)))
    print(f"{name}: {different}/{actual.size} differ; max={maximum_text}")
    return different


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slot0", type=Path)
    parser.add_argument("slot1", type=Path)
    parser.add_argument("native_chain", type=Path)
    args = parser.parse_args()

    _, _, slot0 = read_state(args.slot0)
    _, _, slot1 = read_state(args.slot1)
    source = u16_plane(slot0, 0x68)
    source_float = f32_plane(slot0, 0xE8)
    smooth, residual = replay_prefilters(source)
    failures = compare(
        "normalise u16->f32", source_float[:, :WIDTH], source[:, :WIDTH].astype(np.float32),
    )
    failures += compare("0x70583040 smooth", smooth, u16_plane(slot0, 0x54))
    failures += compare("0x70582C60 residual", residual, i16_plane(slot0, 0x58))
    horizontal, vertical = replay_e790(source_float)
    compact = np.s_[2:54, :36]
    # 0x705721D0 later reuses horizontal rows 2..7 as scratch.
    retained_horizontal = np.s_[8:54, :36]
    failures += compare(
        "0x7056E790 horizontal retained rows",
        horizontal[retained_horizontal],
        f32_plane(slot0, 0x110)[retained_horizontal],
    )
    failures += compare("0x7056E790 vertical", vertical[compact], f32_plane(slot0, 0x114)[compact])
    failures += compare(
        "0x7056E610/0x7056E6D0 compact rows",
        replay_f118(horizontal, vertical)[8:53, :36],
        f32_plane(slot0, 0x118)[8:53, :36],
    )
    packed_directions = u16_plane(slot0, 0x70)
    diagonal = replay_diagonal_chroma(
        f32_plane(slot0, 0xF0), source_float, packed_directions,
    )
    failures += compare(
        "0x702AE330 even chroma lattice",
        diagonal[0][6:50:2, 0:WIDTH:2],
        f32_plane(slot0, 0xF4)[6:50:2, 0:WIDTH:2],
    )
    failures += compare(
        "0x702AE9D0 odd chroma lattice",
        diagonal[1][7:50:2, 1:WIDTH:2],
        f32_plane(slot0, 0xEC)[7:50:2, 1:WIDTH:2],
    )
    phase_region = np.s_[8:48, 8:64]
    for field, source_plane in zip((0xF4, 0xEC), diagonal):
        replayed = replay_directional_fill(
            f32_plane(slot0, 0xF0), source_plane, packed_directions,
        )
        failures += compare(
            "0x702A3450/0x702A3D00 directional fill",
            replayed[phase_region],
            f32_plane(slot0, field)[phase_region],
        )
    phase = replay_phase_conversion(
        f32_plane(slot0, 0xF0), f32_plane(slot0, 0xF4), f32_plane(slot0, 0xEC),
    )
    for name, actual, field in (
        ("0x7029FAC0/0x705721D0 luminance", phase[0], 0xF8),
        ("0x7029FAC0 first chroma", phase[1], 0x100),
        ("0x7029FAC0 second chroma", phase[2], 0x104),
    ):
        failures += compare(name, actual[phase_region], f32_plane(slot0, field)[phase_region])
    interior = np.s_[9:47, 8:64]
    filtered_y = replay_slot1_prefilter(f32_plane(slot0, 0xF8), True)
    failures += compare(
        "0x70582E10 weighted prefilter",
        filtered_y[interior],
        f32_plane(slot1, 0xFC)[interior],
    )
    filtered_chroma = []
    for source_field, destination_field in ((0x100, 0x108), (0x104, 0x10C)):
        filtered = replay_slot1_prefilter(f32_plane(slot0, source_field), False)
        filtered_chroma.append(filtered)
        failures += compare(
            "0x70582AF0 median prefilter",
            filtered[interior],
            f32_plane(slot1, destination_field)[interior],
        )
    f470 = replay_f470(
        f32_plane(slot0, 0xF8),
        f32_plane(slot0, 0x100),
        f32_plane(slot0, 0x104),
        filtered_y,
        filtered_chroma[0],
        filtered_chroma[1],
        packed_directions,
    )
    f470_region = np.s_[10:46, 8:72]
    for name, actual, field, region in (
        ("0x7056F470/0x705721D0 first chroma", f470[0], 0x100, f470_region),
        ("0x7056F470/0x705721D0 second chroma", f470[1], 0x104, f470_region),
        # The native prefilter leaves stale scratch beyond x=63; confidence is
        # downstream-dead there and the reconstructed active domain is exact.
        ("0x7056F470 confidence", f470[2], 0x11C, np.s_[10:46, 8:64]),
    ):
        failures += compare(name, actual[region], f32_plane(slot1, field)[region])
    converted = convert_slot1_planes(
        f32_plane(slot1, 0xF8), f32_plane(slot1, 0x100), f32_plane(slot1, 0x104),
    )
    for name, actual, field, signed in (
        ("slot1 Y conversion", converted[0], 0x0C, False),
        ("slot1 Cr conversion", converted[1], 0x14, True),
        ("slot1 Cb conversion", converted[2], 0x18, True),
    ):
        expected = i16_plane(slot1, field) if signed else u16_plane(slot1, field)
        failures += compare(name, actual[12:44, :WIDTH], expected[12:44, :WIDTH])

    chain = np.fromfile(args.native_chain, dtype="<u2")
    if chain.size != 8640:
        raise SystemExit(f"error: native chain has {chain.size * 2} bytes; expected 17280")
    native_demosaic = chain[:2880].reshape(ACTIVE_HEIGHT, ACTIVE_WIDTH, 3)
    failures += compare(
        "planar Y/Cr/Cb -> native RGB16",
        planar_to_rgb(*converted),
        native_demosaic,
    )
    if failures:
        raise SystemExit("error: gradient replay checkpoint mismatch")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
