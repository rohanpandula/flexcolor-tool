"""Synthetic paired measurements with four fitting patches and two blind patches."""

import json
from pathlib import Path

import numpy as np
import pytest
import tifffile

from flexcolor import input_adapters, paired_patches
from flexcolor.inversion import LinearRGB, load_x5_calibration
from flexcolor.paired_patches import run_paired_patches
from test_auto_input import _scanner_file
from test_input_adapters import write_linear_raw_dng


def _save(path, image):
    tifffile.imwrite(path, image, photometric="rgb", metadata=None)


@pytest.fixture
def pair(tmp_path):
    # Known density transform (R,G,B) -> (B,R,G). Different layouts and bases.
    ratios = np.array([
        [1, 1, 1], [.5, 1, 1], [1, .5, 1], [1, 1, .5], [.25, .5, .5],
        [.5, .25, .25], [.25, .5, .75],
    ])
    camera = (ratios * [50000, 44000, 32000]).astype(np.uint16)
    scanner = (ratios[:, [2, 0, 1]] * [12000, 10000, 8000]).astype(np.uint16)
    _save(tmp_path / "camera.tif", np.tile(camera.repeat(3, axis=0)[None], (2, 1, 1)))
    _save(tmp_path / "reference.tif", np.tile(scanner.repeat(2, axis=0)[:, None], (1, 4, 1)))
    rects = [{"camera": [3*i, 0, 3, 2], "scanner": [0, 2*i, 4, 2]} for i in range(7)]
    data = {
        "camera": "camera.tif", "scanner": "reference.tif", "rig_id": "bench-A",
        "preprocessing_revision": "pipeline-24.1", "base": rects[0],
        "train": rects[1:5], "holdout": rects[5:],
    }
    path = tmp_path / "pairs.json"
    path.write_text(json.dumps(data))
    return path, data


def test_preview_then_publish_strict_calibration(pair, tmp_path):
    manifest, _ = pair
    original = {p: p.read_bytes() for p in tmp_path.iterdir()}
    preview = run_paired_patches(manifest)
    assert json.loads(json.dumps(preview, allow_nan=False)) == preview
    assert preview["status"] == "analyzed" and preview["output"] is None and not preview["exact"]
    assert preview["train"]["count"] == 4 and preview["holdout"]["count"] == 2
    assert preview["holdout"]["rmse_rgb14"] == preview["train"]["rmse_rgb14"] == 0
    assert preview["holdout"]["predicted_rgb14"] == [[3000, 5000, 2000], [9000, 2500, 4000]]
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == original

    out = tmp_path / "rig.json"
    report = run_paired_patches(str(manifest), str(out))
    assert report == {**preview, "status": "calibration written", "output": str(out)}
    fit = load_x5_calibration(out)
    assert fit.version == 4 and fit.rig_id == "bench-A"
    assert (fit.source_space, fit.source_adapter) == ("linear-rgb", "linear-tiff")
    assert fit.preprocessing_revision == "linear-tiff-v2/pipeline-24.1"
    np.testing.assert_allclose(fit.density_matrix, np.eye(3)[[2, 0, 1]], atol=1e-6)
    np.testing.assert_array_equal(fit.x5_clear_base_rgb14, [12000, 10000, 8000])


def test_unseen_residual_does_not_affect_fit(pair, tmp_path):
    manifest, _ = pair
    out = tmp_path / "fit.json"
    run_paired_patches(manifest, out)
    ref = tmp_path / "reference.tif"
    pixels = tifffile.imread(ref)
    pixels[10:12] = [3050, 4970, 2000]
    _save(ref, pixels)
    other = tmp_path / "refit.json"
    changed = run_paired_patches(manifest, other)
    assert out.read_bytes() == other.read_bytes()
    assert changed["holdout"]["residual_rgb14"] == [[-50, 30, 0], [0, 0, 0]]
    assert changed["holdout"]["rmse_rgb14"] == pytest.approx(np.sqrt(3400 / 6))
    assert changed["holdout"]["max_abs_error_rgb14"] == 50


