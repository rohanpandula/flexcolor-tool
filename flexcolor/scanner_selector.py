"""Direct, bit-exact FlexColor 4.8.9 CGradient selector."""
from __future__ import annotations

import numpy as np


WIDTH = 72
HEIGHT = 56
STRIDE = 512


def _plane(value, dtype, height):
    result = np.asarray(value, dtype=dtype)
    if result.shape != (height, STRIDE):
        raise ValueError(f"expected {(height, STRIDE)} plane, got {result.shape}")
    return result


def _fadd(a, b):
    return np.add(a, b, dtype=np.float32)


def _fsub(a, b):
    return np.subtract(a, b, dtype=np.float32)


def _fmul(a, b):
    return np.multiply(a, b, dtype=np.float32)


def _sse_min(a, b):
    a, b = np.asarray(a, np.float32), np.asarray(b, np.float32)
    return np.where(a < b, a, b).astype(np.float32)


def _sse_max(a, b):
    a, b = np.asarray(a, np.float32), np.asarray(b, np.float32)
    return np.where(a > b, a, b).astype(np.float32)


def _fabs(a):
    result = np.asarray(a, np.float32).copy()
    result.view(np.uint32)[:] &= np.uint32(0x7FFFFFFF)
    return result


def _clamp3(value, a, b):
    one = np.float32(1)
    high = _sse_max(_sse_max(a, b), one)
    low = _sse_min(_sse_min(a, b), one)
    return _sse_min(_sse_max(value, low), high)


def _gather(flat, indexes):
    return flat[np.asarray(indexes, np.int64)].astype(np.float32, copy=True)


def _sat16(value):
    return max(-32768, min(32767, int(value)))


def _sadd(*values):
    result = 0
    for value in values:
        result = _sat16(result + value)
    return result


_RAW_PAIRS = (
    ((1, 11, 1), (2, 12, 2), (3, 13, 1), (6, 16, 1), (7, 17, 2), (8, 18, 1)),
    ((6, 8, 1), (7, 9, 1), (11, 13, 2), (12, 14, 2), (16, 18, 1), (17, 19, 1)),
    ((6, 16, 1), (7, 17, 2), (8, 18, 1), (11, 21, 1), (12, 22, 2), (13, 23, 1)),
    ((5, 7, 1), (6, 8, 1), (10, 12, 2), (11, 13, 2), (15, 17, 1), (16, 18, 1)),
    ((3, 7, 2), (4, 12, 2), (7, 11, 2), (8, 16, 2), (9, 13, 2), (13, 17, 2)),
    ((6, 18, 2), (7, 13, 2), (11, 17, 2), (12, 24, 2), (13, 19, 2), (17, 23, 2)),
    ((7, 11, 2), (8, 16, 2), (11, 15, 2), (12, 20, 2), (13, 17, 2), (17, 21, 2)),
    ((0, 12, 2), (1, 7, 2), (5, 11, 2), (6, 18, 2), (7, 13, 2), (11, 17, 2)),
)

_SIMPLE_RAW_PAIRS = (
    *_RAW_PAIRS[:4],
    ((3, 11, 2), (4, 12, 2), (8, 16, 2), (9, 17, 2)),
    ((6, 18, 2), (7, 19, 2), (11, 23, 2), (12, 24, 2)),
    ((7, 15, 2), (8, 16, 2), (12, 20, 2), (13, 21, 2)),
    ((0, 12, 2), (1, 13, 2), (5, 17, 2), (6, 18, 2)),
)


