"""Offline checks of station fitting, spectral reconstruction and exposure rays."""
import json
import os
from pathlib import Path

import numpy as np
import pytest

from flexcolor import density, monotone_x5, x5_chart
from research import extract_wolf, monotone_check, sample_skier, scanner_spectra, spectral_station
from research.unpaired_spectra import _curves, _NM
from test_unpaired import invoke

HERE = Path(__file__).parent / "research"


def saved(name):
    return json.loads((HERE / (name+".json")).read_text())


def test_integer_endpoints_without_relaxing_other_cbor_types():
    prefix = b"\x64test\xa3\x68interval\x0a\x66points\x98\x2c"
    suffix = b"\x65start\x19\x01\x68"
    data = prefix + b"\x00\x01"*22 + suffix
    np.testing.assert_array_equal(_curves(data, b"test"), [0., 1.]*22)
    for bad in (b"\x02", b"\x20", b"\xf4", b""):
        with pytest.raises(ValueError):
            _curves(prefix + bad + b"\x01"*43 + suffix, b"test")


def test_5nm_response_uses_interpolated_film_once():
    rng = np.random.default_rng(72)
    grid = spectral_station.GRID
    sensor, lamp, film = rng.random((3, len(grid))), rng.random(len(grid)), rng.random(len(_NM))
    effective = spectral_station.weights(sensor, lamp)
    np.testing.assert_allclose(effective @ film, sensor @ (lamp*np.interp(grid, _NM, film)))
    with pytest.raises(ValueError):
        spectral_station.weights(sensor, lamp[:-1])
    with pytest.raises(ValueError):
        spectral_station.weights(sensor, -lamp)
    model = density.read_station(HERE/"sony_skier.json")
    np.testing.assert_allclose(model.xyz([1, 1, 1])[0], model.xyz_base)
    np.testing.assert_allclose(model.xyz(model.camera_mid_ratio)[0], model.xyz_mid)


def test_inputs_are_pinned_before_parsing(tmp_path):
    fake = tmp_path / "testscan9cgt.zip"
    fake.write_bytes(b"changed file")
    with pytest.raises(ValueError, match="SHA-256"):
        extract_wolf.checked_archive(fake)
    with pytest.raises(ValueError, match="Skier"):
        sample_skier.sample_chart(fake, _NM)
    with pytest.raises(ValueError, match="Sony"):
        spectral_station.sony_table(fake)
    with pytest.raises(ValueError, match="SHA-256"):
        monotone_x5.load_response(fake)


def test_wrong_conversion_mode_declines_before_reading_image(capsys):
    for extra in ([], ["--unpaired-x5", "sony.dcp", "x5.icc"]):
        with pytest.raises(SystemExit, match="requires --density-x5"):
            invoke(capsys, "absent.ARW", "--monotone-x5", *extra)


@pytest.fixture(scope="module")
def model():
    rng = np.random.default_rng(915)
    xyz = rng.uniform(.005, 1, (384, 3))**2
    neutral = np.arange(len(xyz)) < 48
    xyz[neutral] = np.linspace(.01, .98, 48)[:, None]
    source = x5_chart._Chart(xyz, np.sqrt(xyz), np.ones(3), np.array(["B"]*len(xyz)), neutral)
    return monotone_x5._fit(source, np.ones(len(xyz), bool))


def test_interpolation_seams_knots_and_blocks(model):
    assert not model.table.flags.writeable
    np.testing.assert_array_equal(model.predict(np.array([[0]*3, [1]*3])), [[0]*3, [1]*3])
    rng = np.random.default_rng(561)
    colors = rng.random((2048, 3))**2
    colors[:3] = np.eye(3)
    levels = np.linspace(0, 2, 81)**2
    samples = colors[:, None, :] * levels[None, :, None]
    out, weight = model.evaluate(samples)
    assert np.all((weight >= 0) & (weight <= 1))
    assert np.all((out >= 0) & (out <= 1))
    assert np.min(np.diff(out, axis=1)) >= -2e-14
    np.testing.assert_allclose(model.predict(samples[::-5]), out[::-5], atol=1e-14)
    for i in range(3):
        v = np.roll([.77, .77, .029], i)
        np.testing.assert_allclose(model.predict(v), model.predict(v+1e-9*np.eye(3)[i]), atol=1e-7)
    assert model.predict(np.empty((0, 3))).shape == (0, 3)


@pytest.mark.parametrize("bad", [[0., 1., -1.], [np.inf, .5, .2], [1, 0, np.nan], [0, 0], True])
def test_invalid_values(model, bad):
    with pytest.raises(ValueError):
        model.predict(bad)


def test_reconstruction_blind_control():
    pytest.importorskip("scipy")
    rng = np.random.default_rng(5)
    # A toy library with three independent bands.
    library = np.repeat(rng.uniform(.02, .98, (128, 3)), 4, axis=1)
    actual = np.repeat(rng.uniform(.1, .8, (16, 3)), 4, axis=1)
    cie = np.eye(3).repeat(4, axis=0)/4
    target = actual @ cie * scanner_spectra.D50
    np.testing.assert_allclose(scanner_spectra.infer(target, library, cie), actual, atol=1e-8)
    with pytest.raises(ValueError):
        scanner_spectra.infer(target, library[:4], cie)


