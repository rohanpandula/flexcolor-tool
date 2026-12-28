"""Offline controls for independent station fitting, gate correction and density."""
import json
from pathlib import Path
import os

import numpy as np
import pytest
import tifffile

from flexcolor import density, gate, input_adapters, x5_response
from flexcolor.inversion import LinearRGB
from research import fit_density
from test_film_rim import _negative
from test_unpaired import invoke


STATION = Path(__file__).parent / "research/ultramax_station.json"


class SimpleChart:
    def unbounded(self, xyz):
        return np.sqrt(xyz)

    def evaluate(self, xyz):
        return self.unbounded(xyz), np.ones(xyz.shape[:-1])


@pytest.fixture
def scene(monkeypatch):
    data, raw_base = _negative()
    metadata = {"camera_model": "sony ilce-7cr", "adapter": "rawpy-linear",
                "preprocessing_revision": "test/fixed-white"}
    source = LinearRGB(data, "camera-native", metadata)

    def decode(path, *, fixed_scale):
        assert fixed_scale
        return source

    monkeypatch.setattr(input_adapters, "load_raw_linear", decode)
    monkeypatch.setattr(x5_response, "load_response", lambda p: SimpleChart())
    return ["test.ARW", "--density-x5", STATION, "test.icc"], source, raw_base


def test_exact_base_midpoint_anchors_and_dark_limit():
    s = density.read_station(STATION)
    ratios = np.array([[1]*3, s.camera_mid_ratio, [0]*3, [0, 2, 4], [1e-10]*3])
    xyz, clipped = s.xyz(ratios)
    np.testing.assert_allclose(xyz[:2], [s.xyz_base, s.xyz_mid], atol=1e-9)
    assert np.isfinite(xyz).all() and np.all(xyz[2] == 0)
    assert np.max(xyz[4]) < 1e-8
    assert clipped.tolist() == [False, False, True, True, True]
    with pytest.raises(ValueError):
        s.xyz([-1, .4, .5])


@pytest.mark.parametrize("field,bad", [
    ("xyz_mid", [.4, .3, .2]), ("camera_base", [.4, .2, -1]),
    ("format", "other"), ("coefficients", [[1., 1., 1.]]),
    ("camera_mid_ratio", [1, .2, .3]), ("xyz_base", [.1, float("nan"), .2]),
    ("coefficients", [[1., float("inf"), 1.]] * 9),
])
def test_reject_corrupt_stations(field, bad, tmp_path):
    obj = json.loads(STATION.read_text())
    obj[field] = bad
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(obj))
    with pytest.raises(ValueError):
        density.read_station(path)


def test_cli_reference_and_manual_estimate(scene, capsys, tmp_path):
    args, source, _ = scene
    original = source.pixels.copy()
    out = tmp_path/"photo.tif"
    preview = invoke(capsys, *args, "--gray-rgb", 105, 130, 135, "-o", out)
    data = preview["calibration"]
    assert preview["exact"] is False and data["physical_calibration"] is False
    assert data["measured_base_transmission"] is None and data["white_gate"] is None
    assert preview["gray_rgb"] == [105, 130, 135]
    assert data["base_source"] == "automatic film rim"
    assert data["predicted_mid_rgb14"] == np.rint(
        np.sqrt(density.read_station(STATION).xyz_mid) * 16383).tolist()
    assert tifffile.imread(out).shape == original.shape
    np.testing.assert_array_equal(source.pixels, original)
    source.pixels[:] *= .5
    reduced = invoke(capsys, *args, "--gray-rgb", 105, 130, 135)
    for field in ("shadow_rgb14", "highlight_rgb14"):
        assert reduced[field] == preview[field]
    with pytest.raises(SystemExit, match="already exists"):
        invoke(capsys, *args, "-o", out)


def test_gate_normalizes_from_full_source_even_when_metering_crop(scene, monkeypatch, capsys):
    args, source, _ = scene
    station = density.read_station(STATION)
    h, w, _ = source.pixels.shape
    grid = np.linspace(.8, 1.2, 25)[None, :, None] * np.full((17, 1, 3), .75)
    white = gate.WhiteGate({"active dimensions": (h, w)}, grid)
    monkeypatch.setattr(gate, "load_gate", lambda *args: white)
    monkeypatch.setattr(gate.WhiteGate, "report", lambda self: {"central_gate_rgb": self.center.tolist()})
    light = white.center / white.correct(np.ones_like(source.pixels), 0, 0)
    source.pixels[:] = light * station.camera_base * np.linspace(.05, .95, w)[None, :, None]
    source.pixels[:, 20:60] = light[:, 20:60] * station.camera_base
    options = ["--white-gate", "empty.ARW", "--base-rect", 25, 60, 30, 90,
               "--crop", 90, 40, 820, 440, "--keep-midtones"]
    result = invoke(capsys, *args, *options)
    np.testing.assert_allclose(result["calibration"]["measured_base_transmission"],
                               station.camera_base, rtol=1e-6)
    corrected, metrics = density._project(source.pixels[40:480, 90:910],
                                           white.center*station.camera_base, station,
                                           SimpleChart(), white, (90, 40))
    ratio = np.linspace(.05, .95, w)[90:910, None] * np.ones(3)
    expected = 16383 * np.sqrt(station.xyz(ratio)[0])
    assert np.max(abs(corrected-expected)) < .51
    assert metrics["chart_blend_pixels"] == 0
    source.pixels[:, 20:60] *= .6
    with pytest.raises(SystemExit, match="disagree"):
        invoke(capsys, *args, *options)


