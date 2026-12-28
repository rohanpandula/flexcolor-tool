import json
import os
from pathlib import Path
import plistlib

import numpy as np
import pytest

from flexcolor.auto_negative import _tone_setup, _tables
from flexcolor.auto_levels import Levels
from flexcolor.inversion import _c519_outer_negative_lut
from research import exposure_envelope as envelope, raw_auto as raw
from research.air_reference import measure
from research.rgb_preview import preview


def fixture(tmp_path, **overrides):
    fields = dict(_tone_setup(None, False), Gray=[128, 94, 92, 90], AutoHighlight=0, AutoShadow=0,
                  RemoveCastHighlight=True, RemoveCastShadow=True)
    fields.update(overrides)
    path = tmp_path/"negative.xml"
    path.write_bytes(plistlib.dumps(dict(ImageSetting=dict(ImageCorrection=fields))))
    return path


def test_standard_graph_and_rejections(tmp_path):
    fields, _ = raw.standard(fixture(tmp_path))
    direct = _tables(fields, Levels((0, 0, 0), (16383, 16383, 16383)))
    np.testing.assert_array_equal(envelope._standard_child()[:, _c519_outer_negative_lut()], direct)
    for change in [dict(Gamma=2.2), dict(Gray=[128]*4), dict(RemoveCastShadow=False),
                   dict(EnhancedShadow=True), dict(AutoHighlight=-2)]:
        with pytest.raises(ValueError, match="standard"):
            raw.standard(fixture(tmp_path, **change))


def test_reference_matches_original_no_tone_adjustments(tmp_path):
    base = np.array([.45, .42, .35])
    stack = np.random.default_rng(18).uniform(.08, 1., (129, 165, 3)) * base
    roll = base, dict(flat=False, evidence="roll")
    old, _ = preview(stack, stock="pro-image", kodak=True, film_meter=True, roll=roll, return_codes=True)
    signal, info = raw.field(stack, stock="pro-image", calibration=("roll", *roll))
    codes = raw.encode(signal)
    np.testing.assert_array_equal(codes, old)
    pos, stats = raw.auto(codes, info["geometry"], fixture(tmp_path), render=True, bound_signal=signal)
    assert not stats["custom_curves"] and stats["sensitivity"]["median_y_upper"] >= stats["median_y_preview"]
    expected, earlier = preview(stack, stock="pro-image", kodak=True, film_meter=True, roll=roll,
                                tone_profile=fixture(tmp_path), levels="scanner", render=True)
    np.testing.assert_array_equal(pos, expected)
    assert stats["endpoints"] == earlier["endpoints"]
    with pytest.raises(ValueError, match="linear field"):
        raw.auto(codes, info["geometry"], fixture(tmp_path), bound_signal=signal*.9)
    with pytest.raises(ValueError, match="flat fields"):
        raw.field(stack, stock="pro-image", calibration=("roll", base, dict(flat=True)))


def test_air_path_ignores_edges_uses_pulse_and_rejects_missing_maps():
    stock = json.loads(Path("research/kodak_station.json").read_text())["stocks"]["ultramax"]
    maps = np.ones((512, 768, 3), np.float32)
    air = np.array([.48, 2.61, 3.94])
    params = dict(stock="ultramax", calibration=("air", air, {}), crop=(10, 10, 80, 60),
                  registration=dict(shifts=dict.fromkeys("RGB", [0., 0.])), white_line=True)
    image = np.full((90, 120, 3), air*stock["camera_base"], np.float32)
    with pytest.raises(ValueError, match="Dock"):
        raw.field(image, **params)
    signal, _ = raw.field(image, gains=maps, **params)
    np.testing.assert_allclose(signal[0, 0], 17406*np.array(stock["scanner_base"]), rtol=1e-6)
    image[:7] *= .01
    again, _ = raw.field(image, gains=maps, **params)
    np.testing.assert_array_equal(signal, again)
    bigger, _ = raw.field(image*1.05, gains=maps, **dict(params, calibration=("air", air*1.05, {})))
    np.testing.assert_allclose(signal, bigger, rtol=2e-6)


