"""Check the proxy experiment without requiring camera files or a local ICC."""

import json
import os
from pathlib import Path
import struct

import numpy as np
import pytest

from research import unpaired_spectra as experiment


SAVED = json.loads((Path(__file__).parent / "research/unpaired_spectra.json").read_text())


def test_null_direction_preserves_camera_signal_and_changes_another_observer():
    nm = np.arange(360, 791, 10)
    camera = experiment._normalized(np.exp(-0.5 * ((nm - np.array([[610], [530], [450]])) / 32) ** 2))
    other = experiment._normalized(np.exp(-0.5 * ((nm - np.array([[580], [540], [425]])) / 25) ** 2))
    a, b = experiment._pair(camera)
    for t in (a, b):
        assert np.all((t >= 0.009) & (t <= 0.441))
    np.testing.assert_allclose(camera @ a, camera @ b, atol=1e-12, rtol=0)
    assert np.max(abs(other @ (a - b))) > 0.001
    with pytest.raises(ValueError, match="independent"):
        experiment._pair(np.tile(camera[0], (3, 1)))


def test_float_fields_validate_grid_bounds_and_uniqueness():
    prefix = b"\x64test\xa3\x68interval\x0a\x66points\x98\x2c"
    samples = (b"\xfa" + struct.pack(">f", 0.25) + b"\xfb" + struct.pack(">d", 0.6)) * 22
    data = prefix + samples + b"\x65start\x19\x01\x68"
    np.testing.assert_array_equal(experiment._curves(data, b"test"), [0.25, 0.6] * 22)
    for invalid in (data + data, data[:-1] + b"\x69", prefix + samples[:-1],
                    data.replace(struct.pack(">f", 0.25), struct.pack(">f", float("nan")))):
        with pytest.raises(ValueError):
            experiment._curves(invalid, b"test")


def test_saved_predictions_show_chart_ambiguity():
    a, b = (SAVED["predictions"][name] for name in ("synthetic_a", "synthetic_b"))
    assert a["sony_rgb"] == b["sony_rgb"]
    pair = SAVED["synthetic_pair"]
    assert pair["max_fraction_of_base"] < 1
    assert pair["max_abs_sony_difference_below"] == 1e-12
    for key, diff, tol in (("d50_xyz", "abs_d50_difference", 1.1e-8),
                           ("predicted_chart_rgb_255", "abs_predicted_chart_difference_255", 1.1e-5)):
        np.testing.assert_allclose(abs(np.array(a[key]) - b[key]), pair[diff], atol=tol, rtol=0)
    assert min(pair["abs_d50_difference"]) > 0.01
    assert max(pair["abs_predicted_chart_difference_255"]) > 8


@pytest.mark.slow
def test_regenerate_with_explicit_local_inputs():
    settings, directory = os.getenv("FC_UNPAIRED_SETTINGS"), os.getenv("FLEXCOLOR_RE")
    if not settings or not directory:
        pytest.skip("set FC_UNPAIRED_SETTINGS and FLEXCOLOR_RE for the local experiment")
    pytest.importorskip("colour")
    assert experiment.report(settings, Path(directory) / "Flextight_X5_949.icc") == SAVED
