from contextlib import nullcontext
import hashlib
from itertools import chain
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import tifffile

import flexcolor.input_adapters as input_adapters
from flexcolor.input_adapters import (
    _align,
    _assign_axis_summaries,
    _crop_geometry,
    _estimate_shift,
    _layout_from_pattern,
    _linear_postprocess_kwargs,
    _postprocessed_active_crop,
    _raw_camera_model,
    _raw_preprocessing_revision,
    dng_file_kind,
    load_dng_linear_raw,
    load_linear_tiff,
    load_raw_linear,
    load_rgb_light_stack,
)


_SONY_RGB_LIGHT_SHA256 = {
    "DSC00448.ARW": "b6796a6977b04504a268061a2c96a9ae4d09a5588a85e9046e967b301df2ea61",
    "DSC00449.ARW": "42a74335c2645aad1c2af684724e5a265b220ef3d78008a7daca403ac0ecfa0b",
    "DSC00450.ARW": "07cfbe42172f81e20b008e440a161a5275ae03df28e0e159d09e0b0378a74af7",
}
_FUJI_RGB_LIGHT_SHA256 = {
    "GFX-RGB-002.raf": "7ac89fd258f86edd9e72f312be685de3bb78a7f8ba48cb745240dd08235a4608",
    "GFX-RGB-003.raf": "5bea3da76c43343a963b3d91f16eaa730f07f8cca40e03cd71638a7fa3d11df7",
    "GFX-RGB-004.raf": "c79916fceb46b90cebc62360a08bd0de97a4280a839b63ea3ab884ff63c54f28",
}
_SONY_LINEAR_RAW_DNG_NAME = "Roll001_Frame001.dng"
_SONY_LINEAR_RAW_DNG_SHA256 = (
    "cee0602f673905da0e429abdd4a092075042d7124bbb12b5d3666bbedc7c7b17"
)
_SONY_LINEAR_RAW_DNG_PIXELS_SHA256 = (
    "1666e898e18c9a8fe0767c2d576480a836627086218eb15d8418e00d25baf1dd"
)

_DNG_IDENTITY_MATRIX = tuple(
    (1, 1) if row == column else (0, 1)
    for row in range(3)
    for column in range(3)
)


def _dng_profile_tags(
    *, orientation=1, backward=(1, 1, 0, 0),
    matrix=_DNG_IDENTITY_MATRIX, extra=(),
):
    return [
        (274, "H", 1, orientation, False),
        (50706, "B", 4, (1, 4, 0, 0), False),
        (50707, "B", 4, backward, False),
        (50708, "s", 0, "Synthetic LinearRaw Camera", False),
        # Flat numerator/denominator pairs work with both older and newer
        # tifffile writers. The TIFF count still counts rational values.
        (50721, "2i", 9, tuple(chain.from_iterable(matrix)), False),
        *extra,
    ]


def _dng_raw_tags(
    *, black=(64, 128, 256), white=(4095, 8191, 16383),
    include_black=True, include_white=True, extra=(),
):
    tags = [(50713, "H", 2, (1, 1), False)]
    if include_black:
        tags.append(
            (50714, "2I", 3, tuple(part for value in black for part in (value, 1)), False)
        )
    if include_white:
        tags.append((50717, "I", 3, white, False))
    return [*tags, *extra]


def write_linear_raw_dng(
    path,
    values=None,
    *,
    planar="contig",
    preview=False,
    compression=None,
    orientation=1,
    backward=(1, 1, 0, 0),
    matrix=_DNG_IDENTITY_MATRIX,
    profile_extra=(),
    raw_extra=(),
    include_black=True,
    include_white=True,
    black=(64, 128, 256),
    white=(4095, 8191, 16383),
):
    if values is None:
        values = np.array(
            [
                [[0, 128, 256], [4095, 8191, 16383], [2080, 4159, 8319]],
                [[1072, 2143, 4223], [65535, 0, 12479], [64, 8191, 8319]],
            ],
            dtype=np.uint16,
        )
    stored = values if planar == "contig" else np.moveaxis(values, -1, 0)
    profile_tags = _dng_profile_tags(
        orientation=orientation,
        backward=backward,
        matrix=matrix,
        extra=profile_extra,
    )
    raw_tags = _dng_raw_tags(
        black=black,
        white=white,
        include_black=include_black,
        include_white=include_white,
        extra=raw_extra,
    )
    # Explicitly omit tag 338. Newer writers otherwise describe LinearRaw
    # as a single color plane plus two unspecified extras.
    if preview:
        with tifffile.TiffWriter(path) as writer:
            writer.write(
                np.full((1, 1, 3), 127, dtype=np.uint8),
                photometric="rgb",
                subfiletype=1,
                subifds=1,
                metadata=None,
                extratags=profile_tags,
            )
            writer.write(
                stored,
                photometric=tifffile.PHOTOMETRIC.LINEAR_RAW,
                planarconfig=planar,
                extrasamples=False,
                compression=compression,
                subfiletype=0,
                metadata=None,
                extratags=raw_tags,
            )
    else:
        tifffile.imwrite(
            path,
            stored,
            photometric=tifffile.PHOTOMETRIC.LINEAR_RAW,
            planarconfig=planar,
            extrasamples=False,
            compression=compression,
            metadata=None,
            extratags=[*profile_tags, *raw_tags],
        )
    return values


def test_bayer_layout_identifies_rggb_and_photosite_offsets():
    layout = _layout_from_pattern([[0, 1], [3, 2]], b"RGBG")

    assert layout["positions"] == {
        "r": ((0, 0),),
        "g": ((0, 1), (1, 0)),
        "b": ((1, 1),),
    }
    assert layout["offsets"] == {
        "r": (0.25, 0.25),
        "g": (0.0, 0.0),
        "b": (-0.25, -0.25),
    }


