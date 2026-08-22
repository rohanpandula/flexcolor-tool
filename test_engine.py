#!/usr/bin/env python3
"""Day-6 engine stages recovered from FlexColor.dll.

Covers flexcolor/engine.py: CNegativeCurve, CSharpen family, vignetting,
raw color correction. Pure math — no FlexColor install needed.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from flexcolor import engine


def test_negative_curve_anchors():
    # Curve passes through (0,0), (a*64, b*64), (16383, 16383)
    a, b = 108.0, 145.1
    lut = engine.negative_curve_lut(a, b, sixteen=True)
    assert lut[0] == 0
    ai, bi = int(a * 64), int(b * 64)
    assert abs(int(lut[ai]) - bi) <= 1, (lut[ai], bi)
    assert abs(int(lut[16383]) - 16383) <= 1 or lut[16383] == 0x4000
    # monotone in the useful range
    body = lut[: 16000].astype(int)
    assert np.all(np.diff(body) >= 0)
    print("ok: negative curve anchors (a,b) and endpoint")


def test_negative_curve_slopes():
    a, b = 141.8, 124.0
    lut = engine.negative_curve_lut(a, b).astype(int)
    ai = int(a * 64)
    slope_left = lut[ai] - lut[ai - 1]
    slope_right = lut[ai + 1] - lut[ai]
    assert abs(slope_left - 1) <= 1 and abs(slope_right - 1) <= 2, (slope_left, slope_right)
    print("ok: negative curve unit slope at knee")


def test_negative_curve_8bit():
    lut8 = engine.negative_curve_lut(108.0, 145.1, sixteen=False)
    assert len(lut8) == 256
    assert int(lut8[int(108)]) in (145, 146)
    print("ok: 8-bit negative curve variant")


def test_sharpen_kernel():
    taps, radius, wsum = engine.sharpen_kernel(0.5)
    assert radius >= 1 and wsum == sum(taps) and len(taps) % 2 == 1
    # sigma -> inf approaches flat kernel; sigma small -> dominant center tap
    center = taps[radius]
    assert center == max(taps)
    big, _, _ = engine.sharpen_kernel(50.0)
    assert max(big) - min(big) < 200  # nearly flat at huge sigma
    print("ok: gaussian kernel shape")


def test_gate_lut():
    g = engine.gate_lut(640)  # USMDarkLimit=10 << 6
    assert g[0] == 0 and g[len(g) - 1] == 255
    r = max(640 >> 2, 128)
    assert g[640 - r - 1] == 0
    assert g[640] == 255
    mid = 640 - r // 2
    assert 0 < g[mid] < 255
    print("ok: gate soft-threshold ramp")


def test_tone_lut_continuity():
    lut = engine.tone_lut(640, 100).astype(int)  # pivot word, mode=100
    P = 640
    Q = min(max(engine.TONE_Q_SCALE / 200.0, 1000.0), 10000.0)
    assert abs(lut[P] - Q) <= 2, (lut[P], Q)
    assert abs(lut[16383] - 16383) <= 2
    # no wild discontinuities around the knee
    assert abs(lut[P + 1] - lut[P]) <= 6
    print("ok: tone LUT hits (P,Q) and endpoint")


def test_unsharp_noop_and_signal():
    rng = np.random.default_rng(7)
    img = rng.integers(4000, 12000, size=(24, 24, 3)).astype(np.uint16)
    out0 = engine.unsharp_mask(img, 0.5, amounts=(0.0, 0.0, 0.0))
    assert np.array_equal(out0, np.clip(img.astype(float), 0, 16383).astype(np.uint16))
    out = engine.unsharp_mask(img, 0.5, amounts=(1.5, 1.5, 1.5))
    assert out.dtype == np.uint16 and out.max() <= 16383
    print("ok: USM zero-amount passthrough + clamped response")


def test_unsharp_ycc_hue_preserve():
    rng = np.random.default_rng(3)
    img = rng.integers(4000, 12000, size=(16, 16, 3)).astype(np.uint16)
    out = engine.unsharp_mask(img, 0.4, luma_only=True)
    d = out.astype(int) - img.astype(int)
    per_pixel_equal = np.all(d == d[..., :1], axis=-1)
    assert per_pixel_equal.mean() > 0.9  # shared delta => hue preserved
    print("ok: Ycc luma-only delta shared across channels")


def test_vignette_dead_zone_and_monotone_bins():
    w = h = 801
    base16 = [8192 * k for k in range(1, 17)]
    slope32 = [((base16[min(k + 1, 15)] - base16[k]) << 16) //
               max(engine.RADIAL_BINS_R2[k] - (engine.RADIAL_BINS_R2[k - 1] if k else 0), 1)
               for k in range(16)]
    g = engine.vignette_gain_map(w, h, (400, 400), base16, slope32)
    assert abs(g[400, 400] - base16[0] / 8192.0) < 1e-6      # dead zone untouched
    assert g[400, 700] > g[400, 450]                          # grows with radius
    print("ok: vignette dead zone + radial growth")


def test_raw_color_identity_and_default():
    img = np.full((4, 4, 3), 8000, dtype=np.uint16)
    ident = engine.raw_color_correct(
        img, matrix=np.eye(3), gains=(1.0, 1.0, 1.0))
    assert np.array_equal(ident, img)
    out = engine.raw_color_correct(img)  # recovered defaults
    assert out.shape == img.shape and out.max() <= 16383
    print("ok: raw color matrix identity + default apply")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
    print(f"\n{len(fns)} tests passed")
