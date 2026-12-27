import hashlib
import json

import numpy as np
import pytest

from flexcolor.inversion import (
    LIGHTNESS_8_LUT_SHA256,
    LIGHTNESS_13_LUT_SHA256,
    LIGHTNESS_15_LUT_SHA256,
    LinearRGB,
    X5Calibration,
    X5_CALIBRATION_SCHEMA,
    _c519_four_point_lut,
    _c519_limit_rising_slope,
    apply_c519_post_lut_color_controls,
    apply_c519_rgb14_tail,
    calibrate_film_base,
    camera_to_x5_rgb14,
    c519_lightness_lut,
    fit_x5_calibration,
    load_x5_calibration,
    map_rgb14_luts,
    render_linear_rgb8,
    save_x5_calibration,
)


def test_final_slope_limiter_matches_scalar_recurrence_per_channel():
    ramp = np.arange(65536, dtype=np.uint16).reshape(4, 16384)
    alternating = np.tile(np.array([0, 65535], dtype=np.uint16), 8192)
    curves = np.vstack((ramp, ramp[:, ::-1], alternating, alternating[::-1],
                        np.random.default_rng(312).permutation(65536).reshape(4, 16384)))
    curves = curves.astype(np.uint16)
    expected = curves.copy()
    for row in expected:
        for i in range(1, len(row)):
            row[i] = min(int(row[i]), int(row[i - 1]) + 64)
    curves.flags.writeable = False
    actual = _c519_limit_rising_slope(curves)
    assert actual.dtype == curves.dtype and actual.shape == curves.shape
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(_c519_limit_rising_slope(curves[-1]), expected[-1])


def test_map_rgb14_luts_preserves_channel_order_and_exact_values():
    source = np.array([[[0, 1, 2], [16383, 8192, 4096]]], dtype=np.uint16)
    ramp = np.arange(16384, dtype=np.uint16)
    luts = np.stack((16383 - ramp, ramp, np.minimum(ramp + 17, 16383)))

    mapped = map_rgb14_luts(source, luts)

    expected = np.empty_like(source)
    for channel in range(3):
        expected[..., channel] = luts[channel, source[..., channel]]
    np.testing.assert_array_equal(mapped, expected)


def test_shared_c519_rgb14_tail_composes_exact_luts_and_controls():
    source = np.array(
        [[[0, 1, 2], [16383, 8192, 4096], [10000, 5000, 1000]]],
        dtype=np.uint16,
    )
    ramp = np.arange(16384, dtype=np.uint16)
    luts = np.stack((16383 - ramp, ramp, np.minimum(ramp + 17, 16383)))

    actual = apply_c519_rgb14_tail(source, luts, saturation=15)
    expected = apply_c519_post_lut_color_controls(
        map_rgb14_luts(source, luts), saturation=15,
    )

    np.testing.assert_array_equal(actual, expected)


@pytest.mark.parametrize(("lightness", "expected_sha256"), (
    (8, LIGHTNESS_8_LUT_SHA256),
    (13, LIGHTNESS_13_LUT_SHA256),
    (15, LIGHTNESS_15_LUT_SHA256),
))
def test_c519_lightness_luts_match_proven_native_hashes(
    lightness, expected_sha256,
):
    lut = c519_lightness_lut(lightness)

    assert lut.shape == (16384,)
    assert lut.dtype == np.dtype("uint16")
    assert not lut.flags.writeable
    assert hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest() == (
        expected_sha256
    )


def test_c519_mode5_gradations_lut_matches_native_capture_hash():
    lut = _c519_four_point_lut(
        (0, 93, 216, 255), (0, 124, 187, 255),
    )

    assert lut.shape == (16384,)
    assert lut.dtype == np.dtype("uint16")
    assert not lut.flags.writeable
    assert hashlib.sha256(lut.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "e8c0b674e3b1bc6370b4119c68dbadacf3f01dfda1342727c02934e019d127cd"
    )


