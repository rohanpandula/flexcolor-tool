import json

import numpy as np
import pytest

from flexcolor.inversion import LinearRGB
from research import sony_roll
from test_film_rim import _negative


def test_roll_checks_camera_ratios_instead_of_copying_exposure(tmp_path, monkeypatch, capsys):
    for name in ("a.ARW", "b.arw", "c.ARW", "d.ARW", "e.ARW", "f.ARW", "unrelated.jpg"):
        (tmp_path / name).touch()
    data, base = _negative()
    model = {"camera_model": "sony ilce-7cr"}

    def load(path):
        if path.stem == "d":
            return LinearRGB(data, "camera-native", {"camera_model": "other"})
        if path.stem == "e":
            raise ValueError("cannot decode")
        if path.stem == "f":
            return LinearRGB(np.zeros_like(data), "camera-native", model)
        exposure = {"a": 1, "b": .5, "c": 1.25}[path.stem]
        return LinearRGB(data * exposure, "camera-native", model)

    monkeypatch.setattr(sony_roll, "load_raw_linear", load)
    sony_roll.main([str(tmp_path)])
    result = json.loads(capsys.readouterr().out)
    assert result["frames"] == 6 and result["two_edges"] == 3
    np.testing.assert_allclose(result["rim_color"], base[[0, 2]] / base[1], rtol=.005)
    assert result["option"].startswith("--rim-color ")
    assert all("reason" in m for m in result["measurements"][-3:])
    assert len(list(tmp_path.iterdir())) == 7


@pytest.mark.parametrize("ratios", [[], [[.8, .4]] * 2, [[.8, .4], [.8, .4], [.8, .45]]])
def test_roll_color_refused_if_inconsistent_or_insufficient(ratios):
    summary = sony_roll.summarize([{"rg_bg": r} for r in ratios])
    assert summary["rim_color"] is None and "option" not in summary
    assert summary["reason"]


def test_no_arws_is_an_error(tmp_path):
    with pytest.raises(SystemExit):
        sony_roll.main([str(tmp_path)])
