"""Verify film metering and optical evidence, independently from tone settings."""
import json
import os
from pathlib import Path

import numpy as np
import pytest
import tifffile

from research import ccd_variants, film_meter as fm, film_meter_check as study
from research import rgb_preview as rp, x5_candidate, x5_optics


def flat():
    image = np.full((200, 300, 3), .2)
    return image, np.zeros(image.shape[:2], dtype=bool)


def test_single_edge_and_clipping():
    im, mask = flat()
    im[5:11] = [.51, .61, .54]
    reference, report = fm.estimate(im, mask)
    np.testing.assert_allclose(reference, im[5, 0])
    assert report["used"] == ["top"]
    assert "unconfirmed" in report["evidence"]
    mask[5:11] = True
    assert fm.estimate(im, mask)[0] is None


def test_stray_line_and_chromatic_disagreement():
    im, mask = flat()
    im[8] = .7
    assert fm.estimate(im, mask)[0] is None
    im[7:10] = [.4, .6, .5]
    im[8] = [.6, .4, .5]
    assert fm.estimate(im, mask)[0] is None
    im[7:10] = .4
    im[-12:-6] = .7
    base, detail = fm.estimate(im, mask)
    assert base is None and "conflicting" in detail["reason"]
    im[:, :8] = .4
    base, detail = fm.estimate(im, mask)
    np.testing.assert_allclose(base, .4)
    assert detail["used"] == ["top", "left"]


def test_false_dark_border_and_repeated_scene():
    im, mask = flat()
    assert fm.estimate(im, mask)[0] is None
    im[4:9] = .32
    im[65:135, 100:200] = .7
    assert "incompatible" in fm.estimate(im, mask)[1]["reason"]
    assert fm.estimate(im[:64], mask[:64])[0] is None
    with pytest.raises(ValueError):
        fm.estimate(im, mask.astype(float))


def test_light_scaling_invariance_and_default():
    im, mask = flat()
    im[:, 6:12] = [.6, .5, .45]
    im[:, -12:-6] = [.6, .5, .45]
    im = np.repeat(np.repeat(im, 6, axis=0), 6, axis=1)
    args = dict(stock="pro-image", film_meter=True, return_codes=True, crop=(160, 120, 480, 360))
    x, meta = rp.preview(im, **args)
    y, other = rp.preview(im * [.7, 1.4, .5], **args)
    np.testing.assert_allclose(x, y, atol=1)
    assert len(meta["geometry"]["film_meter"]["used"]) == 2
    assert other["geometry"]["film_meter"]["active"]
    assert not other["geometry"]["film_meter"]["flat_field_applied"]
    a, _ = flat()
    old, before = rp.preview(a, stock="pro-image", return_codes=True)
    new, after = rp.preview(a, stock="pro-image", film_meter=True, return_codes=True)
    np.testing.assert_array_equal(old, new)
    assert "film_meter" not in before["geometry"]
    assert not after["geometry"]["film_meter"]["active"]


def test_pre_gain_clipping_and_patch_precedence():
    image, mask = flat()
    image[1:10, 1:10] = .8
    options = dict(stock="ultramax", film_meter=True, return_codes=True, saturated=mask,
                   base_rect=(2, 2, 5, 5), gains=np.full((512, 768, 3), 1.55, np.float32),
                   registration={"shifts": dict.fromkeys("RGB", (0., 0.))})
    _, info = rp.preview(image, **options)
    np.testing.assert_allclose(info["geometry"]["base_rgb"], 1.24)
    assert info["geometry"]["film_meter"]["evidence"] == "selected patch"
    mask[3, 3] = True
    with pytest.raises(ValueError, match="clipped"):
        rp.preview(image, **options)


