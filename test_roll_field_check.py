"""Prove the edge score resists a frame-specific perturbation."""
import numpy as np
import pytest

from research.roll_field_check import score


def test_roll_reference_leaves_each_frame_out_and_excludes_center():
    data = np.ones((3, 13, 3, 3), dtype=float)
    data[0, :, 0] = 1.1
    data[1, :, 0] = 1.2
    data[2, :, 0] = 1.3
    data[:, :, 2] = .65
    data[:, 6] = 1
    report = score(data)
    assert report["frames_improved_over_raw"] == [0, 3, 0, 2]
    assert report["median_percent"] == [20., 0., 35., 12.]
    assert report["p95_percent"][-1] == round((1.3/1.15-1)*100, 4)
    with pytest.raises(ValueError):
        score(data[:2])
