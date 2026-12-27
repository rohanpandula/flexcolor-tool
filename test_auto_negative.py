"""End-to-end automatic preview and preservation checks."""

import json
import os
from pathlib import Path
import plistlib

import numpy as np
from PIL import Image
import pytest
import tifffile

from flexcolor.cli import main
from flexcolor.inversion import c519_plain_rgb_luts
from flexcolor.scanner_direct import direct_rgb_luts


def _invoke(capsys, *args):
    main(["auto-negative", *map(str, args)])
    return json.loads(capsys.readouterr().out)


@pytest.fixture
def wedge(tmp_path):
    # The same neutral wedge photographed through an orange film mask.
    values = np.geomspace(1, .025, 80)
    image = np.broadcast_to(values[None, :, None] * [0.71, .4, .22], (25, 80, 3))
    path = tmp_path / "negative.tif"
    tifffile.imwrite(path, np.rint(image * 65535).astype(np.uint16), photometric="rgb")
    return path


def test_analysis_only_then_positive_without_touching_input(wedge, capsys):
    original = wedge.read_bytes()
    args = [wedge, "--input-space", "linear-rgb"]
    info = _invoke(capsys, *args)
    assert info["status"] == "analyzed" and info["output"] is None
    assert info["exact"] is False and "uncalibrated" in info["mapping"]
    np.testing.assert_allclose(info["estimated_clear_rgb"], [.71, .4, .22], atol=.0001)
    assert list(wedge.parent.iterdir()) == [wedge]
    out = wedge.with_name("positive.png")
    saved = _invoke(capsys, *args, "-o", out)
    assert saved == {**info, "status": "preview written", "output": str(out)}
    with Image.open(out) as image:
        assert image.mode == "RGB" and image.size == (80, 25)
        pixels = np.asarray(image)
        assert pixels[:, 0].max() == 0 and pixels[:, -1].min() == 255
        assert (np.diff(pixels.astype(int), axis=1) >= 0).all()
    assert original == wedge.read_bytes()


def test_measured_levels_feed_proven_plain_negative_graph(tmp_path, capsys):
    path, out = tmp_path / "scanner.tif", tmp_path / "preview.tiff"
    image = np.tile(np.array([16383] * 3 + [6800] * 4 + [0] * 3, np.uint16)[None, :, None],
                    (6, 1, 3))
    tifffile.imwrite(path, image, photometric="rgb")
    args = [path, "--input-space", "scanner-x5-rgb14", "--crop", 0, 0, 10, 6]
    info = _invoke(capsys, *args, "-o", out)
    assert info["shadow_rgb14"] == [0] * 3 and info["highlight_rgb14"] == [16383] * 3
    assert info["estimated_clear_rgb"] is None
    expected = (c519_plain_rgb_luts(2.0)[np.arange(3), image] >> 6).astype(np.uint8)
    np.testing.assert_array_equal(tifffile.imread(out), expected)
    # The same constructor with a different endpoint matches the pinned
    # modern direct table, independent of this CLI's measurement.
    from flexcolor.auto_negative import _tables, _tone_setup
    from flexcolor.auto_levels import Levels
    selected = _tables(_tone_setup(None, False), Levels((0,)*3, (15680,)*3))
    np.testing.assert_array_equal(selected, direct_rgb_luts())


def test_crop_excludes_frame_and_sets_output_geometry(wedge, capsys):
    args = [wedge, "--input-space", "linear-rgb", "--method", "histogram"]
    full = _invoke(capsys, *args)
    out = wedge.with_name("mono.tif")
    cropped = _invoke(capsys, *args, "--crop", 5, 1, 55, 17, "--monochrome", "-o", out)
    assert cropped["analysis_wh"] == [55, 17]
    assert cropped["estimated_clear_rgb"] != full["estimated_clear_rgb"]
    pixels = tifffile.imread(out)
    assert pixels.shape == (17, 55) and pixels.dtype == np.uint8
    assert int(pixels.max()) - int(pixels.min()) > 235