@pytest.mark.parametrize("key,change,reason", [
    ("train", lambda d: d["train"][:2], "at least three"),
    ("holdout", lambda d: [], "holdout"),
    ("rig_id", lambda d: " ", "rig_id"),
    ("scanner", lambda d: d["camera"], "distinct"),
    ("scanner", lambda d: "wrong.arw", "direct FFF"),
    ("base", lambda d: {"camera": [0, 0, 3, 2]}, "each pair"),
    ("base", lambda d: {**d["base"], "camera": [True, 0, 2, 2]}, "integer"),
    ("base", lambda d: {**d["base"], "camera": [0, 0, 3, 3]}, "outside"),
    ("base", lambda d: {**d["base"], "scanner": [0, -1, 4, 2]}, "outside"),
    ("base", lambda d: {**d["base"], "scanner": [0, 0, 0, 2]}, "empty"),
    ("base", lambda d: {**d["base"], "scanner": [0, 0, 2, 3]}, "overlap"),
    ("holdout", lambda d: [d["train"][0]], "overlap"),
    ("holdout", lambda d: [{**d["holdout"][1], "camera": [14, 0, 2, 1]}], "overlap"),
])
def test_invalid_manifest(pair, tmp_path, key, change, reason):
    manifest, data = pair
    data[key] = change(data)
    manifest.write_text(json.dumps(data))
    out = tmp_path / "absent.json"
    with pytest.raises(ValueError, match=reason):
        run_paired_patches(manifest, out)
    assert not out.exists()


def test_revision_missing_duplicate_field_and_bad_file(pair):
    manifest, data = pair
    del data["preprocessing_revision"]
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="preprocessing_revision"):
        run_paired_patches(manifest)
    manifest.write_text('{"camera":1,"camera":2}')
    with pytest.raises(ValueError, match="duplicate field"):
        run_paired_patches(manifest)
    with pytest.raises(ValueError):
        run_paired_patches(manifest.with_suffix(".missing"))


@pytest.mark.parametrize("name,y,x,value", [
    ("camera.tif", 0, 0, 65535), ("camera.tif", 0, 16, 0),
    ("reference.tif", 4, 0, 16383), ("reference.tif", 12, 1, 0),
])
def test_one_clipped_sample_even_when_median_unaffected(pair, tmp_path, name, y, x, value):
    image = tmp_path / name
    pixels = tifffile.imread(image)
    pixels[y, x, 0] = value
    _save(image, pixels)
    with pytest.raises(ValueError, match="clipped"):
        run_paired_patches(pair[0])


@pytest.mark.parametrize("condition", ["rank", "duplicate", "exceeds"])
def test_degenerate_measurements(pair, tmp_path, condition):
    image = tmp_path / "camera.tif"
    pixels = tifffile.imread(image)
    if condition == "rank":
        pixels[:, 3:15, 1:] = [22000, 16000]
        for i in range(1, 5):
            pixels[:, 3*i:3*i+3, 0] = 5000 * i
    elif condition == "duplicate":
        pixels[:, -3:] = pixels[:, 3:6]
    else:
        pixels[:, -3:, 0] = 51000
    _save(image, pixels)
    with pytest.raises(ValueError, match=condition):
        run_paired_patches(pair[0])


