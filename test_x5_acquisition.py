"""Physical hypotheses, archived counts, and safe export of camera estimates."""
import json
import os
from pathlib import Path

import numpy as np
import pytest
import tifffile

from flexcolor.auto_input import load_auto_input
from research import kodak_station, linex, rgb_preview, x5_candidate, x5_mixtures, x5_storage


HERE = Path(rgb_preview.__file__).parent


def data(name):
    return json.loads((HERE/(name + ".json")).read_text())


def inputs(*names):
    if not all(os.environ.get(k) for k in names):
        pytest.skip("requires the pinned scanner and optical references")
    return [Path(os.environ[k]) for k in names]


def test_anchored_pedestal_preserves_the_measured_base():
    d = data("kodak_station")
    e = rgb_preview.Encoding(2., d)
    base = np.array(d["base_signal"])
    assert d["candidate_sha256"] == x5_candidate.KODAK_SHA
    np.testing.assert_allclose(16383*e.evaluate(base)[0], [10640, 7131, 5184])
    np.testing.assert_allclose(16383*e.evaluate(base*0)[0], np.sqrt(35*16383))
    for signal in [0.05, 0.5, 1.0]:
        expected = np.sqrt(16383*35*(1-signal) + np.square(d["base_rgb14"])*signal)
        np.testing.assert_allclose(16383*e.evaluate(base*signal)[0], expected)
    with pytest.raises(ValueError, match="square root"):
        rgb_preview.Encoding(2.2, d)


def test_ideal_lut_and_archived_disagreements():
    table = x5_storage.reachable()
    assert table.sum() == 12289 and np.flatnonzero(~table)[-1] == 8080
    saved = data("x5_storage")["scans"][0]
    assert saved["model"] == "949"
    assert saved["outside_sqrt_table"]["G"]["rows_with_misses"] == 1400
    assert saved["outside_sqrt_table"]["B"]["columns_with_misses"] == 1859


def test_storage_on_local_originals():
    fff, folder = inputs("FC_SUPERIA_SAMPLE", "FC_PUBLIC_SAMPLES")
    originals = [fff, *(folder/f for f in ("color_negative.fff", "color_positive.fff", "black&white.fff"))]
    assert [x5_storage.analyze(f) for f in originals] == data("x5_storage")["scans"]


def test_recover_given_spectral_response():
    rng = np.random.default_rng(158)
    curves = np.array(data("x5_candidate")["kodak_typical_rgb"])
    s = rng.uniform(.02, .9, (100, 41))
    rgb = (s[:, x5_candidate.VISIBLE] @ (curves/curves.sum(axis=1, keepdims=True)).T)**.5
    a = x5_candidate.fixed(curves, s, rgb)
    b, light = x5_candidate.constrained(curves, s, rgb, .1)
    for fit in (a, b):
        np.testing.assert_allclose(fit.predict(s), rgb, atol=1.e-6)
    np.testing.assert_allclose(light, 1., atol=1.e-5)
    with pytest.raises(ValueError):
        x5_candidate.constrained(curves*0, s, rgb, .1)


def test_digest_and_lamp_grid(tmp_path):
    f = tmp_path/"wrong.pdf"
    f.write_bytes(b"not a data sheet")
    with pytest.raises(ValueError, match="Kodak"):
        x5_candidate.digitize(f)
    with pytest.raises(ValueError, match="OSRAM"):
        linex.spectrum(f, [400, 410])
    with pytest.raises(ValueError, match="wavelengths"):
        linex.spectrum(f, [400, 405, 420])


@pytest.mark.slow
def test_archived_candidate_fit():
    ccd, lamp, icc, target, folder, pdf, fff = inputs(
        "FC_KODAK_CCD", "FC_LINEX", "FLEXCOLOR_ICC_DIR", "FC_HCT_DIR",
        "FC_RVP_DIR", "FC_SUPERIA_PDF", "FC_SUPERIA_SAMPLE")
    actual = x5_candidate.run(ccd, lamp, icc/"Flextight_X5_949.icc", target/"F45T__4062.zip",
                              folder, pdf, fff)
    saved = data("x5_candidate")
    assert actual["kodak_typical_rgb"] == saved["kodak_typical_rgb"]
    for group, records in actual["trials"].items():
        for key, result in records.items():
            ref = saved["trials"][group][key]
            assert result["errors"]["rmse_rgb8"] == pytest.approx(ref["errors"]["rmse_rgb8"], abs=.001)
    entry = actual["trials"]["DINS"]["0.01"]
    assert entry["near_match"]["pairs"] == 5
    err = entry["open_white_test"]["best_common_error_pct"]
    assert max(err) == pytest.approx(-min(err), abs=.002)
    assert max(err) > 4.


