"""Tests for the separate, unpaired three-light preview."""
import json
import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from research import fit_rgb_groups as groups, rgb_capture, rgb_film, rgb_preview as preview

HERE = Path(rgb_film.__file__).parent
PROFILES = json.loads((HERE/"rgb_film.json").read_text())


def synthetic():
    ramp = np.linspace(.045, .74, 320, dtype=np.float32)
    return np.broadcast_to(ramp[None, :, None], (128, 320, 3)).copy()


def test_weights_and_guard():
    m = np.array([[1., .1, .04], [.17, 1., .46], [.02, .25, 1.]])
    exposure = m*np.array([.3, .4, .5])
    observed = np.broadcast_to(exposure, (20, 3, 3))
    np.testing.assert_allclose((groups.weights(m)*exposure).sum(axis=0), [.3, .4, .5])
    with pytest.raises(ValueError):
        groups.weights(np.zeros((3, 3)))
    model = dict(matrix=m.tolist(), fit_n=5)
    report = dict(usable_tiles=20, center_tiles=30, channels_by_light=m.tolist())
    result = rgb_capture.check_response(report, observed, model)
    assert not result["weak_channels_disagree"]
    assert result["projection_vs_dominant_median_abs_pct"] == [0]*3
    with pytest.raises(ValueError, match="less than half"):
        rgb_capture.check_response(dict(report, usable_tiles=14), observed, model)
    m[0, 1] += .06
    with pytest.raises(ValueError, match="outside camera"):
        rgb_capture.check_response(dict(report, channels_by_light=m.tolist()), observed, model)


def test_registration_saturation_and_poor_match(monkeypatch):
    rng = np.random.default_rng(38)
    ref = rng.random((120, 160), dtype=np.float32)
    flags = {c: np.zeros_like(ref, dtype=bool) for c in "RGB"}
    flags["G"][25, 36] = True
    data, info, mask = rgb_capture.register(dict.fromkeys("RGB", ref), flags)
    assert mask.shape == data.shape[:2] and mask.sum() >= 9
    assert min(info["confidence"].values()) > .8
    with pytest.raises(ValueError, match="clipped"):
        preview.geometry(data, base_rect=[15, 15, 30, 30], saturated=mask)
    monkeypatch.setattr(rgb_capture, "_estimate_shift", lambda *_: ((1., 2.), .1))
    with pytest.raises(ValueError, match="registration"):
        rgb_capture.register(dict.fromkeys("RGB", ref), flags)


@pytest.mark.parametrize("stock", ["pro-image", "ultramax"])
def test_station_and_ambiguity(stock):
    model = PROFILES["stocks"][stock]
    fit = rgb_film.station(model)
    for relative, target in [(np.ones(3), fit.target_base), (fit.camera_mid_ratio, fit.target_mid)]:
        signals, limited = fit.project(relative)
        np.testing.assert_allclose(signals, target, atol=1e-7)
        assert not limited
    ambiguity = model["ambiguity"]
    assert ambiguity["max_relative_camera_difference"] < 1e-10
    assert max(ambiguity["scanner_signal_change_pct_of_mid"]) > 10
    for light in (rgb_film.bands(), rgb_film.curve_bands()):
        assert np.all(light >= 0)
        np.testing.assert_allclose(light.sum(axis=1), np.ones(3))


def test_rebuild_when_available():
    names = ["FC_PRO_IMAGE_SHEET", "FC_UNPAIRED_SETTINGS", "FC_SONY_TABLE"]
    if not all(os.environ.get(k) for k in names):
        pytest.skip("needs local stock data and the Sony sensor proxy")
    report = rgb_film.build(*(os.environ[k] for k in names))
    for stock, item in report["stocks"].items():
        saved = PROFILES["stocks"][stock]
        np.testing.assert_allclose(item["coefficients"], saved["coefficients"], atol=1e-7)
        assert item["synthetic_1000_each"] == saved["synthetic_1000_each"]
    assert report["sony_proxy"] == PROFILES["sony_proxy"]


def test_holder_and_base_geometry():
    image = np.full((400, 600, 3), .16, dtype=float)
    image[25:39] = image[-39:-25] = image[:, 35:54] = image[:, -54:-35] = .6
    base, info = preview.geometry(image)
    np.testing.assert_allclose(base, .6)
    assert info["edge_matches"] == 4
    assert info["output_xywh"] == (58, 43, 484, 314)
    image[-39:] = 0
    assert preview.geometry(image)[1]["edge_matches"] == 3
    image[:] = .25
    image[-7:] = .001
    base, info = preview.geometry(image)
    assert info["edge_matches"] == 0 and info["output_xywh"][3] < 393
    with pytest.raises(ValueError, match="too few unclipped"):
        preview.geometry(image, saturated=np.ones((400, 600), bool))
    with pytest.raises(ValueError, match="inside"):
        preview.geometry(image, crop=(-10, 0, 100, 400))