def test_narrowband_raw_decode_never_applies_prophoto_or_white_balance():
    fake_rawpy = SimpleNamespace(
        ColorSpace=SimpleNamespace(raw=object(), ProPhoto=object()),
        DemosaicAlgorithm=SimpleNamespace(AHD=object()),
    )

    kwargs = _linear_postprocess_kwargs(
        fake_rawpy, white_level=15360, black_level=512
    )

    assert kwargs["output_color"] is fake_rawpy.ColorSpace.raw
    assert kwargs["output_color"] is not fake_rawpy.ColorSpace.ProPhoto
    assert kwargs["user_wb"] == [1, 1, 1, 1]
    assert kwargs["use_camera_wb"] is False
    assert kwargs["use_auto_wb"] is False
    assert kwargs["gamma"] == (1, 1)
    assert kwargs["no_auto_bright"] is True
    assert kwargs["user_sat"] == 15360 - 512


def test_postprocessed_raw_crop_requires_the_exact_declared_rgb_shape():
    crop = {
        "visible_top": 1, "visible_left": 2, "height": 4, "width": 6,
    }
    pixels = np.zeros((4, 8, 3), dtype=np.float32)

    with pytest.raises(ValueError, match=r"expected \(4, 6, 3\)"):
        _postprocessed_active_crop(pixels, crop)


def test_raw_crop_uses_common_inset_and_postprocess_rectangle():
    raw = SimpleNamespace(
        sizes=SimpleNamespace(
            crop_width=9552, crop_height=6368,
            crop_top_margin=4, crop_left_margin=32,
            top_margin=2, left_margin=0,
            height=6376, width=9550,
        ),
        raw_image=SimpleNamespace(shape=(6384, 9696)),
    )

    assert _crop_geometry(raw) == {
        "top": 4, "left": 32, "height": 6368, "width": 9518,
        "visible_top": 2, "visible_left": 32,
    }


def test_raw_preprocessing_revision_binds_adapter_and_decoder_versions():
    fake_rawpy = SimpleNamespace(
        __version__="0.27.0",
        libraw_version=(0, 22, 1),
    )
    fake_cv2 = SimpleNamespace(__version__="4.13.0")

    assert _raw_preprocessing_revision(fake_rawpy, "rawpy-linear") == (
        "rawpy-linear-v1/rawpy-0.27.0/libraw-0.22.1"
    )
    assert _raw_preprocessing_revision(
        fake_rawpy, "sony-rgb-lights", fake_cv2,
    ) == (
        "sony-rgb-lights-v2/rawpy-0.27.0/libraw-0.22.1/opencv-4.13.0"
    )


def test_raw_adapter_wraps_libraw_open_failure(tmp_path, monkeypatch):
    rawpy = pytest.importorskip("rawpy")
    source = tmp_path / "broken.arw"
    monkeypatch.setattr(
        input_adapters, "_raw_camera_model", lambda _path: "test camera",
    )

    def fail_open(_path):
        raise rawpy.LibRawIOError("broken container")

    monkeypatch.setattr(rawpy, "imread", fail_open)

    with pytest.raises(
        ValueError,
        match=r"cannot decode RAW .*broken\.arw: LibRawIOError: broken container",
    ):
        load_raw_linear(source)


def test_raw_adapter_wraps_rawpy_postprocess_failure(tmp_path, monkeypatch):
    rawpy = pytest.importorskip("rawpy")
    source = tmp_path / "unsupported.arw"
    monkeypatch.setattr(
        input_adapters, "_raw_camera_model", lambda _path: "test camera",
    )
    monkeypatch.setattr(
        input_adapters, "_crop_geometry", lambda _raw: {"height": 2, "width": 2},
    )
    monkeypatch.setattr(
        input_adapters,
        "_raw_levels",
        lambda _raw: ((0.0,) * 4, (100.0,) * 4),
    )
    monkeypatch.setattr(
        input_adapters,
        "_raw_layout",
        lambda _raw, _crop: {"codes": {"r": (0,), "g": (1,), "b": (2,)}},
    )

    def fail_postprocess(**_kwargs):
        raise rawpy.NotSupportedError("AHD is unavailable")

    fake_raw = SimpleNamespace(postprocess=fail_postprocess)
    monkeypatch.setattr(rawpy, "imread", lambda _path: nullcontext(fake_raw))

    with pytest.raises(
        ValueError,
        match=(
            r"cannot decode RAW .*unsupported\.arw: "
            r"NotSupportedError: AHD is unavailable"
        ),
    ):
        load_raw_linear(source)


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ([(271, "s", 0, "SONY", False), (272, "s", 0, "ILCE-7CR", False)],
         "sony ilce-7cr"),
        ([(50708, "s", 0, "Sony ILCE-7CR", False)], "sony ilce-7cr"),
    ],
)
def test_raw_camera_model_uses_arw_or_dng_identity(tmp_path, tags, expected):
    path = tmp_path / "camera-identity.tif"
    tifffile.imwrite(
        path, np.zeros((2, 2), np.uint16), metadata=None, extratags=tags,
    )

    assert _raw_camera_model(path) == expected


def test_raw_camera_model_uses_fuji_raf_header_identity(tmp_path):
    path = tmp_path / "camera-identity.raf"
    path.write_bytes(
        b"FUJIFILMCCD-RAW "
        b"0201FF189501"
        + b"GFX100 II".ljust(32, b"\0")
    )

    assert _raw_camera_model(path) == "fujifilm gfx100 ii"


