"""Held-out single-exposure checks without access to private photographs."""
import json

import numpy as np
import pytest

from research import fit_rgb_groups as groups, rgb_tile_check as check


MATRIX = np.array([[1., .12, .04], [.15, 1., .43], [.02, .25, 1.]])


def synthetic():
    captures, rows = {}, []
    for i in range(6):
        exposures = []
        paths = {}
        for c, color in enumerate("RGB"):
            mean = .08 + i * .02 + c * .015
            tiles = np.broadcast_to(mean * MATRIX[:, c], (10, 10, 3)).copy()
            path = f"private/{i}/{color}"
            paths[color] = path
            exposure = tiles, np.zeros((10, 10), dtype=bool), dict(
                camera=groups.SONY, crop={}, tile=64)
            captures[path] = exposure
            exposures.append(exposure)
        measured, _ = check.frame_tiles(exposures)
        rows.append({"measurement": measured, "rgb": paths, "description": "named frame",
                     "group": f"private 2020-01-0{i // 3 + 1}", "check": "full RAW tiles"})
    return captures, rows


def test_build_and_reuse_without_raws_and_restore_missing_entry(tmp_path, monkeypatch):
    captures, rows = synthetic()
    monkeypatch.setattr(check, "read_tiles", lambda path: captures[path.as_posix()])
    with pytest.raises(FileNotFoundError):
        check.analyze(rows, tmp_path)
    result = check.analyze(rows, tmp_path, build=True)
    assert result["exposure_hashes_checked"] == 18
    assert "private" not in json.dumps(result)
    candidate = result["cameras"][groups.SONY]["candidate"]
    assert candidate["tiles"] == 6 * 36
    assert candidate["fold_n"] == [3, 3]
    for method in ("constant", "inverse_signal_trial"):
        assert candidate[method]["max_tile_pct"] == [0, 0, 0]
    monkeypatch.setattr(check, "read_tiles", lambda path: pytest.fail("unexpected RAW access"))
    assert result == check.analyze(rows, tmp_path, build=True)
    (tmp_path / "3.npz").unlink()
    monkeypatch.setattr(check, "read_tiles", lambda path: captures[path.as_posix()])
    assert result == check.analyze(rows, tmp_path, build=True)


def test_three_brightness_segments_use_only_off_channel_inputs():
    # True levels cover the low, central and high segments of the fitted curve.
    trial = (MATRIX, groups.OFF * .001, np.ones(3) * 2, np.ones(3) * 5)
    d = np.array([.1, .3, .8])
    truth = groups._predict(trial, d[None, :]) * d
    with pytest.raises(ValueError, match="mask"):
        check._predict(truth, MATRIX, trial)
    masked = truth * groups.OFF
    estimates = check._predict(masked, MATRIX, trial)
    assert np.allclose(estimates["inverse_signal_trial"], d, atol=1e-10)
    assert not np.allclose(estimates["constant"], d)
    # An arbitrarily changed true dominant signal can only affect scoring.
    altered = truth.copy()
    altered[0, 1, 1] /= 2
    errors = check._score(altered, MATRIX, trial)
    assert errors["inverse_signal_trial"][0, 1] == pytest.approx(100)
    assert np.allclose(errors["inverse_signal_trial"][0, [0, 2]], 0)


def test_cache_rejects_stale_counts_mismatched_ratios_and_repeated_exposures(tmp_path):
    _, rows = synthetic()
    measurement = rows[0]["measurement"]
    path = tmp_path / "0.npz"
    signals = np.broadcast_to(MATRIX * .1, (36, 3, 3)).copy()
    hashes = [ch * 64 for ch in "abc"]
    np.savez(path, signals=signals, hashes=hashes)
    seen = set()
    check._load(path, measurement, seen)
    with pytest.raises(ValueError, match="repeated"):
        check._load(path, measurement, seen)
    for tiles, digests, error in (
        (signals, hashes[:2], "three SHA-256"),
        (signals, hashes[:1] * 3, "repeated"),
        (signals[1:], hashes, "count"),
        (signals * np.nan, hashes, "finite"),
        (signals * 10, hashes, "dominant"),
        (signals.transpose(0, 2, 1), hashes, "differ"),
    ):
        np.savez(path, signals=tiles, hashes=digests)
        with pytest.raises(ValueError, match=error):
            check._load(path, measurement, set())


def test_whole_day_withheld_and_outlier_scored(tmp_path, monkeypatch):
    captures, rows = synthetic()
    for i in range(3):
        # Day one has twice the off-channel response to green illumination.
        captures[f"private/{i}/G"][0][:, :, [0, 2]] *= 2
        rows[i]["measurement"] = check.frame_tiles(
            [captures[path] for path in rows[i]["rgb"].values()])[0]
    monkeypatch.setattr(check, "read_tiles", lambda path: captures[path.as_posix()])
    data = check.analyze(rows, tmp_path, build=True)
    result = data["cameras"][groups.SONY]["candidate"]
    assert result["constant"]["max_frame_median_pct"] == [0, 100, 0]
    assert result["constant"]["median_frame_median_pct"] == [0, 75, 0]
    # Both weak channels shift together. The diagnostic cannot catch this.
    assert result["warning_check"]["missed"] == 6


def test_weak_disagreement_is_a_diagnostic_only():
    masked = MATRIX[None, :, :] * groups.OFF * .2
    assert not check._disagreement(masked, MATRIX)
    masked[:, 0, 1] *= 1.3
    assert check._disagreement(masked, MATRIX)
    summary = check._warning_check([{"constant": np.zeros((3, 3))}], [True])
    assert summary["false_alarm"] == 1
    assert summary["unflagged_max_frame_median_pct"] is None
