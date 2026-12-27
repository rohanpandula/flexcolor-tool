"""No scanner pairs are needed to exercise the experimental Sony estimator."""

import json
import os
from pathlib import Path

import numpy as np
import pytest
import tifffile

from flexcolor import auto_negative, unpaired
from flexcolor.auto_levels import auto_levels
from flexcolor.cli import main
from flexcolor.inversion import LinearRGB
from flexcolor.x5_chart import X5Chart
from test_film_rim import _negative


def invoke(capsys, *args):
    main(["auto-negative", *map(str, args)])
    return json.loads(capsys.readouterr().out)


@pytest.fixture
def scene(monkeypatch):
    data, base = _negative()
    details = {"camera_model": "sony ilce-7cr", "adapter": "rawpy-linear",
               "as_shot_gains_rgb": np.array([200., 100., 150.]), "preprocessing_revision": "test"}
    source = LinearRGB(data, "camera-native", details)
    chart = X5Chart(np.array([2., 2., 2.]), np.vstack([np.eye(3), np.zeros((3, 3))]))
    monkeypatch.setattr(auto_negative, "load_linear_source", lambda path: source)
    monkeypatch.setattr(unpaired, "load_chart", lambda path: chart)
    monkeypatch.setattr(unpaired, "read_sony_matrix", lambda path, kelvin: np.eye(3))
    return ["test.ARW", "--unpaired-x5", "sony.dcp", "x5.icc"], source, base


def test_camera_estimate_is_exposure_invariant_and_never_a_rig(scene, tmp_path, capsys):
    args, source, _ = scene
    original = source.pixels.copy()
    result = invoke(capsys, *args)
    assert result["exact"] is False and result["output"] is None
    assert result["shared_negative_transfer"] is False
    assert result["calibration"]["physical_calibration"] is False
    assert result["calibration"]["base_source"] == "automatic film rim"
    assert result["calibration"]["predicted_base_rgb14"][0] == 10640
    assert result["calibration"]["as_shot_gains_rgb"] == [2., 1., 1.5]
    np.testing.assert_array_equal(source.metadata["as_shot_gains_rgb"], [200., 100., 150.])
    np.testing.assert_array_equal(source.pixels, original)
    assert not list(tmp_path.iterdir())
    a, b = tmp_path / "first.tif", tmp_path / "second.tif"
    first = invoke(capsys, *args, "--rotate", 90, "-o", a)
    source.pixels[:] *= 0.5
    second = invoke(capsys, *args, "--rotate", 90, "-o", b)
    for field in ("gray_rgb", "shadow_rgb14", "highlight_rgb14"):
        assert first[field] == second[field]
    np.testing.assert_array_equal(tifffile.imread(a), tifffile.imread(b))
    assert tifffile.imread(a).shape == (1024, 640, 3)
    with pytest.raises(SystemExit, match="already exists"):
        invoke(capsys, *args, "-o", b)


def test_sensor_values_reach_scanner_graph_without_camera_quantization(scene, tmp_path, capsys):
    args, source, base = scene
    path, target = tmp_path / "arw.tif", tmp_path / "predicted.tif"
    xyz = np.array([.4, .35, .13])
    crop = source.pixels[50:540, 98:905]
    codes = np.rint(16383 * np.sqrt(crop.astype(float) * (xyz / base))).astype(np.uint16)
    assert np.any(codes != np.rint(16383 * np.sqrt((np.rint(crop*16383)/16383) * (xyz / base))))
    ref = tmp_path / "reference.tif"
    tifffile.imwrite(ref, codes, photometric="rgb")
    result = invoke(capsys, *args, "--film-base-xyz", *xyz, "--film-base", *base.tolist(),
                    "--crop", 98, 50, 807, 490, "--keep-midtones", "-o", path)
    expected = invoke(capsys, ref, "--input-space", "scanner-x5-rgb14", "-o", target)
    for key in ("shadow_rgb14", "highlight_rgb14", "gray_rgb"):
        assert result[key] == expected[key]
    assert result["calibration"]["predicted_base_rgb14"] == np.rint(16383*np.sqrt(xyz)).tolist()
    np.testing.assert_array_equal(tifffile.imread(path), tifffile.imread(target))


