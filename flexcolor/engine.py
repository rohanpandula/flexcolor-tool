"""Engine stages recovered from FlexColor.dll beyond the tone path (Day 6).

Everything here works in the engine's internal domain: 16-bit samples holding
14-bit values (0..16383), interleaved RGB unless noted. Each function names the
vtable / method addresses it was recovered from.

Newly recovered stages:
- CNegativeCurve      per-channel quadratic negative->positive inversion curve
- CSharpen family     truncated-Gaussian unsharp mask w/ soft-threshold gate
                      and tone-response LUT (RGB and luma-only variants)
- CVignettingAnalysis piecewise-linear radial gain field (r^2 bins, Q16 slopes)
- CRawColorCorrection per-channel gains + 3x3 float matrix
"""
import math

import numpy as np

# ---------------------------------------------------------------------------
# Constants resolved from .rdata
KERNEL_SCALE = 10000.0        # double @0x70733680 (BuildKernel weight scale)
GATE_TONE_DIVISOR = 25500.0   # double @0x70734620 (gate*tone normalizer)
AMOUNT_DIVISOR = 100.0        # double @0x70733750 (percent -> factor)
TONE_Q_SCALE = 1638400.0      # 1.6384e6 in tone-LUT builder @0x7036d590
MAXV = 16383                  # 14-bit max
SIZE16 = 16384

# CNegativeCurve defaults written by the pipeline constructor (@0x702d5adb):
# floats stored at this+0x20 / this+0x24, per channel.
NEG_CURVE_DEFAULTS = (
    (108.0, 145.1),           # R   (0x42d70000, 0x4311199a)
    (141.8, 124.0),           # G   (0x430be666, 0x42f90000)
    (146.7, 90.4),            # B   (0x4312b333, 0x42b4cccd)
)
NEG_CURVE_DEFAULT_GENERIC = (128.0, 128.0)  # the i>3 fallback branch


# ---------------------------------------------------------------------------
# CNegativeCurve (vftable 0x707198fc; 16-bit builder @0x70266ac0,
# 8-bit builder @0x70266ca0)

def negative_curve_lut(a, b, sixteen=True):
    """Piecewise-quadratic inversion curve through (0,0), (a,b), (max,max).

    ``a``/``b`` are the floats stored at this+0x20/+0x24 in 8-bit-domain units.
    The 16-bit builder scales them by 64 into the 16384-entry LUT; the 8-bit
    builder uses them directly against 255. Unit slope at both anchors makes
    the segments C1-continuous.

    Overflow semantics are faithful to the binary: the 16-bit builder clamps
    right-segment overflow to 0x4000 and zeroes left-segment overflow; the
    8-bit builder zeroes both.
    """
    if sixteen:
        A, B = float(a) * 64.0, float(b) * 64.0
        top, size = 16383.0, SIZE16
    else:
        A, B = float(a), float(b)
        top, size = 255.0, 256

    if A <= 0.0:
        return np.arange(size, dtype=np.uint16 if sixteen else np.uint8)

    lut = np.empty(size, dtype=np.uint16 if sixteen else np.uint8)
    hi = top - A
    knee = ((top - B) - hi) / (hi * hi)          # right-segment curvature
    left_q = (A - B) / (A * A)                   # left-segment curvature
    left_l = 1.0 - (A + A - B - B) / A           # left-segment linear term

    ai = int(A)
    xs = np.arange(size, dtype=np.float64)
    # left segment: x < a
    xl = xs[:min(ai, size)]
    vl = left_q * xl * xl + left_l * xl
    bad = (vl <= 0.0) | (vl >= size)
    vl[bad] = 0.0
    lut[:len(xl)] = np.clip(np.floor(vl + 0.5), 0, size - 1).astype(lut.dtype)
    # right segment: x >= a
    xr = xs[ai:] - A
    vr = xr * knee * xr + xr + B
    bad = (vr <= 0.0) | (vr >= size)
    vr[~bad] = np.floor(vr[~bad] + 0.5)
    if sixteen:
        vr[bad] = 0x4000                          # clamp-high quirk
    else:
        vr[bad] = 0.0                             # zero quirk
    vr = np.where(vr < 0, 0, vr)
    lut[ai:] = np.clip(vr, 0, 0xFFFF if sixteen else 0xFF).astype(lut.dtype)
    return lut