@pytest.mark.parametrize("lightness", (7, 14, 16, True, 8.0))
def test_c519_lightness_rejects_unproven_values(lightness):
    with pytest.raises(ValueError, match="unsupported Lightness"):
        c519_lightness_lut(lightness)


@pytest.mark.parametrize(("controls", "expected"), (
    (
        {"saturation": 6},
        [[[10000, 4700, 460], [460, 10000, 4700], [4700, 460, 10000],
          [4000, 4000, 4000]]],
    ),
    (
        {"saturation": 15},
        [[[10000, 4250, 0], [0, 10000, 4250], [4250, 0, 10000],
          [4000, 4000, 4000]]],
    ),
    (
        {"color_corr": [100] + [0] * 35},
        [[[10000, 0, 0], [1000, 10000, 5000], [5000, 1000, 10000],
          [4000, 4000, 4000]]],
    ),
    (
        {"lightness": 8},
        [[[10343, 5343, 1343], [1343, 10343, 5343], [5343, 1343, 10343],
          [4432, 4432, 4432]]],
    ),
    (
        {"lightness": 13},
        [[[10550, 5550, 1550], [1550, 10550, 5550], [5550, 1550, 10550],
          [4691, 4691, 4691]]],
    ),
    (
        {"lightness": 15},
        [[[10636, 5636, 1636], [1636, 10636, 5636], [5636, 1636, 10636],
          [4799, 4799, 4799]]],
    ),
    (
        {"saturation": 15, "lightness": 8},
        [[[10381, 4631, 381], [381, 10381, 4631], [4631, 381, 10381],
          [4432, 4432, 4432]]],
    ),
))
def test_shared_c519_post_lut_controls_preserve_exact_values(controls, expected):
    encoded = np.array(
        [[[10000, 5000, 1000], [1000, 10000, 5000],
          [5000, 1000, 10000], [4000, 4000, 4000]]],
        dtype=np.uint16,
    )

    actual = apply_c519_post_lut_color_controls(encoded, **controls)

    np.testing.assert_array_equal(actual, np.asarray(expected, dtype=np.uint16))


@pytest.mark.parametrize("controls", (
    {"saturation": 15, "lightness": 15},
    {"color_corr": [100] + [0] * 35, "lightness": 8},
))
def test_shared_c519_post_lut_controls_reject_unproven_combinations(controls):
    with pytest.raises(ValueError, match="unsupported combined Lightness controls"):
        apply_c519_post_lut_color_controls(
            np.zeros((1, 1, 3), dtype=np.uint16), **controls,
        )


def test_scanner_module_reexports_shared_c519_controls():
    from flexcolor import scanner_render

    assert scanner_render.c519_lightness_lut is c519_lightness_lut
    assert (
        scanner_render.apply_c519_post_lut_color_controls
        is apply_c519_post_lut_color_controls
    )
    assert scanner_render.apply_c519_rgb14_tail is apply_c519_rgb14_tail


def test_film_base_calibration_neutralizes_unequal_rgb_lights():
    base = np.array([0.10, 0.15, 0.24], dtype=np.float32)
    transmission = np.array(
        [[[1.0, 1.0, 1.0], [0.5, 0.5, 0.5], [0.2, 0.2, 0.2]]],
        dtype=np.float32,
    )
    linear = transmission * base

    calibrated = calibrate_film_base(linear, base)

    np.testing.assert_allclose(calibrated, transmission, rtol=0, atol=2e-7)


@pytest.mark.parametrize("base", ((0.0, 0.5, 1.0), (1.01, 0.5, 1.0)))
def test_film_base_calibration_rejects_values_outside_normalized_linear_range(base):
    with pytest.raises(ValueError, match=r"in \(0, 1\]"):
        calibrate_film_base(np.ones((1, 1, 3), dtype=np.float32), base)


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