@pytest.mark.parametrize("factor", [4, 8])
def test_continuous_upper_includes_exact_integer_replays(factor):
    from research.rgb_preview import scanner_measurement

    rng = np.random.default_rng(785)
    cfg = dict(_tone_setup(None, False), Gray=[128, 94, 92, 90])
    rect = (8, 5, 105, 89)
    for low, high in [(1., 240.), (20., 13000.), (3800., 5500.)]:
        field = rng.uniform(low, high, (97, 125, 3))
        field[:12, :21] = high*2
        field[40:66, 55:77] = low
        upper = None
        for k in range(12):
            gain = np.full(3, envelope.GAIN[k]) if k < 2 else np.exp2(rng.uniform(-4, 1, 3))
            pedestal = np.array([128., 0., 35.]) if k < 2 else rng.uniform(0, 128, 3)
            codes = np.rint(np.sqrt(16383*np.minimum(16383, field*gain+pedestal))).astype(np.uint16)
            measured, info = scanner_measurement(codes, rect, {}, factor=factor)
            if upper is None:
                upper = envelope.ceiling(field, factor, info["preview_meter_xywh"], field, intervals=47)
            actual = _tables(cfg, measured)[np.arange(3), codes] >> 6
            assert np.all(actual <= upper)


def test_bad_inputs():
    x = np.ones((60, 60, 3), np.float32)
    with pytest.raises(ValueError, match="reduction"):
        envelope.ceiling(x, 2, None, x)
    with pytest.raises(ValueError, match="expected"):
        envelope.ceiling(-x, 4, None, x)
    with pytest.raises(ValueError, match="invalid"):
        raw.encode(-x)
    with pytest.raises(ValueError, match="pulse ratios"):
        measure([], [1., np.nan, 1.])
    with pytest.raises(ValueError, match="flat fields"):
        measure([], [1., 1., 1.])


def test_binding_reference_to_actual_capture(tmp_path):
    folder = tmp_path/"dock-cache"
    folder.mkdir()
    files = [tmp_path/f"a__seq{k}.ARW" for k in "RGB"]
    for path in files:
        path.touch()
    red = files[0].name
    roll = dict(film_stock="kodak-ultramax-400", seq_triples={red: [p.name for p in files]},
                light=dict(applied_us={red: dict(r=8, g=16, b=4)}))
    ref = dict(flat_us=[1, 2, 1], scan_us=[7, 15, 3],
               flat_raw=[f"/old/flat__seq{c}.arw" for c in "RGB"])
    light = {red: dict(session_id="a", applied_us=[8, 16, 4], reference_at_capture=ref)}
    active = dict(ref, session_id="a", flat_camera=dict(model="ILCE-7CR"))
    for name, record in zip(["roll", "dock-capture-light", "dock-capture-ref"], [roll, light, active]):
        (folder/f"{name}.json").write_text(json.dumps(record))
    paths, ratios = raw.dock_record(files[::-1])
    assert paths[0] == tmp_path/"flatfield"/"flat__seqR.arw"
    np.testing.assert_array_equal(ratios, [8, 8, 4])
    for replacement in [dict(session_id="stale"), dict(flat_us=[3, 3, 3]), dict(flat_raw=["another"])]:
        (folder/"dock-capture-ref.json").write_text(json.dumps(dict(active, **replacement)))
        with pytest.raises(ValueError, match="inconsistent"):
            raw.dock_record(files)


def test_real_dock_records_when_available():
    index = os.environ.get("FILM_METER_INDEX")
    if not index or not (Path(index).parent/"private/sets.json").is_file():
        pytest.skip("needs local archive")
    entries = json.loads((Path(index).parent/"private/sets.json").read_text())
    for k in [*range(38, 76), *range(78, 94)]:
        r = entries[str(k)]
        files = [r[c] for c in "RGB"]
        if not Path(files[0]).is_file():
            pytest.skip("drive not mounted")
        flats, ratio = raw.dock_record(files)
        expected = entries["77" if k < 78 else "95"]
        assert flats == [Path(expected[c]) for c in "RGB"]
        np.testing.assert_allclose(ratio, [8., 121035/15129, 33701/4213])
