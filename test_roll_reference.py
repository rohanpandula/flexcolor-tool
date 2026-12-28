"""Checks for the leave-one-out camera-film reference."""
import csv
import json
import os

import numpy as np
import pytest

from research.roll_reference import reference


SONY = "sony ilce-7cr"
FUJI = "fujifilm gfx100 ii"
FIRST = "Sony named 2026-12-07-01"
SECOND = "Sony named 2026-12-07-02"
PRO_IMAGE = "Fuji Pro Image 100"
FIELDS = ["Set", "Camera", "Group", "Automatic base status", "Per-light R",
          "Per-light G", "Per-light B", "Relative flat fields applied"]


def rows(n=7):
    return [[i, SONY, FIRST, "multiple agreeing edges", .2, .4, .3, "yes"]
            for i in range(1, n+1)]


def write(tmp_path, data):
    path = tmp_path/"meter-index.csv"
    with path.open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerows([FIELDS, *data])
    return path


def test_target_excluded_and_whole_rgb_rows_rejected(tmp_path):
    data = rows(9)
    data[0][4:7] = [.75, .81, .23]
    data[1][3] = "single edge, unconfirmed"
    data[2][4:7] = [.2, .4, .8]
    data[3][3:] = ["fallback", "", "", "", "no"]
    data[4][2] = SECOND
    index = write(tmp_path, data)
    before = index.read_bytes()
    base, details = reference(index, 1, SONY, True)
    np.testing.assert_allclose(base, [.2, .4, .3])
    assert index.read_bytes() == before
    assert details["target_set"] == 1
    assert details["candidates"] == 6
    assert details["inliers"] == 5
    assert details["rejected_sets"] == [3]
    assert (details["multiple_edges"], details["single_edges"]) == (4, 1)
    json.dumps(details, allow_nan=False)
    data[0][4:7] = [.1, .1, .1]
    again, report = reference(write(tmp_path, data), 1, SONY, True)
    np.testing.assert_array_equal(again, base)
    assert report == details


def test_median_in_log_space_when_target_had_no_measurement(tmp_path):
    data = rows()
    data[0][3:] = ["fallback", "", "", "", "no"]
    for row in data[1:4]:
        row[4] = .205
    base, info = reference(write(tmp_path, data), 1, SONY, True)
    assert info["inliers"] == 6
    np.testing.assert_allclose(base, [np.sqrt(.2*.205), .4, .3], atol=0, rtol=1e-12)
    with pytest.raises(ValueError, match="flat"):
        reference(write(tmp_path, data), 1, SONY, False)


def test_group_and_signal_space(tmp_path):
    data = rows()
    for row in data:
        row[1:3], row[7] = [FUJI, PRO_IMAGE], "no"
    index = write(tmp_path, data)
    assert reference(index, 1, FUJI, False)[1]["inliers"] == 6
    for args in [(1, SONY, False), (1, FUJI, True), (80, FUJI, False),
                 (True, FUJI, False), (1, FUJI, "no")]:
        with pytest.raises(ValueError):
            reference(index, *args)
    for row in data:
        row[2] = "Fuji A/B test"
    with pytest.raises(ValueError, match="named"):
        reference(write(tmp_path, data), 1, FUJI, False)


@pytest.mark.parametrize(("which", "column", "value"), [
    (1, 0, 1), (1, 1, FUJI), (1, 4, "nan"), (1, 5, 0), (1, 6, 1),
    (1, 7, "no"), (0, 7, "no"), (0, 3, "capture rejected"),
])
def test_bad_donor_or_invalid_target(tmp_path, which, column, value):
    data = rows()
    data[which][column] = value
    with pytest.raises(ValueError):
        reference(write(tmp_path, data), 1, SONY, True)


def test_unstable_or_insufficient_roll(tmp_path):
    with pytest.raises(ValueError, match="five"):
        reference(write(tmp_path, rows(5)), 1, SONY, True)
    split = rows(11)
    for row in split[-4:]:
        row[4] = .32
    with pytest.raises(ValueError, match="consistent"):
        reference(write(tmp_path, split), 1, SONY, True)
    spread = rows(11)
    for row in spread[-5:]:
        row[4] *= 2**.08
    with pytest.raises(ValueError, match="spread"):
        reference(write(tmp_path, spread), 1, SONY, True)


def test_actual_roll_index():
    path = os.environ.get("FILM_METER_INDEX")
    if not path:
        pytest.skip("requires the private 245-set film meter index")
    with open(path, encoding="utf-8-sig", newline="") as f:
        data = list(csv.DictReader(f))
    assert len(data) == 245
    accepted = []
    for row in data:
        k, camera = int(row["Set"]), row["Camera"]
        if k in (1, 3, 10, 77) or k > 93:
            with pytest.raises(ValueError):
                reference(path, k, camera, camera == SONY)
            continue
        base, info = reference(path, k, camera, camera == SONY)
        accepted.append(k)
        assert info["inliers"] >= 14
        assert max(info["mad_stops"]) < .011
        if k in (74, 75):
            np.testing.assert_allclose(base, [.226162, .40291, .345415])
            assert info["rejected_sets"] == [44]
    assert len(accepted) == 88
