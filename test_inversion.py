import json

import numpy as np
import pytest

from flexcolor.inversion import (
    LinearRGB,
    X5Calibration,
    X5_CALIBRATION_SCHEMA,
    calibrate_film_base,
    camera_to_x5_rgb14,
    load_x5_calibration,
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


def _identity_x5_calibration(base=(12000, 8000, 4000)):
    return X5Calibration(
        version=1,
        density_matrix=np.eye(3),
        x5_clear_base_rgb14=np.asarray(base),
    )


def test_identity_density_calibration_maps_clear_base_and_transmission_exactly():
    film_base = np.array([0.10, 0.15, 0.24], dtype=np.float32)
    transmission = np.array(
        [[[1.0, 1.0, 1.0], [0.5, 0.25, 0.125]]], dtype=np.float32,
    )
    calibration = _identity_x5_calibration()

    rgb14 = camera_to_x5_rgb14(
        transmission * film_base, film_base, calibration,
    )

    np.testing.assert_array_equal(rgb14[0, 0], (12000, 8000, 4000))
    np.testing.assert_array_equal(rgb14[0, 1], (6000, 2000, 500))


def test_density_matrix_rows_map_source_density_into_x5_channels():
    calibration = X5Calibration(
        version=1,
        density_matrix=np.array([
            [0, 1, 0],
            [0, 0, 1],
            [1, 0, 0],
        ]),
        x5_clear_base_rgb14=np.array([12000, 8000, 4000]),
    )
    transmission = np.array([[[0.5, 0.25, 0.125]]], dtype=np.float32)

    rgb14 = camera_to_x5_rgb14(
        transmission, (1, 1, 1), calibration,
    )

    np.testing.assert_array_equal(rgb14[0, 0], (3000, 1000, 2000))


def test_identity_density_calibration_is_monotone_through_dense_black():
    transmission = np.array(
        [[
            [1.0, 1.0, 1.0],
            [0.5, 0.5, 0.5],
            [0.1, 0.1, 0.1],
            [0.0, 0.0, 0.0],
        ]],
        dtype=np.float32,
    )

    rgb14 = camera_to_x5_rgb14(
        transmission, (1, 1, 1), _identity_x5_calibration(),
    )

    assert np.all(np.diff(rgb14.astype(np.int32), axis=1) <= 0)
    np.testing.assert_array_equal(rgb14[0, -1], (0, 0, 0))


def test_x5_calibration_requires_an_explicit_measured_film_base():
    source = LinearRGB(
        np.ones((1, 1, 3), dtype=np.float32),
        space="camera-native",
        metadata={"adapter": "test"},
    )
    ramp = np.arange(16384, dtype=np.uint16)

    with pytest.raises(ValueError, match="explicit measured film base"):
        render_linear_rgb8(
            source, np.stack((ramp, ramp, ramp)),
            x5_calibration=_identity_x5_calibration(),
        )


def test_film_base_values_and_rectangle_are_mutually_exclusive():
    source = LinearRGB(
        np.ones((1, 1, 3), dtype=np.float32),
        space="linear-rgb",
        metadata={"adapter": "test"},
    )
    ramp = np.arange(16384, dtype=np.uint16)

    with pytest.raises(ValueError, match="mutually exclusive"):
        render_linear_rgb8(
            source, np.stack((ramp, ramp, ramp)),
            film_base=(1, 1, 1), film_base_rect=(0, 0, 1, 1),
        )


def test_already_corrected_x5_input_bypasses_film_base_normalization():
    rgb14 = np.array([[[12000, 8000, 4000], [16383, 0, 8192]]], dtype=np.uint16)
    source = LinearRGB(
        rgb14.astype(np.float32) / 16383.0,
        space="scanner-x5-rgb14",
        metadata={"adapter": "test"},
    )
    ramp = np.arange(16384, dtype=np.uint16)
    luts = np.stack((ramp, ramp, ramp))

    rendered, used_base = render_linear_rgb8(source, luts)

    np.testing.assert_array_equal(rendered, rgb14 >> 6)
    assert used_base is None


def _calibration_document():
    return {
        "schema": X5_CALIBRATION_SCHEMA,
        "version": 1,
        "density_matrix": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        "x5_clear_base_rgb14": [12000, 8000, 4000],
    }


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda doc: doc.update(schema="wrong"), "schema"),
        (lambda doc: doc.update(version=2), "version"),
        (lambda doc: doc.update(density_matrix=[[1, 0], [0, 1]]), "3x3"),
        (lambda doc: doc.update(density_matrix=[[1, 0, 0]] * 3), "full rank"),
        (lambda doc: doc.update(x5_clear_base_rgb14=[12000, 0, 4000]), r"\[1, 16383\]"),
        (lambda doc: doc.update(density_offset=[0, 0, 0]), "unknown"),
    ],
)
def test_x5_calibration_json_fails_closed(tmp_path, change, message):
    document = _calibration_document()
    change(document)
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        load_x5_calibration(path)


def test_x5_calibration_json_loads_versioned_zero_intercept_model(tmp_path):
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(_calibration_document()), encoding="utf-8")

    calibration = load_x5_calibration(path)

    assert calibration.version == 1
    np.testing.assert_array_equal(calibration.density_matrix, np.eye(3))
    np.testing.assert_array_equal(
        calibration.x5_clear_base_rgb14, (12000, 8000, 4000),
    )