def test_dark_lift_and_anchor():
    stack = synthetic()
    stack[:, :250] = .68
    base, report = preview.preview(stack, stock="pro-image", render=True)
    lifted, changed = preview.preview(stack, stock="pro-image", render=True, lift=True)
    assert changed["endpoints"] == report["endpoints"]
    assert changed["gray_input"] == report["gray_input"]
    assert changed["median_y_preview"] > report["median_y_preview"]
    assert np.mean(lifted) > np.mean(base)
    assert 2. < changed["display_gamma"] <= 3.5
    a = preview.Encoding(2.)
    b = preview.Encoding(2.2)
    signal = np.array(a.params["base_signal"])
    for model in (a, b):
        encoded = model.evaluate(signal)[0]
        np.testing.assert_allclose(encoded*16383, a.params["base_rgb14"])
        assert np.all(model.evaluate(np.ones(3))[0] > 1)
    assert np.all(a.evaluate(signal/4)[0] < b.evaluate(signal/4)[0])


def test_dry_run_retry_and_existing_output(tmp_path, monkeypatch, capsys):
    data = synthetic()
    mask = np.zeros(data.shape[:2], bool)
    mask[32, 64] = True
    monkeypatch.setattr(preview, "capture", lambda paths: (data, {}, mask))
    args = ["a", "b", "c", "--film", "ultramax", "--crop", "30", "20", "240", "100"]
    preview.main(args)
    report = json.loads(capsys.readouterr().out)
    assert not report["exact"] and not report["saved"] and not any(tmp_path.iterdir())
    output = tmp_path/"preview.png"
    render = args + ["--out", str(output), "--rotate", "90"]
    with pytest.raises(SystemExit):
        preview.main(render + ["--base-rect", "63", "31", "4", "4"])
    assert not output.exists()
    preview.main(render)
    assert json.loads(capsys.readouterr().out)["saved"]
    with Image.open(output) as im:
        assert im.size == (100, 240)
        im.verify()
    before = output.read_bytes()
    with pytest.raises(SystemExit):
        preview.main(render)
    assert output.read_bytes() == before


def test_mixed_and_repeated_input(tmp_path, monkeypatch):
    paths = [tmp_path / s for s in "abc"]
    for path in paths:
        path.touch()
    monkeypatch.setattr(rgb_capture, "_raw_camera_model", lambda p: groups.SONY if p.name=="a" else groups.FUJI)
    with pytest.raises(ValueError, match="one Sony"):
        rgb_capture.capture(paths)
    with pytest.raises(ValueError, match="different RAW"):
        rgb_capture.capture([paths[0]]*3)


def test_negative_tone_uses_measured_levels(tmp_path):
    import plistlib

    stack = synthetic()
    before, old = preview.preview(stack, stock="pro-image", render=True)
    path = tmp_path/"negative.xml"

    def save(**kw):
        settings = dict(preview._tone_setup(None, False), **kw)
        path.write_bytes(plistlib.dumps({"ImageSetting": {"ImageCorrection": settings}}))

    # Bogus fixed endpoints would break this render if they were imported.
    save(Gray=[128, *old["gray_input"]], Shadow=[9000]*4, Highlight=[1]*4)
    plain, _ = preview.preview(stack, stock="pro-image", tone_profile=path, render=True)
    np.testing.assert_array_equal(before, plain)
    save(Gray=[128, 94, 92, 90], Gamma=2.2)
    pixels, info = preview.preview(stack, stock="pro-image", tone_profile=path, render=True)
    assert info["endpoints"] == old["endpoints"]
    assert info["gray_input"] == [94, 92, 90] and info["gray_output"] == 92
    assert info["display_gamma"] == 2.2 and info["tone_file"] == path.name
    assert not info["stored_levels_used"] and not np.array_equal(before, pixels)
    for option in (dict(lift=True), dict(balance="stock")):
        with pytest.raises(ValueError, match="tone-profile"):
            preview.preview(stack, stock="pro-image", tone_profile=path, **option)
    save(Gray=[128, *old["gray_input"]], EnhancedShadow=True)
    _, enhanced = preview.preview(stack, stock="pro-image", tone_profile=path)
    assert enhanced["enhanced_shadow"] and enhanced["endpoints"] != old["endpoints"]
    save(FilmType=0)
    with pytest.raises(ValueError, match="FilmType"):
        preview.preview(stack, stock="pro-image", tone_profile=path)


def test_setup_conflicts_before_opening_files(capsys):
    for extra in (["--lift"], ["--balance", "scene"], ["--balance", "stock"]):
        with pytest.raises(SystemExit):
            preview.main(["a", "b", "c", "--film", "ultramax", "--tone-profile", "x", *extra])
        assert "--tone-profile" in capsys.readouterr().err
