"""Controls for finding possible clear film without camera metadata."""

import numpy as np
import pytest

from flexcolor.film_rim import find_film_rim


def _negative(*, left=30, right=12, width=32, height=640, length=1024):
    rng = np.random.default_rng(83)
    base = np.array([0.32, 0.38, 0.14], dtype=np.float32)
    image = rng.uniform(0.1, 0.85, (height, length, 3)).astype(np.float32) * base
    image[:, :left] = image[:, length-right:] = 0
    for start in (left, length-right-width):
        image[:, start:start+width] = base * rng.uniform(
            0.975, 1.025, (height, width, 3),
        )
    return image, base


@pytest.mark.parametrize("rotation", [0, 1, 2, 3])
@pytest.mark.parametrize("left,right", [(4, 46), (36, 0)])
def test_opposite_strips_follow_image_orientation_and_holder_shift(rotation, left, right):
    src, base = _negative(left=left, right=right, length=1280)
    image = np.rot90(src, rotation)
    original = image.copy()
    x, y, w, h = find_film_rim(image)
    assert all(type(c) is int for c in (x, y, w, h))
    assert x >= 0 and y >= 0 and x+w <= image.shape[1] and y+h <= image.shape[0]
    patch = image[y:y+h, x:x+w]
    np.testing.assert_allclose(np.median(patch, axis=(0, 1)), base, rtol=0.01)
    assert (patch > 0.95 * base).all()
    np.testing.assert_array_equal(image, original)


def test_unrelated_peak_inside_the_scene_is_ignored():
    image, _ = _negative()
    image[390:420, 500:530] = 1
    x, y, w, h = find_film_rim(image)
    assert x+w <= 62 or x >= 980


@pytest.mark.parametrize("case", [
    "single", "local", "neutral", "cast", "different-exposure", "dark", "dim",
    "clipped", "one-clipped", "noise", "gradient", "no-transition", "blank",
])
def test_rejects_weak_or_conflicting_evidence(case):
    image, base = _negative()
    left = image[:, 30:62]
    right = image[:, 980:1012]
    if case == "single":
        left[:] = 0
    elif case == "local":
        # Two scene highlights near opposite edges are insufficient.
        left[:220] = right[:220] = left[420:] = right[420:] = 0.05
    elif case == "neutral":
        left[:] = right[:] = 0.45
    elif case == "cast":
        left[..., 2] *= 1.14
    elif case == "different-exposure":
        left[:] *= 1.40
    elif case == "dark":
        left[:] = right[:] = [0.002, 0.003, 0.001]
    elif case == "dim":
        left[:] = right[:] = 0.6 * base
    elif case == "clipped":
        left[..., 0] = 1
    elif case == "one-clipped":
        right[320, 16, 1] = 0
    elif case == "noise":
        left[::2] *= 0.85
        left[1::2] *= 1.15
    elif case == "gradient":
        left[300:320] *= 0.91
    elif case == "no-transition":
        left[:] = image[:, 62:200] = base
    elif case == "blank":
        image[:] = base
    assert find_film_rim(image) is None


@pytest.mark.parametrize("width", [6, 120])
def test_rejects_line_or_broad_area(width):
    image, _ = _negative(width=width)
    assert find_film_rim(image) is None


@pytest.mark.parametrize("bad", [np.nan, np.inf, -0.1, 1.1])
def test_rejects_invalid_linear_values(bad):
    image, _ = _negative()
    image[0, 0, 0] = bad
    assert find_film_rim(image) is None


def test_rejects_integer_or_inadequate_data():
    assert find_film_rim(np.zeros((10, 10, 3), np.float32)) is None
    assert find_film_rim(np.zeros((400, 400), np.float32)) is None
    assert find_film_rim(np.zeros((400, 400, 3), np.uint16)) is None


def test_adjacent_film_strips_require_agreement():
    from flexcolor.film_rim import measure_film_rim
    image, base = _negative()
    image[:, 980:] = 0
    image[0:15] = 0
    image[15:37] = base
    rim = measure_film_rim(image)
    assert rim.evidence == "adjacent edges"
    assert rim.bounds[0] >= 62 and rim.bounds[1] >= 37
    image[15:37, :, 2] *= 1.13
    assert measure_film_rim(image) is None
    assert measure_film_rim(image, base[[0, 2]] / base[1]) is None
