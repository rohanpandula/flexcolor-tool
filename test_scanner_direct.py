import hashlib
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

from flexcolor.scanner_direct import (
    direct_rgb_luts,
    validate_supported,
    write_rgb8,
)
from flexcolor.scanner_fff import UnsupportedFFF, read_scanner_fff
from research.build_c519_variants import read_c519, replace_c519
from test_scanner_fff import build_synthetic_fff


_GENUINE_SOURCE = Path(
    "/Users/rohan/Downloads/20200606-01-01-Superia800/"
    "20200606-01-01-05-Superia800-base-2000PPI.fff"
)
_GENUINE_SOURCE_SHA256 = (
    "8963af3399320524acf9e49db330b3d652d8f3c96babbb6e51699b0217a6922d"
)
_USM_OFF_NATIVE_RGB8_SHA256 = (
    "a5645768e5bb4cebb463ac363f5cfbe571d6af675f1e14ccb6cc8aef3cf2eda3"
)


@pytest.fixture
def genuine_usm_off(tmp_path):
    if not _GENUINE_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    data = _GENUINE_SOURCE.read_bytes()
    assert hashlib.sha256(data).hexdigest() == _GENUINE_SOURCE_SHA256
    settings = read_c519(data)
    correction = settings["ImageSettings"][settings["CurrentIx"]]["ImageCorrection"]
    correction["ApplyUSM"] = False
    path = tmp_path / "superia-usm-off.fff"
    path.write_bytes(replace_c519(data, settings))
    return path


def test_direct_rgb_lut_capture_has_durable_native_hash():
    payload = direct_rgb_luts().astype("<u2", copy=False).tobytes()
    assert hashlib.sha256(payload).hexdigest() == (
        "24bc416c50a954398bc41db178ea8f61e67e38a8e2d39d97857098eb44a71599"
    )


def test_genuine_direct_rgb_usm_off_matches_native_zero_tolerance(
    genuine_usm_off, tmp_path,
):
    fff = read_scanner_fff(genuine_usm_off, load_ifd0_pixels=False)
    output = tmp_path / "actual.tif"

    write_rgb8(fff, output)

    pixels = np.asarray(Image.open(output).convert("RGB"))
    assert pixels.shape == (1400, 1859, 3)
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == (
        _USM_OFF_NATIVE_RGB8_SHA256
    )


def test_direct_adapter_rejects_apply_usm_true():
    if not _GENUINE_SOURCE.is_file():
        pytest.skip("genuine Superia direct-RGB corpus is not installed")
    fff = read_scanner_fff(_GENUINE_SOURCE, load_ifd0_pixels=False)
    with pytest.raises(UnsupportedFFF, match="ApplyUSM=true"):
        validate_supported(fff)


def test_direct_adapter_never_falls_through_from_b4c3(tmp_path):
    source = tmp_path / "mosaic.fff"
    build_synthetic_fff(source)
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    assert fff.has_b4c3_tag
    with pytest.raises(UnsupportedFFF, match="mosaic adapter"):
        validate_supported(fff)