def test_rgb_light_assignment_uses_unique_dominant_native_axes():
    summaries = [
        {"path": "green.arw", "dominant_axis": "g", "dominance_ratio": 4.1},
        {"path": "blue.arw", "dominant_axis": "b", "dominance_ratio": 2.3},
        {"path": "red.arw", "dominant_axis": "r", "dominance_ratio": 6.5},
    ]

    assigned = _assign_axis_summaries(summaries, "auto", 1.1)

    assert [assigned[axis]["path"] for axis in "rgb"] == [
        "red.arw", "green.arw", "blue.arw"
    ]


def test_explicit_axis_order_rejects_strong_native_axis_contradiction():
    summaries = [
        {"path": "red.arw", "dominant_axis": "r", "dominance_ratio": 6.5},
        {"path": "green.arw", "dominant_axis": "g", "dominance_ratio": 4.1},
        {"path": "blue.arw", "dominant_axis": "b", "dominance_ratio": 2.3},
    ]

    with pytest.raises(ValueError, match="contradicts strong native-axis"):
        _assign_axis_summaries(summaries, "gbr", 1.1)

    ambiguous = [dict(summary, dominance_ratio=1.05) for summary in summaries]
    assigned = _assign_axis_summaries(ambiguous, "gbr", 1.1)
    assert [assigned[axis]["path"] for axis in "rgb"] == [
        "blue.arw", "red.arw", "green.arw"
    ]


def test_registration_estimate_and_alignment_use_the_same_shift_sign():
    y, x = np.mgrid[:128, :160]
    reference = (
        np.exp(-((x - 37.0) ** 2 + (y - 44.0) ** 2) / 180.0)
        + 0.75 * np.exp(-((x - 112.0) ** 2 / 500.0 + (y - 83.0) ** 2 / 90.0))
        + 0.3 * np.exp(-((x - 75.0) ** 2 / 40.0 + (y - 22.0) ** 2 / 250.0))
    ).astype(np.float32)
    moving = np.zeros_like(reference)
    moving[5:, 7:] = reference[:-5, :-7]

    shift, response = _estimate_shift(reference, moving)
    aligned = _align(moving, shift)

    np.testing.assert_allclose(shift, (7.0, 5.0), atol=0.05, rtol=0)
    assert response > 0.9
    valid = (slice(3, -8), slice(3, -10))
    before = np.mean((moving[valid] - reference[valid]) ** 2)
    after = np.mean((aligned[valid] - reference[valid]) ** 2)
    assert after < before * 0.001


def test_cfa_crop_uses_frame_shifts_plus_photosite_offsets(monkeypatch):
    summaries = tuple(
        {
            "path": f"{axis}.arw",
            "camera_model": "test camera",
            "preprocessing_revision": "test-revision",
            "dominant_axis": axis,
            "dominance_ratio": 2.0,
        }
        for axis in "rgb"
    )
    assigned = dict(zip("rgb", summaries))
    offsets = {"r": (0.25, 0.25), "g": (0.0, 0.0), "b": (-0.25, -0.25)}
    monkeypatch.setattr(
        input_adapters, "_assign_rgb_lights",
        lambda *_args: (assigned, summaries),
    )

    def fake_decode(_path, axis):
        plane = np.full((20, 20), ("rgb".index(axis) + 1) / 10, np.float32)
        return plane, plane, offsets[axis]

    monkeypatch.setattr(input_adapters, "_decode_rgb_light", fake_decode)
    estimates = iter((((0.0, 0.0), 0.9), ((-0.9, 0.0), 0.9)))
    monkeypatch.setattr(
        input_adapters, "_estimate_shift", lambda *_args: next(estimates),
    )
    aligned_shifts = []

    def fake_align(plane, shift):
        aligned_shifts.append(shift)
        return plane

    monkeypatch.setattr(input_adapters, "_align", fake_align)

    result = load_rgb_light_stack(("r", "g", "b"), method="cfa")

    assert aligned_shifts == [(0.25, 0.25), (0.0, 0.0), (-1.15, -0.25)]
    assert result.pixels.shape == (14, 12, 3)
    np.testing.assert_allclose(result.pixels[0, 0], (0.1, 0.2, 0.3))
    assert result.metadata["registration_shift_units"] == (
        "half-resolution output pixels"
    )


def test_rgb_light_stack_rejects_excessive_or_nonfinite_shift(monkeypatch):
    with pytest.raises(ValueError, match="finite and nonnegative"):
        load_rgb_light_stack((), max_registration_shift=float("inf"))

    summaries = tuple(
        {
            "path": f"{axis}.arw",
            "camera_model": "test camera",
            "preprocessing_revision": "test-revision",
            "dominant_axis": axis,
            "dominance_ratio": 2.0,
        }
        for axis in "rgb"
    )
    monkeypatch.setattr(
        input_adapters, "_assign_rgb_lights",
        lambda *_args: (dict(zip("rgb", summaries)), summaries),
    )
    monkeypatch.setattr(
        input_adapters, "_decode_rgb_light",
        lambda _path, _axis: (
            np.zeros((8, 8), np.float32),
            np.zeros((8, 8), np.float32),
            (0.0, 0.0),
        ),
    )
    estimates = iter((((0.0, 0.0), 0.9), ((1.01, 0.0), 0.9)))
    monkeypatch.setattr(
        input_adapters, "_estimate_shift", lambda *_args: next(estimates),
    )

    with pytest.raises(ValueError, match="exceeds configured maximum"):
        load_rgb_light_stack(
            ("r", "g", "b"), max_registration_shift=1.0,
        )


