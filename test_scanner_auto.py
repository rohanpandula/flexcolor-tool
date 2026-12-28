"""Functional tests of the fresh-Auto prediction. No settings are written."""

import json
import os
from pathlib import Path
import plistlib
from types import SimpleNamespace

import numpy as np
import pytest

from flexcolor.auto_negative import _tone_setup
from research import scanner_auto as scanner
from research import rgb_preview

HERE = Path(scanner.__file__).parent


def setup(**overrides):
    c = dict(
        _tone_setup(None, False),
        AutoShadow=0,
        AutoHighlight=0,
        EnhancedShadow=False,
        RemoveCastShadow=True,
        RemoveCastHighlight=True,
        ApplyHistogram=True,
        Shadow=[0] * 4,
        Highlight=[16383] * 4,
    )
    return dict(c, **overrides)


def field():
    a = np.full((19, 27, 3), 4000, dtype=np.uint16)
    a[:, :5] = [11900, 8200, 6200]
    a[:, -5:] = [2200, 1800, 1120]
    return a


def test_origin_extent_and_unit_scales():
    dims = scanner.frame_cm(3356, 5035, 300)
    assert dims == (28.414133071899414, 42.62966537475586)
    assert scanner.bounds((629, 419), dims, (0, 0, *dims)) == (0, 0, 418, 628)
    assert scanner.bounds((629, 419), dims, [0] * 4) == (0, 0, 419, 629)
    assert scanner.bounds((629, 419), dims, [10, 2, 10, 6]) == (0, 0, 419, 629)
    assert scanner.bounds((100, 100), (100, 100), (1.9, 2.9, 9.2, 10.2)) == (1, 2, 7, 7)
    for crop in ((0, 0, 1, 1), (-1, 0, 5, 9), (5, 5, 3, 10), (0, 0, np.nan, 5)):
        with pytest.raises(ValueError):
            scanner.bounds((100, 100), (100, 100), crop)


def test_require_scanner_preview():
    def fake(device=0, tag=False):
        return SimpleNamespace(
            acquisition={"raw": bytes([3, 0, 0, device, 0, 5]) + bytes(43)},
            preview_rgb16=field() << 2,
            _ifds=[{296: (3, 1, b"\x00\x01\x00\x00")}, {}, {340: 0} if tag else {}],
        )

    a, model = scanner.input_plane(fake())
    assert model == 5
    np.testing.assert_array_equal(a, field())
    for bad in [fake(1), fake(tag=True)]:
        with pytest.raises(ValueError):
            scanner.input_plane(bad)


def test_binned_masters_and_unrounded_channels():
    a = field()
    before = setup(Gray=[128, 94, 92, 90])
    r = scanner.decide(a, before)
    assert r["shadow"] == [384, 385, 3874, 7563]
    assert r["highlight"] == [16000, 14958, 15417, 16003]
    assert r["gray_target"] == 92
    assert before["Shadow"] == [0] * 4
    # Old master low bits survive when the channel extreme is in its bin.
    other = setup(
        Shadow=[391, 50, 100, 150],
        Highlight=[16055, 15500, 15600, 15700],
        Gray=[14, 133, 143, 124],
    )
    a[:, 5:-5] = [6900, 3200, 1600]
    q = scanner.decide(a, other)
    assert q["shadow"] == [391, 385, 3874, 7563]
    assert q["highlight"] == [16055, 14958, 15417, 16003]
    assert q["gray_target"] == 133 and q["display"] == r["display"]
    assert scanner.decide(a[:, :-5], other)["highlight"] != q["highlight"]


