"""Exact pure-Python replay of captured FlexColor 4.8.9 color-noise paths.

This module is intentionally fail-closed around the native call contracts that
have been captured and compared bit-for-bit. It does not load or execute native
code. The low-level routines preserve the observed SSE/x87 operation and store
order; public helpers accept the actual 512x512 slot-plane allocations.
"""

from __future__ import annotations

import hashlib
from collections.abc import MutableSequence, Sequence

import numpy as np


__all__ = [
    "CAPTURED_BORDER",
    "CAPTURED_FULL_ROWS",
    "CAPTURED_HEIGHT",
    "CAPTURED_RADIUS",
    "CAPTURED_STRIDE",
    "CAPTURED_WIDTH",
    "LOGICAL_HEIGHT",
    "LOGICAL_WIDTH",
    "OWNER_X",
    "OWNER_Y",
    "PREFILTER_KERNEL_SHA256",
    "RADIUS2_KERNEL_SHA256",
    "RADIUS10_KERNEL_SHA256",
    "apply_color_noise",
    "apply_color_noise_radius10",
    "replay_h1",
    "replay_h1_radius10",
    "replay_h2",
    "replay_h2_radius10",
]


F32 = np.dtype("<f4")
U32 = np.dtype("<u4")

# 0x706E1820 + 64 * 6 == 0x706E19A0, in memory order.
RADIUS2_KERNEL_BITS = np.array(
    [
        0x3EE3ED91,
        0x3F63ED91,
        0x3EE3ED91,
        0x00000000,
        0x3F800000,
        0x3EA5F2B5,
        0x3EE9C38E,
        0x00000000,
        0x3EA4A815,
        0x3F24A815,
        0x3EA4A815,
        0x00000000,
        0x3F800000,
        0x3E6FC388,
        0x3D55F475,
        0x00000000,
    ],
    dtype=U32,
)
RADIUS2_KERNEL = RADIUS2_KERNEL_BITS.view(F32)
RADIUS2_KERNEL_SHA256 = hashlib.sha256(RADIUS2_KERNEL_BITS.tobytes()).hexdigest()

# 0x706E1820 + 64 * 14 == 0x706E1BA0, in memory order.
RADIUS10_KERNEL_BITS = np.array(
    [
        0x3D9FA793,
        0x3E1FA793,
        0x3D9FA793,
        0x00000000,
        0x3F800000,
        0xBFA913B1,
        0x3F21FB2B,
        0x00000000,
        0x3D7D7B55,
        0x3DFD7B55,
        0x3D7D7B55,
        0x00000000,
        0x3F800000,
        0xBF863883,
        0x3E979FB6,
        0x00000000,
    ],
    dtype=U32,
)
RADIUS10_KERNEL = RADIUS10_KERNEL_BITS.view(F32)
RADIUS10_KERNEL_SHA256 = hashlib.sha256(RADIUS10_KERNEL_BITS.tobytes()).hexdigest()
_RADIUS_KERNELS = {2: RADIUS2_KERNEL, 10: RADIUS10_KERNEL}

MASK_FORWARD = np.array([0, 0, 0xFFFFFFFF, 0], dtype=U32).view(F32)
MASK_REVERSE = np.array([0, 0xFFFFFFFF, 0, 0], dtype=U32).view(F32)
HI = np.float32(65534.0)
LO = np.float32(-65534.0)


def _vec4(value: Sequence[float] | np.ndarray) -> np.ndarray:
    result = np.asarray(value, dtype=F32)
    if result.shape != (4,):
        raise ValueError(f"expected vec4, got {result.shape}")
    return result.copy()