def test_linearraw_dng_and_direct_fff(pair, tmp_path):
    manifest, data = pair
    camera = tifffile.imread(tmp_path / data["camera"])
    data["camera"], data["scanner"] = "camera.dng", "reference.fff"
    write_linear_raw_dng(tmp_path / data["camera"], camera, preview=True,
                         black=(0, 0, 0), white=(65535, 65535, 65535))
    path = tmp_path / data["scanner"]
    _scanner_file(path)
    words = tifffile.memmap(path, page=0, mode="r+")
    words[:2, :7] = tifffile.imread(tmp_path / "reference.tif")[::2, 0] << 2
    words.flush()
    del words
    for x, patch in enumerate([data["base"], *data["train"], *data["holdout"]]):
        patch["scanner"] = [x, 0, 1, 2]
    manifest.write_text(json.dumps(data))
    out = tmp_path / "rig.json"
    report = run_paired_patches(manifest, out)
    assert report["scanner_space"] == "scanner-fff"
    assert report["holdout"]["rmse_rgb14"] == 0
    fit = load_x5_calibration(out)
    assert fit.source_adapter == "dng-linearraw" and fit.camera_model == "synthetic linearraw camera"
    assert fit.preprocessing_revision.endswith("/pipeline-24.1")


def test_raw_provenance(pair, tmp_path, monkeypatch):
    manifest, data = pair
    pixels = tifffile.imread(tmp_path / data["camera"]).astype(np.float32) / 65535
    source = LinearRGB(pixels, "camera-native", {
        "adapter": "rawpy-linear", "preprocessing_revision": "rawpy-linear-v1/example",
        "camera_model": "test camera",
    })
    monkeypatch.setattr(input_adapters, "load_raw_linear", lambda path: source)
    data["camera"] = "camera.ARW"
    (tmp_path / data["camera"]).touch()
    del data["preprocessing_revision"]
    manifest.write_text(json.dumps(data))
    out = tmp_path / "rig.json"
    run_paired_patches(manifest, out)
    fit = load_x5_calibration(out)
    assert fit.camera_model == "test camera" and fit.source_adapter == "rawpy-linear"
    assert fit.preprocessing_revision == "rawpy-linear-v1/example"


def test_output_race_and_retry(pair, tmp_path, monkeypatch):
    out = tmp_path / "rig.json"
    manifest = pair[0]
    before = set(tmp_path.iterdir())
    def race(src, dst):
        Path(dst).write_text("other")
        raise FileExistsError("concurrent creation")
    with monkeypatch.context() as m:
        m.setattr(paired_patches.os, "link", race)
        with pytest.raises(ValueError, match="concurrent"):
            run_paired_patches(manifest, out)
    assert set(tmp_path.iterdir()) == before | {out}
    with pytest.raises(ValueError, match="already exists"):
        run_paired_patches(manifest, out)
    assert out.read_text() == "other"
    symlink = tmp_path / "dangling.json"
    symlink.symlink_to(tmp_path / "missing")
    with pytest.raises(ValueError, match="already exists"):
        run_paired_patches(manifest, symlink)
    run_paired_patches(manifest, tmp_path / "new.json")


