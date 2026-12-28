"""Camera response checks with no dependencies on the private RAW archive."""
import json
from pathlib import Path

import numpy as np
import pytest

from research import fit_rgb_groups as groups


def capture(i, *, model=groups.SONY, label="frame", ratio=None):
    # Alternate named and inferred sources on each day. Day 1 and day 2
    # differ by exactly three percentage points in one of six ratios.
    day = i // 3 + 1
    if ratio is None:
        ratio = .1 + (day - 1) * .03
    return {
        "frame": str(i + 1),
        "group": f"private {i % 2} 2020-01-{day:02d} {label}",
        "description": "named " + label,
        "check": "full RAW tiles",
        "rgb": {k: f"/private/{model}/{i}/{k}" for k in "RGB"},
        "measurement": {
            "camera": model, "measured_order": "RGB",
            "usable_tiles": 50, "center_tiles": 100,
            "channels_by_light": [[1, ratio, .02], [.16, 1, .42], [.03, .24, 1]],
            "center_diagonal": [.1 + i / 100, .2, .3],
        },
    }


def test_day_split_screens_training_only_and_omits_identifiers():
    rows = [capture(i) for i in range(6)]
    data = groups.fit(rows)
    camera = data["cameras"][groups.SONY]
    assert camera["validation"]["fold_n"] == [3, 3]
    # Training on only one day must learn the wrong ratio on the other.
    assert camera["validation"]["frame_mae_pp"]["screened_median"]["mean"] == .5
    assert camera["validation"]["screened_matrix_fold_range"][0][1] == .03
    assert camera["matrix"][0][1] == .115
    assert "private" not in json.dumps(data) and "2020-" not in json.dumps(data)

    rows += [capture(6, label="flat", ratio=.7), capture(7, ratio=.8)]
    camera = groups.fit(rows)["cameras"][groups.SONY]
    assert camera["n"] == 8 and camera["fit_n"] == 6
    assert camera["excluded"].keys() == {"flat", "response_outlier"}
    assert camera["validation"]["fold_n"] == [3, 3, 1]
    assert camera["validation"]["frame_mae_pp"]["screened_median"]["max"] > 10
    assert camera["matrix"][0][1] == .115


def test_light_signal_model_is_column_specific_and_bounded():
    rows = [capture(i, model=groups.FUJI, ratio=.12) for i in range(18)]
    for row in rows:
        m = row["measurement"]
        m["channels_by_light"][1][0] = .16 + .003 / m["center_diagonal"][0]
    rows.append(capture(18, model=groups.FUJI, label="test", ratio=.4))
    camera = groups.fit(rows)["cameras"][groups.FUJI]
    assert camera["validation"]["fold_n"] == [9, 9]
    assert camera["excluded"]["test"]["n"] == 1
    trend = camera["inverse_signal_trial"]
    assert trend["slope"][1][0] == pytest.approx(.003)
    assert trend["slope"][0][1] == 0
    model = tuple(np.array(trend[k]) for k in ("base", "slope", "inverse_min", "inverse_max"))
    predicted = groups._predict(model, np.array([[1e-8, .2, .3]]))
    assert predicted[0, 1, 0] == pytest.approx(.16 + .003 * trend["inverse_max"][0])
    assert predicted[0, 0, 1] == .12


def test_bad_inputs_do_not_become_calibration_or_duplicate_evidence():
    rows = [capture(i) for i in range(6)]
    with pytest.raises(ValueError, match="at least two blocks"):
        groups.fit(rows[:3])
    with pytest.raises(ValueError, match="repeated exposure"):
        groups.fit(rows + rows[:1])
    duplicate = capture(8)
    duplicate["measurement"] = rows[0]["measurement"]
    with pytest.raises(ValueError, match="repeated measurement"):
        groups.fit(rows + [duplicate])
    for bad, error in [
        ({"usable_tiles": 49}, "half"),
        ({"measured_order": "GRB"}, "RGB"),
        ({"center_diagonal": [1, np.nan, .2]}, "positive"),
        ({"channels_by_light": np.eye(3) * 1.1}, "normalized"),
    ]:
        row = capture(6)
        row["measurement"].update(bad)
        with pytest.raises(ValueError, match=error):
            groups.fit(rows + [row])


def test_published_counts_and_validation_coverage():
    data = json.loads(Path(groups.__file__).with_name("rgb_group_fit.json").read_text())
    for model, n, fit_n, tested in [(groups.SONY, 208, 187, 206), (groups.FUJI, 37, 36, 36)]:
        camera = data["cameras"][model]
        assert (camera["n"], camera["fit_n"]) == (n, fit_n)
        assert fit_n + sum(e["n"] for e in camera["excluded"].values()) == n
        assert sum(camera["validation"]["fold_n"]) == tested
        assert np.allclose(np.diag(camera["matrix"]), 1)
        assert np.linalg.cond(camera["matrix"]) < 3


def test_swap_camera_control():
    sony = [capture(i, ratio=.18) for i in range(6)]
    fuji = [capture(i, model=groups.FUJI, ratio=.12) for i in range(18)]
    for profile in groups.fit(sony+fuji)["cameras"].values():
        metrics = profile["validation"]
        assert metrics["frame_mae_pp"]["screened_median"]["median"] == 0.
        assert metrics["other_camera_mae_pp"]["median"] == 1.