def _pinned_sony_paths():
    root_value = os.environ.get("FLEXCOLOR_SONY_RGB_LIGHT_FIXTURES")
    if not root_value:
        pytest.skip(
            "set FLEXCOLOR_SONY_RGB_LIGHT_FIXTURES to the directory containing "
            "the pinned Sony triplet"
        )
    root = Path(root_value).expanduser().resolve()
    paths = tuple(root / name for name in _SONY_RGB_LIGHT_SHA256)
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        pytest.skip(f"pinned Sony RGB-light fixtures are unavailable: {missing}")
    for path in paths:
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        assert digest == _SONY_RGB_LIGHT_SHA256[path.name]
    return paths


def _pinned_fuji_paths():
    root_value = os.environ.get("FLEXCOLOR_FUJI_RGB_LIGHT_FIXTURES")
    if not root_value:
        pytest.skip(
            "set FLEXCOLOR_FUJI_RGB_LIGHT_FIXTURES to the directory containing "
            "the pinned GFX triplet"
        )
    root = Path(root_value).expanduser().resolve()
    paths = tuple(root / name for name in _FUJI_RGB_LIGHT_SHA256)
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        pytest.skip(f"pinned GFX RGB-light fixtures are unavailable: {missing}")
    for path in paths:
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        assert digest == _FUJI_RGB_LIGHT_SHA256[path.name]
    return paths


def _pinned_linear_raw_dng_path():
    value = os.environ.get("FLEXCOLOR_LINEAR_RAW_DNG_FIXTURE")
    if not value:
        pytest.skip(
            "set FLEXCOLOR_LINEAR_RAW_DNG_FIXTURE to the pinned Sony "
            "LinearRaw DNG"
        )
    path = Path(value).expanduser().resolve()
    if not path.is_file():
        pytest.skip(f"pinned Sony LinearRaw DNG is unavailable: {path}")
    assert path.name == _SONY_LINEAR_RAW_DNG_NAME
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    assert digest == _SONY_LINEAR_RAW_DNG_SHA256
    return path


@pytest.mark.slow
def test_real_sony_raw_linear_regression():
    pytest.importorskip("rawpy")
    path = _pinned_sony_paths()[0]

    source = load_raw_linear(path)

    assert source.space == "camera-native"
    assert source.pixels.shape == (6336, 9504, 3)
    assert source.pixels.dtype == np.float32
    assert source.metadata == {
        "adapter": "rawpy-linear",
        "camera_model": "sony ilce-7cr",
        "as_shot_gains_rgb": (2691.0, 1024.0, 1698.0),
        "preprocessing_revision": (
            "rawpy-linear-v1/rawpy-0.27.0/libraw-0.22.1"
        ),
        "path": str(path),
        "icc_profile": None,
    }
    np.testing.assert_allclose(
        source.pixels[[0, 3168, 6335], [0, 4752, 9503]],
        (
            (0.05522240, 0.00874342, 0.00248722),
            (0.01710536, 0.00254826, 0.00048829),
            (0.06552224, 0.01103227, 0.00282292),
        ),
        rtol=0,
        atol=1e-8,
    )


@pytest.mark.slow
@pytest.mark.parametrize(
    ("method", "expected_center"),
    (
        ("demosaic", (0.00673304, 0.01068960, 0.00970223)),
        ("cfa", (0.01708984, 0.02311075, 0.01894194)),
    ),
)
def test_real_sony_rgb_light_triplet_regression(method, expected_center):
    pytest.importorskip("rawpy")
    pytest.importorskip("cv2")
    canonical_paths = _pinned_sony_paths()
    paths = tuple(reversed(canonical_paths))

    source = load_rgb_light_stack(paths, method=method)

    assert source.space == "camera-isolated"
    assert source.pixels.shape == (3162, 4746, 3)
    assert source.pixels.dtype == np.float32
    assert source.metadata["adapter"] == "sony-rgb-lights"
    assert source.metadata["camera_model"] == "sony ilce-7cr"
    assert source.metadata["preprocessing_revision"] == (
        "sony-rgb-lights-v2/rawpy-0.27.0/libraw-0.22.1/opencv-4.13.0"
    )
    assert source.metadata["method"] == method
    assert source.metadata["axis_assignment"] == dict(
        zip("rgb", map(str, canonical_paths))
    )
    np.testing.assert_allclose(
        source.pixels[1581, 2373], expected_center, rtol=0, atol=1e-8,
    )

    summaries = source.metadata["source_summaries"]
    assert tuple(summary["dominant_axis"] for summary in summaries) == tuple("bgr")
    for summary in summaries:
        assert summary["camera_model"] == "sony ilce-7cr"
        assert summary["raw_shape"] == (6376, 9600)
        assert summary["crop"] == {
            "top": 20, "left": 32, "height": 6336, "width": 9504,
            "visible_top": 20, "visible_left": 32,
        }
        assert summary["pattern"] == [[0, 1], [3, 2]]
        assert summary["color_desc"] == b"RGBG"
        assert summary["black"] == (512.0,) * 4
        assert summary["white"] == (15360.0,) * 4
        assert summary["clipped"] == {"r": 0, "g": 0, "b": 0}
    np.testing.assert_allclose(
        [summary["dominance_ratio"] for summary in summaries],
        (2.31182779, 4.11607160, 6.37681218),
        rtol=0, atol=1e-6,
    )
    shifts = source.metadata["registration_shift"]
    np.testing.assert_allclose(shifts["r"], (0.0, 0.0), rtol=0, atol=0)
    np.testing.assert_allclose(
        shifts["g"], (-0.1775, -0.1810), rtol=0, atol=0.02,
    )
    np.testing.assert_allclose(
        shifts["b"], (-0.4344, 0.2392), rtol=0, atol=0.02,
    )
    responses = source.metadata["registration_response"]
    assert responses["r"] == 1.0
    assert responses["g"] > 0.9
    assert responses["b"] > 0.75