@pytest.mark.slow
def test_controlled_native():
    if not os.environ.get("FLEXCOLOR_RE"):
        pytest.skip("needs the local Windows image and setup files")
    pytest.importorskip("unicorn")
    pytest.importorskip("pefile")
    from research.verify_auto import NativeAuto, challenge

    d = Path(os.environ["FLEXCOLOR_RE"])
    a = NativeAuto(d / "FlexColor.dll")
    r = challenge(a, d)
    assert r["comparisons"] == 270 and r["unique_gray_inputs"] == 86
    assert r["unique_six_endpoints"] == 1
    assert r["additional_control_trials"] == {"spatial": 128, "histogram": 128}
    c = setup(Gray=[128, 95, 92, 90], Gamma=2.3)
    q = a.measure(field(), c, crop=(0.1, 1.8, 26.8, 18.6), frame=(27, 19))
    assert q["meter_xywh"] == (0, 1, 26, 16)
    assert q["points"] == [(95, 92), (92, 92), (90, 92)]


def test_rgb_scanner_mode_keeps_tone_and_reads_controls(tmp_path):
    f = tmp_path / "negative.xml"
    c = setup(
        Gray=[128, 94, 92, 90],
        AutoShadow=-2,
        AutoHighlight=2,
        RemoveCastShadow=False,
        Gamma=2.1,
    )
    f.write_bytes(plistlib.dumps({"ImageSetting": {"ImageCorrection": c}}))
    a = np.linspace(0.04, 0.72, 360, dtype=np.float32)
    stack = np.broadcast_to(a[None, :, None], (144, 360, 3))
    _, r = rgb_preview.preview(
        stack, stock="pro-image", levels="scanner", tone_profile=f
    )
    report = r["scanner_auto"]
    assert (
        r["gray_input"] == [94, 92, 90]
        and r["gray_output"] == 92
        and r["display_gamma"] == 2.1
    )
    assert (
        report["controls"]["auto_shadow"] == -2
        and report["controls"]["auto_highlight"] == 2
    )
    assert not report["controls"]["remove_cast_shadow"] and report["reduction"] == 4
    # Cast sharing precedes the percentage adjustment. Unequal highlight
    # endpoints make three different spans even with shared shadows.
    assert len(set(r["endpoints"]["shadow"])) == 3
    c["AutoShadow"] = 0
    f.write_bytes(plistlib.dumps({"ImageSetting": {"ImageCorrection": c}}))
    _, common = rgb_preview.preview(
        stack, stock="pro-image", levels="scanner", tone_profile=f
    )
    assert len(set(common["endpoints"]["shadow"])) == 1
    with pytest.raises(ValueError, match="tone profile"):
        rgb_preview.preview(stack, stock="ultramax", levels="scanner")
    with pytest.raises(ValueError, match="preview-factor"):
        rgb_preview.preview(stack, stock="ultramax", preview_factor=4)


def test_real_scans_and_retry(tmp_path, capsys):
    names = ["FC_PUBLIC_SAMPLES", "FC_SUPERIA_SAMPLE"]
    if not all(os.environ.get(n) for n in names):
        pytest.skip("needs scanner 3Fs")
    f = Path(os.environ[names[0]]) / "color_negative.fff"
    scanner.main([str(f)])
    r = json.loads(capsys.readouterr().out)
    assert not r["saved"] and not r["exact_export"]
    assert r["display"] == [3, 35, 65, 224, 240, 243] and r["gray_target"] == 133
    path = tmp_path / "auto.tif"
    args = [os.environ[names[1]], "--out", str(path)]
    with pytest.raises(SystemExit):
        scanner.main(args + ["--record", "5"])
    assert not path.exists()
    scanner.main(args)
    assert json.loads(capsys.readouterr().out)["saved"]
    original = path.read_bytes()
    with pytest.raises(SystemExit):
        scanner.main(args)
    assert path.read_bytes() == original


def test_negative_transfer_exhaustive():
    pytest.importorskip("pefile")
    from flexcolor.inversion import _c519_outer_negative_lut
    from research.native_auto import reference_table

    for flag, scale in [(False, 16383), (True, 17700)]:
        np.testing.assert_array_equal(
            _c519_outer_negative_lut(enhanced_shadow=flag), reference_table(scale)
        )