def test_abstain_then_supply_clear_patch_outside_crop(scene, tmp_path, capsys):
    args, source, base = scene
    out = tmp_path / "retry.tif"
    source.pixels[:, 980:] = 0
    with pytest.raises(SystemExit, match="no reliable clear-film rim"):
        invoke(capsys, *args, "-o", out)
    assert not out.exists()
    result = invoke(capsys, *args, "--base-rect", 35, 48, 20, 80, "--crop", 100, 80, 700, 400,
                    "--light-k", 5000, "--gray-rgb", 128, 132, 132, "-o", out)
    info = result["calibration"]
    np.testing.assert_allclose(info["camera_film_base_rgb"], base, rtol=.005)
    assert info["base_source"] == "provided rectangle" and info["assumed_light_k"] == 5000
    assert result["gray_rgb"] == [128, 132, 132]
    assert tifffile.imread(out).shape == (400, 700, 3)


def test_reference_xyz_midtone_is_an_explicit_model_choice(scene, capsys):
    args, source, base = scene
    result = invoke(capsys, *args, "--film-base", *base.tolist(), "--film-base-xyz", .4, .3, .2,
                    "--film-mid-xyz", .2, .15, .1, "--whole-frame")
    assert result["gray_source"] == "film midtone XYZ estimate"
    assert result["midtone_estimated"]
    mid = np.rint(np.sqrt([.2, .15, .1])*16383).astype(int)
    assert result["calibration"]["predicted_mid_rgb14"] == mid.tolist()
    codes = np.rint(16383*np.sqrt(source.pixels * (np.array([.4, .3, .2])/base))).astype(np.uint16)
    levels = auto_levels(codes, method="spatial")
    baseline = auto_negative._tables(auto_negative._tone_setup(None, False), levels)
    assert result["gray_rgb"] == (baseline[np.arange(3), mid] >> 6).tolist()


@pytest.mark.parametrize("change,reason", [
    ({"camera_model": "other"}, "ILCE-7CR"), ({"adapter": "linear-tiff"}, "camera-native"),
    ({"as_shot_gains_rgb": [0, 1, 1]}, "white balance"),
    ({"as_shot_gains_rgb": [1, 1, float("inf")]}, "white balance"),
    ({"as_shot_gains_rgb": None}, "white balance"),
])
def test_reject_incompatible_camera(scene, capsys, change, reason):
    args, source, _ = scene
    source.metadata.update(change)
    with pytest.raises(SystemExit, match=reason):
        invoke(capsys, *args)


@pytest.mark.parametrize("flags,reason", [
    (["--rig-id", "example"], "measured rig"),
    (["--x5-calibration", "example.json"], "measured rig"),
    (["--monochrome"], "color ARW"),
    (["--input-space", "linear-rgb"], "color ARW"),
    (["--use-fff-preview"], "color ARW"),
    (["--method", "capture"], "color ARW"),
    (["--film-mid-xyz", .06, .08, .05], "requires --film-base-xyz"),
    (["--film-base-xyz", 0, .3, .5], "three relative"),
    (["--film-base-xyz", .5, "nan", .5], "three relative"),
    (["--film-base-xyz", .5, .3, .2, "--film-mid-xyz", .2, .4, .1], "darker"),
    (["--film-base", 0, .2, .3], "unclipped"),
    (["--base-rect", 20, 5, 36, 50], "clipped"),
    (["--base-rect", 1200, 5, 50, 50], "outside"),
])
def test_fail_closed_without_fallback(scene, tmp_path, capsys, flags, reason):
    out = tmp_path / "forbidden.png"
    with pytest.raises(SystemExit, match=reason):
        invoke(capsys, *scene[0], *flags, "-o", out)
    assert not out.exists()