@pytest.mark.slow
def test_real_fuji_rgb_light_triplet_regression():
    pytest.importorskip("rawpy")
    pytest.importorskip("cv2")
    canonical_paths = _pinned_fuji_paths()

    source = load_rgb_light_stack(tuple(reversed(canonical_paths)), method="cfa")

    assert source.space == "camera-isolated"
    assert source.pixels.shape == (3178, 4753, 3)
    assert source.pixels.dtype == np.float32
    assert source.metadata["camera_model"] == "fujifilm gfx100 ii"
    assert source.metadata["axis_assignment"] == dict(
        zip("rgb", map(str, canonical_paths))
    )
    np.testing.assert_allclose(
        source.pixels[1589, 2376],
        (0.10697640, 0.07809648, 0.10594507),
        rtol=0, atol=1e-8,
    )
    summaries = source.metadata["source_summaries"]
    assert tuple(summary["dominant_axis"] for summary in summaries) == tuple("bgr")
    for summary in summaries:
        assert summary["raw_shape"] == (6384, 9696)
        assert summary["crop"] == {
            "top": 4, "left": 32, "height": 6368, "width": 9518,
            "visible_top": 2, "visible_left": 32,
        }
        assert summary["pattern"] == [[0, 1], [3, 2]]
        assert summary["color_desc"] == b"RGBG"
        assert summary["black"] == (256.0,) * 4
        assert summary["white"] == (65535.0,) * 4
    np.testing.assert_allclose(
        [summary["dominance_ratio"] for summary in summaries],
        (2.66300957, 3.82738440, 7.57429981),
        rtol=0, atol=1e-6,
    )
    shifts = source.metadata["registration_shift"]
    np.testing.assert_allclose(shifts["r"], (0.0, 0.0), rtol=0, atol=0)
    np.testing.assert_allclose(
        shifts["g"], (0.3431, 0.1038), rtol=0, atol=0.02,
    )
    np.testing.assert_allclose(
        shifts["b"], (-0.4452, 0.4334), rtol=0, atol=0.02,
    )
    responses = source.metadata["registration_response"]
    assert responses["r"] == 1.0
    assert responses["g"] > 0.8
    assert responses["b"] > 0.5


@pytest.mark.parametrize("planar", ("contig", "separate"))
def test_dng_linearraw_normalizes_explicit_per_channel_levels(
    tmp_path, planar,
):
    path = tmp_path / f"linearraw-{planar}.dng"
    values = write_linear_raw_dng(path, planar=planar)
    with tifffile.TiffFile(path) as tif:
        assert tif.pages[0].tags[277].value == 3
        assert 338 not in tif.pages[0].tags

    loaded = load_dng_linear_raw(
        path, upstream_preprocessing_revision="synthetic-v1",
    )

    black = np.asarray((64, 128, 256), dtype=np.float64)
    white = np.asarray((4095, 8191, 16383), dtype=np.float64)
    expected = np.clip((values - black) / (white - black), 0.0, 1.0)
    assert loaded.space == "camera-native"
    assert loaded.pixels.dtype == np.float32
    np.testing.assert_allclose(loaded.pixels, expected, rtol=0, atol=3e-8)
    assert loaded.metadata["adapter"] == "dng-linearraw"
    assert loaded.metadata["camera_model"] == "synthetic linearraw camera"
    assert loaded.metadata["raw_ifd_path"] == (0,)
    assert loaded.metadata["black_level"] == (64.0, 128.0, 256.0)
    assert loaded.metadata["white_level"] == (4095.0, 8191.0, 16383.0)
    assert loaded.metadata["color_matrix_applied"] is False
    assert loaded.metadata["white_balance_applied"] is False
    assert loaded.metadata["transfer_function_applied"] is False
    assert loaded.metadata["icc_profile"] is None
    assert loaded.metadata["preprocessing_revision"].startswith(
        "dng-linearraw-v1/tifffile-"
    )
    assert loaded.metadata["preprocessing_revision"].endswith("/synthetic-v1")


def test_dng_linearraw_selects_raw_subifd_instead_of_rgb_preview(tmp_path):
    path = tmp_path / "preview-first.dng"
    values = write_linear_raw_dng(
        path,
        preview=True,
        profile_extra=((42240, "2I", 1, (22, 10), False),),
    )

    assert dng_file_kind(path) == "linear-raw"
    loaded = load_dng_linear_raw(path)

    assert loaded.metadata["raw_ifd_path"] == (0, 0)
    assert loaded.pixels.shape == values.shape
    np.testing.assert_array_equal(loaded.pixels[0, 1], (1.0, 1.0, 1.0))
    assert not np.allclose(loaded.pixels[0, 0], 127 / 255)


def test_dng_with_full_cfa_and_reduced_linearraw_stays_on_cfa_route(tmp_path):
    path = tmp_path / "cfa-with-linear-preview.dng"
    with tifffile.TiffWriter(path) as writer:
        writer.write(
            np.zeros((4, 4), dtype=np.uint16),
            photometric=tifffile.PHOTOMETRIC.CFA,
            subfiletype=0,
            subifds=1,
            metadata=None,
            extratags=_dng_profile_tags(),
        )
        writer.write(
            np.zeros((2, 2, 3), dtype=np.uint16),
            photometric=tifffile.PHOTOMETRIC.LINEAR_RAW,
            planarconfig="contig",
            extrasamples=False,
            subfiletype=1,
            metadata=None,
            extratags=_dng_raw_tags(
                black=(0, 0, 0), white=(65535, 65535, 65535),
            ),
        )

    assert dng_file_kind(path) == "cfa"