def _fadd(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.add(a, b, dtype=F32)


def _fsub(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.subtract(a, b, dtype=F32)


def _fmul(a: np.ndarray, b: np.ndarray | np.float32) -> np.ndarray:
    return np.multiply(a, b, dtype=F32)


def _minps(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Intel MINPS: the second operand wins unordered and equal lanes."""
    result = b.copy()
    take_a = (~np.isnan(a)) & (~np.isnan(b)) & (a < b)
    result[take_a] = a[take_a]
    return result


def _maxps(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Intel MAXPS: the second operand wins unordered and equal lanes."""
    result = b.copy()
    take_a = (~np.isnan(a)) & (~np.isnan(b)) & (a > b)
    result[take_a] = a[take_a]
    return result


def _shufps(a: np.ndarray, b: np.ndarray, imm: int) -> np.ndarray:
    """Bit-preserving SHUFPS using Intel destination/source lane rules."""
    au = a.view(U32)
    bu = b.view(U32)
    return np.array(
        [
            au[(imm >> 0) & 3],
            au[(imm >> 2) & 3],
            bu[(imm >> 4) & 3],
            bu[(imm >> 6) & 3],
        ],
        dtype=U32,
    ).view(F32)


def _and(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.bitwise_and(a.view(U32), b.view(U32)).view(F32)


def _or(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.bitwise_or(a.view(U32), b.view(U32)).view(F32)


def _andn(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.bitwise_and(np.bitwise_not(a.view(U32)), b.view(U32)).view(F32)


def _broadcast(value: np.float32 | float) -> np.ndarray:
    return np.full(4, np.float32(value), dtype=F32)


def _flat_f32(array: np.ndarray | MutableSequence[float], name: str) -> np.ndarray:
    result = np.asarray(array)
    if result.dtype != F32 or result.ndim != 1:
        raise ValueError(f"{name} must be a flat little-endian float32 array")
    if not result.flags.writeable:
        raise ValueError(f"{name} must be writeable")
    return result


def forward_70582720(
    dst: np.ndarray,
    src: np.ndarray,
    numerator: np.ndarray,
    denominator: np.ndarray,
    *,
    n: int | None = None,
    hi: np.float32 = HI,
    lo: np.float32 = LO,
) -> None:
    """Lane-exact left-to-right SSE body at 0x70582720."""
    dst = _flat_f32(dst, "dst")
    src = _flat_f32(src, "src")
    b = _vec4(numerator)
    a = _vec4(denominator)
    n = len(src) if n is None else n
    if n < 0 or n > len(src) or n > len(dst):
        raise ValueError("invalid n")
    q = n // 4
    v7 = b
    v0 = a
    m = MASK_FORWARD.copy()
    v0 = _shufps(v0, v0, 0xC6)
    v1 = np.zeros(4, dtype=F32)
    v7 = _shufps(v7, v7, 0xC6)
    v5 = _andn(m, v0)
    v3 = np.zeros(4, dtype=F32)
    prev = v1
    hi4 = _broadcast(hi)
    lo4 = _broadcast(lo)

    for block in range(q):
        v1 = prev
        offset = 4 * block
        v0 = src[offset : offset + 4].copy()
        v0 = _minps(v0, hi4)
        v0 = _maxps(v0, lo4)
        v1 = _shufps(v1, v0, 0x4E)
        v4 = _shufps(v3, v3, 0x4E)
        v3 = _fmul(v1, v7)
        v6 = _fmul(v4, v5)
        v3 = _fsub(v3, v6)
        v6 = _shufps(v3, v3, 0x4E)
        v6 = _fadd(v6, v3)
        v3 = _shufps(v6, v6, 0xB1)
        v3 = _fadd(v3, v6)
        v3 = _and(v3, m)
        v6 = _andn(m, v4)
        v3 = _or(v3, v6)
        v6 = v3
        v5 = _shufps(v5, v5, 0x93)
        v6 = _fmul(v6, v5)
        v4 = _shufps(v7, v7, 0x93)
        v1 = _fmul(v1, v4)
        v1 = _fsub(v1, v6)
        v6 = _shufps(v1, v1, 0x4E)
        v6 = _fadd(v6, v1)
        v1 = _shufps(v6, v6, 0xB1)
        v1 = _fadd(v1, v6)
        m = _shufps(m, m, 0x93)
        v1 = _and(v1, m)
        v6 = _andn(m, v3)
        v1 = _or(v1, v6)
        v1 = _shufps(v1, v1, 0x4E)
        v3 = v0
        v6 = v1
        v4 = _shufps(v4, v4, 0x39)
        v3 = _fmul(v3, v4)
        v5 = _shufps(v5, v5, 0x39)
        v6 = _fmul(v6, v5)
        v3 = _fsub(v3, v6)
        v6 = _shufps(v3, v3, 0x4E)
        v6 = _fadd(v6, v3)
        v3 = _shufps(v6, v6, 0xB1)
        v3 = _fadd(v3, v6)
        m = _shufps(m, m, 0x39)
        prev = v0
        v3 = _and(v3, m)
        v6 = _andn(m, v1)
        v3 = _or(v3, v6)
        v4 = _shufps(v4, v4, 0x93)
        v0 = _fmul(v0, v4)
        v1 = v3
        v5 = _shufps(v5, v5, 0x93)
        v1 = _fmul(v1, v5)
        v0 = _fsub(v0, v1)
        v1 = _shufps(v0, v0, 0x4E)
        v1 = _fadd(v1, v0)
        v0 = _shufps(v1, v1, 0xB1)
        v0 = _fadd(v0, v1)
        m = _shufps(m, m, 0x93)
        v1 = _andn(m, v3)
        v0 = _and(v0, m)
        v0 = _or(v0, v1)
        v4 = _shufps(v4, v4, 0x39)
        v3 = v0
        v7 = v4
        v5 = _shufps(v5, v5, 0x39)
        dst[offset : offset + 4] = v3
        m = _shufps(m, m, 0x39)


def reverse_70582570(
    dst: np.ndarray,
    src: np.ndarray,
    numerator: np.ndarray,
    denominator: np.ndarray,
    *,
    n: int | None = None,
    hi: np.float32 = HI,
    lo: np.float32 = LO,
) -> None:
    """Lane-exact right-to-left SSE body at 0x70582570."""
    dst = _flat_f32(dst, "dst")
    src = _flat_f32(src, "src")
    b = _vec4(numerator)
    a = _vec4(denominator)
    n = len(src) if n is None else n
    if n < 0 or n > len(src) or n > len(dst):
        raise ValueError("invalid n")
    q = n // 4
    v7 = b
    m = MASK_REVERSE.copy()
    v0 = a
    v0 = _shufps(v0, v0, 0x93)
    v7 = _shufps(v7, v7, 0x93)
    v6 = np.zeros(4, dtype=F32)
    v5 = _andn(m, v0)
    v3 = np.zeros(4, dtype=F32)
    prev = v6
    hi4 = _broadcast(hi)
    lo4 = _broadcast(lo)

    for block in range(q):
        v4 = lo4
        v1 = hi4
        v6 = prev
        offset = n - 4 - 4 * block
        v0 = src[offset : offset + 4].copy()
        v0 = _minps(v0, v1)
        v0 = _maxps(v0, v4)
        v4 = _shufps(v3, v3, 0x4E)
        v1 = _shufps(v0, v6, 0x4E)
        v3 = _fmul(v1, v7)
        v6 = _fmul(v4, v5)
        v3 = _fsub(v3, v6)
        v6 = _shufps(v3, v3, 0x4E)
        v6 = _fadd(v6, v3)
        v3 = _shufps(v6, v6, 0xB1)
        v3 = _fadd(v3, v6)
        v3 = _and(v3, m)
        v6 = _andn(m, v4)
        v3 = _or(v3, v6)
        v6 = v3
        v4 = _shufps(v7, v7, 0x39)
        v1 = _fmul(v1, v4)
        v5 = _shufps(v5, v5, 0x39)
        v6 = _fmul(v6, v5)
        v1 = _fsub(v1, v6)
        v6 = _shufps(v1, v1, 0x4E)
        v6 = _fadd(v6, v1)
        v1 = _shufps(v6, v6, 0xB1)
        v1 = _fadd(v1, v6)
        m = _shufps(m, m, 0x39)
        v1 = _and(v1, m)
        v6 = _andn(m, v3)
        v1 = _or(v1, v6)
        v1 = _shufps(v1, v1, 0x4E)
        v3 = v0
        v6 = v1
        v4 = _shufps(v4, v4, 0x93)
        v3 = _fmul(v3, v4)
        v5 = _shufps(v5, v5, 0x93)
        v6 = _fmul(v6, v5)
        v3 = _fsub(v3, v6)
        v6 = _shufps(v3, v3, 0x4E)
        v6 = _fadd(v6, v3)
        v3 = _shufps(v6, v6, 0xB1)
        v3 = _fadd(v3, v6)
        m = _shufps(m, m, 0x93)
        prev = v0
        v3 = _and(v3, m)
        v6 = _andn(m, v1)
        v3 = _or(v3, v6)
        v4 = _shufps(v4, v4, 0x39)
        v0 = _fmul(v0, v4)
        v1 = v3
        v5 = _shufps(v5, v5, 0x39)
        v1 = _fmul(v1, v5)
        v0 = _fsub(v0, v1)
        v1 = _shufps(v0, v0, 0x4E)
        v1 = _fadd(v1, v0)
        v0 = _shufps(v1, v1, 0xB1)
        v0 = _fadd(v0, v1)
        m = _shufps(m, m, 0x39)
        v1 = _andn(m, v3)
        v0 = _and(v0, m)
        v0 = _or(v0, v1)
        v4 = _shufps(v4, v4, 0x93)
        v3 = v0
        v7 = v4
        dst[offset : offset + 4] = v3
        v5 = _shufps(v5, v5, 0x93)
        m = _shufps(m, m, 0x93)


def vertical_70582480(
    state: np.ndarray,
    src: np.ndarray,
    dst: np.ndarray,
    numerator: np.ndarray,
    denominator: np.ndarray,
    *,
    n: int | None = None,
) -> None:
    """Lane-exact per-row vertical state step at 0x70582480."""
    state = _flat_f32(state, "state")
    src = _flat_f32(src, "src")
    dst = _flat_f32(dst, "dst")
    b = _vec4(numerator)
    a = _vec4(denominator)
    n = len(src) if n is None else n
    if n < 0 or n > len(src) or n > len(dst) or len(state) < 4 * n:
        raise ValueError("invalid n/state size")

    for block in range(n // 4):
        si = 16 * block
        pi = 4 * block
        x1 = state[si : si + 4].copy()
        y1 = state[si + 4 : si + 8].copy()
        x = src[pi : pi + 4].copy()
        x2 = state[si + 8 : si + 12].copy()
        y2 = state[si + 12 : si + 16].copy()
        t = _fmul(x1, b[1])
        u = _fmul(x, b[0])
        t = _fadd(t, u)
        u = _fmul(y1, a[1])
        t = _fsub(t, u)
        u = _fmul(x2, b[2])
        t = _fadd(t, u)
        u = _fmul(y2, a[2])
        t = _fsub(t, u)
        state[si : si + 4] = x
        state[si + 4 : si + 8] = t
        state[si + 8 : si + 12] = x1
        state[si + 12 : si + 16] = y1
        dst[pi : pi + 4] = t


def filter_70583250(
    src: np.ndarray,
    dst: np.ndarray,
    *,
    stride: int,
    n: int,
    rows: int,
    kernel: np.ndarray = RADIUS10_KERNEL,
    hi: np.float32 = HI,
    lo: np.float32 = LO,
) -> tuple[np.ndarray, np.ndarray]:
    """Exact pass ordering and buffers of 0x70583250 for tail==0."""
    src = _flat_f32(src, "src")
    dst = _flat_f32(dst, "dst")
    kernel = np.asarray(kernel, dtype=F32)
    if kernel.shape != (16,):
        raise ValueError("kernel must have 16 float32 coefficients")
    if stride <= 0 or n < 0 or rows < 0 or n > stride:
        raise ValueError("invalid dimensions")
    if len(src) < stride * rows or len(dst) < stride * rows:
        raise ValueError("planes are too small")
    state0 = np.zeros(4 * stride, dtype=F32)
    state1 = np.zeros(4 * stride, dtype=F32)
    b0, a0 = kernel[0:4], kernel[4:8]
    b1, a1 = kernel[8:12], kernel[12:16]

    for y in range(rows):
        start = stride * y
        source_row = src[start : start + n]
        dest_row = dst[start : start + n]
        forward_70582720(dest_row, source_row, b0, a0, n=n, hi=hi, lo=lo)
        forward_70582720(dest_row, dest_row, b1, a1, n=n, hi=hi, lo=lo)
        reverse_70582570(dest_row, dest_row, b1, a1, n=n, hi=hi, lo=lo)
        reverse_70582570(dest_row, dest_row, b0, a0, n=n, hi=hi, lo=lo)

    for y in range(rows):
        start = stride * y
        row = dst[start : start + n]
        vertical_70582480(state0, row, row, b0, a0, n=n)
        vertical_70582480(state1, row, row, b1, a1, n=n)

    for y in range(rows - 1, -1, -1):
        start = stride * y
        row = dst[start : start + n]
        vertical_70582480(state1, row, row, b1, a1, n=n)
        vertical_70582480(state0, row, row, b0, a0, n=n)

    return state0, state1


U16 = np.dtype("<u2")

CAPTURED_BORDER = 12
CAPTURED_WIDTH = 104
CAPTURED_HEIGHT = 88
CAPTURED_STRIDE = 512
CAPTURED_FULL_ROWS = 512
CAPTURED_RADIUS = 10
LOGICAL_WIDTH = 102
LOGICAL_HEIGHT = 86
OWNER_X = slice(32, 72)
OWNER_Y = slice(32, 56)

FPCW = 0x027F
MXCSR = 0x1FA0

# 0x706E1440, in memory order.  H1/H2 copy only the first eight dwords into
# the one-stage 0x70583400 object.
PREFILTER_KERNEL_BITS = np.array(
    (
        0x3D8A25FE,
        0x3E0A25FE,
        0x3D8A25FE,
        0x00000000,
        0x3F800000,
        0xBF924D2F,
        0x3ED35ABB,
        0x00000000,
    ),
    dtype=U32,
)
PREFILTER_KERNEL = PREFILTER_KERNEL_BITS.view(F32)
PREFILTER_KERNEL_SHA256 = hashlib.sha256(PREFILTER_KERNEL_BITS.tobytes()).hexdigest()

H1_SCALE = float.fromhex("0x1.99999a0000000p-5")
H2_OFFSET = 100.0
H2_RANGE = 200.0
H2_NORMALIZER = float.fromhex("0x1.47ae140000000p-8")
H2_ENERGY_SCALE = 40000.0

# Low-byte mask order recovered from the eight pointer branches in H1.
DIRECTION_OFFSETS = (
    (-1, 0),  # 0x01 N
    (0, 1),  # 0x02 E
    (1, 0),  # 0x04 S
    (0, -1),  # 0x08 W
    (-1, 1),  # 0x10 NE
    (1, 1),  # 0x20 SE
    (1, -1),  # 0x40 SW
    (-1, -1),  # 0x80 NW
)
SPECIAL_OPPOSITE_DIAGONALS = (0x0250, 0x02A0)


def _f32(value: float | np.float32) -> np.float32:
    """One native ``fstp dword ptr [...]`` boundary."""
    return np.float32(value)


def _f32_plane(value: np.ndarray, name: str, *, write: bool = False) -> np.ndarray:
    result = np.asarray(value)
    if result.dtype != F32 or result.ndim != 1 or not result.flags.c_contiguous:
        raise ValueError(
            f"{name} must be a contiguous flat little-endian float32 plane"
        )
    if write and not result.flags.writeable:
        raise ValueError(f"{name} must be writeable")
    return result


def _u16_plane(value: np.ndarray, name: str) -> np.ndarray:
    result = np.asarray(value)
    if result.dtype != U16 or result.ndim != 1 or not result.flags.c_contiguous:
        raise ValueError(f"{name} must be a contiguous flat little-endian uint16 plane")
    return result


def _validate_dimensions(
    border: int,
    width: int,
    height: int,
    stride: int,
    full_rows: int,
    *,
    captured_only: bool,
) -> int:
    if any(
        type(item) is not int for item in (border, width, height, stride, full_rows)
    ):
        raise ValueError("all dimensions must be native ints")
    if border < 0 or width < 0 or height < 0 or stride <= 0 or full_rows < 0:
        raise ValueError("negative geometry")
    if width > stride or height > full_rows:
        raise ValueError("logical dimensions exceed the plane allocation")
    if width < 32 or height < 4 * border or border < 1:
        raise ValueError("geometry cannot satisfy the native helper bounds")
    if (width - 16) & 3:
        raise ValueError("0x70582720 requires (width - 16) divisible by four")
    captured = (
        CAPTURED_BORDER,
        CAPTURED_WIDTH,
        CAPTURED_HEIGHT,
        CAPTURED_STRIDE,
        CAPTURED_FULL_ROWS,
    )
    if captured_only and (border, width, height, stride, full_rows) != captured:
        raise ValueError(f"only captured geometry {captured} is admitted")
    return stride * full_rows


def _require_distinct(named: tuple[tuple[str, np.ndarray], ...]) -> None:
    for index, (left_name, left) in enumerate(named):
        for right_name, right in named[index + 1 :]:
            if np.shares_memory(left, right):
                raise ValueError(
                    f"native planes {left_name} and {right_name} must not overlap"
                )


def filter_70583400(
    source: np.ndarray,
    destination: np.ndarray,
    *,
    stride: int,
    n: int,
    rows: int,
    hi: np.float32,
    lo: np.float32,
) -> np.ndarray:
    """Replay one-stage wrapper 0x70583400 using the exact SSE primitives."""
    source = _f32_plane(source, "source")
    destination = _f32_plane(destination, "destination", write=True)
    if stride <= 0 or n < 0 or rows < 0 or n > stride or (n & 3):
        raise ValueError("invalid one-stage filter dimensions")
    if len(source) < stride * rows or len(destination) < stride * rows:
        raise ValueError("one-stage filter planes are too small")

    numerator = PREFILTER_KERNEL[0:4]
    denominator = PREFILTER_KERNEL[4:8]
    state = np.zeros(4 * stride, dtype=F32)

    for row in range(rows):
        start = row * stride
        src = source[start : start + n]
        dst = destination[start : start + n]
        forward_70582720(
            dst,
            src,
            numerator,
            denominator,
            n=n,
            hi=hi,
            lo=lo,
        )
        reverse_70582570(
            dst,
            dst,
            numerator,
            denominator,
            n=n,
            hi=hi,
            lo=lo,
        )

    for row in range(rows):
        start = row * stride
        values = destination[start : start + n]
        vertical_70582480(
            state,
            values,
            values,
            numerator,
            denominator,
            n=n,
        )
    for row in range(rows - 1, -1, -1):
        start = row * stride
        values = destination[start : start + n]
        vertical_70582480(
            state,
            values,
            values,
            numerator,
            denominator,
            n=n,
        )
    return state


def _filter_slice_70583400(
    source: np.ndarray,
    destination: np.ndarray,
    *,
    offset: int,
    stride: int,
    n: int,
    rows: int,
    hi: np.float32,
    lo: np.float32,
) -> None:
    filter_70583400(
        source[offset:],
        destination[offset:],
        stride=stride,
        n=n,
        rows=rows,
        hi=hi,
        lo=lo,
    )


def _replay_h1_70573180_flat(
    packed_directions: np.ndarray,
    luminance: np.ndarray,
    chroma0: np.ndarray,
    chroma1: np.ndarray,
    confidence: np.ndarray,
    filtered_luminance: np.ndarray,
    border: int = CAPTURED_BORDER,
    width: int = CAPTURED_WIDTH,
    height: int = CAPTURED_HEIGHT,
    stride: int = CAPTURED_STRIDE,
    full_rows: int = CAPTURED_FULL_ROWS,
    *,
    captured_only: bool = True,
) -> None:
    """Replay H1 ``0x70573180`` with its native argument order.

    ``filtered_luminance`` is overwritten by the one-stage prefilter in
    ``[border:height-border, 8:width-8]``.  ``confidence`` is then attenuated
    in ``[2*border:height-2*border, 16:width-16]``.

    The high-byte count is used exactly as native (low four bits only); H1
    does not validate that it equals the mask popcount.
    """
    required = _validate_dimensions(
        border,
        width,
        height,
        stride,
        full_rows,
        captured_only=captured_only,
    )
    packed_directions = _u16_plane(packed_directions, "packed_directions")
    luminance = _f32_plane(luminance, "luminance")
    chroma0 = _f32_plane(chroma0, "chroma0")
    chroma1 = _f32_plane(chroma1, "chroma1")
    confidence = _f32_plane(confidence, "confidence", write=True)
    filtered_luminance = _f32_plane(
        filtered_luminance,
        "filtered_luminance",
        write=True,
    )
    planes = (
        ("luminance", luminance),
        ("chroma0", chroma0),
        ("chroma1", chroma1),
        ("confidence", confidence),
        ("filtered_luminance", filtered_luminance),
    )
    if len(packed_directions) < required or any(
        len(plane) < required for _, plane in planes
    ):
        raise ValueError("plane is smaller than stride * full_rows")
    _require_distinct(planes)

    filter_offset = border * stride + 8
    filter_rows = height - 2 * border
    filter_n = width - 16
    _filter_slice_70583400(
        luminance,
        filtered_luminance,
        offset=filter_offset,
        stride=stride,
        n=filter_n,
        rows=filter_rows,
        hi=_f32(65535.0),
        lo=_f32(0.0),
    )

    for row in range(2 * border, height - 2 * border):
        row_base = row * stride
        for column in range(16, width - 16):
            index = row_base + column
            packed = int(packed_directions[index])
            mask = packed & 0xFF
            count = (packed >> 8) & 0x0F

            sum_y = _f32(0.0)
            sum_c0 = _f32(0.0)
            sum_c1 = _f32(0.0)
            for bit, (dy, dx) in enumerate(DIRECTION_OFFSETS):
                if not mask & (1 << bit):
                    continue
                neighbor = index + dy * stride + dx

                # Every subtraction and every accumulator update is followed
                # by an explicit native float32 spill.
                delta_y = _f32(float(luminance[index]) - float(luminance[neighbor]))
                sum_y = _f32(float(delta_y) + float(sum_y))
                delta_c0 = _f32(float(chroma0[index]) - float(chroma0[neighbor]))
                sum_c0 = _f32(float(delta_c0) + float(sum_c0))
                delta_c1 = _f32(float(chroma1[index]) - float(chroma1[neighbor]))
                sum_c1 = _f32(float(delta_c1) + float(sum_c1))

            special = _f32(0.0)
            if packed in SPECIAL_OPPOSITE_DIAGONALS:
                chroma_sum = _f32(float(sum_c1) + float(sum_c0))
                special = _f32(abs(float(chroma_sum)))

            mean = _f32(0.0)
            if count != 0:
                absolute_y = abs(float(sum_y))
                numerator = _f32(absolute_y + float(special))
                mean = _f32(float(numerator) / float(count))

            threshold = _f32(float(filtered_luminance[index]) * H1_SCALE)
            difference = float(mean) - float(threshold)
            # TEST AH,0x41/JNE routes unordered values to the lower endpoint.
            if not difference > 0.0:
                factor = 0.0
            elif difference >= 1.0:
                factor = 1.0
            else:
                factor = difference
            confidence[index] = _f32(float(confidence[index]) * factor)


def _normalize_h2_value(value: np.float32) -> tuple[np.float32, np.float32]:
    """Scalar body at 0x70572C7F with both explicit output stores."""
    shifted = float(value) - H2_OFFSET
    # Native unordered compare takes the same branch as the lower clamp.
    if not shifted > 0.0:
        clipped = 0.0
    elif shifted < H2_RANGE:
        clipped = shifted
    else:
        clipped = H2_RANGE
    normalized = _f32(clipped * H2_NORMALIZER)
    energy = _f32(float(normalized) * H2_ENERGY_SCALE)
    return normalized, energy


def _x87_div(numerator: float, denominator: float) -> float:
    """Masked x87-style IEEE division without Python's zero exception."""
    with np.errstate(all="ignore"):
        return float(np.divide(np.float64(numerator), np.float64(denominator)))


def _blend_h2_values(
    amount: np.float32,
    filtered0: np.float32,
    filtered1: np.float32,
    original0: np.float32,
    original1: np.float32,
) -> tuple[np.float32, np.float32]:
    """Instruction-ordered scalar blend at 0x70572F30..0x7057308B."""
    # 0x70572F30 rejects zero, negative, and unordered amounts.
    if not float(amount) > 0.0:
        return original0, original1

    abs_original0 = _f32(abs(float(original0)))
    magnitude = _f32(abs(float(original1)) + float(abs_original0))

    # Native stores the first partial denominator as qword, then the final
    # denominator as dword.
    filtered_partial = float(abs(float(filtered0)) + 1.0)
    filtered_magnitude = _f32(abs(float(filtered1)) + filtered_partial)
    ratio = _f32(_x87_div(float(magnitude), float(filtered_magnitude)))

    delta = float(ratio) - 0.5
    if not delta > 0.0:
        half_factor = 0.0
    elif delta >= 0.5:
        half_factor = 0.5
    else:
        half_factor = delta
    factor = _f32(half_factor + half_factor)

    one_minus_amount = 1.0 - float(amount)
    weighted_filtered1 = float(amount) * float(filtered1)
    weighted_original1 = one_minus_amount * float(original1)
    intermediate1 = _f32(weighted_filtered1 + weighted_original1)

    weighted_filtered0 = float(amount) * float(filtered0)
    weighted_original0 = one_minus_amount * float(original0)
    intermediate0 = _f32(weighted_filtered0 + weighted_original0)

    one_minus_factor = 1.0 - float(factor)
    output0_filtered = float(intermediate0) * float(factor)
    output0_original = float(original0) * one_minus_factor
    output0 = _f32(output0_filtered + output0_original)

    output1_filtered = float(intermediate1) * float(factor)
    output1_original = float(original1) * one_minus_factor
    output1 = _f32(output1_filtered + output1_original)
    return output0, output1


def _replay_h2_70572b10_flat(
    radius: int,
    chroma0: np.ndarray,
    chroma1: np.ndarray,
    filtered0: np.ndarray,
    filtered1: np.ndarray,
    amount: np.ndarray,
    energy: np.ndarray,
    border: int = CAPTURED_BORDER,
    width: int = CAPTURED_WIDTH,
    height: int = CAPTURED_HEIGHT,
    stride: int = CAPTURED_STRIDE,
    full_rows: int = CAPTURED_FULL_ROWS,
    *,
    captured_only: bool = True,
) -> None:
    """Replay H2 ``0x70572B10`` with its native argument order.

    The proven radius-2 and radius-10 routes have no post-filter extension
    stage. Other radius table cells remain fail-closed because their
    coefficients and reached cleanup branch have not been admitted here.
    """
    if type(radius) is not int or radius not in _RADIUS_KERNELS:
        raise ValueError(
            f"only captured radii {tuple(_RADIUS_KERNELS)} are admitted"
        )
    kernel = _RADIUS_KERNELS[radius]
    required = _validate_dimensions(
        border,
        width,
        height,
        stride,
        full_rows,
        captured_only=captured_only,
    )
    chroma0 = _f32_plane(chroma0, "chroma0", write=True)
    chroma1 = _f32_plane(chroma1, "chroma1", write=True)
    filtered0 = _f32_plane(filtered0, "filtered0", write=True)
    filtered1 = _f32_plane(filtered1, "filtered1", write=True)
    amount = _f32_plane(amount, "amount", write=True)
    energy = _f32_plane(energy, "energy", write=True)
    planes = (
        ("chroma0", chroma0),
        ("chroma1", chroma1),
        ("filtered0", filtered0),
        ("filtered1", filtered1),
        ("amount", amount),
        ("energy", energy),
    )
    if any(len(plane) < required for _, plane in planes):
        raise ValueError("plane is smaller than stride * full_rows")
    _require_distinct(planes)

    filter_offset = border * stride + 8
    filter_rows = height - 2 * border
    filter_n = width - 16

    # 0x70572B6E..0x70572BD3: one-stage amount prefilter, in place.
    _filter_slice_70583400(
        amount,
        amount,
        offset=filter_offset,
        stride=stride,
        n=filter_n,
        rows=filter_rows,
        hi=_f32(1000.0),
        lo=_f32(0.0),
    )

    # 0x70572BD8..0x70572BE9 clears the complete allocated energy plane.
    energy[:required].view(U32).fill(np.uint32(0))

    # 0x70572BF1..0x70572DE3.  Vector-unrolled native iterations have the
    # same independent scalar spill boundaries as this loop.
    for row in range(border, height - border):
        row_base = row * stride
        for column in range(8, width - 8):
            index = row_base + column
            amount[index], energy[index] = _normalize_h2_value(amount[index])

    # 0x70572E22..0x70572EC7: select table index radius+4.
    filter_70583250(
        chroma0[filter_offset:],
        filtered0[filter_offset:],
        stride=stride,
        n=filter_n,
        rows=filter_rows,
        kernel=kernel,
        hi=_f32(65534.0),
        lo=_f32(-65534.0),
    )
    filter_70583250(
        chroma1[filter_offset:],
        filtered1[filter_offset:],
        stride=stride,
        n=filter_n,
        rows=filter_rows,
        kernel=kernel,
        hi=_f32(65534.0),
        lo=_f32(-65534.0),
    )

    # 0x70572ECC..0x705730B5: blend only the border-trimmed rectangle.
    for row in range(border, height - border):
        row_base = row * stride
        for column in range(border, width - border):
            index = row_base + column
            chroma0[index], chroma1[index] = _blend_h2_values(
                amount[index],
                filtered0[index],
                filtered1[index],
                chroma0[index],
                chroma1[index],
            )


def _validate_call_contract(
    radius: int,
    border: int,
    width: int,
    height: int,
    stride: int,
    full_rows: int,
) -> None:
    expected_geometry = (
        CAPTURED_BORDER,
        CAPTURED_WIDTH,
        CAPTURED_HEIGHT,
        CAPTURED_STRIDE,
        CAPTURED_FULL_ROWS,
    )
    actual_geometry = (border, width, height, stride, full_rows)
    actual = (radius, *actual_geometry)
    if any(type(value) is not int for value in actual):
        raise ValueError("the captured call contract requires native ints")
    if radius not in _RADIUS_KERNELS or actual_geometry != expected_geometry:
        raise ValueError(
            f"only captured radii {tuple(_RADIUS_KERNELS)} and geometry "
            f"{expected_geometry} are admitted"
        )


def _slot_plane(
    value: np.ndarray,
    name: str,
    dtype: np.dtype,
    *,
    write: bool,
) -> tuple[np.ndarray, np.ndarray]:
    plane = np.asarray(value)
    expected_shape = (CAPTURED_FULL_ROWS, CAPTURED_STRIDE)
    if (
        plane.dtype != dtype
        or plane.shape != expected_shape
        or not plane.flags.c_contiguous
    ):
        raise ValueError(
            f"{name} must be a contiguous {expected_shape} little-endian {dtype.name} slot plane"
        )
    if write and not plane.flags.writeable:
        raise ValueError(f"{name} must be writeable")
    return plane, plane.reshape(-1)


def _slot_f32(
    value: np.ndarray,
    name: str,
    *,
    write: bool,
) -> tuple[np.ndarray, np.ndarray]:
    return _slot_plane(value, name, F32, write=write)


def _slot_u16(value: np.ndarray, name: str) -> tuple[np.ndarray, np.ndarray]:
    return _slot_plane(value, name, U16, write=False)


def replay_h1(
    packed_directions: np.ndarray,
    luminance: np.ndarray,
    chroma0: np.ndarray,
    chroma1: np.ndarray,
    amount: np.ndarray,
    work: np.ndarray,
    *,
    radius: int = CAPTURED_RADIUS,
    border: int = CAPTURED_BORDER,
    width: int = CAPTURED_WIDTH,
    height: int = CAPTURED_HEIGHT,
    stride: int = CAPTURED_STRIDE,
    full_rows: int = CAPTURED_FULL_ROWS,
) -> None:
    """Replay H1 at ``0x70573180`` on actual native slot allocations.

    ``work`` receives filtered luminance. ``amount`` is attenuated in place.
    The geometry arguments exist only to make unsupported calls fail explicitly;
    values outside the captured radius-2/radius-10 contracts are rejected.
    """
    _validate_call_contract(radius, border, width, height, stride, full_rows)
    directions_2d, directions = _slot_u16(packed_directions, "packed_directions")
    luminance_2d, luminance_flat = _slot_f32(luminance, "luminance", write=False)
    chroma0_2d, chroma0_flat = _slot_f32(chroma0, "chroma0", write=False)
    chroma1_2d, chroma1_flat = _slot_f32(chroma1, "chroma1", write=False)
    amount_2d, amount_flat = _slot_f32(amount, "amount", write=True)
    work_2d, work_flat = _slot_f32(work, "work", write=True)
    _require_distinct(
        (
            ("packed_directions", directions_2d),
            ("luminance", luminance_2d),
            ("chroma0", chroma0_2d),
            ("chroma1", chroma1_2d),
            ("amount", amount_2d),
            ("work", work_2d),
        )
    )
    _replay_h1_70573180_flat(
        directions,
        luminance_flat,
        chroma0_flat,
        chroma1_flat,
        amount_flat,
        work_flat,
        border,
        width,
        height,
        stride,
        full_rows,
        captured_only=True,
    )


def replay_h2(
    chroma0: np.ndarray,
    chroma1: np.ndarray,
    scratch0: np.ndarray,
    scratch1: np.ndarray,
    amount: np.ndarray,
    work: np.ndarray,
    *,
    radius: int = CAPTURED_RADIUS,
    border: int = CAPTURED_BORDER,
    width: int = CAPTURED_WIDTH,
    height: int = CAPTURED_HEIGHT,
    stride: int = CAPTURED_STRIDE,
    full_rows: int = CAPTURED_FULL_ROWS,
) -> tuple[np.ndarray, np.ndarray]:
    """Replay H2 at ``0x70572B10`` and return the mutated chroma planes.

    ``scratch0`` and ``scratch1`` receive radius-selected filtered chroma. ``work``
    is cleared across its full allocation and reused for native energy values.
    """
    _validate_call_contract(radius, border, width, height, stride, full_rows)
    chroma0_2d, chroma0_flat = _slot_f32(chroma0, "chroma0", write=True)
    chroma1_2d, chroma1_flat = _slot_f32(chroma1, "chroma1", write=True)
    scratch0_2d, scratch0_flat = _slot_f32(scratch0, "scratch0", write=True)
    scratch1_2d, scratch1_flat = _slot_f32(scratch1, "scratch1", write=True)
    amount_2d, amount_flat = _slot_f32(amount, "amount", write=True)
    work_2d, work_flat = _slot_f32(work, "work", write=True)
    _require_distinct(
        (
            ("chroma0", chroma0_2d),
            ("chroma1", chroma1_2d),
            ("scratch0", scratch0_2d),
            ("scratch1", scratch1_2d),
            ("amount", amount_2d),
            ("work", work_2d),
        )
    )
    _replay_h2_70572b10_flat(
        radius,
        chroma0_flat,
        chroma1_flat,
        scratch0_flat,
        scratch1_flat,
        amount_flat,
        work_flat,
        border,
        width,
        height,
        stride,
        full_rows,
        captured_only=True,
    )
    return chroma0_2d, chroma1_2d


def apply_color_noise(
    packed_directions: np.ndarray,
    luminance: np.ndarray,
    chroma0: np.ndarray,
    chroma1: np.ndarray,
    scratch0: np.ndarray,
    scratch1: np.ndarray,
    amount: np.ndarray,
    work: np.ndarray,
    *,
    radius: int = CAPTURED_RADIUS,
    border: int = CAPTURED_BORDER,
    width: int = CAPTURED_WIDTH,
    height: int = CAPTURED_HEIGHT,
    stride: int = CAPTURED_STRIDE,
    full_rows: int = CAPTURED_FULL_ROWS,
) -> tuple[np.ndarray, np.ndarray]:
    """Apply a proven H1→H2 radius transition to eight slot planes.

    Every float plane is mutated exactly as the native helpers mutate it.
    Direction and luminance are read-only. The returned objects are the same
    ``chroma0`` and ``chroma1`` arrays supplied by the caller.
    """
    _validate_call_contract(radius, border, width, height, stride, full_rows)
    # Validate the complete call before H1 performs any mutation.
    named = (
        ("packed_directions", _slot_u16(packed_directions, "packed_directions")[0]),
        ("luminance", _slot_f32(luminance, "luminance", write=False)[0]),
        ("chroma0", _slot_f32(chroma0, "chroma0", write=True)[0]),
        ("chroma1", _slot_f32(chroma1, "chroma1", write=True)[0]),
        ("scratch0", _slot_f32(scratch0, "scratch0", write=True)[0]),
        ("scratch1", _slot_f32(scratch1, "scratch1", write=True)[0]),
        ("amount", _slot_f32(amount, "amount", write=True)[0]),
        ("work", _slot_f32(work, "work", write=True)[0]),
    )
    _require_distinct(named)
    replay_h1(
        packed_directions,
        luminance,
        chroma0,
        chroma1,
        amount,
        work,
        radius=radius,
        border=border,
        width=width,
        height=height,
        stride=stride,
        full_rows=full_rows,
    )
    return replay_h2(
        chroma0,
        chroma1,
        scratch0,
        scratch1,
        amount,
        work,
        radius=radius,
        border=border,
        width=width,
        height=height,
        stride=stride,
        full_rows=full_rows,
    )


# Preserve the original radius-10 public entry points. Their default radius
# remains 10; callers selecting another captured radius pass it explicitly.
replay_h1_radius10 = replay_h1
replay_h2_radius10 = replay_h2
apply_color_noise_radius10 = apply_color_noise
