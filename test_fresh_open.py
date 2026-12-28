"""Functional coverage for the Scan 3F gate, history and camera replay."""

from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from flexcolor.auto_negative import _tone_setup
from research import fresh_open as fresh
from research.verify_fresh_open import verify_case


def fixture():
    c = dict(
        _tone_setup(None, False),
        ApplyHistogram=True,
        EnhancedShadow=False,
        Gray=[128, 94, 92, 90],
        AutoHighlight=0,
        AutoShadow=0,
        RemoveCastHighlight=True,
        RemoveCastShadow=True,
        Shadow=[448, 448, 4352, 8832],
        Highlight=[15232, 11072, 14336, 15232],
    )
    data = np.full((19, 27, 3), 4000, dtype=np.uint16)
    data[:, :5] = [11900, 8200, 6200]
    data[:, -5:] = [2200, 1800, 1120]
    return c, data


def test_distinct_masters_no_custom_tone():
    c, data = fixture()
    before = deepcopy(c)
    assert fresh.scan_record(None, c, False) == c
    record = fresh.scan_record(data, c, True)
    assert record["Shadow"] == [385, 385, 3874, 7563]
    assert record["Highlight"] == [16003, 14958, 15417, 16003]
    assert dict(record, Shadow=c["Shadow"], Highlight=c["Highlight"]) == before == c
    r = fresh.compare(fresh.Case(data, (27, 19), (0,) * 4, data, {}), c)
    assert r["standard_button_masters"] == [384, 16000]
    assert r["button_vs_scan_lut_differences"] == 0
    assert r["scan_auto_off"]["shadow"] == c["Shadow"]
    assert "open_saved" not in r
    assert all(v["same_final_limits"] for v in r["provisional_proxies"])
    with pytest.raises(ValueError):
        fresh.scan_record(data, c, 1)
    with pytest.raises(ValueError):
        fresh.scan_record(data, dict(c, FilmType=0), True)
    flat = data[:, 6:16]
    assert fresh.scan_record(flat, c, False) == c
    with pytest.raises(ValueError, match="span"):
        fresh.scan_record(flat, c, True)


def test_history_middle_and_explicit(monkeypatch):
    c, data = fixture()
    records = [
        dict(
            ImageDescription=dict.fromkeys(fresh.AXES, 0) | {"Resolution": 300},
            ImageCorrection=dict(c, Gray=[128, 94, i, 90]),
        )
        for i in (87, 89, 91)
    ]
    scan = SimpleNamespace(
        width=216,
        height=152,
        current_ix=1,
        all_settings=records,
        pixels_u14=data.repeat(8, 0).repeat(8, 1),
    )
    monkeypatch.setattr(fresh, "read_scanner_fff", lambda *a, **kw: scan)
    monkeypatch.setattr(fresh, "input_plane", lambda s: (data, 12))
    path = Path("existing.fff")
    a = fresh.read_case(path)
    result = fresh.compare(a, c)
    assert result["record"] == 1
    assert result["open_saved"]["gray"] == [128, 94, 89, 90]
    assert result["open_saved"]["shadow"] == c["Shadow"]
    assert result["auto_after_open"]["shadow"] == [384, 385, 3874, 7563]
    assert result["scan_auto_on"]["gray"] == c["Gray"]
    assert fresh.read_case(path, 0).saved["Gray"][2] == 87
    for invalid in (-1, 3, 0.5):
        with pytest.raises(ValueError, match="index"):
            fresh.read_case(path, invalid)