def _residual_scores(residual, y, x):
    def r(dy, dx):
        return int(residual[y + dy, x + dx]) >> 2

    def ad(a, b):
        return _sat16(abs(r(*a) - r(*b)))

    def chain(points):
        return _sadd(*(ad(points[i], points[i + 1]) for i in range(len(points) - 1)))

    n0 = chain(((-2, 0), (-1, 0), (0, 0), (1, 0)))
    nl = chain(((-2, -1), (-1, -1), (0, -1), (1, -1)))
    nr = chain(((-2, 1), (-1, 1), (0, 1), (1, 1)))
    north = _sadd(n0, _sadd(nl, nr) >> 1)

    s0 = chain(((-1, 0), (0, 0), (1, 0), (2, 0)))
    sl = chain(((-1, -1), (0, -1), (1, -1), (2, -1)))
    sr = chain(((-1, 1), (0, 1), (1, 1), (2, 1)))
    south = _sadd(s0, _sadd(sl, sr) >> 1)

    e0 = chain(((0, -1), (0, 0), (0, 1), (0, 2)))
    eu = chain(((-1, -1), (-1, 0), (-1, 1), (-1, 2)))
    ed = chain(((1, -1), (1, 0), (1, 1), (1, 2)))
    east = _sadd(e0, _sadd(ed, eu) >> 1)

    w0 = chain(((0, -2), (0, -1), (0, 0), (0, 1)))
    wu = chain(((-1, -2), (-1, -1), (-1, 0), (-1, 1)))
    wd = chain(((1, -2), (1, -1), (1, 0), (1, 1)))
    west = _sadd(w0, _sadd(wd, wu) >> 1)

    ne = _sadd(
        ad((1, -1), (0, 0)), ad((-1, 1), (0, 0)),
        ad((-1, 1), (-2, 2)), ad((-1, 0), (-2, 1)) >> 1,
        ad((-1, 0), (0, -1)), ad((-1, 2), (0, 1)) >> 1,
        ad((1, 0), (0, 1)),
    )
    se = _sadd(
        ad((1, 1), (0, 0)), ad((-1, -1), (0, 0)),
        ad((1, 1), (2, 2)), ad((-1, 0), (0, 1)),
        ad((1, 0), (0, -1)), ad((1, 2), (0, 1)) >> 1,
        ad((1, 0), (2, 1)) >> 1,
    )
    sw = _sadd(
        ad((1, -1), (0, 0)), ad((-1, 1), (0, 0)),
        ad((1, -1), (2, -2)), ad((-1, 0), (0, -1)),
        ad((1, 0), (0, 1)), ad((1, -2), (0, -1)) >> 1,
        ad((1, 0), (2, -1)) >> 1,
    )
    nw = _sadd(
        ad((1, 1), (0, 0)), ad((-1, -1), (0, 0)),
        ad((-1, -1), (-2, -2)), ad((-1, 0), (-2, -1)) >> 1,
        ad((-1, 0), (0, 1)), ad((-1, -2), (0, -1)) >> 1,
        ad((1, 0), (0, -1)),
    )
    return north, east, south, west, ne, se, sw, nw