@pytest.mark.parametrize("extra,error", [
    (["--white-gate", "gate.ARW", "--film-base", .2, .3, .14], "coordinates"),
    (["--light-k", 5500], "own film"), (["--film-mid-ratio", .2, .2, .1], "own film"),
    (["--film-base-xyz", .4, .35, .15], "own film"), (["--method", "capture"], "color ARW"),
    (["--x5-calibration", "other.json"], "measured rig"),
])
def test_bad_station_option_combination(scene, capsys, extra, error):
    with pytest.raises(SystemExit, match=error):
        invoke(capsys, *scene[0], *extra)


@pytest.mark.slow
def test_station_reproduction_and_shift_sensitivity():
    report = json.loads((STATION.parent/"density_check.json").read_text())
    assert report["extra_od"]["density"]["rms"] < 1 < report["extra_od"]["dcp"]["rms"]
    assert report["reflectance_filters"]["density"]["rms"] < report[
        "reflectance_filters_10nm_mismatch"]["density"]["rms"]
    if not os.getenv("FC_UNPAIRED_SETTINGS"):
        pytest.skip("set FC_UNPAIRED_SETTINGS")
    pytest.importorskip("colour")
    data = fit_density.preset(os.environ["FC_UNPAIRED_SETTINGS"])
    prior = json.loads(STATION.read_text())
    fit = fit_density.fit(*data, prior["label"])
    for key in ("coefficients", "xyz_mid", "xyz_base", "camera_base", "camera_mid_ratio"):
        np.testing.assert_allclose(fit[key], prior[key], atol=1e-9, rtol=0)


def test_conflicting_or_sparse_midtones_leave_stock_alone():
    anchor = [83, 135, 120]
    shape = (150, 210, 3)
    for mono in (True, False):
        a = np.full(shape, 110, dtype=float)
        if not mono:
            a[:50] = [60, 80, 100]
            a[100:] = [180, 160, 140]
        result, report = density.refine_gray(a, anchor, lambda p, gray: p*64)
        assert result == anchor
        assert ("few" if mono else "disagree") in report["reason"]


def test_consistent_residual_corrected_without_repeated_drift():
    anchor = np.array([80, 132, 114])
    cast = np.array([-12, 4, 8])
    a = np.repeat([82., 120., 162.], 100).reshape(15, 20, 1) + cast

    def render(data, gray):
        return 64*(data-(np.array(gray)-anchor))

    result, report = density.refine_gray(a, anchor.tolist(), render)
    assert result == (anchor+cast).tolist()
    assert report["passes"][-1] == [0., 0., 0.]
    flat = lambda data, gray: 64*data  # noqa: E731
    result, report = density.refine_gray(a, anchor.tolist(), flat)
    assert result == anchor.tolist()
    assert "exceeds" in report["reason"]


def test_station_default_midtone_and_retry_after_clipping(scene, capsys, tmp_path):
    args, source, base = scene
    stock = invoke(capsys, *args, "--stock-midtones")
    adjusted = invoke(capsys, *args)
    assert adjusted["scene_balance"]["stock_gray_rgb"] == stock["gray_rgb"]
    assert "scene_balance" not in stock
    source.pixels[:] = np.linspace(.45, .60, 1024)[None, :, None]*base
    dest = tmp_path/"retry.tif"
    flags = [*args, "--film-base", *base, "-o", dest]
    with pytest.raises(SystemExit, match="keep-midtones"):
        invoke(capsys, *flags)
    assert not dest.exists()
    assert invoke(capsys, *flags, "--keep-midtones")["gray_rgb"] == [128]*3
    assert dest.is_file()


def test_gate_must_not_be_ignored_or_recommend_invalid_retry(scene, monkeypatch, capsys):
    args, source, _ = scene
    with pytest.raises(SystemExit, match="empty holder ARW"):
        invoke(capsys, *args, "--white-gate", "")
    with pytest.raises(SystemExit, match="requires --density-x5"):
        invoke(capsys, "missing.ARW", "--white-gate", "gate.ARW")
    with pytest.raises(SystemExit, match="requires --density-x5"):
        invoke(capsys, "missing.ARW", "--stock-midtones")
    white = gate.WhiteGate({"active dimensions": source.pixels.shape[:2]}, np.ones((17, 25, 3)))
    monkeypatch.setattr(gate, "load_gate", lambda *args: white)
    source.pixels[:, 980:] = 0
    with pytest.raises(SystemExit, match="--base-rect") as fail:
        invoke(capsys, *args, "--white-gate", "gate.ARW")
    assert "--film-base" not in str(fail.value)
    source.metadata["decoder_levels"] = (512, 16383)
    with pytest.raises(SystemExit, match="decoder levels"):
        invoke(capsys, *args, "--white-gate", "gate.ARW")


