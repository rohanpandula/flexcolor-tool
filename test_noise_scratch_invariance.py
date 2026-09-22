"""All-uint16 acceptance proof for the native one-past-scratch sample."""
import numpy as np
import pytest

from flexcolor.scanner_noise import (
    _scratch_acceptance_interval, _unaligned_feature, reduce_unaligned,
)
from flexcolor.scanner_fff import UnsupportedFFF
from flexcolor.scanner_render import rebuild_native_descriptor


@pytest.mark.parametrize('seed,base', [(0, 0), (1, 1024), (2, 32740), (3, 65500)])
def test_interval_equals_exhaustive_uint16_acceptance(seed, base):
    rng = np.random.default_rng(seed)
    pixels = (base + rng.integers(0, 35, (58, 100))).tolist()
    y, x = 35, 63
    target = _unaligned_feature(pixels, 21, 47, 'right')
    word = np.arange(65536, dtype=np.int64)
    # Independent vectorized expression for the odd/odd candidate. All other
    # neighbors are fixed; the southeast word is the only unknown input.
    center = pixels[y][x]
    vertical = (pixels[y-1][x] + pixels[y+1][x] + 1) >> 1
    horizontal = (pixels[y][x-1] + pixels[y+1][x-63] + 1) >> 1
    axial = (vertical + horizontal + 1) >> 1
    left = (pixels[y-1][x-1] + pixels[y+1][x-1] + 1) >> 1
    right = (pixels[y][x-63] + word) >> 1
    diagonal = (left + right + 1) >> 1
    smooth = (((center + diagonal + 1) >> 1) + axial + 1) >> 1
    accepted = ((abs((axial >> 1) - target[0]) < 11)
                & (np.abs((diagonal >> 1) - target[1]) < 11)
                & (abs((center >> 1) - target[2]) < 30)
                & (np.abs((smooth >> 1) - target[3]) < 10))
    interval = _scratch_acceptance_interval(pixels, y, x, target)
    predicted = np.zeros(65536, dtype=bool)
    if interval is not None:
        predicted[slice(*interval)] = True
    assert np.array_equal(predicted, accepted)


def test_captured_low_pattern_rejects_unknown_heap_sample():
    y, x = np.indices((34, 50), dtype=np.uint32)
    mosaic = (1024 + (7*x + 13*y) % 41).astype(np.uint16)
    descriptor = rebuild_native_descriptor(mosaic, (50, 34, 4, 4, 4, 4))
    before = descriptor.copy()
    with pytest.raises(UnsupportedFFF, match='allocation-dependent scratch sample'):
        reduce_unaligned(descriptor)
    assert np.array_equal(descriptor, before)


def test_constant_plane_is_invariant_despite_candidate_membership():
    source = np.full((58, 74), 1024, dtype=np.uint16)
    assert np.array_equal(reduce_unaligned(source), source)


def test_public_cli_rejects_allocation_dependent_input_without_writing(tmp_path):
    from flexcolor.cli import main
    from test_scanner_fff import build_synthetic_fff

    y, x = np.indices((34, 50), dtype=np.uint32)
    source, output = tmp_path / 'noise.fff', tmp_path / 'output.tif'
    build_synthetic_fff(source, width=50, height=34, margins=(4, 4, 4, 4),
                        mosaic=(1024 + (7*x + 13*y) % 41).astype(np.uint16))
    with pytest.raises(SystemExit, match='allocation-dependent scratch sample'):
        main(['fff', str(source), '-o', str(output)])
    assert not output.exists()