def apply_negative_curve(img, curves=(None, None, None)):
    """Apply per-channel CNegativeCurve LUTs to a 14-bit RGB image."""
    out = img.copy()
    for c in range(3):
        a, b = curves[c] if curves[c] else NEG_CURVE_DEFAULTS[c]
        lut = negative_curve_lut(a, b, sixteen=True)
        safe = np.clip(out[..., c], 0, MAXV).astype(np.int64)
        mapped = lut[safe].astype(np.int64)
        mapped[mapped == 0x4000] = MAXV           # engine stores 0x4000; sane view clamps
        out[..., c] = mapped.astype(np.uint16)
    return out


# ---------------------------------------------------------------------------
# CSharpen family (vftables 0x7071f694 / 0x7071f6c8 / 0x7071f6a8)

def sharpen_kernel(sigma):
    """Truncated sampled Gaussian FIR kernel (CSharpen::BuildKernel).

    w[i] = round(exp(-(i/sigma)^2) * 10000) for i in -4..4, keeping weights
    > 1000; falls back to the 3-tap core if fewer than 3 survive.
    Returns (taps, radius, weight_sum).
    """
    taps = []
    for i in range(-4, 5):
        w = int(round(math.exp(-((i / sigma) ** 2)) * KERNEL_SCALE))
        if w > 1000:
            taps.append(w)
    if len(taps) < 3:
        taps = [int(round(math.exp(-((i / sigma) ** 2)) * KERNEL_SCALE))
                for i in (-1, 0, 1)]
    radius = (len(taps) - 1) // 2
    return taps, radius, sum(taps)


def _sep_blur(img, taps, radius, wsum):
    """Separable FIR blur with edge replication (the two ring passes)."""
    k = np.array(taps, dtype=np.float64)
    pad = np.pad(img.astype(np.float64),
                 ((radius, radius), (radius, radius), (0, 0)), mode="edge")
    tmp = np.empty_like(pad[:, : img.shape[1]])
    for x in range(img.shape[1]):
        tmp[:, x] = pad[:, x:x + len(k)] @ k
    out = np.empty_like(img, dtype=np.float64)
    for y in range(img.shape[0]):
        out[y] = tmp[y:y + len(k)].sum(axis=0) / wsum
    return out