def test_external_check_never_refits_or_rebases(pair, tmp_path, monkeypatch):
    manifest, data = pair
    out = tmp_path / "rig.json"
    run_paired_patches(manifest, out)
    del data["train"]
    # A second pair with different illumination and a shifted scanner clear level.
    camera = tifffile.imread(tmp_path / data["camera"])
    scanner = tifffile.imread(tmp_path / data["scanner"])
    data.update(camera="other-cam.tif", scanner="other-ref.tif")
    _save(tmp_path / data["camera"], camera // 2)
    _save(tmp_path / data["scanner"], scanner + np.array([20, 40, 80], dtype=np.uint16))
    second = tmp_path / "second.json"
    second.write_text(json.dumps(data))
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    monkeypatch.setattr(paired_patches, "fit_x5_calibration", lambda *a, **kw: pytest.fail("refit"))
    report = run_paired_patches(second, check=out)
    assert report["status"] == "checked" and report["output"] is None and "train" not in report
    assert report["measured_clear_rgb14"] == [12020, 10040, 8080]
    assert report["model_clear_rgb14"] == [12000, 10000, 8000]
    assert report["clear_residual_rgb14"] == [-20, -40, -80]
    assert report["holdout"]["residual_rgb14"] == [[-20, -40, -80]] * 2
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_check_rejects_training_patches_output_or_wrong_provenance(pair, tmp_path):
    manifest, data = pair
    out = tmp_path / "rig.json"
    run_paired_patches(manifest, out)
    with pytest.raises(ValueError, match="omit train"):
        run_paired_patches(manifest, check=out)
    with pytest.raises(ValueError, match="mutually exclusive"):
        run_paired_patches(manifest, tmp_path / "new.json", check=out)
    del data["train"]
    for key, message in (("rig_id", "rig ID"), ("preprocessing_revision", "revision")):
        manifest.write_text(json.dumps({**data, key: "different"}))
        with pytest.raises(ValueError, match=message):
            run_paired_patches(manifest, check=out)


def test_check_rejects_clipped_predictions(pair, tmp_path):
    manifest, data = pair
    out = tmp_path / "rig.json"
    run_paired_patches(manifest, out)
    del data["train"]
    manifest.write_text(json.dumps(data))
    artifact = json.loads(out.read_text())
    artifact["density_matrix"] = [[-1, 0, 0], [0, 1, 0], [0, 0, 1]]
    out.write_text(json.dumps(artifact))
    with pytest.raises(ValueError, match="predicts clipped"):
        run_paired_patches(manifest, check=out)


def test_cli_fit_check_and_use_in_preview(pair, tmp_path, capsys):
    from flexcolor.cli import main

    manifest, data = pair
    camera = tmp_path / data["camera"]
    _save(camera, np.tile(tifffile.imread(camera), (3, 1, 1)))
    rig = tmp_path / "rig.json"
    main(["calibrate-patches", str(manifest), "-o", str(rig)])
    assert json.loads(capsys.readouterr().out)["status"] == "calibration written"
    # Check route only. The disjoint-pair experiment above tests actual drift.
    del data["train"]
    manifest.write_text(json.dumps(data))
    main(["calibrate-patches", str(manifest), "--check", str(rig)])
    assert json.loads(capsys.readouterr().out)["status"] == "checked"
    reference = tifffile.imread(tmp_path / data["scanner"])[::2, 0]
    aligned = tmp_path / "aligned.tif"
    _save(aligned, np.tile(reference.repeat(3, axis=0)[None], (6, 1, 1)))
    a, b = tmp_path / "camera-preview.tif", tmp_path / "reference-preview.tif"
    main(["auto-negative", str(camera), "--input-space", "linear-rgb",
          "--x5-calibration", str(rig), "--rig-id", data["rig_id"],
          "--linear-preprocessing-revision", data["preprocessing_revision"],
          "--base-rect", "0", "0", "3", "2", "-o", str(a)])
    measured = json.loads(capsys.readouterr().out)
    assert measured["calibration"]["rig_id"] == "bench-A"
    main(["auto-negative", str(aligned), "--input-space", "scanner-x5-rgb14", "-o", str(b)])
    np.testing.assert_array_equal(tifffile.imread(a), tifffile.imread(b))


@pytest.mark.parametrize("base", [[50000, 44000, 32000], [50021, 44041, 32029]])
def test_rounding_noise_cannot_turn_a_neutral_wedge_into_a_color_chart(pair, tmp_path, base):
    manifest, data = pair
    steps = np.array([1, .9, .7, .6, .5, .4, .3])[:, None]
    cam = np.rint(steps * base).astype(np.uint16)
    scan = np.rint(steps * [13000, 10003, 8005]).astype(np.uint16)
    _save(tmp_path / data["camera"], np.tile(cam.repeat(3, axis=0)[None], (2, 1, 1)))
    _save(tmp_path / data["scanner"], np.tile(scan.repeat(2, axis=0)[:, None], (1, 4, 1)))
    out = tmp_path / "unstable.json"
    with pytest.raises(ValueError, match="rank 3"):
        run_paired_patches(manifest, out)
    assert not out.exists()
