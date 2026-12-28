"""Input boundaries for the single-negative automatic analysis path."""

import os
from pathlib import Path
import plistlib
import struct

import numpy as np
import pytest
import tifffile

from flexcolor import input_adapters
from flexcolor.auto_input import load_auto_input
from flexcolor.inversion import LinearRGB
from test_input_adapters import write_linear_raw_dng


def _record(data):
    return struct.pack(">I", len(data)) + data


def _scanner_file(
    path, *, film=1, description=None, shadow=0, low=0, extra=(),
    preview=True, preview_tags=(), preview_dtype=np.uint16,
):
    acquisition = bytearray(49)
    struct.pack_into(">HH", acquisition, 23, 2000, 101)
    acquisition[38:48] = b"FX12345678"
    settings = {"ImageSettings": [{
        "ImageCorrection": {"FilmType": film, "Shadow": [shadow] * 4},
        "ImageDescription": description or {},
    }]}
    records = {0xB4C7: _record(acquisition), 0xC519: _record(plistlib.dumps(settings))}
    tags = [(tag, "B", len(data), data, False) for tag, data in records.items()]
    codes = np.arange(6 * 8 * 3, dtype=np.uint16).reshape(6, 8, 3)
    codes[-1, -1, -1] = 16383
    words = codes << 2
    words[-1, -1, -1] |= low
    with tifffile.TiffWriter(path, byteorder=">") as writer:
        writer.write(words, photometric="rgb", metadata=None, extratags=tags + list(extra))
        if preview:
            writer.write(np.zeros((3, 4, 3), np.uint8), photometric="rgb", metadata=None)
            writer.write(
                np.full((3, 4, 3), 43, preview_dtype),
                photometric="rgb", metadata=None, extratags=preview_tags,
            )
    return codes


def test_full_raster_ignores_saved_levels_and_preview(tmp_path):
    path = tmp_path / "scan.FFF"
    for shadow in (0, 1370):
        expected = _scanner_file(path, shadow=shadow)
        with pytest.raises(ValueError, match="FilmType 2"):
            load_auto_input(path, monochrome=True)
        pixels, space = load_auto_input(path)
        assert space == "scanner-fff"
        assert pixels.dtype == np.uint16
        np.testing.assert_array_equal(pixels, expected)
        reduced, space = load_auto_input(path, analysis_preview=True)
        assert space == "scanner-fff"
        np.testing.assert_array_equal(reduced, np.full((3, 4, 3), 10, np.uint16))


@pytest.mark.parametrize("options, message", [
    ({"film": True}, "color negative"),
    ({"description": {"Rotation": 90}}, "rotation"),
    ({"description": {"Mirror": True}}, "mirror"),
    ({"extra": [(274, "H", 1, 6, False)]}, "Orientation"),
    ({"extra": [(0xB4C3, "H", 1, 0, False)]}, "B4C3"),
    ({"extra": [(34675, "B", 4, b"abcd", False)]}, "transform"),
    ({"low": 2}, "14-bit"),
])
def test_reject_unsupported_scanner_inputs(tmp_path, options, message):
    path = tmp_path / "scan.fff"
    _scanner_file(path, **options)
    with pytest.raises(ValueError, match=message):
        load_auto_input(path)


def test_positive_film_rejected_in_both_modes(tmp_path):
    path = tmp_path / "positive.fff"
    _scanner_file(path, film=0)
    with pytest.raises(ValueError, match="color negative"):
        load_auto_input(path)
    with pytest.raises(ValueError, match="FilmType 2"):
        load_auto_input(path, monochrome=True)


@pytest.mark.parametrize("low", [0, 2])
def test_even_monochrome_words_require_monochrome_mode(tmp_path, low):
    path = tmp_path / "bw.fff"
    expected = _scanner_file(path, film=2, low=low)
    with pytest.raises(ValueError, match="color negative"):
        load_auto_input(path)
    pixels, space = load_auto_input(path, monochrome=True)
    assert space == "scanner-fff"
    np.testing.assert_array_equal(pixels, expected)


@pytest.mark.parametrize("low", [1, 3])
def test_monochrome_rejects_odd_words(tmp_path, low):
    path = tmp_path / "bw.fff"
    _scanner_file(path, film=2, low=low)
    with pytest.raises(ValueError, match="low bits"):
        load_auto_input(path, monochrome=True)