def test_dng_linearraw_does_not_apply_color_matrix(tmp_path):
    path = tmp_path / "nonidentity-matrix.dng"
    matrix = tuple(
        (value, 1)
        for value in (2, 0, 0, 0, 3, 0, 0, 0, 4)
    )
    values = np.array([[[2080, 4159, 8319]]], dtype=np.uint16)
    write_linear_raw_dng(path, values, matrix=matrix)

    loaded = load_dng_linear_raw(path)

    np.testing.assert_allclose(
        loaded.pixels[0, 0],
        ((2080 - 64) / 4031, (4159 - 128) / 8063, (8319 - 256) / 16127),
        rtol=0,
        atol=3e-8,
    )
    assert loaded.metadata["color_matrix1"] == (
        (2.0, 0.0, 0.0),
        (0.0, 3.0, 0.0),
        (0.0, 0.0, 4.0),
    )
    assert loaded.metadata["color_matrix_applied"] is False


def test_dng_linearraw_accepts_explicit_float32_deflate(tmp_path):
    path = tmp_path / "float32-deflate.dng"
    values = np.array(
        [[[0.0, 0.25, 0.5], [1.0, 0.75, 2.0]]], dtype=np.float32,
    )
    write_linear_raw_dng(
        path,
        values,
        compression=8,
        backward=(1, 4, 0, 0),
        black=(0, 0, 0),
        white=(1, 1, 1),
    )

    loaded = load_dng_linear_raw(path)

    np.testing.assert_array_equal(loaded.pixels, np.clip(values, 0, 1))
    assert loaded.metadata["sample_format"] == "ieee-float"
    assert loaded.metadata["compression"] == 8


@pytest.mark.parametrize(
    ("missing", "message"),
    (("black", "per-channel BlackLevel"), ("white", "per-channel WhiteLevel")),
)
def test_dng_linearraw_requires_explicit_per_channel_levels(
    tmp_path, missing, message,
):
    path = tmp_path / f"missing-{missing}.dng"
    write_linear_raw_dng(
        path,
        include_black=missing != "black",
        include_white=missing != "white",
    )

    with pytest.raises(ValueError, match=message):
        load_dng_linear_raw(path)


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"orientation": 6}, "only Orientation 1"),
        (
            {"raw_extra": ((50712, "H", 2, (0, 1), False),)},
            "LinearizationTable",
        ),
        (
            {"raw_extra": ((301, "H", 3, (0, 1, 2), False),)},
            "TransferFunction",
        ),
        ({"compression": "deflate"}, "only uncompressed samples"),
    ],
)
def test_dng_linearraw_rejects_unapplied_or_unsupported_semantics(
    tmp_path, options, message,
):
    path = tmp_path / "unsupported.dng"
    write_linear_raw_dng(path, **options)

    with pytest.raises(ValueError, match=message):
        load_dng_linear_raw(path)


@pytest.mark.parametrize("samples,photometric,extras", [(4, "rgb", 1), (3, "minisblack", 2)])
def test_dng_linearraw_rejects_extra_sample(tmp_path, samples, photometric, extras):
    # Construct an explicit channel layout before setting the LinearRaw tag.
    # tifffile versions disagree on the implicit plane count for LinearRaw.
    path = tmp_path / "extra-samples.dng"
    tifffile.imwrite(
        path,
        np.zeros((2, 2, samples), dtype=np.uint16),
        photometric=photometric,
        planarconfig="contig",
        extrasamples=("unspecified",) * extras,
        metadata=None,
        extratags=[
            *_dng_profile_tags(),
            (50713, "H", 2, (1, 1), False),
            (50714, "2I", samples, (0, 1) * samples, False),
            (50717, "I", samples, (65535,) * samples, False),
        ],
    )
    with tifffile.TiffFile(path, mode="r+") as tif:
        tif.pages[0].tags[262].overwrite(int(tifffile.PHOTOMETRIC.LINEAR_RAW))
    with tifffile.TiffFile(path) as tif:
        assert tif.pages[0].photometric == tifffile.PHOTOMETRIC.LINEAR_RAW
        assert tif.pages[0].tags[277].value == samples
        assert tif.pages[0].tags[338].count == extras

    with pytest.raises(ValueError, match="exactly three color samples"):
        load_dng_linear_raw(path)


def test_genuine_rgb_preview_only_dng_is_not_linear_input(tmp_path):
    path = tmp_path / "rgb-preview-only.dng"
    tifffile.imwrite(
        path,
        np.zeros((2, 2, 3), dtype=np.uint8),
        photometric="rgb",
        subfiletype=1,
        metadata=None,
        extratags=_dng_profile_tags(),
    )

    assert dng_file_kind(path) == "unsupported"
    with pytest.raises(ValueError, match="exactly one full-resolution raw IFD"):
        load_dng_linear_raw(path)


def test_dng_linearraw_rejects_ambiguous_full_raw_ifds(tmp_path):
    path = tmp_path / "two-raws.dng"
    values = np.zeros((2, 2, 3), dtype=np.uint16)
    with tifffile.TiffWriter(path) as writer:
        writer.write(
            np.zeros((1, 1, 3), dtype=np.uint8),
            photometric="rgb",
            subfiletype=1,
            subifds=2,
            metadata=None,
            extratags=_dng_profile_tags(),
        )
        for _ in range(2):
            writer.write(
                values,
                photometric=tifffile.PHOTOMETRIC.LINEAR_RAW,
                planarconfig="contig",
                extrasamples=False,
                subfiletype=0,
                metadata=None,
                extratags=_dng_raw_tags(),
            )

    with pytest.raises(ValueError, match="found 2 LinearRaw among 2"):
        load_dng_linear_raw(path)