@pytest.mark.slow
def test_csv_support_rejects_bad_grid_or_rank(tmp_path):
    f = tmp_path / "curve.csv"
    x = fit_density._NM
    data = np.column_stack((x, np.ones((44, 4)), np.full(44, .3), np.full(44, .8)))
    np.savetxt(f, data, delimiter=",", header=",".join(fit_density.HEADER), comments="")
    cam, base, mid = fit_density.measured(f)
    np.testing.assert_allclose(cam.sum(axis=1), np.ones(3))
    np.testing.assert_allclose(mid/base, 10**-.5)
    data[13, 0] = 480
    np.savetxt(f, data, delimiter=",", header=",".join(fit_density.HEADER), comments="")
    with pytest.raises(ValueError, match="spectra"):
        fit_density.measured(f)
    pytest.importorskip("colour")
    with pytest.raises(ValueError, match="independent channels"):
        fit_density.fit(cam, base, mid, "test")


@pytest.mark.parametrize("station_file,extra,flag", [
    ("sony_transmission.json", [], "inferred_transmission"),
    ("sony_skier.json", ["--monotone-x5"], "chart_response"),
])
def test_opt_in_render_paths(scene, capsys, tmp_path, station_file, extra, flag):
    if "FLEXCOLOR_RE" not in os.environ:
        pytest.skip("local X5/949 profile required")
    _, source, _ = scene
    path = tmp_path/"experimental.tif"
    icc = Path(os.environ["FLEXCOLOR_RE"])/"Flextight_X5_949.icc"
    args = ["test.ARW", "--density-x5", STATION.with_name(station_file), icc, *extra]
    analysis = invoke(capsys, *args)
    assert analysis["output"] is None and not path.exists()
    assert flag in analysis["calibration"] and not analysis["calibration"]["physical_calibration"]
    assert not analysis["exact"]
    written = invoke(capsys, *args, "-o", path)
    assert written["gray_rgb"] == analysis["gray_rgb"]
    assert tifffile.imread(path).shape == source.pixels.shape
    with pytest.raises(SystemExit, match="already exists"):
        invoke(capsys, *args, "-o", path)


def test_chart_midtones_only_changes_output_target(scene, capsys, tmp_path, monkeypatch):
    from flexcolor import monotone_x5, x5_chart
    from research.midtone_check import tones
    monkeypatch.setattr(monotone_x5, "load_response", lambda p: SimpleChart())
    monkeypatch.setattr(x5_chart, "_tags", lambda p: {})
    _, source, _ = scene
    guide = STATION.with_name("sony_skier.json")
    model = STATION.with_name("sony_transmission.json")
    trial = ["test.ARW", "--density-x5", model, "test.icc"]
    chart = invoke(capsys, "test.ARW", "--density-x5", guide, "test.icc", "--monotone-x5")
    before = invoke(capsys, *trial)
    options = [*trial, "--chart-midtones", guide]
    after = invoke(capsys, *options)
    assert not after["exact"] and after["output"] is None
    assert after["gray_target"] == chart["gray_target"] != before["gray_target"]
    assert after["unlinked_gray_target"] == before["gray_target"]
    stock = invoke(capsys, *trial, "--stock-midtones")
    assert stock["gray_source"] == "film midtone transmission estimate"
    for field in ("calibration", "gray_rgb", "shadow_rgb14", "highlight_rgb14", "scene_balance"):
        assert after[field] == before[field]
    dest = tmp_path/"linked.tif"
    invoke(capsys, *options, "-o", dest)
    station = density.read_station(model)
    base = np.array(before["calibration"]["camera_film_base_rgb"], np.float32)
    codes, _ = density._project(source.pixels, base, station, station.response, None, (0, 0))
    expected = tones(codes, before, before["gray_rgb"], chart["gray_target"])
    np.testing.assert_array_equal(tifffile.imread(dest), expected)
    with pytest.raises(SystemExit, match="already exists"):
        invoke(capsys, *options, "-o", dest)
    for bad in (STATION, model):
        with pytest.raises(SystemExit, match="matching camera and film anchors"):
            invoke(capsys, *trial, "--chart-midtones", bad)
    with pytest.raises(SystemExit, match="transmission station"):
        invoke(capsys, "test.ARW", "--chart-midtones", guide)
    with pytest.raises(SystemExit, match="transmission station"):
        invoke(capsys, "test.ARW", "--density-x5", guide, "test.icc", "--chart-midtones", guide)
    with pytest.raises(SystemExit, match="plain tone"):
        invoke(capsys, *options, "--tone-profile", "unused.xml")
    with pytest.raises(SystemExit):
        invoke(capsys, *options, "--keep-midtones")