def test_profiles_and_bounds_before_reading_raw(tmp_path, capsys):
    dcp = tmp_path / "wrong.dcp"
    dcp.write_bytes(b"IIRC")
    for option in (["--light-k", 5000], ["--film-base-xyz", .8, .8, .8]):
        with pytest.raises(SystemExit, match="require --unpaired-x5"):
            invoke(capsys, "missing.ARW", *option)
    with pytest.raises(SystemExit, match="Sony ILCE-7CR Adobe Standard"):
        invoke(capsys, "missing.ARW", "--unpaired-x5", dcp, "missing.icc")
    for k in (0, 2855, 6505):
        with pytest.raises(ValueError, match="anchors"):
            unpaired.read_sony_matrix(dcp, k)


def test_real_dcp_maps_white_and_interpolates_in_reciprocal_kelvin():
    if not os.environ.get("FC_SONY_DCP"):
        pytest.skip("set FC_SONY_DCP for Adobe Standard ILCE-7CR")
    import tifffile
    path = Path(os.environ["FC_SONY_DCP"])
    with tifffile.TiffFile(path) as profile:
        matrices = []
        for name in ("ForwardMatrix1", "ForwardMatrix2"):
            pairs = np.array(profile.pages[0].tags[name].value).reshape(9, 2)
            matrices.append((pairs[:, 0]/pairs[:, 1]).reshape(3, 3))
    for k in (2856, 4500, 5500, 6504):
        actual = unpaired.read_sony_matrix(path, k)
        a = (1/k-1/6504) / (1/2856-1/6504)
        expected = a*matrices[0] + (1-a)*matrices[1]
        np.testing.assert_allclose(actual, expected / expected.sum(axis=1)[:, None], atol=1e-14)
        np.testing.assert_allclose(actual @ np.ones(3), np.ones(3), atol=1e-14)


@pytest.mark.parametrize("rotate", [False, True])
def test_two_confirmed_film_edges_excluded_from_auto_levels(scene, capsys, rotate):
    args, source, _ = scene
    if rotate:
        object.__setattr__(source, "pixels", source.pixels.swapaxes(0, 1))
    auto = invoke(capsys, *args)
    x, y, w, h = auto["meter_xywh_in_crop"]
    if rotate:
        assert y >= 62 and y+h <= 980
    else:
        assert x >= 62 and x+w <= 980
    cropped = invoke(capsys, *args, "--crop", x, y, w, h)
    for field in ("shadow_rgb14", "highlight_rgb14", "gray_rgb"):
        assert cropped[field] == auto[field]
    full = invoke(capsys, *args, "--whole-frame")
    assert full["meter_xywh_in_crop"] == [0, 0, *source.pixels.shape[:2][::-1]]
    assert full["highlight_rgb14"] != auto["highlight_rgb14"]


def test_two_point_curve_hits_measured_mid_and_film_base(scene, capsys):
    args, source, base = scene
    ratios = [.4, .6, .5]
    source.pixels[100:120, 100:120] = base * ratios
    result = invoke(capsys, *args, "--film-base", *base, "--film-base-xyz", .4, .3, .2,
                    "--film-mid-xyz", .2, .15, .1, "--film-mid-ratio", *ratios)
    info = result["calibration"]
    np.testing.assert_allclose(info["density_scale_xyz"], np.log(.5)/np.log(ratios))
    assert info["camera_mid_over_base"] == ratios
    assert result["gray_source"] == "film midtone XYZ estimate"
    chart = unpaired.load_chart(None)
    matrix = np.diag(np.array([.4, .3, .2])/base)
    levels = np.array([base, base*ratios, np.zeros(3)])[None, :, :]
    mapped, low, high = unpaired._project(levels, matrix, chart,
                                          np.array([.4, .3, .2]), info["density_scale_xyz"])
    assert mapped[0].tolist() == [info["predicted_base_rgb14"], info["predicted_mid_rgb14"], [0]*3]
    assert low == high == [0]*3


