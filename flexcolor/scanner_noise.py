"""Exact FlexColor scanner-noise reduction for the supported descriptors."""

from __future__ import annotations

import struct

import numpy as np


__all__ = (
    "reduce_aligned", "reduce_unaligned",
    "reduce_unaligned_strip",
)


_UNALIGNED_CENTRAL_STOP = {
    72: 48,
    74: 48,
    112: 80,
    # W114 metadata has equal aligned source/destination pointers; its exact
    # final oracle pins x96. W112's source is displaced by eight bytes.
    114: 96,
    116: 96,
    128: 112,
    136: 112,
    352: 336,
}

_PARTIAL_UNALIGNED_WIDTHS = frozenset((114, 116, 118, 120))


def _pavg(a: int, b: int) -> int:
    """SSE2 ``pavgw`` for one unsigned-word lane."""
    return (a + b + 1) >> 1


def _f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _rounded_mean(total: int, count: int) -> int:
    """``cvtdq2ps; divps; cvtps2dq`` under MXCSR 0x1fa0."""
    return round(_f32(_f32(total) / count))


def _wrap_start(width: int) -> int:
    return 16 + 16 * ((width - 17) // 16) + 1


def _sample(pixels: list[list[int]], y: int, x: int, wrap: int) -> int:
    width = len(pixels[0])
    if not width & 15:
        if x < 0:
            return pixels[y - 1][x + width]
        if x >= width:
            return pixels[y + 1][x - width]
        return pixels[y][x]
    # The partial final vector crosses two distinct scratch-buffer boundaries.
    # Odd lanes continue in the next row; four absent even lanes retain the
    # corresponding odd tail lanes' sign bits over a 0x7fff fill, then the
    # following even lane continues at column one of the next row.
    if x >= wrap and x & 1:
        return pixels[y + 1][x - wrap]
    if x >= width:
        if x < width + 8:
            return 0x7fff | (pixels[y][x - 7] & 0x8000)
        return pixels[y + 1][x - width - 7]
    return pixels[y][x]


def _feature(
    pixels: list[list[int]],
    y: int,
    x: int,
    wrap: int,
    diagonal_rounding: str | None = None,
) -> tuple[int, int, int, int]:
    get = lambda dy, dx: _sample(pixels, y + dy, x + dx, wrap)
    center = get(0, 0)
    north, south = get(-1, 0), get(1, 0)
    west, east = get(0, -1), get(0, 1)
    if (x ^ y) & 1:
        vertical = _pavg(north, south)
        horizontal = _pavg(west, east)
        smooth = _pavg(_pavg(vertical, horizontal), center)
        return vertical >> 1, horizontal >> 1, center >> 1, smooth >> 1

    axial = _pavg(_pavg(north, south), _pavg(west, east))
    northwest, southwest = get(-1, -1), get(1, -1)
    northeast, southeast = get(-1, 1), get(1, 1)
    left = (
        (northwest + southwest) >> 1
        if diagonal_rounding == "left"
        else _pavg(northwest, southwest)
    )
    right = (
        (northeast + southeast) >> 1
        if diagonal_rounding == "right"
        else _pavg(northeast, southeast)
    )
    diagonal = _pavg(left, right)
    smooth = _pavg(_pavg(center, diagonal), axial)
    return axial >> 1, diagonal >> 1, center >> 1, smooth >> 1


def reduce_aligned(source: np.ndarray) -> np.ndarray:
    """Return native ``0x705AA190`` noise reduction for an aligned plane.

    The input is the full 16-pixel-halo Bayer descriptor.  This implements
    the aligned SSE2 branch used by the captured 72x56 X5/949 object; callers
    must not use it as a substitute for FlexColor's distinct unaligned branch.
    """
    array = np.asarray(source)
    if array.ndim != 2 or array.dtype.kind != "u" or array.dtype.itemsize != 2:
        raise ValueError("source must be a two-dimensional uint16 plane")
    height, width = array.shape
    if width < 48 or height < 35:
        raise ValueError("source must include FlexColor's 16-pixel halo")

    original = [[int(value) for value in row] for row in array]
    output = [row.copy() for row in original]
    wrap = _wrap_start(width)
    features: list[list[tuple[int, int, int, int] | None]] = [
        [None] * width for _ in range(height)
    ]
    for y in range(1, height - 2):
        for x in range(1, width - 1):
            features[y][x] = _feature(original, y, x, wrap)

    for y in range(18, height - 16):
        for x in range(16, wrap - 1):
            if not (x & 1 or y & 1 or x & 15):
                target = _feature(original, y, x, wrap, "left")
            elif x & y & 1 and (x & 15) == 15:
                target = _feature(original, y, x, wrap, "right")
            else:
                target = features[y][x]
            assert target is not None

            total = count = 0
            for candidate_y in range(y - 16, y + 16, 2):
                for candidate_x in range(x - 16, x + 18, 2):
                    if (
                        not 0 <= candidate_x < width
                        if not width & 15
                        else candidate_x < 1
                    ):
                        continue
                    thresholds = (15, 15, 30, 10)
                    if not (x & 1 or y & 1) or (
                        x & y & 1 and candidate_x == x + 16
                    ):
                        thresholds = (11, 11, 30, 10)
                    if (
                        not (x & 1 or y & 1 or x & 15)
                        and candidate_x == x - 16
                    ):
                        candidate = _feature(
                            original, candidate_y, candidate_x, wrap, "left",
                        )
                    elif x & y & 1 and (candidate_x & 15) == 15:
                        candidate = _feature(
                            original, candidate_y, candidate_x, wrap, "right",
                        )
                    elif candidate_x in (0, width - 1) or candidate_x >= width:
                        candidate = _feature(
                            original, candidate_y, candidate_x, wrap,
                        )
                    else:
                        candidate = features[candidate_y][candidate_x]
                    assert candidate is not None
                    if all(
                        abs(actual - wanted) < limit
                        for actual, wanted, limit in zip(
                            candidate, target, thresholds,
                        )
                    ):
                        total += _sample(
                            original, candidate_y, candidate_x, wrap,
                        )
                        count += 1
            output[y][x] = _rounded_mean(total, count)

    return np.asarray(output, dtype=np.uint16)


def _scalar_feature(
    pixels: list[list[int]], y: int, x: int,
) -> tuple[int, int, int, int]:
    center = pixels[y][x]
    if (x ^ y) & 1:
        horizontal = (pixels[y][x - 1] + pixels[y][x + 1]) >> 1
        vertical = (pixels[y - 1][x] + pixels[y + 1][x]) >> 1
        return center, horizontal, vertical, center + horizontal + vertical
    cross = (
        pixels[y - 1][x] + pixels[y + 1][x]
        + pixels[y][x - 1] + pixels[y][x + 1]
    ) >> 2
    diagonal = (
        pixels[y - 1][x - 1] + pixels[y - 1][x + 1]
        + pixels[y + 1][x - 1] + pixels[y + 1][x + 1]
    ) >> 2
    return center, cross, diagonal, center + cross + diagonal


def _unaligned_feature(
    pixels: list[list[int]],
    y: int,
    x: int,
    diagonal_rounding: str | None = None,
    wrap_right: bool = False,
    southeast: int | None = None,
) -> tuple[int, ...]:
    center = pixels[y][x]
    north, south = pixels[y - 1][x], pixels[y + 1][x]
    west = pixels[y][x - 1]
    northwest, southwest = pixels[y - 1][x - 1], pixels[y + 1][x - 1]
    if wrap_right:
        chunk_start = x - 63
        east = pixels[y + 1][chunk_start]
        northeast = pixels[y][chunk_start]
        if southeast is None:
            southeast = pixels[y + 2][chunk_start]
    else:
        east = pixels[y][x + 1]
        northeast = pixels[y - 1][x + 1]
        southeast = pixels[y + 1][x + 1]

    vertical = _pavg(north, south)
    horizontal = _pavg(west, east)
    left = (
        (northwest + southwest) >> 1
        if diagonal_rounding == "left"
        else _pavg(northwest, southwest)
    )
    right = (
        (northeast + southeast) >> 1
        if diagonal_rounding == "right"
        else _pavg(northeast, southeast)
    )
    diagonal = _pavg(left, right)
    if (x ^ y) & 1:
        return (
            diagonal >> 1,
            vertical >> 1,
            horizontal >> 1,
            center >> 1,
            _pavg(_pavg(vertical, horizontal), center) >> 1,
        )
    axial = _pavg(vertical, horizontal)
    return (
        axial >> 1,
        diagonal >> 1,
        center >> 1,
        _pavg(_pavg(center, diagonal), axial) >> 1,
    )


def _unaligned_boundary(width: int) -> int:
    try:
        return _UNALIGNED_CENTRAL_STOP[width]
    except KeyError as error:
        raise ValueError(
            f"unproven unaligned FlexColor descriptor width: {width}",
        ) from error


def _reduce_unaligned_tail(
    original: list[list[int]], output: list[list[int]], x_start: int,
) -> None:
    height, width = len(original), len(original[0])
    x_stop = (width - 17) & ~1
    y_stop = (height - 17) & ~1
    for y in range(18, y_stop):
        for x in range(x_start, x_stop):
            target = _scalar_feature(original, y, x)
            structural_limit = 31 if (x ^ y) & 1 else 22
            total = count = 0
            for candidate_y in range(y - 16, y + 16, 2):
                for candidate_x in range(x - 16, x + 16, 2):
                    candidate = _scalar_feature(
                        original, candidate_y, candidate_x,
                    )
                    if (
                        abs(candidate[3] - target[3]) < 54
                        and abs(candidate[0] - target[0]) < 60
                        and abs(candidate[1] - target[1]) < structural_limit
                        and abs(candidate[2] - target[2]) < structural_limit
                    ):
                        total += original[candidate_y][candidate_x]
                        count += 1
            if count > 1:
                output[y][x] = total // count


def reduce_unaligned_strip(source: np.ndarray) -> np.ndarray:
    """Return the exact scalar right strip from native ``0x705ABFC0``.

    The remainder of that function's central SIMD region is deliberately not
    approximated here.  Unchanged central pixels therefore make this a
    composable primitive, not a complete unaligned noise-filter replacement.
    """
    array = np.asarray(source)
    if array.ndim != 2 or array.dtype.kind != "u" or array.dtype.itemsize != 2:
        raise ValueError("source must be a two-dimensional uint16 plane")
    height, width = array.shape
    if width < 49 or height < 35:
        raise ValueError("source must include FlexColor's 16-pixel halo")

    original = [[int(value) for value in row] for row in array]
    output = [row.copy() for row in original]
    _reduce_unaligned_tail(original, output, _unaligned_boundary(width))
    return np.asarray(output, dtype=np.uint16)


def reduce_unaligned(source: np.ndarray) -> np.ndarray:
    """Return native ``0x705ABFC0`` reduction for a captured unaligned plane."""
    array = np.asarray(source)
    if array.ndim != 2 or array.dtype.kind != "u" or array.dtype.itemsize != 2:
        raise ValueError("source must be a two-dimensional uint16 plane")
    height, width = array.shape
    if height < 35:
        raise ValueError("source must include FlexColor's 16-pixel halo")
    if width in _PARTIAL_UNALIGNED_WIDTHS:
        # Native stages a partial final SIMD vector in a 128-word scratch row.
        # Its missing lanes continue through the contiguous next source row;
        # the final row's padding is not read by the live output region.
        padded = np.zeros((height, 128), dtype=np.uint16)
        padded[:, :width] = array
        padded[:-1, width:] = array[1:, :128 - width]
        return reduce_unaligned(padded)[:, :width]
    central_stop = _unaligned_boundary(width)

    original = [[int(value) for value in row] for row in array]
    output = [row.copy() for row in original]
    _reduce_unaligned_tail(original, output, central_stop)

    features: list[list[tuple[int, ...] | None]] = [
        [None] * width for _ in range(height)
    ]
    for y in range(1, height - 1):
        for x in range(1, width - 1):
            features[y][x] = _unaligned_feature(original, y, x)

    y_stop = (height - 17) & ~1
    for y in range(18, y_stop):
        for x in range(16, central_stop):
            phase = ((y & 1) << 1) | (x & 1)
            target_rounding = None
            if phase in (0, 2) and not x & 15:
                target_rounding = "left"
            elif phase in (1, 3) and (x & 15) == 15:
                target_rounding = "right"
            target = (
                _unaligned_feature(original, y, x, target_rounding)
                if target_rounding else features[y][x]
            )
            assert target is not None

            total = count = 0
            for candidate_y in range(y - 16, y + 16, 2):
                for candidate_x in range(x - 16, x + 18, 2):
                    if (
                        phase in (0, 2)
                        and not x & 15
                        and candidate_x == x - 16
                    ):
                        continue
                    candidate_rounding = (
                        "right"
                        if phase in (1, 3) and (candidate_x & 15) == 15
                        else None
                    )
                    wrap_right = (
                        candidate_x == x + 16
                        and (candidate_x & 31) == 31
                    )
                    stale_southeast = None
                    if (
                        phase == 3
                        and (x & 15) == 15
                        and wrap_right
                        and candidate_y == y + 14
                    ):
                        stale_southeast = output[y - 1][x - 31]
                    candidate = (
                        _unaligned_feature(
                            original,
                            candidate_y,
                            candidate_x,
                            candidate_rounding,
                            wrap_right,
                            stale_southeast,
                        )
                        if candidate_rounding or wrap_right
                        else features[candidate_y][candidate_x]
                    )
                    assert candidate is not None

                    if phase in (1, 2):
                        thresholds = (10, 15, 15, 30, 10)
                    elif phase == 0 or (
                        phase == 3 and candidate_x == x + 16
                    ):
                        thresholds = (11, 11, 30, 10)
                    else:
                        thresholds = (15, 15, 30, 10)
                    if all(
                        abs(actual - wanted) < limit
                        for actual, wanted, limit in zip(
                            candidate, target, thresholds,
                        )
                    ):
                        total += original[candidate_y][candidate_x]
                        count += 1
            output[y][x] = _rounded_mean(total, count)

    return np.asarray(output, dtype=np.uint16)
