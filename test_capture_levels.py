"""Scalar checks of the live scanner detector preparation and capture levels."""

from itertools import product
from math import isqrt

import numpy as np
import pytest

from flexcolor.auto_levels import Levels
from flexcolor.capture_levels import capture_levels, prepare_detector_rows
from flexcolor.film_detector import detect_film


@pytest.mark.parametrize("width", [5, 6, 7, 23])
def test_five_sample_median_per_row_and_channel(width):
    rng = np.random.default_rng(width)
    samples = rng.integers(0, 16384, (4, width, 3), dtype=np.int32)[:, ::-1]
    before = samples.copy()
    expected = np.empty_like(samples)
    for y, row in enumerate(samples):
        for x in range(width):
            start = max(0, min(x - 2, width - 5))
            for c in range(3):
                expected[y, x, c] = sorted(row[start:start + 5, c])[2]
    result = prepare_detector_rows(samples)
    np.testing.assert_array_equal(result, expected)
    np.testing.assert_array_equal(samples, before)
    assert result.dtype == np.uint16


def test_median_suppresses_isolated_extrema_across_strip_boundary():
    samples = np.full((502, 1000, 3), 1000, dtype=np.uint16)
    samples[500:] = 8000
    samples[499:501, 500] = [16383, 0, 4500]
    result = prepare_detector_rows(samples)
    assert np.all(result[:500] == 1000)
    assert np.all(result[500:] == 8000)


@pytest.mark.parametrize("bad", [
    np.zeros((0, 5, 3), int), np.zeros((1, 4, 3), int), np.zeros((5, 3), int),
    np.zeros((1, 5, 4), int), np.zeros((1, 5, 3)), np.full((1, 5, 3), -1),
    np.full((1, 5, 3), 16384),
])
def test_invalid_detector_rows(bad):
    with pytest.raises(ValueError):
        prepare_detector_rows(bad)


def _detection():
    # In a two-pixel area both percentile observations have rank 1.
    # Independent minimum and maximum readings must drive the conversion.
    return detect_film(np.array([[[147, 293, 1009], [8099, 8999, 11999]]]))


def test_extrema_orientation_and_rounding_for_each_film_choice():
    d = _detection()
    assert d.minimum == d.low == d.high == (148, 294, 1010)
    assert d.maximum == (8100, 9000, 12000)
    assert capture_levels(d, negative=True) == Levels(
        (541, 304, 22), (15656, 14964, 11918),
    )
    assert capture_levels(d, negative=False) == Levels(
        (1557, 2194, 4067), (11519, 12142, 14021),
    )


def _integer_levels(detection, negative, shadow, highlight, share_low, share_high):
    # Exact integer arithmetic independently of the floating-point transforms.
    def convert(value):
        if negative:
            return (16383 - value) ** 5 // 16383 ** 4
        return isqrt(16383 * value)

    def offset(percent, span):
        if percent <= 0:
            return 0
        if percent >= 100:
            return span
        return divmod(span * percent, 100)[0]

    low, high = [], []
    for pair in zip(detection.minimum, detection.maximum):
        a, b = sorted(map(convert, pair))
        low.append(a + offset(shadow, b - a))
        high.append(b - offset(highlight, b - a))
    return Levels((min(low),) * 3 if share_low else tuple(low),
                  (max(high),) * 3 if share_high else tuple(high))


@pytest.mark.parametrize("shadow, highlight", [
    (-128, -1), (-2, 13), (7, -2), (23, 15), (0, 99),
    (100, 0), (127, 0), (0, 127), (51, 63),
])
def test_percentages_use_original_span_before_independent_cast_sharing(shadow, highlight):
    d = _detection()
    for negative, share_low, share_high in product((False, True), repeat=3):
        expected = _integer_levels(d, negative, shadow, highlight, share_low, share_high)
        options = dict(negative=negative, auto_shadow=shadow, auto_highlight=highlight,
                       remove_cast_shadow=not share_low, remove_cast_highlight=not share_high)
        if any(a >= b for a, b in zip(expected.shadow, expected.highlight)):
            with pytest.raises(ValueError):
                capture_levels(d, **options)
        else:
            assert capture_levels(d, **options) == expected


def test_missing_or_collapsed_endpoints_decline_conversion():
    for samples in [np.zeros((1, 5, 3), int), np.full((1, 5, 3), 999),
                    np.array([[[14989] * 3, [14999] * 3]])]:
        with pytest.raises(ValueError):
            capture_levels(detect_film(samples), negative=True)


def test_one_flat_channel_can_get_a_valid_span_from_either_shared_endpoint():
    d = detect_film(np.array([[[1999, 293, 1009], [1999, 8999, 11999]]]))
    assert d.minimum[0] == d.maximum[0] == 2000
    with pytest.raises(ValueError):
        capture_levels(d, negative=True)
    assert capture_levels(d, negative=True, remove_cast_shadow=False) == Levels(
        (22, 22, 22), (8544, 14964, 11918),
    )
    assert capture_levels(d, negative=True, remove_cast_highlight=False) == Levels(
        (8544, 304, 22), (14964, 14964, 14964),
    )


@pytest.mark.parametrize("options", [
    {"negative": 1}, {"negative": False, "auto_shadow": -129},
    {"negative": False, "auto_highlight": 128}, {"negative": True, "auto_shadow": True},
    {"negative": True, "remove_cast_shadow": 1}, {"negative": True, "remove_cast_highlight": 0},
])
def test_invalid_controls(options):
    with pytest.raises(ValueError):
        capture_levels(_detection(), **options)