def test_saved_comparisons():
    chart = saved("monotone_check")
    assert chart["monotone"]["patches"] == 108
    assert chart["monotone"]["rmse_rgb8"] < .50 < chart["previous"]["rmse_rgb8"]
    assert chart["training_cross_validation"]["pooled"]["rmse_rgb8"] < .9
    assert min(chart["neutral_minimum_rgb8_steps"]) > 0
    assert chart["monotone_extended_stress"]["falling_steps_below_minus_0.000001"] == 0
    spec = saved("scanner_spectra")
    assert spec["profile_transfer"]["cubic_delta"]["rmse_rgb8"] < .4
    assert spec["set9_validation"]["848_profile_vs_export"]["rmse_rgb8"] > 20
    assert spec["set9_validation"]["848_fit_inferred_spectra_vs_export"]["rmse_rgb8"] < 3
    assert len({m["effective_peak_nm"][0] for m in spec["sensitivity_by_smoothing"].values()}) > 1


def test_profile_regeneration():
    if "FLEXCOLOR_RE" not in os.environ:
        pytest.skip("local X5 ICC required")
    path = Path(os.environ["FLEXCOLOR_RE"]) / "Flextight_X5_949.icc"
    new = monotone_check.check(path)
    old = saved("monotone_check")
    for k in ("monotone", "training_cross_validation", "monotone_stress"):
        assert new[k] == old[k]


@pytest.mark.slow
def test_actual_spectral_sources():
    keys = ("FC_SONY_TABLE", "FC_SKIER_CHART", "FC_UNPAIRED_SETTINGS")
    if not all(os.getenv(k) for k in keys):
        pytest.skip("local spectral inputs required")
    pytest.importorskip("colour")
    model_data, report = spectral_station.station(*(Path(os.environ[k]) for k in keys))
    assert model_data == saved("sony_skier")
    prior = saved("spectral_station")
    prior.pop("settings_count")
    assert report == prior


@pytest.mark.slow
def test_external_slides():
    if not os.getenv("FC_FAUST_SET9") or not os.getenv("FLEXCOLOR_RE"):
        pytest.skip("local Set 9 archives and ICCs required")
    pytest.importorskip("colour")
    icc = Path(os.environ["FLEXCOLOR_RE"]) / "Flextight_X5_949.icc"
    measured = scanner_spectra.report(icc, Path(os.environ["FC_FAUST_SET9"]))
    original = saved("scanner_spectra")
    assert measured["profile_transfer"] == original["profile_transfer"]
    for key, val in measured["sensitivity_by_smoothing"].items():
        old = original["sensitivity_by_smoothing"][key]
        np.testing.assert_allclose(val["effective_centroids_nm"], old["effective_centroids_nm"], atol=.1)
        assert val["x5_heldout"]["rmse_rgb8"] == pytest.approx(old["x5_heldout"]["rmse_rgb8"], abs=.002)


def test_inferred_response_is_explicit_and_preserves_anchors():
    from research.inferred_station import observer
    station = density.read_station(HERE/"sony_transmission.json")
    assert isinstance(station, density.TransmissionStation)
    assert not hasattr(station, "xyz")
    computed, limited = station.project(np.array([[0]*3, [1]*3, station.camera_mid_ratio]))
    np.testing.assert_allclose(computed, [np.zeros(3), station.target_base, station.target_mid])
    signal, _ = station.response.evaluate(computed)
    assert np.all(signal[0] == 0) and np.all(signal[1] > signal[2]) and np.max(signal) < 1
    assert limited.tolist() == [True, False, False]
    np.testing.assert_allclose(observer().sum(axis=1), 1)
    assert saved("inferred_station")["trial_powers"]["2.2"]["remaining_gb_relative_error_pct"] == [-1.58, -.47]


@pytest.mark.parametrize("k,v", [("power", False), ("gain", 0), ("power", float("nan")),
                                  ("scanner_sha256", ""), ("transmission_base", [1., .2, .1])])
def test_invalid_transmission_model(k, v, tmp_path):
    invalid = saved("sony_transmission")
    invalid[k] = v
    path = tmp_path/"model.json"
    path.write_text(json.dumps(invalid))
    with pytest.raises(ValueError):
        density.read_station(path)


def test_cli_rejects_mixing_modes_and_fake_profile(capsys, tmp_path):
    fake = tmp_path/"wrong.icc"
    fake.write_bytes(b"not the X5 profile")
    args = ["absent.ARW", "--density-x5", HERE/"sony_transmission.json", fake]
    with pytest.raises(SystemExit, match="XYZ station"):
        invoke(capsys, *args, "--monotone-x5")
    with pytest.raises(SystemExit, match="SHA-256"):
        invoke(capsys, *args)


@pytest.mark.slow
def test_regenerate_superia_comparison_and_trial():
    from research import inferred_station, superia_check
    keys = ("FC_SONY_TABLE", "FC_SKIER_CHART", "FC_UNPAIRED_SETTINGS", "FC_FUJI_PDF", "FC_SUPERIA_SAMPLE")
    if not os.getenv("FLEXCOLOR_RE") or not all(os.getenv(k) for k in keys):
        pytest.skip("local Sony, Skier, film and scanner data required")
    pytest.importorskip("colour")
    paths = [Path(os.environ[k]) for k in keys]
    icc = Path(os.environ["FLEXCOLOR_RE"]) / "Flextight_X5_949.icc"
    assert superia_check.check(*paths[3:], icc) == saved("superia_check")
    trial, report = inferred_station.build(*paths)
    assert trial == saved("sony_transmission")
    assert report == saved("inferred_station")
