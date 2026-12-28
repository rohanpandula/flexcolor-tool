"""Check scanner-preview arithmetic against simple loops and real 3Fs."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from research import preview_reduction as pr


@pytest.mark.parametrize("factor", [4, 8])
def test_reduction_precision_and_alignment(factor):
    rng = np.random.default_rng(20261228)
    pixels = rng.integers(0, 16384, size=(19, 27, 3), dtype=np.uint16)
    pixels[:factor, :factor] = 16383
    original = pixels.copy()
    result = pr.reduce_rgb14(pixels, factor)
    assert result.dtype == np.uint16 and result.shape == (19 // factor, 27 // factor, 3)
    assert (result[0, 0] == 16383).all()
    for y, x, c in np.ndindex(result.shape):
        block = pixels[y * factor : (y + 1) * factor, x * factor : (x + 1) * factor, c]
        stride = factor // 4
        submeans = [
            int(block[j : j + stride, i : i + stride].sum()) // stride**2
            for j in range(0, factor, stride)
            for i in range(0, factor, stride)
        ]
        assert result[y, x, c] == sum(submeans) // 16
    np.testing.assert_array_equal(original, pixels)
    if factor == 8:
        assert np.any(result != pr._box(pixels[:16, :24], 8))


def test_reduction_rejects_unsupported_inputs():
    pixels = np.full((8, 8, 3), 2000, dtype=np.int32)
    for image in (pixels[:3], pixels[..., 0], -pixels, pixels * 9, pixels * 1.0):
        with pytest.raises(ValueError, match="RGB14"):
            pr.reduce_rgb14(image, 4)
    for factor in (2, 4.0, 16):
        with pytest.raises(ValueError, match="factor"):
            pr.reduce_rgb14(pixels, factor)


@pytest.mark.slow
def test_four_3f_reductions():
    samples = os.getenv("FC_PUBLIC_SAMPLES")
    genuine = os.getenv("FC_SUPERIA_SAMPLE")
    if not samples or not genuine:
        pytest.skip("requires the original four 3Fs")
    observed = pr.report(Path(samples), Path(genuine))
    assert observed == json.loads(Path(pr.__file__).with_suffix(".json").read_text())
    data = observed["files"]
    for name in ("color_negative.fff", "genuine-base-mode0.fff"):
        assert data[name]["proposed_mismatches"] == 0
        assert data[name]["repeated_2x_mismatches"] > 0
    for row in data.values():
        assert not row["expansion_mismatches"]
        assert not row["mismatched_blocks_outside_one_block_margin"]
        assert row["spatial_full_preview_delta"] == [0] * 6
