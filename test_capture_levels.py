"""Scalar checks of the live scanner detector preparation and capture levels."""

from itertools import product
from math import isqrt

import numpy as np
import pytest

from flexcolor.auto_levels import Levels, auto_levels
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


# A nonconstant field avoids confusing an input error with an unusable span.
_RAMP = np.arange(5 * 5 * 3).reshape(5, 5, 3) * 200


@pytest.mark.parametrize("pixels", [
    pytest.param(_RAMP[:0], id="no-rows"),
    pytest.param(_RAMP[:, :0], id="no-columns"),
    pytest.param(_RAMP[..., 0], id="no-channel-axis"),
    pytest.param(np.concatenate([_RAMP, _RAMP[..., :1]], axis=2), id="rgba"),
    pytest.param(_RAMP.astype(bool), id="boolean"),
    pytest.param(_RAMP.astype(float), id="float"),
    pytest.param(_RAMP - 1, id="below-black"),
    pytest.param(_RAMP + (16384 - _RAMP.max()), id="above-white"),
])
def test_rgb14_rejected_before_filtering_detection_or_levels(pixels):
    with pytest.raises(ValueError, match="integer RGB14"):
        prepare_detector_rows(pixels)
    with pytest.raises(ValueError, match="nonempty integer RGB"):
        detect_film(pixels)
    with pytest.raises(ValueError, match="at least 3x3 integer RGB"):
        auto_levels(pixels)


def test_four_columns_suffice_for_levels_but_not_the_detector_median():
    pixels = _RAMP[:, :4]
    levels = auto_levels(pixels)
    assert all(a < b for a, b in zip(levels.shadow, levels.highlight))
    with pytest.raises(ValueError, match="at least five columns"):
        prepare_detector_rows(pixels)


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


@pytest.mark.parametrize("field, capture_value, auto_value", [
    ("negative", 1, 2), ("remove_cast_shadow", 1, 0), ("remove_cast_highlight", 0, "no"),
])
def test_both_level_paths_require_boolean_switches(field, capture_value, auto_value):
    with pytest.raises(ValueError, match="capture switches must be Boolean"):
        capture_levels(_detection(), **{"negative": True, field: capture_value})
    with pytest.raises(ValueError, match="Auto Levels switches must be Boolean"):
        auto_levels(_RAMP, **{field: auto_value})


@pytest.mark.parametrize("field, outside_byte, outside_auto, wrong_type", [
    ("auto_shadow", -129, -101, True),
    ("auto_highlight", 128, 100, 3.5),
])
def test_capture_and_auto_use_different_percentage_limits(field, outside_byte, outside_auto, wrong_type):
    detection = _detection()
    with pytest.raises(ValueError, match="signed bytes"):
        capture_levels(detection, negative=False, **{field: outside_byte})
    with pytest.raises(ValueError, match="Auto percentages"):
        auto_levels(_RAMP, **{field: outside_auto})
    with pytest.raises(ValueError, match="signed bytes"):
        capture_levels(detection, negative=True, **{field: wrong_type})
    with pytest.raises(ValueError, match="Auto percentages"):
        auto_levels(_RAMP, **{field: wrong_type})