def _raw_score(raw, y, x, pairs):
    values = [int(raw[y + q // 5 - 2, x + q % 5 - 2]) for q in range(25)]
    full = [abs(values[a] - values[b]) for a, b, weight in pairs if weight == 2]
    half = [abs(values[a] - values[b]) for a, b, weight in pairs if weight == 1]
    return _sat16(_sat16(sum(full)) + (_sat16(sum(half)) >> 1))


def _score_planes(source, residual, width):
    height = source.shape[0]
    work_width = (width + 7) // 8 * 8
    score_end = min(work_width, STRIDE - 2)
    scores_a = np.zeros((8, height, STRIDE), np.int16)
    scores_b = np.zeros_like(scores_a)
    if height <= 8 or work_width <= 4:
        return scores_a, scores_b

    shifted_residual = residual.astype(np.int32)
    np.right_shift(shifted_residual, 2, out=shifted_residual)
    residual_window = np.lib.stride_tricks.sliding_window_view(
        shifted_residual, (5, 5),
    )[2:height - 6, 2:score_end - 2]
    raw_window = np.lib.stride_tricks.sliding_window_view(
        (source >> 3).astype(np.int32), (5, 5),
    )[2:height - 6, 2:score_end - 2]
    limit = np.int32(32767)

    def cap(value):
        return np.minimum(value, limit)

    def sample(dy, dx):
        return residual_window[..., dy + 2, dx + 2]

    def difference(first, second):
        return np.abs(sample(*first) - sample(*second))

    def chain(points):
        return cap(sum(
            difference(points[index], points[index + 1])
            for index in range(len(points) - 1)
        ))

    n0 = chain(((-2, 0), (-1, 0), (0, 0), (1, 0)))
    nl = chain(((-2, -1), (-1, -1), (0, -1), (1, -1)))
    nr = chain(((-2, 1), (-1, 1), (0, 1), (1, 1)))
    north = cap(n0 + (cap(nl + nr) >> 1))

    s0 = chain(((-1, 0), (0, 0), (1, 0), (2, 0)))
    sl = chain(((-1, -1), (0, -1), (1, -1), (2, -1)))
    sr = chain(((-1, 1), (0, 1), (1, 1), (2, 1)))
    south = cap(s0 + (cap(sl + sr) >> 1))

    e0 = chain(((0, -1), (0, 0), (0, 1), (0, 2)))
    eu = chain(((-1, -1), (-1, 0), (-1, 1), (-1, 2)))
    ed = chain(((1, -1), (1, 0), (1, 1), (1, 2)))
    east = cap(e0 + (cap(ed + eu) >> 1))

    w0 = chain(((0, -2), (0, -1), (0, 0), (0, 1)))
    wu = chain(((-1, -2), (-1, -1), (-1, 0), (-1, 1)))
    wd = chain(((1, -2), (1, -1), (1, 0), (1, 1)))
    west = cap(w0 + (cap(wd + wu) >> 1))

    ne = cap(sum((
        difference((1, -1), (0, 0)), difference((-1, 1), (0, 0)),
        difference((-1, 1), (-2, 2)), difference((-1, 0), (-2, 1)) >> 1,
        difference((-1, 0), (0, -1)), difference((-1, 2), (0, 1)) >> 1,
        difference((1, 0), (0, 1)),
    )))
    se = cap(sum((
        difference((1, 1), (0, 0)), difference((-1, -1), (0, 0)),
        difference((1, 1), (2, 2)), difference((-1, 0), (0, 1)),
        difference((1, 0), (0, -1)), difference((1, 2), (0, 1)) >> 1,
        difference((1, 0), (2, 1)) >> 1,
    )))
    southwest = cap(sum((
        difference((1, -1), (0, 0)), difference((-1, 1), (0, 0)),
        difference((1, -1), (2, -2)), difference((-1, 0), (0, -1)),
        difference((1, 0), (0, 1)), difference((1, -2), (0, -1)) >> 1,
        difference((1, 0), (2, -1)) >> 1,
    )))
    nw = cap(sum((
        difference((1, 1), (0, 0)), difference((-1, -1), (0, 0)),
        difference((-1, -1), (-2, -2)), difference((-1, 0), (-2, -1)) >> 1,
        difference((-1, 0), (0, 1)), difference((-1, -2), (0, -1)) >> 1,
        difference((1, 0), (0, -1)),
    )))
    scores_a[:, 4:height - 4, 4:score_end] = np.stack(
        (north, east, south, west, ne, se, southwest, nw),
    ).astype(np.int16)

    def raw_score(pairs):
        full = np.zeros(raw_window.shape[:2], np.int32)
        half = np.zeros_like(full)
        for first, second, weight in pairs:
            value = np.abs(
                raw_window[..., first // 5, first % 5]
                - raw_window[..., second // 5, second % 5]
            )
            if weight == 2:
                full += value
            else:
                half += value
        return cap(cap(full) + (cap(half) >> 1))

    raw_scores = [raw_score(pairs) for pairs in _RAW_PAIRS]
    scores_b[:4, 4:height - 4, 4:score_end] = np.stack(
        raw_scores[:4],
    ).astype(np.int16)
    even = (
        (np.arange(4, score_end)[None, :]
         - np.arange(4, height - 4)[:, None]) & 1
    ) == 0
    for direction in range(4, 8):
        simple = raw_score(_SIMPLE_RAW_PAIRS[direction])
        scores_b[direction, 4:height - 4, 4:score_end] = np.where(
            even, raw_scores[direction], simple,
        ).astype(np.int16)
    return scores_a, scores_b


def _cardinal_candidates(source, horizontal, vertical, y, x, k):
    sf, hf, vf = source.reshape(-1), horizontal.reshape(-1), vertical.reshape(-1)
    center = _gather(sf, y * STRIDE + x)
    north = _fmul(_gather(vf, (y - 1) * STRIDE + k), center)
    south = _fmul(_gather(vf, (y + 1) * STRIDE + k), center)
    if y & 1:
        west = _fmul(_gather(hf, y * STRIDE + k), center)
        east = _fmul(_gather(hf, y * STRIDE + k + 1), center)
    else:
        east = _fmul(_gather(hf, y * STRIDE + k), center)
        west = _fmul(_gather(hf, y * STRIDE + k - 1), center)
    return np.stack((north, east, south, west))


def _diagonal_candidates(source, metric, y, x, k):
    sf, mf = source.reshape(-1), metric.reshape(-1)
    center = _gather(sf, y * STRIDE + x)
    ur = _gather(sf, (y - 1) * STRIDE + x + 1)
    ul = _gather(sf, (y - 1) * STRIDE + x - 1)
    lr = _gather(sf, (y + 1) * STRIDE + x + 1)
    ll = _gather(sf, (y + 1) * STRIDE + x - 1)
    m0 = _gather(mf, y * STRIDE + k)
    if y & 1:
        mul = _gather(mf, (y - 1) * STRIDE + k)
        mur = _gather(mf, (y - 1) * STRIDE + k + 1)
        mll = _gather(mf, (y + 1) * STRIDE + k)
        mlr = _gather(mf, (y + 1) * STRIDE + k + 1)
    else:
        mur = _gather(mf, (y - 1) * STRIDE + k)
        mul = _gather(mf, (y - 1) * STRIDE + k - 1)
        mlr = _gather(mf, (y + 1) * STRIDE + k)
        mll = _gather(mf, (y + 1) * STRIDE + k - 1)

    center_ne_sw_alt = _clamp3(
        m0,
        _gather(mf, (y - 2) * STRIDE + k - 1),
        _gather(mf, (y + 2) * STRIDE + k + 1),
    )
    center_se_nw_alt = _clamp3(
        m0,
        _gather(mf, (y - 2) * STRIDE + k + 1),
        _gather(mf, (y + 2) * STRIDE + k - 1),
    )
    mean_ne_sw = _fmul(_fadd(ur, ll), np.float32(0.5))
    ne_sw_isolated = _fmul(mean_ne_sw, np.float32(0.25)) < _sse_min(
        _fabs(_fsub(mean_ne_sw, lr)), _fabs(_fsub(mean_ne_sw, ul)),
    )
    mean_se_nw = _fmul(_fadd(lr, ul), np.float32(0.5))
    se_nw_isolated = _fmul(mean_se_nw, np.float32(0.25)) < _sse_min(
        _fabs(_fsub(mean_se_nw, ll)), _fabs(_fsub(mean_se_nw, ur)),
    )
    center_ne_sw = np.where(ne_sw_isolated, center_ne_sw_alt, m0).astype(np.float32)
    center_se_nw = np.where(se_nw_isolated, center_se_nw_alt, m0).astype(np.float32)
    center_ne_sw = _fmul(center_ne_sw, center)
    center_se_nw = _fmul(center_se_nw, center)

    factor_ur = _clamp3(mur, mul, mlr)
    factor_ll = _clamp3(mll, mul, mlr)
    factor_lr = _clamp3(mlr, mur, mll)
    factor_ul = _clamp3(mul, mur, mll)
    ne = _fmul(_fadd(center_ne_sw, _fmul(factor_ur, ur)), np.float32(0.5))
    se = _fmul(_fadd(center_se_nw, _fmul(factor_lr, lr)), np.float32(0.5))
    sw = _fmul(_fadd(center_ne_sw, _fmul(factor_ll, ll)), np.float32(0.5))
    nw = _fmul(_fadd(center_se_nw, _fmul(factor_ul, ul)), np.float32(0.5))
    return np.stack((ne, se, sw, nw))


def _ordered_sum(candidates, odd):
    result = _fadd(candidates[0], np.float32(0))
    result = _fadd(result, candidates[2])
    near, far = (3, 1) if odd else (1, 3)
    result = _fadd(result, candidates[near])
    result = _fadd(result, candidates[far])
    for direction in range(4, 8):
        result = _fadd(candidates[direction], result)
    return result


def _score_thresholds(a, b):
    def sat16(value):
        return np.clip(np.asarray(value, dtype=np.int32), -32768, 32767)

    amin = np.min(a, axis=0).astype(np.int32)
    amax = np.max(a, axis=0).astype(np.int32)
    alo, ahi = amin >> 1, amax >> 1
    quarter = sat16(ahi - alo) >> 2
    ta = np.maximum(
        50,
        sat16(sat16(alo * 3) + sat16(quarter - (quarter >> 2))),
    )
    bmin = np.min(b, axis=0).astype(np.int32)
    bmax = np.max(b, axis=0).astype(np.int32)
    blo, bhi = bmin >> 1, bmax >> 1
    tb = np.maximum(400, sat16(sat16(blo * 3) + sat16(bhi - blo)))
    return ta, tb


def _complex_mask(a, b):
    ta, tb = _score_thresholds(a, b)
    bits = _DIRECTION_BITS.reshape((8,) + (1,) * (a.ndim - 1))
    enabled = (a < ta[None, ...]) & (b < tb[None, ...])
    return np.bitwise_or.reduce(np.where(enabled, bits, 0), axis=0).astype(np.uint16)


def _selected_aggregates(candidates, center, mask, odd):
    order = (0, 2, 3, 1, 4, 5, 6, 7) if odd else (0, 2, 1, 3, 4, 5, 6, 7)
    total = np.zeros(mask.shape, np.float32)
    low = np.full(mask.shape, np.float32(65535))
    high = np.zeros(mask.shape, np.float32)
    closest = np.full(mask.shape, np.float32(131070))
    closest_mask = np.zeros(mask.shape, np.uint32)
    for direction in order:
        enabled = (mask & np.uint16(1 << direction)) != 0
        value = np.where(enabled, candidates[direction], np.float32(0)).astype(np.float32)
        total = _fadd(total, value)
        low = _sse_min(low, np.where(enabled, candidates[direction], np.float32(65535)))
        high = _sse_max(high, value)
        if direction < 4:
            old_distance = _fsub(_sse_max(closest, center), _sse_min(closest, center))
            new_distance = _fsub(_sse_max(value, center), _sse_min(value, center))
            take = enabled & (new_distance < old_distance)
            closest = np.where(take, value, closest).astype(np.float32)
            closest_mask = np.where(take, np.uint32(1 << direction), closest_mask)
    return total, low, high, closest, closest_mask


def _special_eligibility(horizontal, vertical, y, k, mask):
    hf, vf = horizontal.reshape(-1), vertical.reshape(-1)
    north = _gather(vf, (y - 1) * STRIDE + k)
    south = _gather(vf, (y + 1) * STRIDE + k)
    if y & 1:
        west = _gather(hf, y * STRIDE + k)
        east = _gather(hf, y * STRIDE + k + 1)
        first, last = west, east
    else:
        east = _gather(hf, y * STRIDE + k)
        west = _gather(hf, y * STRIDE + k - 1)
        first, last = east, west
    metric_sum = _fadd(north, first)
    metric_sum = _fadd(metric_sum, south)
    metric_sum = _fadd(metric_sum, last)
    vertical_low, vertical_high = _sse_min(north, south), _sse_max(north, south)
    horizontal_low, horizontal_high = _sse_min(east, west), _sse_max(east, west)
    disjoint = (vertical_high < horizontal_low) | (horizontal_high < vertical_low)
    all_cardinals = (mask & np.uint16(0x0F)) == np.uint16(0x0F)
    return (metric_sum >= np.float32(1)) & disjoint & all_cardinals


_RECIPROCALS = np.array(
    (0, 0x3F800000, 0x3F000000, 0x3EAAAAAB, 0x3E800000,
     0x3E4CCCCD, 0x3E2AAAAB, 0x3E124924, 0x3E000000),
    np.uint32,
).view(np.float32)
_SPECIAL_RATIO = np.array([0x3E8354B3], np.uint32).view(np.float32)[0]
_DIRECTION_BITS = np.uint16(1) << np.arange(8, dtype=np.uint16)


def _mask_bit_counts(mask):
    count = np.zeros(np.asarray(mask).shape, dtype=np.uint16)
    for direction in range(8):
        count += (mask >> np.uint16(direction)) & np.uint16(1)
    return count


def _simple_mask(a, b):
    ta, tb = _score_thresholds(a, b)
    bits = _DIRECTION_BITS.reshape((8,) + (1,) * (a.ndim - 1))
    ma = np.bitwise_or.reduce(np.where(a < ta[None, ...], bits, 0), axis=0)
    mb = np.bitwise_or.reduce(np.where(b < tb[None, ...], bits, 0), axis=0)
    mask = ma & mb
    mask = np.where(mask != 0, mask, ma)
    mask = np.where(mask != 0, mask, np.uint16(0xFF)).astype(np.uint16)
    return (_mask_bit_counts(mask) << np.uint16(8)) | mask


def _select_row(
    source_float, horizontal, vertical, compact, scores_a, scores_b,
    y, x, k, simple_x,
):
    odd = bool(y & 1)
    candidates = np.concatenate((
        _cardinal_candidates(source_float, horizontal, vertical, y, x, k),
        _diagonal_candidates(source_float, compact, y, x, k),
    ))
    a, b = scores_a[:, y, x], scores_b[:, y, x]
    mask = _complex_mask(a, b)
    count = _mask_bit_counts(mask).astype(np.int32)
    center = source_float[y, x]
    total, low, high, closest, closest_mask = _selected_aggregates(
        candidates, center, mask, odd,
    )
    all_sum = _ordered_sum(candidates, odd)
    eligible = _special_eligibility(horizontal, vertical, y, k, mask)
    min_cardinal = np.min(a[:4], axis=0)
    min_diagonal = np.min(a[4:], axis=0)
    selected_scores = np.where(
        (mask[None, ...] & _DIRECTION_BITS[:, None, None]) != 0,
        a,
        np.int16(0),
    )
    max_selected_score = np.max(selected_scores, axis=0)
    range_ok = _fmul(_fadd(low, high), _SPECIAL_RATIO) < _fsub(high, low)
    special = (
        (min_diagonal > min_cardinal)
        & (np.minimum(min_cardinal, min_diagonal) > (max_selected_score >> 1))
        & eligible
        & (count > 2)
        & (count < 6)
        & range_ok
    )
    normal = _fmul(total, _RECIPROCALS[count])
    empty = count == 0
    normal = np.where(empty, _fmul(all_sum, _RECIPROCALS[8]), normal)
    selected = np.where(special, closest, normal).astype(np.float32)
    selected_mask = np.where(
        special,
        np.uint16(0x100) | closest_mask.astype(np.uint16),
        np.where(
            empty,
            np.uint16(0x8FF),
            (count.astype(np.uint16) << np.uint16(8)) | mask,
        ),
    ).astype(np.uint16)
    simple_mask = _simple_mask(scores_a[:, y, simple_x], scores_b[:, y, simple_x])
    return selected, selected_mask, simple_mask


def replay_selector(
    source, residual, source_float, horizontal, vertical, compact, width=WIDTH,
):
    """Return exact native +F0 float32 and packed +70 uint16 selector planes."""
    source = np.asarray(source, dtype=np.uint16)
    height = source.shape[0]
    source = _plane(source, np.uint16, height)
    residual = _plane(residual, np.int16, height)
    source_float = _plane(source_float, np.float32, height)
    horizontal = _plane(horizontal, np.float32, height)
    vertical = _plane(vertical, np.float32, height)
    compact = _plane(compact, np.float32, height)
    scores_a, scores_b = _score_planes(source, residual, width)
    out = np.zeros((height, STRIDE), np.float32)
    packed = np.zeros((height, STRIDE), np.uint16)

    block = np.arange((width + 7) // 8, dtype=np.int64)[:, None]
    lane = np.arange(4, dtype=np.int64)[None, :]
    k = block * 4 + lane
    even_x = block * 8 + 2 * lane
    odd_x = even_x + 1
    for y in range(4, height - 4):
        x, simple_x = (odd_x, even_x) if y & 1 else (even_x, odd_x)
        selected, selected_mask, simple_mask = _select_row(
            source_float, horizontal, vertical, compact, scores_a, scores_b,
            y, x, k, simple_x,
        )
        out[y, x] = selected
        packed[y, x] = selected_mask
        out[y, simple_x] = source_float[y, simple_x]
        packed[y, simple_x] = simple_mask
    return out, packed
