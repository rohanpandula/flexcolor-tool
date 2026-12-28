"""Tests for optional display output and the independent 3F preview check."""

import ctypes.util
from copy import deepcopy
import json
import os
from pathlib import Path

import numpy as np
import pytest

from research import display_check, display_rgb, fresh_open
from flexcolor.selected_graph import selected_curve_graph
from flexcolor.inversion import apply_c519_post_lut_color_controls


def archive():
    if (
        not os.getenv("FLEXCOLOR_RE")
        or not display_rgb.SRGB_PROFILE.is_file()
        or not ctypes.util.find_library("lcms2")
    ):
        pytest.skip("uses the local Flextight and macOS sRGB profiles and Little CMS 2")
    return Path(os.environ["FLEXCOLOR_RE"])


def test_reject_unidentified_primaries(tmp_path):
    (tmp_path / "Flextight_Input.icc").write_bytes(b"different input")
    with pytest.raises(ValueError, match="unexpected color profile"):
        with display_rgb.display_transform(tmp_path):
            pytest.fail("profile hash was ignored")


def test_bad_code_arrays():
    a = np.zeros((2, 3, 3), np.uint16)
    display_rgb.check_rgb14(a)
    for bad in [a[0], a[:0], a.astype("u1"), a[..., :2], a + 16384, None]:
        with pytest.raises(ValueError, match="RGB14"):
            display_rgb.check_rgb14(bad)


def test_score_no_wrap_on_errors():
    x = np.array([[[0, 127, 255]]], dtype="u1")
    y = np.array([[[255, 127, 0]]], dtype="u1")
    result = display_check.score(x, y)
    assert result["exact"] == 1
    assert result["maximum"] == 255
    assert result["bias_rgb"] == [-255, 0, 255]
    assert result["rmse"] == round(float(np.sqrt((2 * 255**2) / 3)), 6)
    with pytest.raises(ValueError):
        display_check.score(x, y[0])


def test_unchanged_tone_and_preset():
    folder = archive()
    c = fresh_open.factory(folder / "Negative_RGB_standard.xml")
    initial = deepcopy(c)
    # Cross two 96-row chunks, edge codes, and a non-contiguous view.
    pixels = np.random.default_rng(452).integers(0, 16384, (215, 109, 3), dtype="u2")
    pixels[0, 0] = [0, 16383, 4095]
    pixels = pixels[:, ::-1]
    before = pixels.copy()
    with display_rgb.display_transform(folder) as display:
        got = display.standard(pixels, c)
        tone = selected_curve_graph(c)[np.arange(3), pixels]
        single = display.convert(
            apply_c519_post_lut_color_controls(tone, saturation=15)
        )
        np.testing.assert_array_equal(got, single)
        for edits in (
            dict(Gray=[128] * 4),
            dict(Saturation=0),
            dict(Convert=False),
            dict(Gamma=2.2),
        ):
            with pytest.raises(ValueError, match="original standard"):
                display.standard(pixels, dict(c, **edits))
    assert c == initial
    np.testing.assert_array_equal(before, pixels)
    with pytest.raises(ValueError, match="closed"):
        display.convert(pixels)


def test_tagged_output_roundtrip_interrupt_and_retry(tmp_path, monkeypatch):
    image = pytest.importorskip("PIL.Image")
    tifffile = pytest.importorskip("tifffile")
    folder = archive()
    a = np.random.default_rng(102).integers(0, 65536, (120, 72, 3), dtype=np.uint16)
    img = np.rot90(a)
    png = tmp_path / "test.png"
    tif = tmp_path / "test.tif"
    with display_rgb.display_transform(folder) as display:

        def interrupt(*args, **kwargs):
            raise OSError("interrupted")

        with monkeypatch.context() as m:
            m.setattr(tifffile, "imwrite", interrupt)
            with pytest.raises(OSError, match="interrupted"):
                display.save_new(tif, img)
        assert not list(tmp_path.iterdir())
        display.save_new(tif, img)
        display.save_new(png, img)
        for path in (tif, png):
            with pytest.raises(ValueError, match="already exists"):
                display.save_new(path, a)
        assert set(tmp_path.iterdir()) == {tif, png}
        with tifffile.TiffFile(tif) as f:
            assert f.pages[0].tags[34675].value == display.profile
            np.testing.assert_array_equal(f.asarray(), img)
        with image.open(png) as f:
            assert f.info["icc_profile"] == display.profile
            np.testing.assert_array_equal(np.asarray(f), img >> 8)


