import numpy as np
import pytest

from flexcolor.inversion import (
    LinearRGB,
    calibrate_film_base,
    map_rgb14_luts,
    render_linear_rgb8,
)


def test_map_rgb14_luts_preserves_channel_order_and_exact_values():
    source = np.array([[[0, 1, 2], [16383, 8192, 4096]]], dtype=np.uint16)
    ramp = np.arange(16384, dtype=np.uint16)
    luts = np.stack((16383 - ramp, ramp, np.minimum(ramp + 17, 16383)))

    mapped = map_rgb14_luts(source, luts)

    expected = np.empty_like(source)
    for channel in range(3):
        expected[..., channel] = luts[channel, source[..., channel]]
    np.testing.assert_array_equal(mapped, expected)


def test_film_base_calibration_neutralizes_unequal_rgb_lights():
    base = np.array([0.10, 0.15, 0.24], dtype=np.float32)
    transmission = np.array(
        [[[1.0, 1.0, 1.0], [0.5, 0.5, 0.5], [0.2, 0.2, 0.2]]],
        dtype=np.float32,
    )
    linear = transmission * base

    calibrated = calibrate_film_base(linear, base)

    np.testing.assert_allclose(calibrated, transmission, rtol=0, atol=2e-7)


def test_shared_renderer_uses_one_film_base_before_flexcolor_luts():
    pixels = np.array(
        [[[0.10, 0.15, 0.24], [0.05, 0.075, 0.12]]], dtype=np.float32
    )
    source = LinearRGB(pixels, space="camera-isolated", metadata={"adapter": "test"})
    ramp = np.arange(16384, dtype=np.uint16)
    luts = np.stack((16383 - ramp,) * 3)

    rendered, used_base = render_linear_rgb8(
        source, luts, film_base=(0.10, 0.15, 0.24)
    )

    np.testing.assert_allclose(used_base, (0.10, 0.15, 0.24), rtol=0, atol=1e-7)
    np.testing.assert_array_equal(rendered[0, 0], (0, 0, 0))
    np.testing.assert_array_equal(rendered[0, 1], (127, 127, 127))


def test_linear_contract_rejects_false_output_space_and_bad_ranges():
    with pytest.raises(ValueError, match="camera-isolated"):
        LinearRGB(np.zeros((1, 1, 3), np.float32), space="ProPhoto", metadata={})
    with pytest.raises(ValueError, match="outside"):
        LinearRGB(
            np.array([[[0.0, 1.1, 0.0]]], np.float32),
            space="camera-isolated",
            metadata={},
        )