def gate_lut(threshold_word):
    """Soft-threshold gate LUT_B[16384] (builder @0x7036d9a0).

    threshold_word is the value at this+0xBA (profile USMDarkLimit << 6).
    Knee width r = max(T>>2, 128); ramp 0 -> 255 between T-r and T.
    """
    T = int(threshold_word) & 0xFFFF
    r = T >> 2
    r = max(r, 128)
    d = np.arange(SIZE16)
    lutb = np.where(d < T - r, 0,
                    np.where(d < T, ((d - T + r) * 255) // r, 255))
    return lutb.astype(np.uint8)


def tone_lut(pivot_word, mode):
    """Tone-response LUT_A[16384] (builder @0x7036d590).

    Quadratic through (0,0),(P,Q),(16383,16383) with slope 3 at P, where
    P = min(pivot_word, 16383) and Q = clamp(1638400/(mode+100), [1000,10000]).
    Overflow entries take the mode value verbatim (binary behaviour); the
    whole table degenerates to that constant when mode <= 0.
    """
    P = min(float(pivot_word), 16383.0)
    Q = TONE_Q_SCALE / (mode + 100)
    Q = min(max(Q, 1000.0), 10000.0)
    if mode <= 0:
        return np.full(SIZE16, mode & 0xFFFFFFFF, dtype=np.uint32)
    lut = np.full(SIZE16, mode & 0xFFFFFFFF, dtype=np.uint32)
    x = np.arange(SIZE16, dtype=np.float64)
    pi = int(P)
    if pi > 0:
        xl = x[:pi]
        vl = ((3 * P - Q) / (P * P)) * xl * xl + (3.0 - (6 * P - 2 * Q) / P) * xl
        bad = (vl <= 0) | (vl >= 16384)
        vl[bad] = mode
        lut[:pi] = np.clip(np.floor(vl + 0.5), 0, 0xFFFF).astype(np.uint32)
    T = 16383.0 - P
    k = ((16383.0 - Q) - 3.0 * T) / (T * T)
    t = x[pi:] - P
    vr = Q + 3.0 * t + k * t * t
    bad = (vr <= 0) | (vr >= 16384)
    vr[bad] = mode
    lut[pi:] = np.clip(np.floor(vr + 0.5), 0, 0xFFFF).astype(np.uint32)
    return lut


def unsharp_mask(img, sigma, amounts=(1.0, 1.0, 1.0), dark_limit=10,
                 noise_limit=0, mode=1, luma_only=False,
                 luma_coefs=(0.299, 0.587, 0.114)):
    """FlexColor unsharp mask (CSharpen / CSharpenYcc ProcessLine).

    amounts are the configured per-channel gains (USMAmount*USMColFactor/100^2).
    luma_only selects the CSharpenYcc behaviour: one delta added to all three
    channels, preserving hue. Threshold/pivot words follow Configure():
    dark_limit<<6 gates, noise_limit<<6 drives the tone table.
    """
    taps, radius, wsum = sharpen_kernel(sigma)
    blur = _sep_blur(img, taps, radius, wsum)
    gate = gate_lut((dark_limit & 0xFFFF) << 6).astype(np.float64)
    tone = tone_lut((noise_limit & 0xFFFF) << 6, mode).astype(np.float64)

    if luma_only:
        coef = np.array(luma_coefs, dtype=np.float64)
        ys = np.rint(img @ coef).astype(np.int64)
        yb = np.rint(blur @ coef).astype(np.int64)
        s_cl = np.clip(ys, 0, MAXV)
        d_cl = np.clip(np.abs(ys - yb), 0, MAXV)
        f = gate[d_cl] * tone[s_cl] / GATE_TONE_DIVISOR
        delta = np.rint(f * (ys - yb))
        out = img.astype(np.int64) + delta[..., None]
        return np.clip(out, 0, MAXV).astype(np.uint16)

    ls = np.clip(np.rint(img.mean(axis=2)).astype(np.int64), 0, MAXV)
    lb = np.clip(np.rint(blur.mean(axis=2)).astype(np.int64), 0, MAXV)
    dl = np.clip(np.abs(ls - lb), 0, MAXV)
    f = gate[dl] * tone[ls] / GATE_TONE_DIVISOR
    diff = img.astype(np.float64) - blur
    amt = np.array(amounts, dtype=np.float64)
    out = img.astype(np.float64) + f[..., None] * diff * amt
    return np.clip(out, 0, MAXV).astype(np.uint16)


# ---------------------------------------------------------------------------
# CVignettingAnalysis (vftable 0x70720884)

# Radial bin breakpoints recovered from .rdata: squared radii at multiples of
# the 149 px zone width (tables @0x706D4138 / @0x706D4190; dead zone 149 px).
ZONE_PX = 149
RADIAL_BINS_R2 = tuple((ZONE_PX * k) ** 2 for k in range(1, 17))


def vignette_gain_map(w, h, center, base16, slope32,
                      bins=RADIAL_BINS_R2, dead_zone=ZONE_PX):
    """Piecewise-linear radial gain field in r^2 (@0x704f80b0 shape).

    base16[k]  per-bin u16 base gain
    slope32[k] per-bin i32 Q16 slope across the bin
    Returns float gains (engine applies them as >>13-normalized multipliers).
    """
    cx, cy = center
    yy, xx = np.mgrid[0:h, 0:w]
    r2 = (xx - cx) ** 2 + (yy - cy) ** 2
    edges = np.asarray(bins, dtype=np.int64)
    idx = np.searchsorted(edges, r2, side="left")
    idx = np.clip(idx, 0, len(edges) - 1)
    lo = np.where(idx == 0, 0, edges[np.clip(idx - 1, 0, len(edges) - 1)])
    hi = edges[idx]
    base = np.asarray(base16, dtype=np.float64)[idx]
    slope = np.asarray(slope32, dtype=np.float64)[idx]
    frac = np.where(hi > lo, (r2 - lo) * slope / (1 << 16), 0.0)
    g = base + frac
    g[r2 <= dead_zone ** 2] = base16[0]
    return g / 8192.0


# ---------------------------------------------------------------------------
# CRawColorCorrection (serializer @0x7031BA30; defaults @0x7031BDF0)

RAW_COLOR_DEFAULT_MATRIX = (
    (1.7559, -0.7549, -0.0015),
    (-0.4504, 1.8143, -0.3644),
    (0.3262, -0.9672, 1.6405),
)


def raw_color_correct(img, matrix=None, gains=(1.0, 1.0, 1.0)):
    """Per-channel gains then 3x3 float matrix (row-major), 14-bit clamp."""
    m = np.asarray(RAW_COLOR_DEFAULT_MATRIX if matrix is None else matrix,
                   dtype=np.float64)
    g = np.asarray(gains, dtype=np.float64)
    out = img.astype(np.float64) * g
    return np.clip(out @ m.T, 0, MAXV).astype(np.uint16)