def test_map_origin_and_guarded_discovery(tmp_path):
    paths = [tmp_path/f"{tmp_path.name}-001__seq{c}.ARW" for c in "RGB"]
    for p in paths:
        p.touch()
    folder = tmp_path/"flatfield"
    folder.mkdir()
    assert fm.discover(paths, "sony ilce-7cr") is None
    gains = np.ones((512, 768, 3), dtype="<f4")
    gains[0] = 1.5
    for i, c in enumerate("RGB"):
        f = folder/f"dock_flatfield_demo__seq{c}.arw.ffgain8_led{i}.pfm"
        f.write_bytes(b"PF\n768 512\n-1\n" + gains.tobytes())
        if i < 2:
            with pytest.raises(ValueError, match="incomplete"):
                fm.discover(paths, "sony ilce-7cr")
    assert fm.discover(paths, "fujifilm gfx100 ii") is None
    field = fm.discover(paths, "sony ilce-7cr")
    np.testing.assert_allclose(field, gains[::-1])
    f.write_bytes(b"PF\n768 512\n-1\n")
    with pytest.raises(ValueError, match="incomplete"):
        fm.discover(paths, "sony ilce-7cr")


def test_cli_labels_and_no_overwrite(monkeypatch, tmp_path, capsys):
    im, mask = flat()
    im[:10] = .5
    monkeypatch.setattr(rp, "capture", lambda paths: (im, {"camera": "test"}, mask))
    out = tmp_path/"codes.tif"
    args = ["a", "b", "c", "--film", "ultramax", "--film-meter", "--codes-out", str(out)]
    rp.main(args)
    assert "one candidate" in capsys.readouterr().err
    with tifffile.TiffFile(out) as f:
        report = json.loads(f.pages[0].description)
    assert report["geometry"]["film_meter"]["used"] == ["top"]
    content = out.read_bytes()
    with pytest.raises(SystemExit):
        rp.main(args)
    assert content == out.read_bytes()
    im[:] = .2
    rp.main(args[:-1]+[str(tmp_path/"fallback.tif")])
    assert "earlier estimate" in capsys.readouterr().err


def test_leave_one_out_and_report():
    assert study._stats([[1., 1., 1.]]) is None
    check = study._stats([[.2]*3, [.4]*3, [.4]*3])
    assert check["median_stops"] == pytest.approx(np.log2(4/3), abs=.00001)
    report = json.loads(Path(fm.__file__).with_name("film_meter_check.json").read_text())
    assert sum(report["counts"].values()) == report["inventory"] == 245
    assert sum(sum(block.values()) for block in report["transition"].values()) == 222


def optical_files(*keys):
    if any(not os.environ.get(k) for k in keys):
        pytest.skip("requires local optical reference files")
    return [Path(os.environ[k]) for k in keys]


def test_sensor_variants():
    onsemi, rev4, rev2, blue = optical_files("FC_ONSEMI", "FC_KODAK_2008", "FC_KODAK_CCD", "FC_8013_BLUE")
    curves = ccd_variants.digitize(onsemi)
    previous = ccd_variants.digitize_2008(rev4)
    stats = ccd_variants.comparison(curves, previous, x5_candidate.digitize(rev2))
    assert stats["max_absolute_rev4_vs_rev2"] < .04
    assert ccd_variants.blue_8013(blue, curves)["common_blue_samples"] == 9
    with pytest.raises(AssertionError):
        ccd_variants.comparison(dict(solid=curves["dotted"], dotted=curves["solid"]),
                                previous, previous)


@pytest.mark.slow
def test_full_chart_coverage_and_fit():
    files = optical_files("FC_KODAK_CCD", "FC_ONSEMI", "FC_LINEX", "OSRAM_LINEX_FAMILY",
                          "FLEXCOLOR_ICC_DIR", "FC_HCT_DIR", "FC_RVP_DIR", "FC_SUPERIA_PDF",
                          "FC_SUPERIA_SAMPLE")
    files[4] /= "Flextight_X5_949.icc"
    files[5] /= "F45T__4062.zip"
    actual = x5_optics.run(*files)
    saved = json.loads(Path(fm.__file__).with_name("x5_optics.json").read_text())
    assert actual["sha256"] == saved["sha256"]
    assert len(actual["results"]) == 6
    for name, result in actual["results"].items():
        for key in ("fixed", "smooth"):
            assert sum(row["patches"] for row in result[key]["folds"]) == 528
            expected = saved["results"][name][key]["crossfit"]["rmse_rgb8"]
            assert result[key]["crossfit"]["rmse_rgb8"] == pytest.approx(expected, abs=.001)
