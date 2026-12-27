import numpy as np
import pytest

from research.rgb_fields import check


def make_field(seed):
    rng = np.random.default_rng(seed)
    fields = rng.uniform(.2, .4, size=(40, 60, 3, 3))
    for i in range(3):
        fields[:, :, i, i] += .12
    ref = fields @ [.3, .4, .1]
    return [(a, np.zeros((40, 60), bool), dict(camera="sony ilce-7cr", dominant=d, crop={}))
            for a, d in zip([*np.moveaxis(fields, -1, 0), ref], "RGBG")]


def test_prediction_uses_only_training_left_and_independent_test_right():
    train = make_field(0)
    test = make_field(1)
    train[-1][0][:, 30:] = .55
    test[-1][0][:, :30] = .75
    metrics = check(train, test)
    assert metrics["weights"] == [.3, .4, .1]
    assert metrics["three_fields"]["p95_pct"] == [0.] * 3
    assert min(metrics["one_green_field"]["median_pct"]) > 0
    test[0][1][:, 30:] = True
    with pytest.raises(ValueError, match="few usable"):
        check(train, test)


def test_nonpositive_field_fit_is_rejected():
    train = make_field(22)
    train[-1][0][:] = np.stack([item[0] for item in train[:3]], axis=3) @ [-.1, .5, .2]
    with pytest.raises(ValueError, match="positive"):
        check(train, make_field(31))
