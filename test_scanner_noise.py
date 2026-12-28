import numpy as np
import pytest

from flexcolor import scanner_noise


def _descriptor(shape, case):
    y, x = np.indices(shape, dtype=np.int64)
    if case == "high-entropy":
        return (
            (x * 40503 + y * 27611 + x * y * 7919 + 36440) & 0xFFFF
        ).astype(np.uint16)
    return (
        32768 + ((x * 11 + y * 7 + x * y * 3) % 121) - 60
    ).astype(np.uint16)


_LARGE_PLANES = (
    pytest.param((112, 128), "near-threshold", marks=pytest.mark.slow),
    pytest.param((112, 136), "high-entropy", marks=pytest.mark.slow),
    pytest.param((272, 352), "high-entropy", marks=pytest.mark.slow),
)


@pytest.mark.parametrize(
    ("shape", "case"),
    (
        ((56, 72), "near-threshold"),
        ((80, 112), "high-entropy"),
        *_LARGE_PLANES,
    ),
)
def test_vector_aligned_matches_scalar_reference(shape, case):
    source = _descriptor(shape, case)
    frozen = source.copy()

    expected = scanner_noise._reduce_aligned_scalar(source)
    actual = scanner_noise.reduce_aligned(source)

    assert np.array_equal(actual, expected)
    assert np.array_equal(source, frozen)
    assert actual.dtype == np.dtype(np.uint16)


@pytest.mark.parametrize(
    ("shape", "case"),
    (
        ((56, 72), "high-entropy"),
        ((58, 74), "near-threshold"),
        ((80, 112), "high-entropy"),
        ((82, 114), "near-threshold"),
        ((84, 116), "high-entropy"),
        ((82, 118), "near-threshold"),
        ((82, 120), "high-entropy"),
        *_LARGE_PLANES,
    ),
)
def test_vector_unaligned_matches_scalar_reference(shape, case):
    source = _descriptor(shape, case)
    frozen = source.copy()

    expected = scanner_noise._reduce_unaligned_scalar(source)
    # This reference reproduces the historical adjacent-allocation emulator.
    actual = scanner_noise.reduce_unaligned(source, require_scratch_invariance=False)

    assert np.array_equal(actual, expected)
    assert np.array_equal(source, frozen)
    assert actual.dtype == np.dtype(np.uint16)


@pytest.mark.parametrize("width", (72, 74, 112, 114, 116, 128, 136, 352))
def test_vector_unaligned_strip_matches_scalar_reference(width):
    source = _descriptor((42, width), "near-threshold")

    expected = scanner_noise._reduce_unaligned_strip_scalar(source)
    actual = scanner_noise.reduce_unaligned_strip(source)

    assert np.array_equal(actual, expected)
