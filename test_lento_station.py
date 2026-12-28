"""Tests for characterization from saved empty-gate checks alone."""

import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pytest

from research import lento_station as ls


@pytest.fixture
def make_station(tmp_path):
    def make(*, mode="c41", mutation=None):
        base = tmp_path / "flatfield"
        base.mkdir(exist_ok=True)
        bands = "RGB" if mode == "c41" else "W"
        key = "ILCE-7CR | f/8 | Lento Dock 35 (fw 1.0.264)"
        if mode == "bw":
            key += " [BWHITE]"
        # Linear horizontal shading with a narrow masked strip on one side.
        values = np.array([.35, .55, .45])
        ref = np.broadcast_to(
            np.linspace(.8, 1.2, 512)[:, None] * values, (341, 512, 3)
        ).astype(np.float16)
        ref[:, :3, :] = .005
        gain = np.broadcast_to(
            1 / np.linspace(.8, 1.2, 256)[:, None], (171, 256, 3)
        ).astype(np.float32)
        digest = hashlib.blake2b(gain.tobytes(), digest_size=8).hexdigest()
        data = dict(gain=gain, reference=ref, layout="sensor", name=key, token=digest,
                    check=np.array([-.01, .02, .005, 0.]))
        checks = [
            dict(path=f"original/flat_{letter}.ARW", black_subtracted_verified=True,
                 black_level_per_channel=[512]*4, white_level=16380,
                 camera_white_level_per_channel=[15360]*4, raw_p01=800, raw_p99=9200)
            for letter in bands
        ]
        entry = dict(station_key=key, mode=mode, shutter="1/15" if mode == "c41" else "1/30",
                     iso="100", camera="ILCE-7CR", aperture="f/8", dock="Lento Dock 35 (fw 1.0.264)",
                     levels=[220, 100, 20] if mode == "c41" else [1, 2, 3],
                     black_level_checks=checks, black_subtracted_verified=True,
                     gain_shape=list(gain.shape), gain_path="moved/folder/gate.npz", token=digest,
                     evenness=dict(low=-.01, high=.02, color=.005, clipped=False))
        if mutation:
            mutation(entry, data)
        np.savez(base/"gate.npz", **data)
        (tmp_path/"station_flats.json").write_text(json.dumps(
            {"version": 1, "stations": {key: entry}}))
        return base

    return make


@pytest.mark.parametrize("mode", ["bw", "c41"])
def test_station_divides_once_and_rejects_carrier(make_station, mode):
    folder = make_station(mode=mode)
    station = ls.load_station(folder.parent, mode)
    assert station.settings["iso"] == 100
    assert station.settings["levels"] == ([220, 100, 20] if mode == "c41" else None)
    assert not station.reference.flags.writeable and not station.gain.flags.writeable
    metrics = ls._summary(station, station)
    assert min(metrics["raw_spread_pct"]) > 15 > 1 > max(metrics["corrected_spread_pct"])
    gate, valid = ls.flat_at(station, (682, 1024, 3))
    assert gate.shape == (682, 1024, 3) and valid.shape == (682, 1024)
    assert not valid[:, :7].any() and valid[:, 8:].all()
    assert gate[100, 800, 1] > gate[100, 100, 1]  # still a shaded denominator
    with pytest.raises(ValueError, match="3:2"):
        ls.flat_at(station, (1024, 682))


@pytest.mark.parametrize("mutation, message", [
    (lambda e, d: e.update(shutter="1/20"), "exposure"),
    (lambda e, d: e.update(levels=[220, 100, 50]), "RGB settings"),
    (lambda e, d: e["black_level_checks"].reverse(), "channel order"),
    (lambda e, d: e.update(black_subtracted_verified=False), "black-level"),
    (lambda e, d: e["evenness"].update(clipped=True), "clipping"),
    (lambda e, d: d.update(layout="rotated"), "layout"),
    (lambda e, d: d["gain"].fill(1), "checksum"),
    (lambda e, d: d.update(reference=d["reference"][:, :, ::-1]*np.float16(np.nan)), "invalid gain"),
    (lambda e, d: d["reference"].fill(1), "clipped reference"),
    (lambda e, d: d.update(reference=d["reference"][:, ::-1]), "does not flatten"),
    (lambda e, d: d.update(reference=d["reference"][::2]), "shape"),
])
def test_rejects_incompatible_profiles(make_station, mutation, message):
    with pytest.raises(ValueError, match=message):
        ls.load_station(make_station(mutation=mutation), "c41")


def test_fixed_station_modes_only(tmp_path):
    with pytest.raises(ValueError, match="mode"):
        ls.load_station(tmp_path, "other")


def test_local_station_reproduction():
    folder = os.getenv("FC_LENTO_FOLDER")
    if not folder:
        pytest.skip("set FC_LENTO_FOLDER to the saved station directory")
    saved = Path(__file__).parent/"research/lento_station.json"
    assert ls.report(folder) == json.loads(saved.read_text())


def test_other_light_shape_is_a_separate_check(make_station):
    white = ls.load_station(make_station(mode="bw"), "bw")
    other = ls.load_station(make_station(), "c41")
    reversed_gain = ls.Station(other.reference, other.gain[:, ::-1], other.settings, other.check)
    stats = ls._summary(white, reversed_gain)
    assert min(stats["other_mode_gain_spread_pct"]) > 20
    assert max(stats["corrected_spread_pct"]) < 1


@pytest.mark.slow
def test_reference_roll_native_red_measurement():
    path = os.getenv("FC_LENTO_REBATE")
    if not path:
        pytest.skip("set FC_LENTO_REBATE to the previous Roll 2 reference frame")
    import rawpy
    with rawpy.imread(path) as raw:
        assert raw.black_level_per_channel == [512]*4
        assert raw.camera_white_level_per_channel == [15360]*4
        assert raw.sizes.top_margin == raw.sizes.left_margin == 0
        x, y = 9405 + raw.sizes.crop_left_margin, 3070 + raw.sizes.crop_top_margin
        patch = np.s_[y:y+196, x:x+64]
        red = raw.raw_image_visible[patch][raw.raw_colors_visible[patch] == 0]
        assert len(red) == 3136 and np.median(red) == 4470
