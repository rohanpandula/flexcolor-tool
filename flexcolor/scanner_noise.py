"""Exact FlexColor scanner-noise reduction for the supported descriptors."""

from __future__ import annotations

import struct
from bisect import bisect_left

import numpy as np

from .scanner_fff import UnsupportedFFF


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
    282: 272,
    352: 336,
    514: 496,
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
    def get(dy: int, dx: int) -> int:
        return _sample(pixels, y + dy, x + dx, wrap)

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


def _reduce_aligned_scalar(source: np.ndarray) -> np.ndarray:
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


def _reduce_unaligned_strip_scalar(source: np.ndarray) -> np.ndarray:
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


def _reduce_unaligned_scalar(source: np.ndarray) -> np.ndarray:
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
        return _reduce_unaligned_scalar(padded)[:, :width]
    central_stop = _unaligned_boundary(width)

    original = [[int(value) for value in row] for row in array]
    output = [row.copy() for row in original]
    _reduce_unaligned_tail(original, output, central_stop)
    if width in (282, 514):
        for y, row in enumerate(original):
            row.extend(original[y + 1][:32] if y + 1 < height else [0] * 32)
    sample_width = len(original[0])

    features: list[list[tuple[int, ...] | None]] = [
        [None] * sample_width for _ in range(height)
    ]
    for y in range(1, height - 1):
        for x in range(1, sample_width - 1):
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


