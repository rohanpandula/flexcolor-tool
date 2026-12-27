"""Numerical controls for the prepared-area color detector."""

from dataclasses import asdict
import json
import math
import struct

import numpy as np
import pytest

from flexcolor.film_detector import FilmDetection, detect_film


def test_film_references_and_rgb_bin_edges():
    # Both references align exactly. The float32 normalized dot product
    # rounds above one for these vectors, so the angles must stay finite.
    rgb = np.tile([(999, 399, 199), (1999, 1049, 549)], (2, 10, 1))
    result = detect_film(rgb)
    assert result == FilmDetection(
        film_type=1, low=(1000, 400, 200), high=(2000, 1050, 550),
        minimum=(1000, 400, 200), maximum=(2000, 1050, 550),
        valid_counts=(40, 40, 40), angles=(0, 0), votes=8,
    )
    assert json.loads(json.dumps(asdict(result)))["film_type"] == 1


@pytest.mark.parametrize("blue, votes, film_type", [(4999, 3, 0), (4997, 4, 1)])
def test_four_votes_required_and_upper_limit_exclusive(blue, votes, film_type):
    rgb = np.tile([(1999, 1999, blue), (1999, 1999, 5999)], (2, 10, 1))
    result = detect_film(rgb)
    assert result.angles == (52, 52)
    assert result.votes == votes
    assert result.film_type == film_type


@pytest.mark.parametrize("edge, channel, ref, threshold", [
    ((9846, 4636, 622), 0, (1000, 400, 200), 8),
    ((9452, 4764, 4634), 1, (1000, 525, 275), 10),
])
def test_intermediate_float32_rounding_changes_vote(edge, channel, ref, threshold):
    cosine = sum(a * b for a, b in zip(edge, ref)) / math.hypot(*edge) / math.hypot(*ref)
    assert int(math.degrees(math.acos(cosine))) == threshold
    result = detect_film((np.array(edge) - 1).reshape(1, 1, 3))
    assert result.angles[channel] == threshold - 1


def test_counting_range_and_truncated_percentile_ranks():
    values = [0, 119, 120, *range(122, 158, 2), 14999, 15000, 16383]
    rgb = np.broadcast_to(np.array(values, np.uint64)[None, :, None], (1, 24, 3))
    result = detect_film(rgb)
    assert result.valid_counts == (20,) * 3
    assert result.minimum == result.low == (122,) * 3
    # 0.95 stored as float32, then promoted and multiplied by 20, is just
    # below 19. The 18th observation belongs to the bin ending at 156.
    assert result.high == (156,) * 3
    assert result.maximum == (15000,) * 3


def test_rejects_weak_signal_but_one_eligible_channel_suffices():
    rgb = np.zeros((1, 1000, 3), dtype=np.uint16)
    rgb[0, :33, 0] = 999
    weak = detect_film(rgb)
    assert weak.film_type is weak.minimum is weak.maximum is None
    assert weak.valid_counts == (33, 0, 0)
    rgb[0, 33, 0] = 999
    detected = detect_film(rgb)
    assert detected.film_type == 0
    assert detected.minimum == (1000, 120, 120)
    assert detected.maximum == (1000, 14998, 14998)
    assert detected.low == (1000, 862, 862)
    assert detected.high == (1000, 14254, 14254)


def test_one_thirtieth_rank_cutoff_is_distinct_from_eligibility():
    rgb = np.zeros((1, 300, 3), dtype=np.uint16)
    rgb[0, :10] = 999
    detected = detect_film(rgb)
    assert detected.film_type == 0
    assert detected.valid_counts == (10,) * 3
    assert detected.low == (862,) * 3
    assert detected.high == (14254,) * 3


def test_histogram_matches_sorted_values_on_strided_input():
    rng = np.random.default_rng(489)
    original = rng.integers(0, 16384, (33, 59, 3), dtype=np.uint16)
    rgb = original[::2, ::-1]
    before = rgb.copy()
    detected = detect_film(rgb)
    np.testing.assert_array_equal(rgb, before)
    for c in range(3):
        values = sorted(int(x) for x in rgb[..., c].flat if 120 <= x < 15000)
        assert detected.valid_counts[c] == len(values)
        for fraction, measured in [(0, detected.minimum), (0.05, detected.low),
                                   (0.95, detected.high), (1, detected.maximum)]:
            single, = struct.unpack("f", struct.pack("f", fraction))
            val = values[max(0, int(single * len(values)) - 1)]
            assert measured[c] == (val // 2 + 1) * 2


@pytest.mark.parametrize("pixels", [
    np.empty((0, 1, 3), int), np.empty((1, 0, 3), int), np.zeros((3, 3), int),
    np.zeros((1, 1, 4), int), np.ones((1, 1, 3), bool), np.zeros((1, 1, 3)),
    np.full((1, 1, 3), -1), np.full((1, 1, 3), 16384),
])
def test_invalid_samples(pixels):
    with pytest.raises(ValueError, match="RGB"):
        detect_film(pixels)