@pytest.mark.parametrize("ratio,reason", [
    ([1., .4, .4], "three channel ratios"), ([.1, -.4, .5], "three channel ratios"),
    ([.001, .4, .5], "extreme density"), (["nan", .4, .4], "three channel ratios"),
])
def test_bad_midpoint_ratios_are_rejected(scene, capsys, ratio, reason):
    args, _, _ = scene
    with pytest.raises(SystemExit, match="requires --film-mid-xyz"):
        invoke(capsys, *args, "--film-mid-ratio", *ratio)
    with pytest.raises(SystemExit, match=reason):
        invoke(capsys, *args, "--film-base-xyz", .4, .3, .2, "--film-mid-xyz", .2, .15, .1,
               "--film-mid-ratio", *ratio)


def test_impossible_scanner_midpoint_is_rejected(scene, monkeypatch, capsys):
    coeff = np.vstack([np.eye(3), np.zeros((3, 3))])
    coeff[:, 1] = [-1, 2, 0, 0, 0, 0]
    monkeypatch.setattr(unpaired, "load_chart", lambda path: X5Chart(np.array([2.]*3), coeff))
    with pytest.raises(SystemExit, match="outside the usable chart"):
        invoke(capsys, *scene[0], "--film-base-xyz", .4, .3, .2, "--film-mid-xyz", .2, .25, .15)


def test_clipped_sensor_pixel_cannot_be_recovered_by_camera_matrix(scene, capsys, monkeypatch):
    args, source, base = scene
    monkeypatch.setattr(unpaired, "read_sony_matrix", lambda path, kelvin: np.array(
        [[.63, .25, .12], [.27, .68, .05], [.1, .12, .78]]))
    source.pixels[300:308, 300:308] = [0, .15, .06]
    flags = [*args, "--film-base", *base, "--film-base-xyz", .4, .3, .2, "--whole-frame",
             "--method", "histogram", "--neutral-rect", 300, 300, 8, 8]
    with pytest.raises(SystemExit, match="neutral sample is clipped"):
        invoke(capsys, *flags)
    source.pixels[300, 300] = base * .4
    patch = invoke(capsys, *flags)["neutral_patch"]
    assert patch["usable_pixels"] == 1 and patch["excluded_pixels"] == 63


def test_roll_color_checks_a_single_strip_without_copying_exposure(scene, capsys):
    args, source, base = scene
    info = invoke(capsys, *args)["calibration"]
    assert info["rim_evidence"] == "opposite edges"
    source.pixels[:, 980:] = 0
    source.pixels[:] *= .7
    args = [*args, "--rim-color", *info["base_rg_bg"]]
    single = invoke(capsys, *args)
    second = single["calibration"]
    assert second["rim_evidence"] == "single edge with roll color"
    np.testing.assert_allclose(second["camera_film_base_rgb"], base*.7, rtol=.005)
    manual = invoke(capsys, *scene[0], "--base-rect", 35, 48, 20, 80)
    for auto in (single, manual):
        assert auto["calibration"]["center_meter_fallback"]
        x, y, w, h = auto["meter_xywh_in_crop"]
        assert x >= 62 and x+w <= 980
        assert max(auto["highlight_rgb14"]) < 16383
        cropped = invoke(capsys, *args, "--crop", x, y, w, h) if auto is single else invoke(
            capsys, *scene[0], "--base-rect", 35, 48, 20, 80, "--crop", x, y, w, h)
        assert cropped["highlight_rgb14"] == auto["highlight_rgb14"]
    with pytest.raises(SystemExit, match="manual base"):
        invoke(capsys, *args, "--film-base", *base)
    with pytest.raises(SystemExit, match="positive R/G"):
        invoke(capsys, *args[:-1], "nan")
    with pytest.raises(SystemExit, match="no reliable"):
        invoke(capsys, *args[:-1], .7)
    source.pixels[:, :62] = 0
    with pytest.raises(SystemExit, match="no reliable"):
        invoke(capsys, *args)