def test_estimate_meter_and_no_overwrite(tmp_path):
    tifffile = pytest.importorskip("tifffile")
    c, data = fixture()
    path = tmp_path / "est.tif"
    d = dict(
        geometry=dict(meter_xywh=[21, 14, 100, 68], output_xywh=[17, 10, 108, 76]),
        range=[0, 16383],
        orientation="aligned, before display rotation",
        power=2,
    )
    tifffile.imwrite(
        path,
        data.repeat(4, axis=0).repeat(4, axis=1),
        metadata=None,
        photometric="rgb",
        description=json.dumps(d),
    )
    a = fresh.read_case(path)
    np.testing.assert_array_equal(a.preview, data)
    assert a.rect() == (1, 1, 25, 17)
    with pytest.raises(ValueError):
        fresh.read_case(path, 0)
    out = tmp_path / "preview.png"
    fresh.compare(a, c, out=out)
    first = out.read_bytes()
    assert first.startswith(b"\x89PNG")
    with pytest.raises(ValueError, match="already exists"):
        fresh.compare(a, c, out=out)
    assert out.read_bytes() == first
    plain = tmp_path / "plain.tif"
    tifffile.imwrite(plain, data, photometric="rgb")
    with pytest.raises(ValueError):
        fresh.read_case(plain)


def test_original_gate_and_resolution():
    if not os.environ.get("FLEXCOLOR_RE"):
        pytest.skip("requires local FlexColor calculation and preset")
    pytest.importorskip("pefile")
    pytest.importorskip("unicorn")
    from research.native_auto import NativeAuto

    d = Path(os.environ["FLEXCOLOR_RE"])
    native = NativeAuto(d / "FlexColor.dll")
    c = fresh.factory(d / "Negative_RGB_standard.xml")
    rng = np.random.default_rng(101)
    data = rng.integers(500, 12600, (90, 120, 3), dtype=np.uint16)
    case = fresh.Case(data, (120, 90), (8, 4, 102, 70), data, {})
    runs = verify_case(native, case, c)
    assert runs[0]["meter_xywh"] is None
    assert runs[1]["meter_xywh"] == (8, 4, 94, 66)
    scaled = native.scan3f(data, c, True, crop=(4, 2, 51, 35), resolution=(600, 300))
    assert scaled == runs[1]
    assert verify_case(
        native, case, dict(c, RemoveCastHighlight=False, RemoveCastShadow=False)
    )


def test_auto_crop_border_ruler_and_reference(tmp_path):
    from research.scan_crop import auto_trim, crop_from_trims
    from PIL import Image

    c, _ = fixture()
    pixels = np.random.default_rng(5500).integers(
        2500, 11500, (60, 90, 3), dtype=np.uint16
    )
    pixels[:6] = pixels[-12:] = pixels[:, :5] = pixels[:, -9:] = [10640, 7131, 5184]
    assert auto_trim(pixels, 254) == (4, 5, 8, 11)
    assert auto_trim(pixels, 254, (6910, 3103, 1640)) == (4, 5, 8, 11)
    assert auto_trim(pixels, 254, (8000, 7000, 1000)) == (0, 0, 0, 0)
    for scale in (0, True, 65536):
        with pytest.raises(ValueError):
            auto_trim(pixels, scale)
    with pytest.raises(ValueError):
        crop_from_trims(pixels.shape, (50, 0, 50, 0), (90, 60))
    full = pixels.repeat(4, axis=0).repeat(4, axis=1)
    case = fresh.Case(
        pixels,
        (360, 240),
        (0, 0, 0, 0),
        pixels,
        dict(full_wh=[360, 240], resolution=300),
        full=full,
    )
    out = tmp_path / "full.tif"
    data = fresh.compare(case, c, scan_crop=True, full_size=True, rotate=90, out=out)
    assert data["output"]["meter"] == "scan_auto_crop"
    assert data["scan_auto_crop"]["trims_ltrb"] == (4, 5, 8, 11)
    assert data["meter_xywh"] == (0, 0, 90, 60)
    with Image.open(out) as im:
        assert im.size == (240, 360)
    with pytest.raises(ValueError):
        fresh.compare(case, c, full_size=True)


def test_bounds_preserve_physical_rounding():
    from research.scan_crop import crop_from_trims

    shape = (387, 593, 3)
    frame = (2.54 * 4746 / 300, 2.54 * 3101 / 300)
    rect = crop_from_trims(shape, (0, 0, 7, 0), frame)
    assert fresh.bounds(shape, fresh.frame_cm(4746, 3101, 300), rect) == (
        0,
        0,
        585,
        386,
    )