def test_stock_rebuild():
    paths = inputs("FC_SUPERIA_PDF", "FC_PRO_IMAGE_SHEET", "FC_UNPAIRED_SETTINGS")
    actual = kodak_station.build(*paths)
    for stock, v in actual["stocks"].items():
        ref = data("kodak_station")["stocks"][stock]
        np.testing.assert_allclose(v["coefficients"], ref["coefficients"], atol=1e-7)


def test_spatial_averages_preserve_camera_values():
    a = np.array([[0.], [.5], [1.]])
    area = x5_mixtures.pair(a, np.array([1., 2., 1.]))
    np.testing.assert_allclose(area @ a, .5)
    with pytest.raises(ValueError, match="dependent"):
        x5_mixtures.pair(np.ones_like(a), np.arange(3))


def test_full_nine_signal_comparison():
    paths = inputs("FC_RVP_DIR", "FC_SONY_TABLE", "FC_SUPERIA_PDF")
    cases = x5_mixtures.run(*paths)["cases"]
    for case in cases.values():
        assert case["max_relative_nine_error"] < 1e-8
        assert case["separation_rgb14"] > 10


def test_estimated_codes_cli_and_safe_retry(tmp_path, monkeypatch, capsys):
    ramp = np.linspace(.045, .74, 320, dtype=np.float32)
    image = np.broadcast_to(ramp[None, :, None], (128, 320, 3)).copy()
    mask = np.zeros(image.shape[:2], dtype=bool)
    monkeypatch.setattr(rgb_preview, "capture", lambda _: (image, {}, mask))
    f = tmp_path/"codes.tif"
    cmd = ["a.raf", "b.raf", "c.raf", "--film", "pro-image", "--kli-8023", "--codes-out", str(f)]
    rgb_preview.main(cmd)
    info = json.loads(capsys.readouterr().out)
    assert info["saved"] and not info["exact"] and not info["sensor_confirmed"]
    with tifffile.TiffFile(f) as t:
        meta = json.loads(t.pages[0].description)
        assert meta["offset"] == 35 and "Estimated" in meta["source"]
    original = f.read_bytes()
    codes, space = load_auto_input(f, input_space="scanner-x5-rgb14")
    reference, _ = rgb_preview.preview(image, stock="pro-image", return_codes=True, kodak=True)
    assert space == "scanner-x5-rgb14"
    np.testing.assert_array_equal(codes, reference)
    for extra in ([], ["--rvp"], ["--out", str(tmp_path/"positive.png")]):
        with pytest.raises(SystemExit):
            rgb_preview.main(cmd+extra)
    with pytest.raises(ValueError, match="new"):
        rgb_preview.save_codes(f, codes, info)
    assert f.read_bytes() == original and list(tmp_path.iterdir()) == [f]
    f.unlink()
    with pytest.raises(SystemExit):
        rgb_preview.main(cmd+["--rotate", "90"])
    with pytest.raises(SystemExit):
        rgb_preview.main(cmd+["--power", "2.2"])
    with pytest.raises(ValueError, match="uint16"):
        rgb_preview.save_codes(f, codes.astype(float), info)
    monkeypatch.setattr(tifffile, "imwrite", lambda *a, **kw: (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError):
        rgb_preview.save_codes(f, codes, info)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("span", [0., .01])
def test_flat_targets_do_not_require_auto_levels(span, tmp_path):
    a = np.linspace(.55, .55-span, 200)
    image = np.broadcast_to(a[None, :, None], (160, 200, 3)).copy()
    with pytest.raises(ValueError, match="channel span"):
        rgb_preview.preview(image, stock="pro-image")
    codes, info = rgb_preview.preview(image, stock="pro-image", return_codes=True,
                                      levels="scanner", tone_profile=tmp_path/"absent.xml")
    assert info["tone_processing"] == "skipped before Auto" and "endpoints" not in info
    out = tmp_path/"flat.tif"
    rgb_preview.save_codes(out, codes, info)
    np.testing.assert_array_equal(load_auto_input(out, input_space="scanner-x5-rgb14")[0], codes)


def test_sensitivity_uses_linear_signal_and_keeps_pedestal():
    from research.x5_exposure import table

    for offset in (0, 35):
        np.testing.assert_array_equal(table(0, offset), np.arange(16384))
        lut = table(1, offset)
        assert lut[0] == round(np.sqrt(16383*offset))
        assert lut[5000] == round(np.sqrt(2*5000**2-16383*offset))
        assert lut[-1] == 16383
        assert np.all(lut[1:] >= lut[:-1])
    with pytest.raises(ValueError):
        table(float("nan"), 0)
