"""Distinguish setup, measured patch, explicit and calibrated camera inputs."""

import os
from pathlib import Path

import numpy as np
import pytest
import tifffile

from flexcolor.auto_input import load_linear_source
from flexcolor.auto_negative import _patch_rgb, _tone_setup
from flexcolor.cli import main
from flexcolor.inversion import (
    X5Calibration, camera_to_x5_rgb14, save_x5_calibration,
)
from test_auto_negative import _invoke


@pytest.fixture(scope="module")
def camera(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("calibration")
    path = tmp_path / "negative.tif"
    # A measured film rim excluded from the output, followed by a full range
    # of densities. Uneven channels and strips exercise precision and tiling.
    base = np.array([.71, .44, .31], np.float32)
    rng = np.random.default_rng(93)
    data = rng.uniform(.15, .96, (269, 57, 3)).astype(np.float32) * base
    data[:, :4] = base
    tifffile.imwrite(path, data, photometric="rgb")
    calibration = X5Calibration(
        4, [[.6, .1, .1], [.05, .55, .12], [.04, .15, .47]],
        [10640, 7131, 5184], "table-1", "linear-rgb", "linear-tiff", None, "linear-tiff-v2/dev2",
    )
    rig = tmp_path / "rig.json"
    save_x5_calibration(rig, calibration)
    data.flags.writeable = False
    return path, calibration, data, (
        path, "--input-space", "linear-rgb", "--x5-calibration", rig, "--rig-id", "table-1",
        "--base-rect", 0, 0, 4, 269, "--linear-preprocessing-revision", "dev2",
    )


@pytest.mark.parametrize("method", ["spatial", "histogram"])
def test_measured_camera_matches_scanner_input_exactly(camera, capsys, method, tmp_path):
    _, calibration, data, args = camera
    codes = camera_to_x5_rgb14(data, data[0, 0], calibration)
    rounded = camera_to_x5_rgb14(np.rint(data * 16383) / 16383, data[0, 0], calibration)
    assert (rounded != codes).any()
    scanner = tmp_path / "scanner.tif"
    tifffile.imwrite(scanner, codes, photometric="rgb")
    a, b = tmp_path / "a.tif", tmp_path / "b.tif"
    common = ["--crop", 4, 0, 53, 269, "--method", method, "--rotate", 90]
    measured = _invoke(capsys, *args, *common, "-o", a)
    direct = _invoke(capsys, scanner, "--input-space", "scanner-x5-rgb14", *common, "-o", b)
    for key in ("shadow_rgb14", "highlight_rgb14", "gray_rgb", "gray_target"):
        assert measured[key] == direct[key]
    assert measured["calibration"]["camera_film_base_rgb"] == data[0, 0].tolist()
    assert measured["calibration"]["rig_id"] == "table-1"
    assert measured["exact"] is False and measured["estimated_clear_rgb"] is None
    assert not measured["shared_negative_transfer"] and not measured["midtone_estimated"]
    np.testing.assert_array_equal(tifffile.imread(a), tifffile.imread(b))


@pytest.mark.parametrize("omit, replacements", [
    ("--rig-id", [([], "rig-id"), (["--rig-id", "other"], "rig ID")]),
    ("--x5-calibration", [([], "require --x5-calibration")]),
    ("--linear-preprocessing-revision", [
        ([], "upstream preprocessing"), (["--linear-preprocessing-revision", "dev3"], "revision"),
    ]),
    ("--base-rect", [
        ([], "base-rect"), (["--base-rect", 0, 0, 400, 100], "outside"),
        (["--film-base", 1, .5, .7], "unclipped"), (["--film-base", .6, "nan", .7], "unclipped"),
    ]),
    ("--input-space", [(["--input-space", "scanner-x5-rgb14"], "scanner input")]),
    (None, [(["--whole-frame"], "uncalibrated"), (["--keep-midtones"], "uncalibrated")]),
])
def test_invalid_calibration_never_falls_back(camera, capsys, tmp_path, omit, replacements):
    args = list(camera[-1])
    if omit:
        i = args.index(omit)
        del args[i:i + (5 if omit == "--base-rect" else 2)]
    new = tmp_path / "no.png"
    for flags, error in replacements:
        with pytest.raises(SystemExit, match=error):
            _invoke(capsys, *args, *flags, "-o", new)
        assert not new.exists(), flags


def test_picker_truncates_14_bits_and_median_is_after_mapping():
    tables = np.tile(np.arange(16384, dtype=np.uint16), (3, 1))
    patch = np.array([[[127, 128, 191], [256, 257, 383], [255, 200, 355]]], np.uint16)
    assert _patch_rgb(patch[:, :1], tables) == [1, 2, 2]
    tables[1, 200] = 32
    assert _patch_rgb(patch, tables) == [3, 2, 5]


def test_neutral_patch_matches_explicit_gray_in_full_source_coordinates(tmp_path, capsys):
    # The center is the known neutral, with a synthetic color cast.
    x = np.linspace(16383, 0, 123).astype(np.uint16)
    data = np.tile(x[None, :, None], (36, 1, 3))
    data[12:18, 52:58] = [7060, 5000, 3480]
    path = tmp_path / "wedge.tif"
    tifffile.imwrite(path, data, photometric="rgb")
    common = [path, "--input-space", "scanner-x5-rgb14", "--crop", 4, 5, 110, 25, "--rotate", 90]
    first, second, third = (tmp_path / f"{n}.tif" for n in range(3))
    _invoke(capsys, *common, "-o", first)
    picked = _invoke(capsys, *common, "--neutral-rect", 52, 12, 6, 6, "-o", second)
    before = np.rot90(tifffile.imread(first))[7, 48].tolist()
    after = np.rot90(tifffile.imread(second))[7, 48].tolist()
    assert picked["neutral_patch"] == {
        "xywh": [52, 12, 6, 6], "gray_reset_rgb8": before, "after_rgb8": after,
        "usable_pixels": 36, "excluded_pixels": 0,
    }
    assert picked["gray_rgb"] == before and picked["gray_target"] == sum(before) // 3
    assert np.ptp(before) > 10 and np.ptp(after) <= 1
    explicit = _invoke(capsys, *common, "--gray-rgb", *before, "-o", third)
    assert explicit["gray_source"] == "explicit RGB"
    assert explicit["shadow_rgb14"] == picked["shadow_rgb14"]
    np.testing.assert_array_equal(tifffile.imread(second), tifffile.imread(third))


@pytest.mark.parametrize("flags,error", [
    (["--gray-rgb", 0, 80, 90], "between"),
    (["--gray-rgb", 128, 128, 256], "between"),
    (["--monochrome", "--gray-rgb", 150, 145, 160], "color negative"),
    (["--crop", 6, 0, 48, 240, "--neutral-rect", 5, 10, 5, 10], "inside"),
    (["--neutral-rect", 10, 10, 0, 1], "inside"),
    (["--neutral-rect", 0, 0, 3, 3], "clipped"),
])
def test_reject_bad_gray_input(camera, capsys, flags, error):
    path, _, _, _ = camera
    with pytest.raises(SystemExit, match=error):
        _invoke(capsys, path, "--input-space", "linear-rgb", *flags)


def test_cfa_cannot_claim_a_converter_revision():
    with pytest.raises(ValueError, match="revision"):
        load_linear_source("image.ARW", preprocessing_revision="fake")


def test_transfer_selected_tone_does_not_take_saved_levels_or_sliders(camera, capsys):
    fff = Path(os.environ.get("FC_PUBLIC_SAMPLES", "")) / "color_negative.fff"
    if not fff.exists():
        pytest.skip("public negative unavailable")
    setup = _tone_setup(fff, False)
    assert "Shadow" not in setup and "Highlight" not in setup and "Saturation" not in setup
    args = camera[-1]
    baseline = _invoke(capsys, *args)
    with_tone = _invoke(capsys, *args, "--tone-profile", fff)
    assert with_tone["gray_source"] == "saved scanner tone"
    assert with_tone["gray_rgb"] == [133, 143, 124] and with_tone["gray_target"] == 133
    assert with_tone["shadow_rgb14"] == baseline["shadow_rgb14"]
    assert with_tone["highlight_rgb14"] == baseline["highlight_rgb14"]
    with pytest.raises(ValueError, match="FilmType"):
        _tone_setup(fff, True)


def test_check_and_save_are_exclusive():
    with pytest.raises(SystemExit) as exc:
        main(["calibrate-patches", "missing.json", "-o", "out.json", "--check", "rig.json"])
    assert exc.value.code == 2


def test_two_clipped_extremes_cannot_create_a_fake_neutral(tmp_path, capsys):
    data = np.full((10, 20, 3), 6000, np.uint16)
    data[:, :5], data[:, 5:10] = 0, 16383
    image = tmp_path / "bad-neutral.tif"
    tifffile.imwrite(image, data, photometric="rgb")
    with pytest.raises(SystemExit, match="clipped"):
        _invoke(capsys, image, "--input-space", "scanner-x5-rgb14",
                "--neutral-rect", 4, 0, 2, 1)


def test_base_rect_cannot_hide_clipping_under_a_valid_median(camera, capsys, tmp_path):
    _, _, data, args = camera
    clipped = data.copy()
    clipped[0, 0] = [0, 1, 0]
    path = tmp_path / "clipped.tif"
    tifffile.imwrite(path, clipped, photometric="rgb")
    with pytest.raises(SystemExit, match="clipped"):
        _invoke(capsys, path, *args[1:])


def test_tone_donor_cannot_reactivate_disabled_gray(monkeypatch):
    from flexcolor import auto_negative
    hidden = dict(_tone_setup(None, False), ApplyHistogram=False, Gray=[128, 133, 143, 124])
    monkeypatch.setattr(auto_negative, "read_scanner_tone", lambda path: hidden)
    with pytest.raises(ValueError, match="Histogram"):
        _tone_setup("disabled.fff", False)


@pytest.mark.parametrize("method", ["spatial", "histogram"])
def test_different_midtone_hues_with_identical_tails_keep_setup_gray(tmp_path, capsys, method):
    import plistlib
    preset = tmp_path / "stock.xml"
    correction = dict(_tone_setup(None, False), Gray=[128, 133, 143, 124])
    preset.write_bytes(plistlib.dumps({"ImageSetting": {"ImageCorrection": correction}}))
    results = []
    for index, color in enumerate(([6500, 5200, 5300], [8500, 4700, 2800])):
        data = np.tile(np.array(color, np.uint16), (64, 96, 1))
        data[:, :10], data[:, -10:] = 0, 16383
        path = tmp_path / f"hue{index}.tif"
        tifffile.imwrite(path, data, photometric="rgb")
        args = [path, "--input-space", "scanner-x5-rgb14", "--tone-profile", preset,
                "--method", method]
        info = _invoke(capsys, *args)
        picked = _invoke(capsys, *args, "--neutral-rect", 40, 27, 1, 1)
        assert info["gray_rgb"] == [133, 143, 124]
        assert info["gray_target"] == 133
        results.append((info["shadow_rgb14"], info["highlight_rgb14"], picked["gray_rgb"]))
    assert results[0][:2] == results[1][:2]
    assert results[0][-1] != results[1][-1]