def test_tone_profile_fields_only(wedge, capsys):
    path = wedge.with_name("profile.xml")
    identity = {"Points": [{"X": 0, "Y": 0}, {"X": 255, "Y": 255}]}
    profile = {"FilmType": 1, "Gamma": 2.2, "Gray": [128, 125, 120, 122],
               "Gradations": [identity] * 7, "Shadow": [500] * 4, "Highlight": [11000] * 4}

    def check(suffix):
        path.write_bytes(plistlib.dumps({"ImageSetting": {"ImageCorrection": profile}}))
        out = wedge.with_name(suffix + ".png")
        info = _invoke(capsys, wedge, "--input-space", "linear-rgb",
                       "--tone-profile", path, "-o", out)
        assert info["gamma"] == 2.2 and info["gray_rgb"] == [125, 120, 122]
        return info["shadow_rgb14"], info["highlight_rgb14"], out.read_bytes()

    initial = check("first")
    profile.update(Shadow=[0]*4, Highlight=[16383]*4, AutoShadow=4, Saturation=15)
    assert check("second") == initial
    profile["FilmType"] = 0
    with pytest.raises(SystemExit, match="FilmType"):
        check("bad")


def test_failure_retry_and_no_clobber(wedge, monkeypatch, capsys):
    out = wedge.with_name("recovered.png")
    args = [wedge, "--input-space", "linear-rgb", "-o", out]
    original = wedge.read_bytes()

    def interrupted(_image, tmp, **_kwargs):
        tmp.write(b"partial")
        raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(Image.Image, "save", interrupted)
        with pytest.raises(SystemExit, match="interrupted"):
            _invoke(capsys, *args)
    assert list(wedge.parent.iterdir()) == [wedge]
    _invoke(capsys, *args)
    content = out.read_bytes()
    alias = wedge.with_name("alias.tiff")
    alias.symlink_to(wedge)
    for candidate in (wedge, alias, out):
        with pytest.raises(SystemExit, match="already exists"):
            _invoke(capsys, *args[:-1], candidate)
    assert wedge.read_bytes() == original and out.read_bytes() == content


@pytest.mark.parametrize("options", [
    ["--crop", -1, 0, 10, 10], ["--crop", 0, 0, 81, 23],
    ["--use-fff-preview"], ["--auto-shadow", 60, "--auto-highlight", 60],
])
def test_reject_invalid_requests_without_leaving_output(wedge, capsys, options):
    out = wedge.with_name("bad.png")
    with pytest.raises(SystemExit):
        _invoke(capsys, wedge, "--input-space", "linear-rgb", *options, "-o", out)
    assert not out.exists()


def test_real_preview_uses_reduced_levels_and_full_resolution_output(tmp_path, capsys):
    path = Path(os.environ.get("FC_PUBLIC_SAMPLES", "")) / "color_negative.fff"
    if not path.exists():
        pytest.skip("public color negative unavailable")
    info = _invoke(capsys, path, "--use-fff-preview")
    assert info["analysis_wh"] == [609, 614]
    assert info["shadow_rgb14"] == [251, 2299, 4161]
    assert info["highlight_rgb14"] == [14358, 15422, 15592]
    out = tmp_path / "detail.png"
    cropped = _invoke(capsys, path, "--crop", 750, 1300, 451, 500,
                      "--use-fff-preview", "-o", out)
    assert cropped["analysis_wh"] == [56, 62]
    with Image.open(out) as image:
        assert image.size == (451, 500)


@pytest.mark.parametrize("method", ["spatial", "histogram"])
def test_unknown_linear_color_mask_keeps_the_neutral_wedge_gray(wedge, capsys, method):
    out = wedge.with_name("gray-ramp.png")
    info = _invoke(capsys, wedge, "--input-space", "linear-rgb", "--method", method, "-o", out)
    assert info["shared_negative_transfer"] and info["gray_rgb"] == [128] * 3
    with Image.open(out) as image:
        assert int(np.ptp(np.asarray(image), axis=2).max()) <= 1


def test_camera_border_exclusion_affects_measurement_only(tmp_path, capsys):
    path = tmp_path / "frame.tiff"
    rng = np.random.default_rng(23)
    content = rng.integers(800, 31000, (216, 336, 3), dtype=np.uint16)
    image = np.zeros((240, 360, 3), dtype=np.uint16)
    image[5:-5, 5:-5] = [65000, 55555, 40000]
    image[12:-12, 12:-12] = content
    tifffile.imwrite(path, image, photometric="rgb")
    args = [path, "--input-space", "linear-rgb"]
    out = tmp_path / "complete.png"
    full = _invoke(capsys, *args, "--whole-frame")
    auto = _invoke(capsys, *args, "-o", out, "--rotate", 90)
    assert full["analysis_wh"] == [360, 240]
    assert auto["analysis_wh"][0] < 336 and auto["analysis_wh"][1] < 216
    assert max(auto["estimated_clear_rgb"]) < .5 < min(full["estimated_clear_rgb"])
    with Image.open(out) as result:
        assert result.size == (240, 360)
    chosen = _invoke(capsys, *args, "--crop", 3, 4, 350, 230, "--keep-midtones")
    assert chosen["meter_xywh_in_crop"] == [0, 0, 350, 230]
    assert not chosen["midtone_estimated"]
    assert chosen["gray_rgb"] == [128] * 3


