"""Complete-domain checks against retained independent native captures."""

import hashlib

import numpy as np
import pytest

from flexcolor import scanner_render as renderer
from flexcolor.inversion import c519_plain_rgb_luts


@pytest.mark.parametrize("curve", [0, 2, 4])
def test_generated_raw_curve_matches_every_native_word(curve):
    captured = (
        renderer.decode_film_curve_2_lut0() if curve == 2
        else renderer.decode_lut0(renderer._LUT0_B85)
    )
    generated = renderer.x5_949_lut0(curve)
    np.testing.assert_array_equal(generated, captured)
    assert generated.shape == (65536,)
    assert not generated.flags.writeable


@pytest.mark.parametrize("portra", [False, True])
def test_generated_color_tail_matches_every_native_word(portra):
    encoded = (
        renderer._PORTRA_GRADATIONS_GAMMA_2_2_RGB_LUTS_B85 if portra
        else renderer._FILMTYPE_2_GAMMA_2_2_RGB_LUTS_B85
    )
    digest = (
        renderer.PORTRA_GRADATIONS_GAMMA_2_2_RGB_LUT_SHA256 if portra
        else renderer.FILMTYPE_2_GAMMA_2_2_RGB_LUT_SHA256
    )
    captured = renderer.decode_rgb_luts(encoded, digest, signed_deltas=portra)
    generated = renderer.c519_rgb_luts(
        2.2, film_type=1 if portra else 2, portra_gradations=portra,
    )
    np.testing.assert_array_equal(generated, captured)
    assert generated.shape == (3, 16384)
    assert not generated.flags.writeable


def test_raw_constructor_failure_cannot_enter_renderer(monkeypatch):
    renderer.x5_949_lut0.cache_clear()
    monkeypatch.setattr(renderer, "raw_lut", lambda curve: np.zeros(65536, dtype=np.uint16))
    try:
        with pytest.raises(ValueError, match="differs from native reference"):
            renderer.x5_949_lut0(2)
    finally:
        renderer.x5_949_lut0.cache_clear()


def test_generated_enhanced_shadow_matches_every_native_word():
    captured = renderer.decode_rgb_luts(
        renderer._ENHANCED_SHADOW_RGB_LUTS_B85,
        renderer.ENHANCED_SHADOW_RGB_LUT_SHA256,
    )
    generated = renderer.c519_rgb_luts(2.2, enhanced_shadow=True)
    np.testing.assert_array_equal(generated, captured)
    assert not generated.flags.writeable
    assert hashlib.sha256(generated.astype("<u2", copy=False).tobytes()).hexdigest() == (
        "0ae192e76ece3c95433b4effd15ee593a3f9f98b859b22bd452a562f974c1cdc"
    )


@pytest.mark.parametrize("gamma, enhanced", [(2.0, True), (2.2, 1)])
def test_enhanced_shadow_generator_keeps_proven_boundary(gamma, enhanced):
    with pytest.raises(ValueError, match="EnhancedShadow"):
        c519_plain_rgb_luts(gamma, enhanced_shadow=enhanced)


def test_portra_constructor_failure_cannot_enter_renderer(monkeypatch):
    renderer._build_c519_portra_rgb_luts.cache_clear()
    renderer.c519_rgb_luts.cache_clear()
    monkeypatch.setattr(
        renderer, "_c519_four_point_lut",
        lambda *args: np.arange(16384, dtype=np.uint16),
    )
    try:
        with pytest.raises(ValueError, match="differs from native reference"):
            renderer.c519_rgb_luts(2.2, portra_gradations=True)
    finally:
        renderer._build_c519_portra_rgb_luts.cache_clear()
        renderer.c519_rgb_luts.cache_clear()