@pytest.mark.parametrize("load", (load_dng_linear_raw, load_linear_tiff))
def test_upstream_revision_rejected_before_file_access(tmp_path, load):
    path = tmp_path / "missing"
    for revision in ("", " ", ".hidden", "trailing-", "two words", "tool/v1", "é", "a" * 129):
        with pytest.raises(ValueError, match="upstream preprocessing revision"):
            load(path, upstream_preprocessing_revision=revision)


@pytest.mark.slow
def test_real_sony_linearraw_dng_regression():
    path = _pinned_linear_raw_dng_path()

    source = load_dng_linear_raw(
        path, upstream_preprocessing_revision="roll001-composite-v1",
    )

    assert source.space == "camera-native"
    assert source.pixels.shape == (6376, 9564, 3)
    assert source.pixels.dtype == np.float32
    assert source.metadata["adapter"] == "dng-linearraw"
    assert source.metadata["camera_model"] == "sony ilce-7cr"
    assert source.metadata["preprocessing_revision"].startswith(
        "dng-linearraw-v1/tifffile-"
    )
    assert source.metadata["preprocessing_revision"].endswith(
        "/roll001-composite-v1"
    )
    assert source.metadata["black_level"] == (0.0, 0.0, 0.0)
    assert source.metadata["white_level"] == (65535.0, 65535.0, 65535.0)
    np.testing.assert_allclose(
        source.pixels[[0, 3188, 6375], [0, 4782, 9563]],
        (
            (0.37145036, 0.49526209, 0.40483710),
            (0.11242847, 0.22111848, 0.25513086),
            (0.35046920, 0.42003509, 0.39304188),
        ),
        rtol=0,
        atol=1e-8,
    )
    assert hashlib.sha256(source.pixels).hexdigest() == (
        _SONY_LINEAR_RAW_DNG_PIXELS_SHA256
    )


def test_linear_tiff_adapter_preserves_rgb_order_and_linear_values(tmp_path):
    values = np.array(
        [[[0, 32768, 65535], [65535, 16384, 0]]], dtype=np.uint16
    )
    path = tmp_path / "linear.tif"
    tifffile.imwrite(path, values, photometric="rgb", metadata=None)

    loaded = load_linear_tiff(path)

    assert loaded.space == "linear-rgb"
    assert loaded.metadata["adapter"] == "linear-tiff"
    assert loaded.metadata["preprocessing_revision"] == "linear-tiff-v2"
    np.testing.assert_allclose(loaded.pixels, values / 65535.0, rtol=0, atol=1e-7)


@pytest.mark.parametrize("width", [3, 7])
def test_linear_tiff_adapter_rejects_separate_rgb_planes(tmp_path, width):
    # For a three-pixel-wide image, CxHxW also looks like HxWx3.
    path = tmp_path / "planes.tif"
    values = np.arange(6 * width * 3, dtype=np.uint16).reshape(6, width, 3)
    tifffile.imwrite(
        path, np.moveaxis(values, -1, 0), photometric="rgb",
        planarconfig="separate", metadata=None,
    )

    for space in ("linear-rgb", "scanner-x5-rgb14"):
        with pytest.raises(ValueError, match="interleaved RGB"):
            load_linear_tiff(path, space=space)


@pytest.mark.parametrize("layout", ["contig", "separate"])
def test_linear_tiff_adapter_rejects_alpha_planes(tmp_path, layout):
    path = tmp_path / "alpha.tif"
    values = np.zeros((6, 3, 4), dtype=np.uint16)
    tifffile.imwrite(
        path, np.moveaxis(values, -1, 0) if layout == "separate" else values,
        photometric="rgb", planarconfig=layout, metadata=None,
    )

    with pytest.raises(ValueError, match="exactly three RGB samples"):
        load_linear_tiff(path)


@pytest.mark.parametrize("options, error", [
    ({"extratags": [(50706, "B", 4, (1, 4, 0, 0), False)]}, "DNGVersion"),
    ({"subfiletype": 1}, "full-resolution"),
])
def test_linear_tiff_adapter_rejects_disguised_preview(tmp_path, options, error):
    path = tmp_path / "preview.tif"
    tifffile.imwrite(
        path, np.zeros((6, 8, 3), np.uint16), photometric="rgb", metadata=None, **options,
    )

    with pytest.raises(ValueError, match=error):
        load_linear_tiff(path)


def test_linear_tiff_adapter_rejects_ambiguous_subifds(tmp_path):
    path = tmp_path / "multiple-images.tif"
    with tifffile.TiffWriter(path) as writer:
        writer.write(np.zeros((6, 8, 3), np.uint16), photometric="rgb", subifds=1)
        writer.write(np.ones((6, 8, 3), np.uint16), photometric="rgb")

    with pytest.raises(ValueError, match="SubIFD"):
        load_linear_tiff(path)


def test_linear_tiff_adapter_binds_the_upstream_preprocessing_revision(tmp_path):
    path = tmp_path / "linear.tif"
    tifffile.imwrite(
        path, np.zeros((1, 1, 3), dtype=np.uint16),
        photometric="rgb", metadata=None,
    )

    loaded = load_linear_tiff(
        path, upstream_preprocessing_revision="darktable-4.8.1",
    )

    assert loaded.metadata["preprocessing_revision"] == (
        "linear-tiff-v2/darktable-4.8.1"
    )


