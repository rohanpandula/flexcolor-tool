"""Regression checks for the archived 4062 match and the two response models."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from research import hct_match as hct, hct_response as response

HERE = Path(hct.__file__).parent


def test_inverse_lab_and_rounding():
    # Include black, white, the linear CIELAB branch, and a half-step.
    xyzlab = hct.regenerate(
        np.array([[0.0, 0.0, 0.0], [100.0, 0.0, 0.0], [5.125, 0.0, 0.0]])
    )
    np.testing.assert_array_equal(
        xyzlab[:2, :3], [[0.0, 0.0, 0.0], [96.42, 100.0, 82.49]]
    )
    assert xyzlab[2, 3] == 5.12
    np.testing.assert_array_equal(xyzlab[2, :3], [0.55, 0.57, 0.47])


def test_id_order_and_corrupt_data():
    ids = [r + str(n) for r in "ABCDEFGHIJKLMNOPQRSTUV" for n in range(1, 25)]
    header = "MEDIA_TYPE TRANSMISSION\nBEGIN_DATA_FORMAT\nSAMPLE_ID " + " ".join(
        hct.FIELDS
    )
    header += "\nEND_DATA_FORMAT\nBEGIN_DATA\n"
    rows = [f"{k[0]}{int(k[1:]):02} {i / 10} 0 0 0 0 0" for i, k in enumerate(ids)]
    raw = (header + "\n".join(rows[::-1]) + "\nEND_DATA\n").encode()
    np.testing.assert_array_equal(hct.parse(raw, ids)[0][:, 0], np.arange(528) / 10)
    for old, new in (
        (b"B01", b"A1"),
        (b"A01", b"A*"),
        (b"A01 0.0", b"A01 nan"),
        (b"TRANSMISSION", b"REFLECTION"),
        (b"LAB_A", b"LAB_B"),
    ):
        with pytest.raises(ValueError):
            hct.parse(raw.replace(old, new), ids)


def test_duplicate_removal_and_model_limits():
    held = np.array([True, False, False, False])
    keep = response.split(
        held, np.array([[1], [1], [3], [4]]), np.array([[1], [2], [1], [4]])
    )
    np.testing.assert_array_equal(keep, [False, False, False, True])
    report = json.loads((HERE / "hct_response.json").read_text())
    ramp = report["shared_chart"]["near_neutral_strip"]
    assert (ramp["train"], ramp["test"], ramp["removed_duplicates"]) == (459, 63, 6)
    assert ramp["empirical_reference_xyz"]["rmse_rgb8"] < 0.7
    trials = report["shared_chart"]["DINS"]["spectral_reference_xyz"]
    assert len({tuple(item["effective_peak_nm"]) for item in trials.values()}) > 1
    mid = trials["1.0"]["base_check"]["anchored_mid_rgb14_unverified"]
    assert np.all(np.array(mid["2.2"]) - mid["2.0"] > 150)


def test_pinned_inputs(tmp_path):
    name = next(iter(response.BATCHES))
    (tmp_path / (name + ".zip")).write_bytes(b"not the reference")
    with pytest.raises(ValueError, match="unexpected archive"):
        response.read_batch(tmp_path, name)


def local_inputs(*names):
    if not all(os.environ.get(k) for k in names):
        pytest.skip("needs original archive files")
    return [Path(os.environ[k]) for k in names]


@pytest.mark.slow
def test_real_archive_match():
    directory, iccdir = local_inputs("FC_HCT_DIR", "FLEXCOLOR_ICC_DIR")
    icc = iccdir / "Flextight_X5_949.icc"
    keys, target = hct.profile(icc)
    samples, meta = hct.reference(directory / "F45T__4062.zip", keys)
    np.testing.assert_array_equal(hct.regenerate(samples[:, 3:]), target)
    assert not np.array_equal(samples[:, :3], target[:, :3])
    check = hct.compare(icc, directory)
    assert check["regenerated_all_exact"] == [meta["url"]]
    assert meta["archive_sha256"] == response.HCT_SHA


@pytest.mark.slow
def test_live_rebuild():
    iccdir, hctdir, batches, pdf, fff = local_inputs(
        "FLEXCOLOR_ICC_DIR",
        "FC_HCT_DIR",
        "FC_RVP_DIR",
        "FC_SUPERIA_PDF",
        "FC_SUPERIA_SAMPLE",
    )
    data = response.benchmark(
        iccdir / "Flextight_X5_949.icc", hctdir / "F45T__4062.zip", batches, pdf, fff
    )
    saved = json.loads((HERE / "hct_response.json").read_text())
    assert data["prior"]["spectra"] == 2301
    assert data["check_949"]["base_rgb14"] == [10640, 7131, 5184]
    for name, split in data["shared_chart"].items():
        expected = saved["shared_chart"][name]
        assert split["train"] == expected["train"]
        assert split["test"] == expected["test"]
        for field in ("empirical_reference_xyz", "spectral_icc_xyz_smooth_1"):
            assert split[field]["rmse_rgb8"] == pytest.approx(
                expected[field]["rmse_rgb8"], abs=0.001
            )
        for k, model in split["spectral_reference_xyz"].items():
            ref = expected["spectral_reference_xyz"][k]
            assert model["errors"]["rmse_rgb8"] == pytest.approx(
                ref["errors"]["rmse_rgb8"], abs=0.001
            )
            if "base_check" in ref:
                np.testing.assert_allclose(
                    model["base_check"]["sqrt"]["error_pct"],
                    ref["base_check"]["sqrt"]["error_pct"],
                    atol=0.01,
                )


def test_rvp_end_to_end_and_base():
    from research import rgb_film, rgb_preview

    trial = json.loads((HERE / "hct_station.json").read_text())
    encoding = rgb_preview.Encoding(2.0, trial)
    base = encoding.evaluate(np.array(trial["base_signal"]))[0]
    np.testing.assert_allclose(base * 16383, [10640, 7131, 5184])
    with pytest.raises(ValueError):
        rgb_preview.Encoding(2.0, dict(trial, base_rgb14=[1, 2, 3]))
    for stock, data in trial["stocks"].items():
        fitted = rgb_film.station(data)
        np.testing.assert_allclose(
            fitted.project(fitted.camera_mid_ratio)[0], fitted.target_mid, atol=1e-7
        )
        assert data["ambiguity"]["max_relative_camera_difference"] < 1e-10
        ramp = np.linspace(0.045, 0.74, 320, dtype=np.float32)
        stack = np.broadcast_to(ramp[None, :, None], (128, 320, 3))
        old, _ = rgb_preview.preview(stack, stock=stock, render=True)
        new, info = rgb_preview.preview(stack, stock=stock, rvp=True, render=True)
        assert "4062" in info["scanner"] and not info["exact"]
        assert not np.array_equal(old, new)


def test_stock_rebuild():
    from research.hct_station import build

    inputs = local_inputs(
        "FC_SUPERIA_PDF", "FC_PRO_IMAGE_SHEET", "FC_UNPAIRED_SETTINGS"
    )
    trial = build(*inputs)
    saved = json.loads((HERE / "hct_station.json").read_text())
    np.testing.assert_allclose(trial["base_signal"], saved["base_signal"], atol=1e-8)
    for stock, data in trial["stocks"].items():
        np.testing.assert_allclose(
            data["coefficients"], saved["stocks"][stock]["coefficients"], atol=1e-7
        )