def test_cli_same_meter_and_rotation(tmp_path, capsys):
    image = pytest.importorskip("PIL.Image")
    tifffile = pytest.importorskip("tifffile")
    folder = archive()
    c = folder / "Negative_RGB_standard.xml"
    data = np.full((84, 108, 3), 4500, dtype=np.uint16)
    data[:, :24] = [11900, 8200, 6200]
    data[:, -24:] = [2200, 1800, 1120]
    data[-16:, 30:62] = [8191, 4095, 1600]
    d = dict(
        geometry=dict(meter_xywh=[1, 2, 108, 84], output_xywh=[1, 2, 108, 84]),
        range=[0, 16383],
        orientation="aligned, before display rotation",
        power=2,
    )
    path = tmp_path / "case.tif"
    tifffile.imwrite(
        path, data, metadata=None, photometric="rgb", description=json.dumps(d)
    )
    args = [str(path), "--profile", str(c)]
    fresh_open.main(args)
    old = json.loads(capsys.readouterr().out)
    fresh_open.main([*args, "--srgb"])
    new = json.loads(capsys.readouterr().out)
    assert old.pop("tone_only") is True
    assert new.pop("tone_only") is False
    details = new.pop("srgb")
    assert details["meter"] == "scan_auto_on"
    stages = details["stages"]
    assert stages["after_profile"]["median_y"] == details["median_y"]
    assert stages["after_standard_tone"]["median_y"] == old["scan_auto_on"]["median_y"]
    assert stages["sample_pixels"] == data.size // 3
    assert old == new
    assert list(tmp_path.iterdir()) == [path]
    dest = tmp_path / "rotated.png"
    fresh_open.main(
        [*args, "--srgb", "--full-size", "--rotate", "90", "--out", str(dest)]
    )
    output = json.loads(capsys.readouterr().out)
    assert output["scan_auto_on"] == old["scan_auto_on"]
    case = fresh_open.read_case(path)
    setup = fresh_open.scan_record(case.meter(), fresh_open.factory(c), True)
    with display_rgb.display_transform(folder) as display, image.open(dest) as f:
        assert f.info["icc_profile"] == display.profile
        np.testing.assert_array_equal(
            np.asarray(f), np.rot90(display.standard(data, setup) >> 8, -1)
        )


def test_embedded_controls():
    folder = archive()
    if not all(os.getenv(v) for v in ["FC_PUBLIC_SAMPLES", "FC_SUPERIA_SAMPLE"]):
        pytest.skip("requires the local 848 samples and 949 variant")
    rows = display_check.verify(
        folder,
        Path(os.environ["FC_PUBLIC_SAMPLES"]),
        Path(os.environ["FC_SUPERIA_SAMPLE"]),
    )["cases"]
    exact = rows["949_variant"]["scores"]["saved_gray_color_usm"]
    assert exact["components"] == exact["exact"] == 487200
    negative = rows["color_negative.fff"]["scores"]
    assert negative["saved_gray_tone"]["mae"] > 11
    assert negative["saved_gray_color_srgb"]["mae"] < 3
    assert negative["neutral_gray_color_srgb"]["mae"] < 0.2
    assert negative["neutral_gray_color_usm_srgb"]["mae"] > 1
    assert rows["black&white.fff"]["scores"]["saved_gray_color_srgb"]["mae"] < 0.3
    assert rows["color_positive.fff"]["scores"]["saved_gray_color"]["mae"] < 0.06


def test_stage_readings_normalization_and_inversion():
    from flexcolor.inversion import _c519_outer_negative_lut

    folder = archive()
    c = fresh_open.factory(folder / "Negative_RGB_standard.xml")
    # From darkest to clearest negative samples. Each channel uses its own endpoint.
    src = np.repeat(np.arange(16384, dtype=np.uint16).reshape(1, -1, 1), 3, axis=2)
    with display_rgb.display_transform(folder) as display:
        managed = (display.standard(src, c) >> 8).astype("u1")
        for edit in [
            dict(EnhancedShadow=True),
            dict(DotColor=[25] * 7 + [230] * 7),
            dict(ApplyHistogram=False),
            dict(Gradations=[]),
        ]:
            with pytest.raises(ValueError, match="original standard"):
                display.standard(src, dict(c, **edit))
    readout = display_rgb.transfer_stages(src, c, managed)
    with pytest.raises(ValueError, match="corresponding RGB8"):
        display_rgb.transfer_stages(src, c, managed[:, :1])
    # Derive the scalar normalization separately. Approximate within one output code.
    flipped = _c519_outer_negative_lut()[src].astype(float)
    lo = np.asarray(c["Shadow"][1:])
    hi = np.asarray(c["Highlight"][1:])
    expected = np.floor(np.clip((flipped - lo) / (hi - lo), 0, 1) * 16383 / 64)
    observed = readout["after_inversion_and_levels"]
    assert (
        abs(observed["median_y"] - np.median(expected @ [0.2126, 0.7152, 0.0722]))
        < 0.01
    )
    for i, code in ((0, 255), (-1, 0)):
        stage = display_rgb.transfer_stages(src[:, [i]], c, managed[:, [i]])
        assert stage["after_inversion_and_levels"]["median_y"] == code