def test_linear_tiff_adapter_preserves_float_samples(tmp_path):
    values = np.array([[[0.0, 0.5, 1.0]]], dtype=np.float32)
    path = tmp_path / "linear-float.tif"
    tifffile.imwrite(path, values, photometric="rgb", metadata=None)

    loaded = load_linear_tiff(path)

    np.testing.assert_array_equal(loaded.pixels, values)


def test_linear_tiff_adapter_can_declare_corrected_x5_space(tmp_path):
    ramp = np.arange(16384, dtype=np.uint16)
    values = np.repeat(ramp[None, :, None], 3, axis=2)
    path = tmp_path / "corrected-x5.tif"
    tifffile.imwrite(path, values, photometric="rgb", metadata=None)

    loaded = load_linear_tiff(path, space="scanner-x5-rgb14")

    assert loaded.space == "scanner-x5-rgb14"
    assert loaded.metadata["declared_space"] == "scanner-x5-rgb14"
    assert loaded.metadata["sample_encoding"] == "uint16-rgb14-code"
    np.testing.assert_array_equal(
        np.rint(loaded.pixels * 16383).astype(np.uint16), values,
    )

    with pytest.raises(ValueError, match="applies only to linear-rgb"):
        load_linear_tiff(
            path,
            space="scanner-x5-rgb14",
            upstream_preprocessing_revision="darktable-4.8.1",
        )


def test_corrected_x5_uint16_tiff_rejects_values_above_rgb14(tmp_path):
    path = tmp_path / "not-rgb14.tif"
    tifffile.imwrite(
        path, np.array([[[0, 16384, 0]]], dtype=np.uint16),
        photometric="rgb", metadata=None,
    )

    with pytest.raises(ValueError, match="RGB14 codes"):
        load_linear_tiff(path, space="scanner-x5-rgb14")


def test_linear_tiff_adapter_rejects_ambiguous_rgb8(tmp_path):
    path = tmp_path / "not-proven-linear.tif"
    tifffile.imwrite(path, np.zeros((2, 2, 3), np.uint8), photometric="rgb")

    with pytest.raises(ValueError, match="16-bit or float"):
        load_linear_tiff(path)


def test_linear_tiff_adapter_rejects_packed_rgb12(tmp_path):
    path = tmp_path / "packed-rgb12.tif"
    tifffile.imwrite(
        path,
        iter([bytes.fromhex("000800fff0")]),
        shape=(1, 1, 3),
        dtype=np.uint16,
        photometric="rgb",
        metadata=None,
        bitspersample=12,
    )

    with pytest.raises(ValueError, match="16 BitsPerSample"):
        load_linear_tiff(path)


def test_linear_tiff_adapter_rejects_non_rgb_photometric_data(tmp_path):
    path = tmp_path / "three-sample-grayscale.tif"
    tifffile.imwrite(
        path, np.zeros((2, 2, 3), np.uint16),
        photometric="minisblack", planarconfig="contig", metadata=None,
    )

    with pytest.raises(ValueError, match="RGB PhotometricInterpretation"):
        load_linear_tiff(path)


def test_linear_tiff_adapter_rejects_unapplied_orientation(tmp_path):
    path = tmp_path / "rotated-linear.tif"
    tifffile.imwrite(
        path, np.zeros((2, 3, 3), np.uint16), photometric="rgb",
        metadata=None, extratags=[(274, "H", 1, 6, False)],
    )

    with pytest.raises(ValueError, match="Orientation must be 1"):
        load_linear_tiff(path)


def test_linear_tiff_reports_all_unhandled_color_metadata(tmp_path):
    tags = [
        (340, "H", 3, (0, 0, 0), False),
        (341, "H", 3, (65535, 65535, 65535), False),
        (342, "H", 6, (0, 65535, 0, 65535, 0, 65535), False),
        (532, "2I", 6, (0, 1, 255, 1) * 3, False),
        (50721, "B", 4, b"test", False),
        (34675, "B", 4, b"test", False),
        (40961, "H", 1, 1, False),
        (42240, "2I", 1, (1, 1), False),
        (50713, "H", 2, (1, 1), False),
        (50714, "2I", 3, (0, 1) * 3, False),
        (50715, "2i", 2, (0, 1) * 2, False),
        (50716, "2i", 2, (0, 1) * 2, False),
        (50717, "I", 3, (65535, 65535, 65535), False),
    ]
    path = tmp_path / "tagged-rgb.tif"
    tifffile.imwrite(
        path, np.zeros((2, 2, 3), np.uint16), photometric="rgb",
        metadata=None, extratags=tags,
    )

    with pytest.raises(ValueError, match="unhandled color/transfer metadata") as error:
        load_linear_tiff(path)
    assert set(str(error.value).split(": ")[-1].split(", ")) == {
        "SMinSampleValue", "SMaxSampleValue", "TransferRange", "ReferenceBlackWhite",
        "ColorMatrix1", "InterColorProfile", "ColorSpace", "Gamma", "BlackLevelRepeatDim",
        "BlackLevel", "BlackLevelDeltaH", "BlackLevelDeltaV", "WhiteLevel",
    }


def test_linear_tiff_rejects_even_a_single_color_tag(tmp_path):
    path = tmp_path / "profile.tif"
    tifffile.imwrite(
        path, np.zeros((2, 2, 3), np.uint16), photometric="rgb",
        metadata=None, extratags=[(34675, "B", 4, b"test", False)],
    )
    with pytest.raises(ValueError, match="unhandled color/transfer metadata: InterColorProfile"):
        load_linear_tiff(path)
