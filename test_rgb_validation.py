"""No private paths, camera files or scanner profiles needed."""
import numpy as np
import pytest

from research import scanner_encoding as encoding, rgb_validation as rgb


def exposures():
    matrix = np.array([[1., .08, .02], [.16, 1., .42], [.03, .24, 1.]])
    diag = np.random.default_rng(227).uniform(.04, .6, (10, 10, 3))
    return [(diag[:, :, j, None] * matrix[:, j], np.zeros((10, 10), bool),
             {"camera": "synthetic", "tile": 64, "crop": {"left": 0}}) for j in range(3)]


def test_matrix_recovers_synthetic_lights_and_masks_any_clipped_site():
    stack = exposures()
    stack[1][1][3, 3] = True
    stack[0][0][4, 4] = 0
    first, signal = rgb.frame_tiles(stack)
    assert first["usable_tiles"] == 34 and first["center_tiles"] == 36
    second = rgb.frame_tiles(exposures())
    result = rgb.score_split([first], [second])
    assert result["fit"]["p95_pct"] == [0., 0., 0.]
    assert min(result["no_separation"]["median_pct"]) > 0
    assert signal.shape == (34, 3, 3)
    with pytest.raises(ValueError, match="separately"):
        rgb.score_split([dict(first, camera="other")], [second])


def test_mixed_exposures_clipping_and_duplicates_are_not_validation():
    stack = exposures()
    with pytest.raises(ValueError, match="capture order"):
        rgb.frame_tiles(stack[::-1])
    stack[1][1][:] = True
    record, signals = rgb.frame_tiles(stack)
    assert record["usable_tiles"] == len(signals) == 0
    with pytest.raises(ValueError, match="both sides"):
        rgb.score_split([record], [(record, signals)])
    item = {"rgb": {k: k for k in "RGB"}, "id": 1, "split": "train"}
    with pytest.raises(ValueError, match="repeated exposure"):
        rgb.analyze([item, dict(item, split="test")], lambda path: stack["RGB".index(path.name)])


def test_scanner_parity_control_and_empty_windows():
    controls = encoding.controls()
    for g, other in (("2.0", "2.2"), ("2.2", "2.0")):
        assert controls["1.0"][g]["imbalance"] == 0
        assert controls[g][g]["imbalance"] > .85
        assert abs(controls[g][other]["imbalance"]) < .1
        assert encoding.parity(np.array([1, 2]))[g]["imbalance"] is None
    assert encoding.MODELS[12] == "949" and encoding.MODELS[15] == "X5"


def test_aliases_and_renamed_copies_rejected():
    stack = exposures()
    records = [dict(id=1, split=split, rgb={k: split+k for k in "RGB"}) for split in ("train", "test")]

    def reader(path):
        return stack["RGB".index(path.name[-1])]

    with pytest.raises(ValueError, match="repeated frame id"):
        rgb.analyze(records, reader)
    records[1]["id"] = 2
    with pytest.raises(ValueError, match="repeated tile data"):
        rgb.analyze(records, reader)


def test_counterfactuals_must_share_a_crop_and_have_rgb14_codes():
    from research.midtone_check import measure
    a = np.full((6, 6, 3), 7000)
    b = a.copy()
    b[0, 0] = -1
    with pytest.raises(ValueError, match="RGB14"):
        measure(a, b, [{}, {}])
    with pytest.raises(ValueError, match="source crops"):
        measure(a, a, [{"crop_xywh": [0, 0, 6, 6]}, {"crop_xywh": [1, 0, 6, 6]}])
