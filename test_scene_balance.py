"""Controls for automatic print balance and the separate roll reference."""
import json

import numpy as np
from PIL import Image
import pytest

from research import rgb_preview as preview, scene_balance


def sample():
    y, x = np.mgrid[0:1:160j, 0:1:240j]
    d = np.stack([x**3, x**3+.04*y, x**3+.06*y], axis=2)
    return np.exp2(-d*3) * [.35, .42, .29]


def test_missing_base_lights_cancel_and_neutral_ramp_is_monotone():
    # No pixel is unexposed film. Scaling all three lights independently
    # must disappear even when it is also impossible to identify the mask.
    image = sample()
    out, report = scene_balance.balance(image, render=True)
    scaled, other = scene_balance.balance(image*[1.63, .25, .81], render=True)
    assert np.abs(scaled.astype(int)-out).max() <= 1
    np.testing.assert_allclose(other["span_stops"], report["span_stops"], atol=1e-6)
    assert 60 < report["median_y_preview"] < 100
    assert report["neutral_candidate_cells"] > 0 and not report["scanner_auto_applied"]
    mono = image[..., :1]*[.73, 1., 1.3]
    rgb, _ = scene_balance.balance(mono, render=True)
    assert np.ptp(rgb, axis=-1).max() <= 1
    assert (np.diff(rgb.astype(int), axis=1) >= 0).all()


def test_crop_excludes_all_borders_and_saturated_pixels():
    image = sample()
    mask = np.zeros(image.shape[:2], bool)
    mask[30:54, 45:100] = True
    box = (20, 15, 170, 110)
    a, report = preview.picture_preview(image, saturated=mask, crop=box, render=True)
    other = np.full_like(image, 1.)
    other[15:125, 20:190] = image[15:125, 20:190]
    other[mask] = .0001
    b, check = preview.picture_preview(other, saturated=mask, crop=box, render=True)
    assert report == check and report["discarded_cells"] == mask.sum()
    valid = ~mask[15:125, 20:190]
    np.testing.assert_array_equal(a[valid], b[valid])
    assert report["geometry"]["output_xywh"] == list(box)


def test_blank_cast_noise_and_clipping():
    image = sample()
    with pytest.raises(ValueError, match="blank"):
        scene_balance.balance(np.ones_like(image)+np.random.default_rng(10).normal(0, .01, image.shape))
    with pytest.raises(ValueError, match="unclipped"):
        scene_balance.balance(image, np.ones(image.shape[:2], bool))
    with pytest.raises(ValueError, match="mask"):
        scene_balance.balance(image, np.ones(image.shape, bool))
    with pytest.raises(ValueError, match="finite"):
        scene_balance.balance(image * np.nan)
    with pytest.raises(ValueError, match="48"):
        scene_balance.balance(image[:30])
    offset, count = scene_balance._midtone(np.tile([.81, .21, .12], (500, 1)))
    assert not count and not offset.any()


def test_unsupported_framing_avoids_holder():
    image = sample()
    image[:24] = image[-24:] = .001
    pixels, report = preview.picture_preview(image)
    assert pixels is None and report["geometry"]["meter_xywh"] == [40, 26, 160, 108]
    assert max(report["span_stops"]) < 2.


def test_separate_roll_override_does_not_estimate_from_target(monkeypatch):
    from research import film_meter

    def fail(*_):
        raise AssertionError("target meter was called")

    monkeypatch.setattr(film_meter, "meter", fail)
    rgb = np.array([.4, .45, .3])
    params = dict(stock="ultramax", film_meter=True, roll=(rgb, dict(evidence="roll")), return_codes=True)
    out, report = preview.preview(sample(), **params)
    assert out.dtype == np.uint16 and out.max() <= 16383
    area = report["geometry"]
    assert area["base_rgb"] == rgb.tolist() and area["film_meter"]["active"]
    with pytest.raises(ValueError, match="roll"):
        preview.preview(sample(), base_rect=(2, 3, 5, 6), **params)


def test_dry_run_render_no_overwrite_and_conflicts(monkeypatch, tmp_path, capsys):
    image = sample()
    mask = np.zeros(image.shape[:2], bool)
    monkeypatch.setattr(preview, "capture", lambda _: (image, dict(camera="test"), mask))
    args = ["a", "b", "c", "--auto-balance", "--rotate", "90"]
    dst = tmp_path/"preview.png"
    preview.main(args)
    info = json.loads(capsys.readouterr().out)
    assert not info["saved"] and not info["exact"]
    preview.main([*args, "-o", str(dst)])
    assert json.loads(capsys.readouterr().out)["saved"]
    with Image.open(dst) as result:
        assert result.size == image.shape[:2]
        result.verify()
    saved = dst.read_bytes()
    for extra in (["-o", str(dst)], ["--codes-out", "x.tif"], ["--film", "ultramax"],
                  ["--film-meter"], ["--scanner-auto"], ["--tone-profile", "x"], ["--lift"]):
        with pytest.raises(SystemExit):
            preview.main([*args, *extra])
    assert saved == dst.read_bytes()


def test_custom_print_keeps_measured_levels_and_gray_and_serializes(tmp_path):
    import plistlib

    from flexcolor.selected_graph import selected_curve_graph

    path = tmp_path/"negative.xml"
    setup = dict(preview._tone_setup(None, False), Gray=[128, 94, 92, 90], AutoShadow=0,
                 AutoHighlight=0, RemoveCastShadow=True, RemoveCastHighlight=True)
    path.write_bytes(plistlib.dumps({"ImageSetting": {"ImageCorrection": setup}}))
    options = dict(stock="ultramax", levels="scanner", tone_profile=path,
                   crop=(10, 10, 207, 125), kodak=True)
    image = sample()
    codes, _ = preview.preview(image, **options, return_codes=True)
    _, plain = preview.preview(image, **options)
    pixels, fitted = preview.preview(image, **options, fit_print=True, render=True)
    assert fitted["endpoints"] == plain["endpoints"]
    assert fitted["print_fit"]["preset_median_y"] == plain["median_y_preview"]
    assert fitted["median_y_preview"] > plain["median_y_preview"]
    fields = json.loads(json.dumps(fitted["print_fit"]["fields"], allow_nan=False))
    assert fields["Gray"] == setup["Gray"]
    for curve in fields["Gradations"]:
        assert np.all(np.diff([p["Y"] for p in curve["Points"]]) >= 0)
    tables = selected_curve_graph(fields)
    np.testing.assert_array_equal(tables[np.arange(3), codes] >> 6, pixels)
    with pytest.raises(ValueError, match="print fitting"):
        preview.preview(image, **options, fit_print=True, return_codes=True)