def test_camera_renderer_uses_shared_c519_post_lut_controls():
    rgb14 = np.array(
        [[[10000, 5000, 1000], [1000, 10000, 5000], [5000, 1000, 10000]]],
        dtype=np.uint16,
    )
    source = LinearRGB(
        rgb14.astype(np.float32) / 16383.0,
        space="linear-rgb",
        metadata={"adapter": "linear-tiff"},
    )
    ramp = np.arange(16384, dtype=np.uint16)

    rendered, _ = render_linear_rgb8(
        source,
        np.stack((ramp, ramp, ramp)),
        film_base=(1, 1, 1),
        lightness=8,
    )

    np.testing.assert_array_equal(
        rendered,
        np.array([[[161, 83, 20], [20, 161, 83], [83, 20, 161]]], dtype=np.uint8),
    )


def test_linear_contract_rejects_false_output_space_and_bad_ranges():
    with pytest.raises(ValueError, match="camera-isolated"):
        LinearRGB(np.zeros((1, 1, 3), np.float32), space="ProPhoto", metadata={})
    with pytest.raises(ValueError, match="outside"):
        LinearRGB(
            np.array([[[0.0, 1.1, 0.0]]], np.float32),
            space="camera-isolated",
            metadata={},
        )


def _identity_x5_calibration(
    base=(12000, 8000, 4000),
    *,
    source_space="camera-native",
    source_adapter=None,
    camera_model="sony ilce-7cr",
    preprocessing_revision="test-preprocessing-v1",
    raw_method=None,
    rig_id="a7cr-copy-stand-flash-v1",
):
    if source_adapter is None:
        source_adapter = {
            "camera-isolated": "sony-rgb-lights",
            "camera-native": "rawpy-linear",
            "linear-rgb": "linear-tiff",
        }[source_space]
    if source_space == "linear-rgb":
        camera_model = None
    return X5Calibration(
        version=4,
        density_matrix=np.eye(3),
        x5_clear_base_rgb14=np.asarray(base),
        rig_id=rig_id,
        source_space=source_space,
        source_adapter=source_adapter,
        camera_model=camera_model,
        preprocessing_revision=preprocessing_revision,
        raw_method=raw_method,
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


def test_base_anchored_preview_uses_an_identity_density_endpoint():
    film_base = np.array([0.10, 0.15, 0.24], dtype=np.float32)
    transmission = np.array(
        [[[1.0, 1.0, 1.0], [0.5, 0.25, 0.125]]], dtype=np.float32,
    )
    source = LinearRGB(
        transmission * film_base,
        space="camera-native",
        metadata={"adapter": "test"},
    )
    endpoint = np.array([12000, 8000, 4000])
    ramp = np.arange(16384, dtype=np.uint16)

    rendered, used_base = render_linear_rgb8(
        source,
        np.stack((ramp, ramp, ramp)),
        film_base=film_base,
        preview_x5_clear_base=endpoint,
    )

    expected_rgb14 = np.rint(transmission * endpoint).astype(np.uint16)
    np.testing.assert_array_equal(rendered, expected_rgb14 >> 6)
    np.testing.assert_array_equal(used_base, film_base)


@pytest.mark.parametrize(
    "endpoint",
    ((1, 2), (1, 2, np.nan), (-1, 2, 3), (0, 1, 16384)),
)
def test_base_anchored_preview_rejects_invalid_x5_endpoints(endpoint):
    source = LinearRGB(
        np.ones((1, 1, 3), dtype=np.float32),
        space="camera-native",
        metadata={"adapter": "test"},
    )
    ramp = np.arange(16384, dtype=np.uint16)

    with pytest.raises(ValueError, match=r"three finite values in \[0, 16383\]"):
        render_linear_rgb8(
            source,
            np.stack((ramp, ramp, ramp)),
            film_base=(1, 1, 1),
            preview_x5_clear_base=endpoint,
        )


def test_base_anchored_preview_requires_camera_input_and_measured_base():
    ramp = np.arange(16384, dtype=np.uint16)
    luts = np.stack((ramp, ramp, ramp))
    camera = LinearRGB(
        np.ones((1, 1, 3), dtype=np.float32),
        space="camera-native",
        metadata={"adapter": "test"},
    )

    with pytest.raises(ValueError, match="explicit measured film base"):
        render_linear_rgb8(
            camera,
            luts,
            preview_x5_clear_base=(12000, 8000, 4000),
            allow_uncalibrated_preview=True,
        )
    with pytest.raises(ValueError, match="mutually exclusive"):
        render_linear_rgb8(
            camera,
            luts,
            film_base=(1, 1, 1),
            preview_x5_clear_base=(12000, 8000, 4000),
            x5_calibration=_identity_x5_calibration(),
        )

    corrected_x5 = LinearRGB(
        camera.pixels, space="scanner-x5-rgb14", metadata={"adapter": "test"},
    )
    with pytest.raises(ValueError, match="already-corrected X5 input"):
        render_linear_rgb8(
            corrected_x5,
            luts,
            preview_x5_clear_base=(12000, 8000, 4000),
        )


def test_density_matrix_rows_map_source_density_into_x5_channels():
    calibration = X5Calibration(
        version=4,
        density_matrix=np.array([
            [0, 1, 0],
            [0, 0, 1],
            [1, 0, 0],
        ]),
        x5_clear_base_rgb14=np.array([12000, 8000, 4000]),
        rig_id="a7cr-copy-stand-flash-v1",
        source_space="camera-native",
        source_adapter="rawpy-linear",
        camera_model="sony ilce-7cr",
        preprocessing_revision="test-preprocessing-v1",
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


@pytest.mark.parametrize("allow_preview", (False, True))
def test_x5_calibration_requires_an_explicit_measured_film_base(allow_preview):
    source = LinearRGB(
        np.ones((1, 1, 3), dtype=np.float32),
        space="camera-native",
        metadata={
            "adapter": "rawpy-linear",
            "camera_model": "sony ilce-7cr",
            "preprocessing_revision": "test-preprocessing-v1",
        },
    )
    ramp = np.arange(16384, dtype=np.uint16)

    with pytest.raises(ValueError, match="explicit measured film base"):
        render_linear_rgb8(
            source, np.stack((ramp, ramp, ramp)),
            x5_calibration=_identity_x5_calibration(),
            rig_id="a7cr-copy-stand-flash-v1",
            allow_uncalibrated_preview=allow_preview,
        )


def test_whole_frame_base_estimation_requires_explicit_preview_opt_in():
    pixels = np.array(
        [[[0.25, 0.5, 0.75], [0.5, 0.75, 1.0]]], dtype=np.float32,
    )
    source = LinearRGB(
        pixels, space="linear-rgb", metadata={"adapter": "linear-tiff"},
    )
    ramp = np.arange(16384, dtype=np.uint16)
    luts = np.stack((ramp, ramp, ramp))

    with pytest.raises(ValueError, match="requires explicit preview opt-in"):
        render_linear_rgb8(source, luts)

    rendered, used_base = render_linear_rgb8(
        source, luts, allow_uncalibrated_preview=True,
    )

    np.testing.assert_allclose(used_base, (0.49975, 0.74975, 0.99975), atol=1e-7)
    assert rendered.shape == pixels.shape


def test_x5_calibration_rejects_a_different_input_space():
    source = LinearRGB(
        np.ones((1, 1, 3), dtype=np.float32),
        space="linear-rgb",
        metadata={"adapter": "linear-tiff"},
    )
    ramp = np.arange(16384, dtype=np.uint16)

    with pytest.raises(ValueError, match="does not match input space"):
        render_linear_rgb8(
            source,
            np.stack((ramp, ramp, ramp)),
            film_base=(1, 1, 1),
            x5_calibration=_identity_x5_calibration(source_space="camera-native"),
            rig_id="a7cr-copy-stand-flash-v1",
        )


def test_camera_isolated_calibration_requires_the_same_raw_method():
    source = LinearRGB(
        np.ones((1, 1, 3), dtype=np.float32),
        space="camera-isolated",
        metadata={
            "adapter": "sony-rgb-lights",
            "camera_model": "sony ilce-7cr",
            "preprocessing_revision": "test-preprocessing-v1",
            "method": "cfa",
        },
    )
    ramp = np.arange(16384, dtype=np.uint16)
    luts = np.stack((ramp, ramp, ramp))

    with pytest.raises(ValueError, match="does not match input raw method"):
        render_linear_rgb8(
            source,
            luts,
            film_base=(1, 1, 1),
            x5_calibration=_identity_x5_calibration(
                source_space="camera-isolated", raw_method="demosaic",
            ),
            rig_id="a7cr-copy-stand-flash-v1",
        )

    rendered, _ = render_linear_rgb8(
        source,
        luts,
        film_base=(1, 1, 1),
        x5_calibration=_identity_x5_calibration(
            source_space="camera-isolated", raw_method="cfa",
        ),
        rig_id="a7cr-copy-stand-flash-v1",
    )
    np.testing.assert_array_equal(rendered, np.array([[[187, 125, 62]]]))


@pytest.mark.parametrize(
    ("metadata_change", "calibration_change", "message"),
    [
        ({"camera_model": "sony ilce-7cr"}, {"camera_model": "sony ilce-7r v"},
         "does not match input camera model"),
        ({"preprocessing_revision": "raw-v2"},
         {"preprocessing_revision": "raw-v1"},
         "does not match input revision"),
        ({"adapter": "rawpy-linear"}, {"source_adapter": "other-raw-adapter"},
         "does not match input adapter"),
    ],
)
def test_x5_calibration_rejects_incompatible_input_provenance(
    metadata_change, calibration_change, message,
):
    metadata = {
        "adapter": "rawpy-linear",
        "camera_model": "sony ilce-7cr",
        "preprocessing_revision": "test-preprocessing-v1",
    }
    metadata.update(metadata_change)
    source = LinearRGB(
        np.ones((1, 1, 3), dtype=np.float32),
        space="camera-native",
        metadata=metadata,
    )
    calibration_kwargs = {
        "camera_model": metadata["camera_model"],
        "preprocessing_revision": metadata["preprocessing_revision"],
    }
    calibration_kwargs.update(calibration_change)
    ramp = np.arange(16384, dtype=np.uint16)

    with pytest.raises(ValueError, match=message):
        render_linear_rgb8(
            source,
            np.stack((ramp, ramp, ramp)),
            film_base=(1, 1, 1),
            x5_calibration=_identity_x5_calibration(**calibration_kwargs),
            rig_id="a7cr-copy-stand-flash-v1",
        )


def test_x5_calibration_requires_linear_tiff_upstream_preprocessing_revision():
    ramp = np.arange(16384, dtype=np.uint16)
    luts = np.stack((ramp, ramp, ramp))
    source = LinearRGB(
        np.ones((1, 1, 3), dtype=np.float32),
        space="linear-rgb",
        metadata={
            "adapter": "linear-tiff",
            "preprocessing_revision": "linear-tiff-v2",
        },
    )

    with pytest.raises(ValueError, match="explicit upstream preprocessing revision"):
        render_linear_rgb8(
            source,
            luts,
            film_base=(1, 1, 1),
            x5_calibration=_identity_x5_calibration(
                source_space="linear-rgb",
                preprocessing_revision="linear-tiff-v2",
            ),
            rig_id="a7cr-copy-stand-flash-v1",
        )

    revision = "linear-tiff-v2/darktable-4.8.1"
    source = LinearRGB(
        source.pixels,
        space="linear-rgb",
        metadata={"adapter": "linear-tiff", "preprocessing_revision": revision},
    )
    rendered, _ = render_linear_rgb8(
        source,
        luts,
        film_base=(1, 1, 1),
        x5_calibration=_identity_x5_calibration(
            source_space="linear-rgb", preprocessing_revision=revision,
        ),
        rig_id="a7cr-copy-stand-flash-v1",
    )
    np.testing.assert_array_equal(rendered, np.array([[[187, 125, 62]]]))


def test_x5_calibration_requires_linearraw_dng_upstream_revision():
    ramp = np.arange(16384, dtype=np.uint16)
    luts = np.stack((ramp, ramp, ramp))
    revision = "dng-linearraw-v1/tifffile-2026.5.15"
    source = LinearRGB(
        np.ones((1, 1, 3), dtype=np.float32),
        space="camera-native",
        metadata={
            "adapter": "dng-linearraw",
            "camera_model": "sony ilce-7cr",
            "preprocessing_revision": revision,
            "upstream_preprocessing_revision": None,
        },
    )

    with pytest.raises(ValueError, match="explicit upstream preprocessing revision"):
        render_linear_rgb8(
            source,
            luts,
            film_base=(1, 1, 1),
            x5_calibration=_identity_x5_calibration(
                source_space="camera-native",
                source_adapter="dng-linearraw",
                camera_model="sony ilce-7cr",
                preprocessing_revision=revision,
            ),
            rig_id="a7cr-copy-stand-flash-v1",
        )


@pytest.mark.parametrize(
    ("rig_id", "message"),
    [
        (None, "requires an explicit nonempty rig ID"),
        ("", "requires an explicit nonempty rig ID"),
        ("different-flashlight", "does not match caller rig ID"),
    ],
)
def test_x5_calibration_requires_the_matching_physical_rig(rig_id, message):
    source = LinearRGB(
        np.ones((1, 1, 3), dtype=np.float32),
        space="camera-native",
        metadata={
            "adapter": "rawpy-linear",
            "camera_model": "sony ilce-7cr",
            "preprocessing_revision": "test-preprocessing-v1",
        },
    )
    ramp = np.arange(16384, dtype=np.uint16)

    with pytest.raises(ValueError, match=message):
        render_linear_rgb8(
            source,
            np.stack((ramp, ramp, ramp)),
            film_base=(1, 1, 1),
            x5_calibration=_identity_x5_calibration(),
            rig_id=rig_id,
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
        "version": 4,
        "density_matrix": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        "x5_clear_base_rgb14": [12000, 8000, 4000],
        "rig_id": "a7cr-copy-stand-flash-v1",
        "source_space": "camera-native",
        "source_adapter": "rawpy-linear",
        "camera_model": "sony ilce-7cr",
        "preprocessing_revision": "test-preprocessing-v1",
        "raw_method": None,
    }


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda doc: doc.update(schema="wrong"), "schema"),
        (lambda doc: doc.update(version=5), "version"),
        (lambda doc: doc.update(density_matrix=[[1, 0], [0, 1]]), "3x3"),
        (lambda doc: doc.update(density_matrix=[[1, 0, 0]] * 3), "full rank"),
        (lambda doc: doc.update(x5_clear_base_rgb14=[12000, 0, 4000]), r"\[1, 16383\]"),
        (lambda doc: doc.update(source_space="scanner-x5-rgb14"), "source_space"),
        (lambda doc: doc.update(source_adapter=""), "source_adapter"),
        (lambda doc: doc.update(rig_id=""), "rig_id"),
        (lambda doc: doc.update(camera_model=None), "camera_model"),
        (lambda doc: doc.update(preprocessing_revision=""), "preprocessing_revision"),
        (lambda doc: doc.update(source_space="camera-isolated"), "raw_method"),
        (lambda doc: doc.update(raw_method="demosaic"), "camera-isolated"),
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

    assert calibration.version == 4
    assert calibration.rig_id == "a7cr-copy-stand-flash-v1"
    assert calibration.source_space == "camera-native"
    assert calibration.source_adapter == "rawpy-linear"
    assert calibration.camera_model == "sony ilce-7cr"
    assert calibration.preprocessing_revision == "test-preprocessing-v1"
    assert calibration.raw_method is None
    np.testing.assert_array_equal(calibration.density_matrix, np.eye(3))
    np.testing.assert_array_equal(
        calibration.x5_clear_base_rgb14, (12000, 8000, 4000),
    )


def test_x5_calibration_json_saves_exact_schema_and_round_trips(tmp_path):
    calibration = _identity_x5_calibration()
    path = tmp_path / "calibration.json"

    save_x5_calibration(path, calibration)

    assert json.loads(path.read_text(encoding="utf-8")) == _calibration_document()
    loaded = load_x5_calibration(path)
    np.testing.assert_array_equal(
        loaded.density_matrix, calibration.density_matrix,
    )
    np.testing.assert_array_equal(
        loaded.x5_clear_base_rgb14, calibration.x5_clear_base_rgb14,
    )
    assert loaded.source_space == calibration.source_space
    assert loaded.rig_id == calibration.rig_id
    assert loaded.source_adapter == calibration.source_adapter
    assert loaded.camera_model == calibration.camera_model
    assert loaded.preprocessing_revision == calibration.preprocessing_revision
    assert loaded.raw_method == calibration.raw_method


def test_x5_calibration_save_preserves_destination_if_replace_fails(
    tmp_path, monkeypatch,
):
    path = tmp_path / "calibration.json"
    path.write_text("previous calibration\n", encoding="utf-8")

    def fail_replace(source, destination):
        raise OSError("simulated replace failure")

    monkeypatch.setattr("flexcolor.inversion.os.replace", fail_replace)

    with pytest.raises(ValueError, match="simulated replace failure"):
        save_x5_calibration(path, _identity_x5_calibration())

    assert path.read_text(encoding="utf-8") == "previous calibration\n"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize(
    ("version", "message"),
    [
        (1, "older versions lack required full input provenance"),
        (2, "older versions lack required full input provenance"),
        (3, "version 3 lacks required rig provenance"),
    ],
)
def test_old_x5_calibration_fails_with_provenance_migration_message(
    tmp_path, version, message,
):
    document = _calibration_document()
    document["version"] = version
    document.pop("rig_id")
    if version in (1, 2):
        for field in ("source_adapter", "camera_model", "preprocessing_revision"):
            document.pop(field)
    path = tmp_path / f"calibration-v{version}.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        load_x5_calibration(path)


def test_fit_x5_calibration_recovers_matrix_orientation_and_round_trips():
    camera_base = np.array([0.8, 0.7, 0.9])
    x5_base = np.array([16000, 14000, 12000], dtype=np.uint16)
    expected_matrix = np.array([
        [0.0, 1.25, 0.0],
        [0.0, 0.0, 0.8],
        [1.1, 0.0, 0.0],
    ])
    x5_samples = np.array([
        [8000, 14000, 12000],
        [16000, 7000, 12000],
        [16000, 14000, 6000],
        [8000, 7000, 6000],
        [4000, 14000, 3000],
        [16000, 3500, 1500],
    ], dtype=np.uint16)
    density_x5 = -np.log10(x5_samples / x5_base)
    density_camera = density_x5 @ np.linalg.inv(expected_matrix).T
    camera_samples = camera_base * np.power(10.0, -density_camera)

    fit = fit_x5_calibration(
        camera_samples, x5_samples, camera_base, x5_base,
        rig_id="a7cr-copy-stand-flash-v1",
        source_space="camera-native",
        source_adapter="rawpy-linear",
        camera_model="sony ilce-7cr",
        preprocessing_revision="test-preprocessing-v1",
    )

    assert fit.sample_count == len(camera_samples)
    assert fit.density_rmse < 1e-14
    assert fit.density_max_abs_error < 1e-14
    np.testing.assert_allclose(
        fit.calibration.density_matrix, expected_matrix, rtol=0, atol=1e-13,
    )
    np.testing.assert_array_equal(
        camera_to_x5_rgb14(
            camera_samples.reshape(1, -1, 3), camera_base, fit.calibration,
        ),
        x5_samples.reshape(1, -1, 3),
    )


def test_fit_x5_calibration_recovers_a_noisy_synthetic_model():
    rng = np.random.default_rng(731)
    camera_base = np.array([0.82, 0.71, 0.93])
    x5_base = np.array([15500, 14300, 13100], dtype=np.uint16)
    expected_matrix = np.array([
        [1.05, 0.08, 0.03],
        [0.04, 0.92, 0.11],
        [0.12, 0.02, 1.08],
    ])
    density_camera = rng.uniform(0.04, 1.0, size=(80, 3))
    density_x5 = (
        density_camera @ expected_matrix.T
        + rng.normal(0.0, 0.002, size=(80, 3))
    )
    camera_samples = camera_base * np.power(10.0, -density_camera)
    x5_samples = np.rint(
        x5_base * np.power(10.0, -density_x5)
    ).astype(np.uint16)

    fit = fit_x5_calibration(
        camera_samples, x5_samples, camera_base, x5_base,
        rig_id="a7cr-copy-stand-flash-v1",
        source_space="camera-native",
        source_adapter="rawpy-linear",
        camera_model="sony ilce-7cr",
        preprocessing_revision="test-preprocessing-v1",
    )

    np.testing.assert_allclose(
        fit.calibration.density_matrix, expected_matrix, rtol=0, atol=0.003,
    )
    assert 0 < fit.density_rmse < 0.004
    assert fit.density_rmse <= fit.density_max_abs_error < 0.01


def _valid_x5_fit_inputs():
    camera_base = np.array([0.8, 0.7, 0.9])
    x5_base = np.array([12000, 11000, 10000], dtype=np.uint16)
    density = np.array([
        [0.1, 0.2, 0.3],
        [0.4, 0.1, 0.2],
        [0.2, 0.5, 0.1],
        [0.3, 0.3, 0.4],
    ])
    camera = camera_base * np.power(10.0, -density)
    x5 = np.rint(x5_base * np.power(10.0, -density)).astype(np.uint16)
    return camera, x5, camera_base, x5_base


@pytest.mark.parametrize(
    ("invalidate", "message"),
    [
        (lambda camera, x5, camera_base, x5_base:
            (camera[:, :2], x5, camera_base, x5_base), "Nx3"),
        (lambda camera, x5, camera_base, x5_base:
            (camera, x5[:-1], camera_base, x5_base), "paired one-to-one"),
        (lambda camera, x5, camera_base, x5_base:
            (camera[:2], x5[:2], camera_base, x5_base), "at least three"),
        (lambda camera, x5, camera_base, x5_base:
            (np.full_like(camera, np.nan), x5, camera_base, x5_base), "finite"),
        (lambda camera, x5, camera_base, x5_base:
            (camera, np.full_like(x5, np.nan, dtype=float), camera_base, x5_base),
            "integer codes"),
        (lambda camera, x5, camera_base, x5_base:
            (camera, x5, [0.8, np.nan, 0.9], x5_base), "camera film base"),
        (lambda camera, x5, camera_base, x5_base:
            (camera, x5, camera_base, [12000, 11000.5, 10000]),
            "X5 clear base"),
        (lambda camera, x5, camera_base, x5_base:
            (np.vstack((camera_base * 1.01, camera[1:])), x5,
             camera_base, x5_base), "exceed the camera film base"),
        (lambda camera, x5, camera_base, x5_base:
            (camera, np.vstack((x5_base + (1, 0, 0), x5[1:])),
             camera_base, x5_base), "exceed the X5 clear base"),
        (lambda camera, x5, camera_base, x5_base:
            (np.broadcast_to(camera_base * 0.5, camera.shape), x5,
             camera_base, x5_base), "rank 3"),
    ],
)
def test_fit_x5_calibration_fails_closed(invalidate, message):
    with pytest.raises(ValueError, match=message):
        fit_x5_calibration(
            *invalidate(*_valid_x5_fit_inputs()), source_space="camera-native",
            source_adapter="rawpy-linear", camera_model="sony ilce-7cr",
            preprocessing_revision="test-preprocessing-v1",
            rig_id="a7cr-copy-stand-flash-v1",
        )