def _pavg_array(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Vector ``pavgw`` with an explicitly widened unsigned sum."""
    return (a + b + np.uint32(1)) >> np.uint32(1)


def _rounded_mean_array(total: np.ndarray, count: np.ndarray) -> np.ndarray:
    """Vector ``cvtdq2ps; divps; cvtps2dq`` under round-to-nearest-even."""
    if np.any(count == 0):
        raise ZeroDivisionError("native noise-reduction candidate set is empty")
    quotient = total.astype(np.float32) / count.astype(np.float32)
    return np.rint(quotient).astype(np.uint16)


def _aligned_sample_grid(
    pixels: np.ndarray, y: np.ndarray, x: np.ndarray, wrap: int,
) -> np.ndarray:
    """Vector form of ``_sample`` for broadcast-compatible coordinates."""
    y, x = np.broadcast_arrays(y, x)
    mapped_y = np.array(y, dtype=np.intp, copy=True)
    mapped_x = np.array(x, dtype=np.intp, copy=True)
    width = pixels.shape[1]
    if not width & 15:
        left = x < 0
        right = x >= width
        mapped_y[left] -= 1
        mapped_x[left] += width
        mapped_y[right] += 1
        mapped_x[right] -= width
        return pixels[mapped_y, mapped_x]

    odd_wrap = (x >= wrap) & ((x & 1) != 0)
    beyond = (x >= width) & ~odd_wrap
    fill = beyond & (x < width + 8)
    next_row = beyond & ~fill
    negative = x < 0
    mapped_x[negative] += width
    mapped_y[odd_wrap] += 1
    mapped_x[odd_wrap] -= wrap
    mapped_x[fill] -= 7
    mapped_y[next_row] += 1
    mapped_x[next_row] -= width + 7
    sampled = pixels[mapped_y, mapped_x]
    return np.where(
        fill,
        np.uint32(0x7FFF) | (sampled & np.uint32(0x8000)),
        sampled,
    )


def _aligned_feature_planes(
    pixels: np.ndarray, wrap: int, max_x: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build normal, left-floor, and right-floor aligned feature planes."""
    height = pixels.shape[0]
    y = np.arange(2, height - 2, dtype=np.intp)[:, None]
    x = np.arange(max_x + 1, dtype=np.intp)[None, :]

    def sample(dy: int, dx: int) -> np.ndarray:
        return _aligned_sample_grid(pixels, y + dy, x + dx, wrap)

    center = sample(0, 0)
    north, south = sample(-1, 0), sample(1, 0)
    west, east = sample(0, -1), sample(0, 1)
    northwest, southwest = sample(-1, -1), sample(1, -1)
    northeast, southeast = sample(-1, 1), sample(1, 1)
    vertical = _pavg_array(north, south)
    horizontal = _pavg_array(west, east)
    axial = _pavg_array(vertical, horizontal)
    odd = ((x ^ y) & 1) != 0
    odd_features = np.stack((
        vertical >> 1,
        horizontal >> 1,
        center >> 1,
        _pavg_array(_pavg_array(vertical, horizontal), center) >> 1,
    ), axis=-1)
    left_normal = _pavg_array(northwest, southwest)
    right_normal = _pavg_array(northeast, southeast)

    def compose(left: np.ndarray, right: np.ndarray) -> np.ndarray:
        diagonal = _pavg_array(left, right)
        even_features = np.stack((
            axial >> 1,
            diagonal >> 1,
            center >> 1,
            _pavg_array(_pavg_array(center, diagonal), axial) >> 1,
        ), axis=-1)
        return np.where(odd[..., None], odd_features, even_features)

    normal = compose(left_normal, right_normal)
    left_floor = compose((northwest + southwest) >> 1, right_normal)
    right_floor = compose(left_normal, (northeast + southeast) >> 1)
    shape = (height, max_x + 1, 4)
    planes = []
    for values in (normal, left_floor, right_floor):
        plane = np.zeros(shape, dtype=np.int32)
        plane[2:height - 2] = values
        planes.append(plane)
    samples = np.zeros((height, max_x + 1), dtype=np.uint32)
    samples[2:height - 2] = center
    return planes[0], planes[1], planes[2], samples


def reduce_aligned(source: np.ndarray) -> np.ndarray:
    """Return exact native aligned reduction using vector candidate masks."""
    array = np.asarray(source)
    if array.ndim != 2 or array.dtype.kind != "u" or array.dtype.itemsize != 2:
        raise ValueError("source must be a two-dimensional uint16 plane")
    height, width = array.shape
    if width < 48 or height < 35:
        raise ValueError("source must include FlexColor's 16-pixel halo")
    original = array.astype(np.uint16, copy=False).astype(np.uint32)
    output = array.astype(np.uint16, copy=True)
    wrap = _wrap_start(width)
    ys = np.arange(18, height - 16, dtype=np.intp)
    xs = np.arange(16, wrap - 1, dtype=np.intp)
    y_grid, x_grid = np.meshgrid(ys, xs, indexing="ij")
    normal, left, right, samples = _aligned_feature_planes(
        original, wrap, int(xs[-1]) + 16,
    )
    target = normal[y_grid, x_grid].copy()
    target_left = ((y_grid & 1) == 0) & ((x_grid & 15) == 0)
    target_right = (
        ((y_grid & 1) != 0)
        & ((x_grid & 1) != 0)
        & ((x_grid & 15) == 15)
    )
    np.copyto(target, left[y_grid, x_grid], where=target_left[..., None])
    np.copyto(target, right[y_grid, x_grid], where=target_right[..., None])

    total = np.zeros(y_grid.shape, dtype=np.uint32)
    count = np.zeros(y_grid.shape, dtype=np.uint16)
    even_even = ((x_grid & 1) == 0) & ((y_grid & 1) == 0)
    odd_odd = ((x_grid & 1) != 0) & ((y_grid & 1) != 0)
    for dy in range(-16, 16, 2):
        candidate_y = ys + dy
        for dx in range(-16, 18, 2):
            candidate_x = xs + dx
            candidate = normal[
                candidate_y[:, None], candidate_x[None, :],
            ].copy()
            if dx == -16:
                np.copyto(
                    candidate,
                    left[candidate_y[:, None], candidate_x[None, :]],
                    where=target_left[..., None],
                )
            candidate_right = odd_odd & (
                ((candidate_x[None, :] & 15) == 15)
            )
            np.copyto(
                candidate,
                right[candidate_y[:, None], candidate_x[None, :]],
                where=candidate_right[..., None],
            )
            close_limit = np.where(
                even_even | (odd_odd & (dx == 16)), 11, 15,
            )
            accepted = (
                (np.abs(candidate[..., 0] - target[..., 0]) < close_limit)
                & (np.abs(candidate[..., 1] - target[..., 1]) < close_limit)
                & (np.abs(candidate[..., 2] - target[..., 2]) < 30)
                & (np.abs(candidate[..., 3] - target[..., 3]) < 10)
            )
            if not width & 15:
                accepted &= (
                    (candidate_x >= 0) & (candidate_x < width)
                )[None, :]
            else:
                accepted &= (candidate_x >= 1)[None, :]
            sampled = samples[
                candidate_y[:, None], candidate_x[None, :],
            ]
            total += np.where(accepted, sampled, np.uint32(0))
            count += accepted
    output[np.ix_(ys, xs)] = _rounded_mean_array(total, count)
    return output


def _unaligned_feature_planes(
    pixels: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build unaligned normal/rounded planes and the 64-sample wrap plane."""
    height, width = pixels.shape
    center = pixels[1:-1]
    north, south = pixels[:-2], pixels[2:]
    west, east = np.roll(center, 1, axis=1), np.roll(center, -1, axis=1)
    northwest = np.roll(north, 1, axis=1)
    southwest = np.roll(south, 1, axis=1)
    northeast = np.roll(north, -1, axis=1)
    southeast = np.roll(south, -1, axis=1)
    vertical = _pavg_array(north, south)
    horizontal = _pavg_array(west, east)
    left_normal = _pavg_array(northwest, southwest)
    right_normal = _pavg_array(northeast, southeast)
    y = np.arange(1, height - 1, dtype=np.intp)[:, None]
    x = np.arange(width, dtype=np.intp)[None, :]
    odd = ((x ^ y) & 1) != 0

    def compose(left_average: np.ndarray, right_average: np.ndarray) -> np.ndarray:
        diagonal = _pavg_array(left_average, right_average)
        odd_features = np.stack((
            diagonal >> 1,
            vertical >> 1,
            horizontal >> 1,
            center >> 1,
            _pavg_array(_pavg_array(vertical, horizontal), center) >> 1,
        ), axis=-1)
        axial = _pavg_array(vertical, horizontal)
        even_features = np.stack((
            axial >> 1,
            diagonal >> 1,
            center >> 1,
            _pavg_array(_pavg_array(center, diagonal), axial) >> 1,
            np.zeros_like(center),
        ), axis=-1)
        return np.where(odd[..., None], odd_features, even_features)

    normal_values = compose(left_normal, right_normal)
    left_values = compose((northwest + southwest) >> 1, right_normal)
    right_values = compose(left_normal, (northeast + southeast) >> 1)

    normal = np.zeros((height, width, 5), dtype=np.int32)
    left = np.zeros_like(normal)
    right = np.zeros_like(normal)
    normal[1:-1], left[1:-1], right[1:-1] = (
        normal_values, left_values, right_values,
    )

    wrap_center = pixels[1:-2]
    wrap_north, wrap_south = pixels[:-3], pixels[2:-1]
    wrap_west = np.roll(wrap_center, 1, axis=1)
    wrap_northwest = np.roll(wrap_north, 1, axis=1)
    wrap_southwest = np.roll(wrap_south, 1, axis=1)
    chunk = (np.arange(width, dtype=np.intp) - 63) % width
    wrap_east = pixels[2:-1, chunk]
    wrap_northeast = pixels[1:-2, chunk]
    wrap_southeast = pixels[3:, chunk]
    wrap_vertical = _pavg_array(wrap_north, wrap_south)
    wrap_horizontal = _pavg_array(wrap_west, wrap_east)
    wrap_left = _pavg_array(wrap_northwest, wrap_southwest)
    wrap_right_average = (wrap_northeast + wrap_southeast) >> 1
    wrap_diagonal = _pavg_array(wrap_left, wrap_right_average)
    wrap_y = np.arange(1, height - 2, dtype=np.intp)[:, None]
    wrap_odd = ((x ^ wrap_y) & 1) != 0
    wrap_odd_features = np.stack((
        wrap_diagonal >> 1,
        wrap_vertical >> 1,
        wrap_horizontal >> 1,
        wrap_center >> 1,
        _pavg_array(
            _pavg_array(wrap_vertical, wrap_horizontal), wrap_center,
        ) >> 1,
    ), axis=-1)
    wrap_axial = _pavg_array(wrap_vertical, wrap_horizontal)
    wrap_even_features = np.stack((
        wrap_axial >> 1,
        wrap_diagonal >> 1,
        wrap_center >> 1,
        _pavg_array(
            _pavg_array(wrap_center, wrap_diagonal), wrap_axial,
        ) >> 1,
        np.zeros_like(wrap_center),
    ), axis=-1)
    wrap = np.zeros_like(normal)
    wrap[1:-2] = np.where(
        wrap_odd[..., None], wrap_odd_features, wrap_even_features,
    )
    return normal, left, right, wrap


def _scalar_feature_plane(pixels: np.ndarray) -> np.ndarray:
    """Vector form of ``_scalar_feature`` for the unaligned right strip."""
    height, width = pixels.shape
    center = pixels[1:-1, 1:-1]
    north, south = pixels[:-2, 1:-1], pixels[2:, 1:-1]
    west, east = pixels[1:-1, :-2], pixels[1:-1, 2:]
    northwest, northeast = pixels[:-2, :-2], pixels[:-2, 2:]
    southwest, southeast = pixels[2:, :-2], pixels[2:, 2:]
    horizontal = (west + east) >> 1
    vertical = (north + south) >> 1
    cross = (north + south + west + east) >> 2
    diagonal = (northwest + northeast + southwest + southeast) >> 2
    y = np.arange(1, height - 1, dtype=np.intp)[:, None]
    x = np.arange(1, width - 1, dtype=np.intp)[None, :]
    odd = ((x ^ y) & 1) != 0
    odd_values = np.stack((
        center, horizontal, vertical, center + horizontal + vertical,
    ), axis=-1)
    even_values = np.stack((
        center, cross, diagonal, center + cross + diagonal,
    ), axis=-1)
    features = np.zeros((height, width, 4), dtype=np.int32)
    features[1:-1, 1:-1] = np.where(
        odd[..., None], odd_values, even_values,
    )
    return features


def _reduce_unaligned_tail_vector(
    original: np.ndarray, output: np.ndarray, x_start: int,
) -> None:
    height, width = original.shape
    x_stop = (width - 17) & ~1
    y_stop = (height - 17) & ~1
    ys = np.arange(18, y_stop, dtype=np.intp)
    xs = np.arange(x_start, x_stop, dtype=np.intp)
    if not ys.size or not xs.size:
        return
    y_grid, x_grid = np.meshgrid(ys, xs, indexing="ij")
    features = _scalar_feature_plane(original)
    target = features[y_grid, x_grid]
    total = np.zeros(y_grid.shape, dtype=np.uint32)
    count = np.zeros(y_grid.shape, dtype=np.uint16)
    structural_limit = np.where(((x_grid ^ y_grid) & 1) != 0, 31, 22)
    for dy in range(-16, 16, 2):
        candidate_y = ys + dy
        for dx in range(-16, 16, 2):
            candidate_x = xs + dx
            candidate = features[
                candidate_y[:, None], candidate_x[None, :],
            ]
            accepted = (
                (np.abs(candidate[..., 3] - target[..., 3]) < 54)
                & (np.abs(candidate[..., 0] - target[..., 0]) < 60)
                & (
                    np.abs(candidate[..., 1] - target[..., 1])
                    < structural_limit
                )
                & (
                    np.abs(candidate[..., 2] - target[..., 2])
                    < structural_limit
                )
            )
            total += np.where(
                accepted,
                original[candidate_y[:, None], candidate_x[None, :]],
                np.uint32(0),
            )
            count += accepted
    old = output[np.ix_(ys, xs)]
    divided = total // np.maximum(count, np.uint16(1))
    output[np.ix_(ys, xs)] = np.where(count > 1, divided, old)


def reduce_unaligned_strip(source: np.ndarray) -> np.ndarray:
    """Return the exact scalar right strip using vector candidate masks."""
    array = np.asarray(source)
    if array.ndim != 2 or array.dtype.kind != "u" or array.dtype.itemsize != 2:
        raise ValueError("source must be a two-dimensional uint16 plane")
    height, width = array.shape
    if width < 49 or height < 35:
        raise ValueError("source must include FlexColor's 16-pixel halo")
    original = array.astype(np.uint16, copy=False).astype(np.uint32)
    output = array.astype(np.uint16, copy=True)
    _reduce_unaligned_tail_vector(original, output, _unaligned_boundary(width))
    return output


def _stale_unaligned_candidate(
    original: np.ndarray, output: np.ndarray,
    y: np.ndarray, x: np.ndarray,
) -> np.ndarray:
    """Return the stateful phase-3 corner candidate from ``0x705ABFC0``."""
    candidate_y, candidate_x = y + 14, x + 16
    chunk = candidate_x - 63
    center = original[candidate_y, candidate_x]
    north = original[candidate_y - 1, candidate_x]
    south = original[candidate_y + 1, candidate_x]
    west = original[candidate_y, candidate_x - 1]
    east = original[candidate_y + 1, chunk]
    northwest = original[candidate_y - 1, candidate_x - 1]
    southwest = original[candidate_y + 1, candidate_x - 1]
    northeast = original[candidate_y, chunk]
    southeast = output[y - 1, x - 31].astype(np.uint32)
    vertical = _pavg_array(north, south)
    horizontal = _pavg_array(west, east)
    left = _pavg_array(northwest, southwest)
    right = (northeast + southeast) >> 1
    diagonal = _pavg_array(left, right)
    axial = _pavg_array(vertical, horizontal)
    return np.stack((
        axial >> 1,
        diagonal >> 1,
        center >> 1,
        _pavg_array(_pavg_array(center, diagonal), axial) >> 1,
    ), axis=-1).astype(np.int32)


def _scratch_acceptance_interval(pixels, y, x, target):
    """Exact half-open uint16 interval accepting the one-past-scratch word."""
    def feature(word):
        return _unaligned_feature(pixels, y, x, "right", True, word)

    first = feature(0)
    if abs(int(first[0]) - int(target[0])) >= 11 or abs(int(first[2]) - int(target[2])) >= 30:
        return None
    lower, upper = 0, 65536
    for channel, threshold in ((1, 11), (3, 10)):
        # Rounded unsigned averages are monotone in the unknown word.
        def values(word):
            return int(feature(word)[channel])

        lower = max(lower, bisect_left(range(65536), int(target[channel]) - threshold + 1, key=values))
        upper = min(upper, bisect_left(range(65536), int(target[channel]) + threshold, key=values))
    return (lower, upper) if lower < upper else None


def reduce_unaligned(source: np.ndarray, *, require_scratch_invariance: bool = True) -> np.ndarray:
    """Return native unaligned reduction, rejecting heap-dependent results.

    Disabling the guard only replays the historical adjacent-allocation model;
    it does not establish native heap independence.
    """
    array = np.asarray(source)
    if array.ndim != 2 or array.dtype.kind != "u" or array.dtype.itemsize != 2:
        raise ValueError("source must be a two-dimensional uint16 plane")
    height, width = array.shape
    if height < 35:
        raise ValueError("source must include FlexColor's 16-pixel halo")
    if width in _PARTIAL_UNALIGNED_WIDTHS:
        padded = np.zeros((height, 128), dtype=np.uint16)
        padded[:, :width] = array
        padded[:-1, width:] = array[1:, :128 - width]
        return reduce_unaligned(padded, require_scratch_invariance=require_scratch_invariance)[:, :width]
    central_stop = _unaligned_boundary(width)
    original = array.astype(np.uint16, copy=False).astype(np.uint32)
    output = array.astype(np.uint16, copy=True)
    _reduce_unaligned_tail_vector(original, output, central_stop)
    if width in (282, 514):
        # These captured scratch chunks continue through the physical next
        # source row; extending only sampling preserves the true tail bounds.
        extended = np.pad(original, ((0, 0), (0, 32)))
        extended[:-1, width:] = original[1:, :32]
        original = extended

    y_stop = (height - 17) & ~1
    ys = np.arange(18, y_stop, dtype=np.intp)
    xs = np.arange(16, central_stop, dtype=np.intp)
    if not ys.size or not xs.size:
        return output
    y_grid, x_grid = np.meshgrid(ys, xs, indexing="ij")
    phase = ((y_grid & 1) << 1) | (x_grid & 1)
    normal, left, right, wrap = _unaligned_feature_planes(original)
    target = normal[y_grid, x_grid].copy()
    target_left = np.isin(phase, (0, 2)) & ((x_grid & 15) == 0)
    target_right = np.isin(phase, (1, 3)) & ((x_grid & 15) == 15)
    np.copyto(target, left[y_grid, x_grid], where=target_left[..., None])
    np.copyto(target, right[y_grid, x_grid], where=target_right[..., None])

    total = np.zeros(y_grid.shape, dtype=np.uint32)
    count = np.zeros(y_grid.shape, dtype=np.uint16)
    odd_feature = np.isin(phase, (1, 2))
    even_x_boundary = np.isin(phase, (0, 2)) & ((x_grid & 15) == 0)
    for dy in range(-16, 16, 2):
        candidate_y = ys + dy
        for dx in range(-16, 18, 2):
            candidate_x = xs + dx
            candidate = normal[
                candidate_y[:, None], candidate_x[None, :],
            ].copy()
            candidate_right = (
                ((x_grid & 1) != 0)
                & ((candidate_x[None, :] & 15) == 15)
            )
            np.copyto(
                candidate,
                right[candidate_y[:, None], candidate_x[None, :]],
                where=candidate_right[..., None],
            )
            wrap_right = (
                dx == 16
                and np.any((candidate_x & 31) == 31)
            )
            if wrap_right:
                wrap_columns = (candidate_x & 31) == 31
                np.copyto(
                    candidate,
                    wrap[candidate_y[:, None], candidate_x[None, :]],
                    where=wrap_columns[None, :, None],
                )
            else:
                wrap_columns = np.zeros(candidate_x.shape, dtype=bool)

            accepted_odd = (
                (np.abs(candidate[..., 0] - target[..., 0]) < 10)
                & (np.abs(candidate[..., 1] - target[..., 1]) < 15)
                & (np.abs(candidate[..., 2] - target[..., 2]) < 15)
                & (np.abs(candidate[..., 3] - target[..., 3]) < 30)
                & (np.abs(candidate[..., 4] - target[..., 4]) < 10)
            )
            close_limit = np.where(
                (phase == 0) | ((phase == 3) & (dx == 16)), 11, 15,
            )
            accepted_even = (
                (np.abs(candidate[..., 0] - target[..., 0]) < close_limit)
                & (np.abs(candidate[..., 1] - target[..., 1]) < close_limit)
                & (np.abs(candidate[..., 2] - target[..., 2]) < 30)
                & (np.abs(candidate[..., 3] - target[..., 3]) < 10)
            )
            accepted = np.where(odd_feature, accepted_odd, accepted_even)
            if dx == -16:
                accepted &= ~even_x_boundary
            if dy == 14 and dx == 16:
                accepted &= ~(
                    (phase == 3) & wrap_columns[None, :]
                )
            total += np.where(
                accepted,
                original[candidate_y[:, None], candidate_x[None, :]],
                np.uint32(0),
            )
            count += accepted

    means = _rounded_mean_array(total, count)
    even_rows = (ys & 1) == 0
    output[np.ix_(ys[even_rows], xs)] = means[even_rows]

    stale_y_index = np.flatnonzero((ys & 1) != 0)
    stale_x_index = np.flatnonzero((xs & 31) == 15)
    if stale_y_index.size and stale_x_index.size:
        stale_y = ys[stale_y_index][:, None]
        stale_x = xs[stale_x_index][None, :]
        candidate = _stale_unaligned_candidate(
            original, output, stale_y, stale_x,
        )
        wanted = target[np.ix_(stale_y_index, stale_x_index)]
        accepted = (
            (np.abs(candidate[..., 0] - wanted[..., 0]) < 11)
            & (np.abs(candidate[..., 1] - wanted[..., 1]) < 11)
            & (np.abs(candidate[..., 2] - wanted[..., 2]) < 30)
            & (np.abs(candidate[..., 3] - wanted[..., 3]) < 10)
        )
        selected = np.ix_(stale_y_index, stale_x_index)
        stale_total = total[selected]
        stale_count = count[selected]
        if require_scratch_invariance:
            for row, y in enumerate(stale_y[:, 0]):
                for column, x in enumerate(stale_x[0]):
                    interval = _scratch_acceptance_interval(
                        original, int(y) + 14, int(x) + 16,
                        wanted[row, column],
                    )
                    if interval is None or interval == (0, 65536):
                        continue
                    base_total = int(stale_total[row, column])
                    base_count = int(stale_count[row, column])
                    value = int(original[y + 14, x + 16])
                    if _rounded_mean(base_total, base_count) != _rounded_mean(
                        base_total + value, base_count + 1,
                    ):
                        raise UnsupportedFFF(
                            "native noise output depends on an allocation-dependent scratch "
                            f"sample at descriptor ({x}, {y})"
                        )
        stale_total += np.where(
            accepted,
            original[stale_y + 14, stale_x + 16],
            np.uint32(0),
        )
        stale_count += accepted
        total[selected], count[selected] = stale_total, stale_count
    output[np.ix_(ys, xs)] = _rounded_mean_array(total, count)
    return output