@pytest.mark.parametrize("options", [
    {"preview": False},
    {"preview_dtype": np.uint8},
    {"preview_tags": [(274, "H", 1, 6, False)]},
])
def test_preview_must_be_a_valid_independent_ifd2(tmp_path, options):
    path = tmp_path / "scan.fff"
    _scanner_file(path, **options)
    with pytest.raises(ValueError, match="IFD2"):
        load_auto_input(path, analysis_preview=True)
    assert load_auto_input(path)[0].shape == (6, 8, 3)


@pytest.mark.parametrize("suffix", [".tif", ".TIFF", ".dng"])
def test_tiff_requires_explicit_space_and_preserves_rgb14(tmp_path, suffix):
    path = tmp_path / ("scan" + suffix)
    codes = np.array([[[0, 8192, 16383]]], dtype=np.uint16)
    tifffile.imwrite(path, codes, photometric="rgb")
    with pytest.raises(ValueError, match="--input-space"):
        load_auto_input(path)
    pixels, space = load_auto_input(path, input_space="scanner-x5-rgb14")
    assert space == "scanner-x5-rgb14"
    np.testing.assert_array_equal(pixels, codes)
    pixels, space = load_auto_input(path, input_space="linear-rgb")
    assert space == "linear-rgb"
    np.testing.assert_array_equal(pixels, [[[0, 2048, 4096]]])
    with pytest.raises(ValueError, match="preview"):
        load_auto_input(path, input_space="linear-rgb", analysis_preview=True)


def test_linear_raw_dng_skips_preview_and_keeps_camera_space(tmp_path):
    path = tmp_path / "scan.dng"
    write_linear_raw_dng(path, preview=True)
    pixels, space = load_auto_input(path)
    assert space == "camera-native"
    assert pixels.dtype == np.uint16 and pixels.shape == (2, 3, 3)
    np.testing.assert_array_equal(pixels[0, :2], [[0, 0, 0], [16383] * 3])
    with pytest.raises(ValueError, match="cannot relabel"):
        load_auto_input(path, input_space="linear-rgb")


def test_preview_only_dng_rejected_even_with_input_space(tmp_path):
    path = tmp_path / "scan.dng"
    tifffile.imwrite(
        path, np.zeros((3, 4, 3), np.uint16), photometric="rgb",
        extratags=[(50706, "B", 4, (1, 4, 0, 0), False)],
    )
    with pytest.raises(ValueError, match="no CFA"):
        load_auto_input(path, input_space="linear-rgb")


@pytest.mark.parametrize("suffix", [".ARW", ".dng"])
def test_bayer_input_uses_single_raw_adapter(monkeypatch, suffix):
    pixels = np.array([[[0, 0.5, 1]]], dtype=np.float32)
    monkeypatch.setattr(input_adapters, "dng_file_kind", lambda path: "cfa")
    monkeypatch.setattr(input_adapters, "load_raw_linear",
                        lambda path: LinearRGB(pixels, "camera-native", {}))
    codes, space = load_auto_input("scan" + suffix)
    assert space == "camera-native"
    np.testing.assert_array_equal(codes, [[[0, 8192, 16383]]])


@pytest.mark.parametrize("env, name, full, reduced, monochrome", [
    ("FC_PUBLIC_SAMPLES", "color_negative.fff", (4916, 4877), (614, 609), False),
    ("FC_PUBLIC_SAMPLES", "black&white.fff", (5035, 3356), (629, 419), True),
    ("FC_ORACLE_ROOT", "rgb-fff-fixtures/genuine-base-mode0.fff", (1400, 1859), (350, 464), False),
])
def test_real_direct_negatives(env, name, full, reduced, monochrome):
    if not os.environ.get(env):
        pytest.skip(f"{env} is unset")
    path = Path(os.environ[env]) / name
    if not path.is_file():
        pytest.skip(f"fixture unavailable: {name}")
    with pytest.raises(ValueError, match="FilmType"):
        load_auto_input(path, monochrome=not monochrome)
    with tifffile.TiffFile(path) as tif:
        for preview, shape in ((False, full), (True, reduced)):
            pixels, space = load_auto_input(
                path, analysis_preview=preview, monochrome=monochrome,
            )
            assert space == "scanner-fff"
            assert pixels.shape == (*shape, 3) and pixels.dtype == np.uint16
            page = tif.pages[2 if preview else 0]
            stored = np.memmap(path, dtype=">u2", mode="r",
                               offset=page.dataoffsets[0], shape=page.shape)
            np.testing.assert_array_equal(pixels[::17, ::13], stored[::17, ::13] >> 2)
