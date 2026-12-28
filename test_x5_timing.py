"""Synthetic firmware arithmetic. No scanner, firmware or photo files needed."""

import pytest

from research.x5_timing import (
    Calibration, adaptive_count, calibrate, dark_sample, dark_step,
    host_limit_request, line_peak, timing,
)


def replay(peaks, **kwargs):
    values = iter(peaks)
    return calibrate(1, lambda _: next(values), **kwargs)


def test_rgb_peak_includes_all_channels_and_discards_two_bits():
    assert line_peak([0, 60003, 255, 32768, 1000, 1001]) == 15000
    assert line_peak([0, 1, 65535]) == 16383


@pytest.mark.parametrize("mode, minimum, reported", [
    (1, 128, 4926), (2, 64, 2468), (3, 43, 2212), (4, 32, 2059),
])
def test_modes(mode, minimum, reported):
    assert timing(mode, minimum) == reported
    assert calibrate(mode, lambda _: 15000) == Calibration(minimum, reported, 2, None)


def test_same_target_can_require_different_integration():
    # Two different reference signals both reach 15000 in three passes.
    assert calibrate(1, lambda n: 60 * n) == Calibration(250, 9611, 3, None)
    assert calibrate(1, lambda n: 30 * n) == Calibration(500, 19211, 3, None)


def test_inclusive_endpoints_reset_and_near_saturation():
    assert replay([14750, 15250]).passes == 2
    assert replay([14750, 14749, 15000, 15000]).passes == 4
    assert replay([7500, 15783, 15000, 15000]).count == 128
    assert replay([7500, 15782, 15000, 15000]).count == 243
    assert replay([15251]).error == 12
    assert replay([400]).error == 13
    assert replay([16383] * 21) == Calibration(128, 4926, 21, 10)
    assert replay([16383] * 19 + [15000, 15000]).error == 10


def test_low_signal_word_wrap_and_stalled_proportional_step():
    assert replay([29, 15000, 15000]).count == 670
    assert calibrate(4, lambda n: 14749 if n == 32 else 15000).passes == 4


def test_separate_scaling_and_adaptive_light():
    assert replay([15000, 15000], scale_percent=150).count == 192
    assert adaptive_count(1, 250, 0) == 250
    assert adaptive_count(1, 250, 100) == 500
    assert adaptive_count(4, 4095, 255) == 4095


def test_missing_or_invalid_measurements():
    with pytest.raises(StopIteration):
        replay([15000])
    with pytest.raises(ValueError):
        line_peak([])
    for peak in (0, 16384):
        with pytest.raises(ValueError):
            replay([peak])
    with pytest.raises(ValueError):
        timing(0, 128)
    with pytest.raises(ValueError):
        timing(1, 127)


def test_dark_offsets_use_sixth_sample_without_bit_shift():
    assert dark_sample([1, 3, 1, 2, 4, 700, 450, 502]) == 450
    with pytest.raises(ValueError):
        dark_sample([400] * 5)
    assert dark_step(2048, 400) == dark_step(2048, 500) == (2048, None)
    assert dark_step(2048, 399) == (2058, None)
    assert dark_step(2048, 501) == (2038, None)
    assert dark_step(5, 501) == (0, 14)
    assert dark_step(4090, 399) == (4095, 15)


def test_host_limit_depends_on_model_shutter_and_preference():
    assert host_limit_request(15, 1, 9611, shutter=0) == 8000
    assert host_limit_request(12, 1, 9611, shutter=0) is None
    assert host_limit_request(12, 2, 9611, shutter=0) == 6000
    assert host_limit_request(15, 1, 8000, shutter=0) is None
    assert host_limit_request(15, 1, 9611, shutter=5) is None
    assert host_limit_request(15, 1, 9611, shutter=0, preference=0) is None
    assert host_limit_request(15, 2, 9611, shutter=0, preference=9999) == 4999
    assert host_limit_request(15, 4, 2059, shutter=0) == 2000
