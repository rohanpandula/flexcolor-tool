"""Offline controls for preset inference and camera-back picker calculations."""

import hashlib
import json
import os
from pathlib import Path
import struct

import numpy as np
import pytest

from flexcolor.lut import load_lut
from flexcolor.scanner_white_balance import _EXPECTED, _gains
from research.calibration_matrix import correlated_temperature, flash_xyz
from research.camera_balance import ROWS, balance_from_gains, picker_gains
from research.gray_replay import FIELDS, select_profile, without_gray


def test_select_only_unambiguous_non_gray_fields():
    fields = dict.fromkeys(FIELDS, 1)
    stock = dict(fields, Gray=[128, 133, 143, 124])
    other = dict(fields, Shadow=2)
    first = without_gray({"ImageCorrection": dict(fields, Gray=[128] * 4)})
    assert first == fields
    assert select_profile(first, [("other", other), ("stock", stock)]) == ("stock", stock)
    for rows in ([], [("other", other)], [("stock", stock), ("second", fields)]):
        with pytest.raises(ValueError, match="expected one"):
            select_profile(first, rows)


@pytest.mark.slow
def test_reproduce_installed_preset_inheritance_when_data_available():
    directory = Path(os.environ.get("FLEXCOLOR_RE", ""))
    source = Path(os.environ.get("FC_PUBLIC_SAMPLES", "")) / "color_negative.fff"
    if not source.exists() or not (directory / "Kodak_VPS_III_160.xml_2").exists():
        pytest.skip("profile or public color negative unavailable")
    from research.gray_replay import check
    expected = Path(__file__).parent / "research/gray_replay.json"
    assert check(source, directory) == json.loads(expected.read_text())


def test_numeric_rows_match_static_bytes():
    data = b"".join(struct.pack("<4d", *row) for row in ROWS)
    path = Path(__file__).parent / "research/auto_level_regions.json"
    expected = json.loads(path.read_text())["regions"]["white_balance_table_90_to_600"]
    assert hashlib.sha256(data).hexdigest() == expected["sha256"]


@pytest.mark.parametrize("bad", [(0, 1, 2), (1, 2), (4, 4, 16384), (True, 24, 32)])
def test_invalid_picker_samples(bad):
    with pytest.raises(ValueError, match="14-bit"):
        picker_gains(bad)


def test_picker_gain_scale_cancels_and_identity_default():
    assert picker_gains((2048, 8192, 4096)) == (4, 1, 2)
    a = balance_from_gains(picker_gains((2000, 2000, 2000)))
    assert a == balance_from_gains([4096] * 3)
    assert a["kelvin"] == 5454
    for gains in ((0, 1, 1), (1, np.inf, 1), (1, np.nan, 1), (1, 1)):
        with pytest.raises(ValueError):
            balance_from_gains(gains)


@pytest.mark.parametrize("setting,observed", list(_EXPECTED.items()))
def test_quantized_gain_roundtrip_is_close_but_lossy(setting, observed):
    temperature, tint = setting
    decoded = balance_from_gains(observed)
    assert abs(decoded["continuous_kelvin"] - temperature) < 1
    assert abs(decoded["tint"] - (tint or 0)) < 0.000025
    direct = balance_from_gains(_gains(*setting))
    assert abs(direct["continuous_kelvin"] - temperature) < .22
    assert abs(direct["tint"] - (tint or 0)) < .000001
    if setting == (3200, 0.01):
        assert direct["kelvin"] == 3199
        assert decoded["kelvin"] == 3200


def test_cross_check_temperature_on_all_installed_profiles():
    files = sorted(Path(os.environ.get("FLEXCOLOR_RE", "")).glob("LUTTable*.xml"))
    if not files:
        pytest.skip("camera profiles unavailable")
    assert len(files) == 7
    for path in files:
        profile = load_lut(path)
        result = balance_from_gains((1, 1, 1), profile)
        expected = correlated_temperature(flash_xyz(profile))
        assert result["continuous_kelvin"] == pytest.approx(expected, abs=1e-9, rel=0)
        assert result["low_temperature_clamped"] == (path.name == "LUTTable39MP.xml")


def test_resolve_case_insensitively_without_falling_back(tmp_path):
    from research.camera_balance import lookup
    with pytest.raises(ValueError, match="unlisted"):
        lookup(tmp_path, 0, 0)
    with pytest.raises(ValueError, match="found 0"):
        lookup(tmp_path, 7, 0)
    xml = tmp_path / "LUTTableleica.xml"
    xml.touch()
    assert lookup(tmp_path, 7, 0) == xml