def test_one_bright_side_does_not_trigger_camera_rim(tmp_path, capsys):
    path = tmp_path / "single-edge.tif"
    image = np.random.default_rng(6).integers(500, 28500, size=(160, 270, 3), dtype=np.uint16)
    image[:6] = [50000, 45000, 40000]
    tifffile.imwrite(path, image, photometric="rgb")
    info = _invoke(capsys, path, "--input-space", "linear-rgb")
    assert info["meter_xywh_in_crop"] == [0, 0, 270, 160]


def test_simulated_capture_and_diagnostics(capsys):
    path = Path(os.environ.get("FC_PUBLIC_SAMPLES", "")) / "color_negative.fff"
    if not path.exists():
        pytest.skip("public color negative unavailable")
    info = _invoke(capsys, path, "--use-fff-preview", "--method", "capture")
    assert info["exact"] is False
    assert info["capture_detector_estimate"]["votes"] == 8
    assert info["capture_detector_estimate"]["film_type"] == 1
    assert info["shadow_rgb14"] == [236, 2263, 4123]
    assert info["highlight_rgb14"] == [14351, 15512, 15704]


def test_unverified_capture_input_does_not_fall_back(wedge, capsys):
    with pytest.raises(SystemExit, match="requires scanner codes"):
        _invoke(capsys, wedge, "--input-space", "linear-rgb", "--method", "capture")


def test_all_negative_gray_sums_truncate_like_the_constructor():
    sums = np.arange(766)
    np.testing.assert_array_equal((sums / 3.).astype(np.float32).astype(int), sums // 3)


def test_non_neutral_gray_uses_rgb_mean_and_ignores_master():
    from flexcolor.auto_negative import _tone_setup
    from flexcolor.selected_graph import selected_curve_graph
    for bw in (False, True):
        setup = dict(_tone_setup(None, bw), Shadow=[0]*4, Highlight=[16383]*4,
                     Gray=[144, 128, 127, 128])
        computed = selected_curve_graph(setup)
        np.testing.assert_array_equal(computed, selected_curve_graph(setup, gray_output=(127,)*3))
        assert not np.array_equal(computed, selected_curve_graph(setup, gray_output=(128,)*3))


@pytest.mark.parametrize("source,label,votes", [
    ("color_negative.fff", "color negative", 8),
    ("color_positive.fff", "positive", 0),
    ("black&white.fff", "positive", 3),  # Known failure outside the two classes.
])
def test_detection_estimate_independent_of_saved_class(capsys, source, label, votes):
    path = Path(os.environ.get("FC_PUBLIC_SAMPLES", "")) / source
    if not path.exists():
        pytest.skip("public preview unavailable")
    main(["detect-film", str(path)])
    info = json.loads(capsys.readouterr().out)
    assert info["estimate"] == label and info["exact"] is False
    assert info["detector"]["votes"] == votes
    assert "Black-and-white" in info["limitations"]


def test_linear_camera_dng_preview_uses_raw_not_rgb_thumbnail(tmp_path, capsys):
    from test_input_adapters import write_linear_raw_dng

    yy, xx = np.indices((48, 64))
    raw = (np.array([64, 128, 256]) + (xx + yy)[..., None] * [32, 47, 61]).astype(np.uint16)
    path = tmp_path / "linear.dng"
    write_linear_raw_dng(path, values=raw, preview=True)
    out = tmp_path / "linear.png"
    report = _invoke(capsys, path, "-o", out)
    assert report["source"] == "camera-native"
    assert report["analysis_wh"] == [64, 48]
    with Image.open(out) as img:
        assert img.size == (64, 48)
        assert min(img.getpixel((0, 0))) > max(img.getpixel((63, 47)))
