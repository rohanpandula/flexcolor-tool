"""Independent scalar arithmetic and ranking checks, without camera data."""

from itertools import product
import math
import struct

import numpy as np
import pytest

from flexcolor.auto_levels import Levels, auto_levels


def _scalar(pixels, method, a, b, cast_a, cast_b, enhanced):
    def mapped(x):
        return math.floor(16383 * (1 - (int(x) / (17700 if enhanced else 16383))**2)**5)

    def rank(percent, n):
        value = max(0, percent) / 100 if percent else 0.008
        fraction, = struct.unpack("f", struct.pack("f", value))
        return int(fraction * n)

    low, high = [], []
    for channel in range(3):
        grid = [[mapped(x) for x in row] for row in pixels[..., channel]]
        if method == "spatial":
            means = []
            for y in range(len(grid) - 2):
                for x in range(len(grid[0]) - 2):
                    means.append(sum(sum(row[x:x+3]) // 3 for row in grid[y:y+3]) // 3)
            low.append(min(means))
            high.append(max(means))
        else:
            values = sorted(x for row in grid for x in row)
            low.append(values[rank(a, len(values))] & ~63)
            high.append(values[-1-rank(b, len(values))] & ~63)
    if not cast_a:
        low = [min(low)] * 3
    if not cast_b:
        high = [max(high)] * 3
    if method == "histogram":
        a, b = (p if p < -1 else 0 for p in (a, b))

    def offset(span, pct):
        return (span * abs(pct) // 100) * (-1 if pct < 0 else 1)

    spans = [h - lo for lo, h in zip(low, high)]
    return Levels(
        tuple(max(0, lo + offset(d, a)) for lo, d in zip(low, spans)),
        tuple(min(16383, h - offset(d, b)) for h, d in zip(high, spans)),
    )


@pytest.mark.parametrize("method", ["spatial", "histogram"])
def test_auto_matches_scalar_windows_and_sorted_ranks(method):
    rng = np.random.default_rng(512)
    for h, w in [(4, 9), (5, 10), (6, 10), (7, 3), (19, 27)]:
        pixels = rng.integers(112, 12000, (h, w, 3), dtype=np.uint16)
        for left, right, enhanced in product((False, True), repeat=3):
            for a, b in [(0, 0), (-2, 7), (12, -1), (-5, -3)]:
                expected = _scalar(pixels, method, a, b, left, right, enhanced)
                assert auto_levels(
                    pixels, method=method, auto_shadow=a, auto_highlight=b,
                    remove_cast_shadow=left, remove_cast_highlight=right,
                    enhanced_shadow=enhanced,
                ) == expected


def test_spatial_truncates_twice_and_includes_final_window():
    # A single /9 would give 101 rather than 100 for the first window.
    grid = [[100, 100, 102], [100, 100, 102], [100, 100, 105], [900, 900, 900]]
    levels = auto_levels(np.repeat(np.array(grid)[..., None], 3, axis=-1), negative=False)
    assert levels == Levels((100,) * 3, (367,) * 3)


def test_spatial_strip_boundary_contains_only_extremum():
    pixels = np.full((1005, 1000, 3), 7000, dtype=np.uint16)
    pixels[999:1002, :3] = 0
    pixels[-3:, -3:] = 16383
    assert auto_levels(pixels) == Levels((0,) * 3, (16383,) * 3)


@pytest.mark.parametrize("n,percent,skip", [
    (125, 0, 1),  # default 0.008f is slightly greater than 1/125
    (125, -1, 0),  # exact extrema, no expansion
    (100, 1, 0),  # 0.01f * 100 is just below 1
    (200, 1, 1),
    (100, 25, 25),  # equal cumulative count advances to next bin
])
def test_histogram_tail_rank_float_precision(n, percent, skip):
    rgb = np.broadcast_to(np.arange(n).reshape(5, n // 5, 1) * 64 + 63, (5, n // 5, 3))
    levels = auto_levels(rgb, negative=False, method="histogram",
                         auto_shadow=percent, auto_highlight=percent)
    assert levels == Levels((skip * 64,) * 3, ((n - 1 - skip) * 64,) * 3)


def test_histogram_expands_using_initial_span_then_clamps():
    codes = np.array([[64, 640, 0], [16000, 13440, 16383]], dtype=np.uint16)
    pixels = np.tile(codes, (3, 2, 1))
    levels = auto_levels(pixels, method="histogram", negative=False,
                         auto_shadow=-2, auto_highlight=-3)
    assert levels == Levels((0, 384, 0), (16383, 13824, 16383))


@pytest.mark.parametrize("options", [
    {"method": "guess"}, {"auto_shadow": True}, {"auto_highlight": 3.5},
    {"auto_shadow": -101}, {"auto_highlight": 100}, {"remove_cast_shadow": 0},
    {"remove_cast_highlight": "no"}, {"enhanced_shadow": 1}, {"negative": 2},
    {"negative": False, "enhanced_shadow": True},
])
def test_invalid_controls(options):
    with pytest.raises(ValueError):
        auto_levels(np.arange(90).reshape(3, 10, 3) * 150, **options)


@pytest.mark.parametrize("bad", [
    np.zeros((2, 5, 3), int), np.zeros((3, 3, 4), int), np.zeros((5, 5, 3)),
    np.full((4, 4, 3), 16384), np.full((5, 5, 3), -1), np.zeros((4, 4, 3), int),
])
def test_invalid_pixels_and_unusable_spans(bad):
    with pytest.raises(ValueError):
        auto_levels(bad)
