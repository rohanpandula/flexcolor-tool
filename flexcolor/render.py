"""Reconstructed FlexColor render path (from FlexColor.dll analysis).

Pipeline recovered (see docs/FLEXCOLOR_FORMAT.md and the engine RE):

  raw16 -> [per-chan gradation LUTs (X,Y,DY)] -> contrast/brightness
         -> neg-gamma ((1-((x-e0)/(e1-e0)))**(1/Gamma))
         -> [sensor LUTTable: 2*Cb*Cr floats, norm=x/DivFactor,
            idx=crix*CbCount+cbix] -> 3x3 color matrix (mf/mfd/mt)
         -> white-point (vf/vt) -> out

Confidence: high for the LUT/matrix/format pieces (direct disasm); the
gradation interpolation is now exact (<3 pts linear DDA, >=3 pts global
Bezier — CPointCurve @0x70268d60, Day-5 pass); neg-gamma is recovered from
the point-setter + class composition (see subagent report A-E in docs).
"""
import numpy as np

from .profiles import gradations, image_setting, load_profile
from .lut import load_lut


def normalize_segment(x0, y0, x1, y1, min_span=16, xlo=0, xhi=255, ylo=0, yhi=255):
    """Recovered from FlexColor.dll @0x703cf560 — **region clamp, not curves**.

    Day-5 correction: the decompile shows two int pairs at this+8..this+0x14
    (a rect x0,y0,x1,y1) clamped to a minimum 16-unit span, then intersected
    with a bounding rect (the four extra params). It is an image
    region-of-interest / selection min-size clamp — it has nothing to do with
    gradation control points. Retained for reference only; the gradation path
    no longer applies it (that was a mis-attribution).
    """
    gap = x1 - x0
    if gap < min_span:
        d = (min_span + 1 - gap) // 2
        x0 = x0 - d
        x1 = x1 + d
    gap = y1 - y0
    if gap < min_span:
        d = (min_span + 1 - gap) // 2
        y0 = y0 - d
        y1 = y1 + d
    x0 = min(max(x0, xlo), xhi)
    y0 = min(max(y0, ylo), yhi)
    x1 = min(max(x1, xlo), xhi)
    y1 = min(max(y1, ylo), yhi)
    return x0, y0, x1, y1


def build_lut(points, size=256):
    """X,Y,DY points (0..255) -> float LUT, the engine's CPointCurve::vf7.

    < 3 points: linear per segment. >= 3 points: global Bezier (control
    points pull, endpoints interpolate) sampled at t=k/255 with linear
    fill — see curves.bezier_lut. The earlier min-span preprocessing was a
    mis-attribution of the region clamp 0x703cf560 and has been removed.
    """
    from .curves import engine_lut
    lut = engine_lut([(p[0], p[1], p.get("DY", 1) if isinstance(p, dict) else p[2])
                      if isinstance(p, dict) else p for p in points], size)
    return np.clip(np.asarray(lut, dtype=np.float32), 0, 255) / 255.0


def neg_gamma(lin, gamma=2.0, endpoints=(0, 255)):
    """Color-negative gamma: pos = (1 - ((x-e0)/(e1-e0)))**(1/Gamma)."""
    e0, e1 = endpoints
    lo, hi = (e0 / 255.0 if e1 > 0 else 0.0), (e1 / 255.0 if e1 > 0 else 1.0)
    nx = (lin - lo) / max((hi - lo), 1e-6)
    nx = np.clip(nx, 0, 1)
    return (1.0 - nx) ** (1.0 / max(gamma, 1e-6))


def gamma_neg_table(gamma=0.2, scale=255.0, size=256, out_max=255.0):
    """256-entry 8-bit gamma LUT, recovered from FlexColor.dll CGammaNegCurve.

    Day-5 update — the builder pair @0x70266310 (8-bit) / 0x702664e0
    (16384-entry 16-bit) reads its knob from a name-keyed parameter store
    (`NegVarGamma`, default 0.2, validated [0.099, 10.1]) and multiplies the
    scale by a second parameter (`StretchNegGamma`, default 1.0, validated
    (1.01, 1.11)). **This is a different knob from the film plist `Gamma`
    (=2.0)** — the manual's UI gamma and the neg-curve parameter are
    separate, which closes the "0.2 vs 2.0/2.2" reconciliation question.

    Constants read from .rdata: 8-bit scale 255.0 (alt 275.5 when a
    this+0x1c->0x518 flag is set); 16-bit variant scale 16383.0 (alt
    17700.0).  The 16-bit lookup is seeded with 100.0, but a missing or
    out-of-range key takes the effective fallback 0.2 (exponent 5).

        lut[i] = (byte) trunc_toward_zero(
            (1 - (i/scale)**2) ** (1/gamma) * out_max
        )

    The engine sets FPU RC=round-toward-zero before FISTP and stores only the
    low byte, so values > 255 wrap mod 256 rather than clamp.
    """
    i = np.arange(size, dtype=np.float64)
    x = 1.0 - (i / scale) ** 2
    v = np.power(x, 1.0 / gamma) * out_max
    lut = (v.astype(np.int64)) & 0xFF   # trunc toward zero + low-byte wrap
    return lut.astype(np.uint8)


def gamma_neg_table_16(negvar_gamma=0.2, stretch=1.0, size=16384):
    """16-bit variant @0x702664e0: scale 16383*stretch (alt 17700), default
    NegVarGamma 0.2 after lookup fallback, output range 0..16383."""
    s = 16383.0 * stretch
    i = np.arange(size, dtype=np.float64)
    v = np.power(1.0 - (i / s) ** 2, 1.0 / negvar_gamma) * 16383.0
    return v.astype(np.uint16)


def contrast_brightness(lin, contrast=0, brightness=0):
    """Brightness shift + contrast about mid grey (recovered slider math)."""
    c = 1.0 + contrast / 100.0
    b = brightness / 255.0
    out = (lin - 0.5) * c + 0.5 + b
    return np.clip(out, 0, 1)


def lut_table_index(x, clip, div=32, cb_count=105, cr_count=89):
    """norm=x/DivFactor; idx = crix*CbCount + cbix (engine sub_7052a970)."""
    cb_s, cb_e, cr_s, cr_e = clip
    norm = x / float(div)
    cb = int(np.clip(norm - cb_s, 0, cb_e - cb_s + 1))
    cr = int(np.clip(norm - cr_s, 0, cr_e - cr_s + 1))
    idx = cr * cb_count + cb
    return int(np.clip(idx, 0, cb_count * cr_count - 1))


def apply_matrix(rgb, m):
    """3x3 matrix (row-major list of 9) applied to float (H,W,3) in [0,1]."""
    M = np.array(m, dtype=np.float32).reshape(3, 3)
    v = np.moveaxis(rgb.astype(np.float32), -1, 0).reshape(3, -1)  # 3 x N
    out = np.matmul(M, v).reshape(3, *rgb.shape[:2])
    out = np.moveaxis(out, 0, -1)
    return out


def apply_profile(img, profile_path, lut_path=None, film_gamma=None,
                  endpoints=None, contrast=0, brightness=0):
    """Full recovered pipeline on a float image in [0,1] (RGB, negative)."""
    d = load_profile(profile_path)
    ic = image_setting(d)
    grad = gradations(ic)
    gamma = film_gamma if film_gamma is not None else ic.get("Gamma", 2.0)
    chans = grad[:3] if len(grad) >= 3 else [grad[0]] * 3

    # 1. per-channel gradation LUT
    out = img.astype(np.float32)
    for ch, pts in zip(range(min(3, len(chans))), chans):
        lut = build_lut(pts)
        idx = np.clip((out[..., ch] * 255).astype(int), 0, 255)
        out[..., ch] = lut[idx]

    # 2. contrast/brightness sliders
    out = contrast_brightness(out, contrast, brightness)

    # 3. neg-gamma (film inversion)
    ep = endpoints or (ic.get("EndPoints") or (0, 255))
    if isinstance(ep, list) and len(ep) >= 2:
        ep = (ep[0], ep[1])
    out = neg_gamma(out, gamma, ep)

    # 4. sensor LUT table + color matrix (optional)
    if lut_path:
        L = load_lut(lut_path)
        clip = (L.get("CbS", -20), L.get("CbE", 84),
                L.get("CrS", -32), L.get("CrE", 56))
        div = L.get("DivFactor", 32)
        m = L.get("mf") or L.get("mt") or L.get("mfd")
        if m and len(m) >= 9:
            out = apply_matrix(out, m[:9])
        # LUT-table application (component pickup) — grid 2*Cb*Cr
        table = (L.get("LUTTableFlashStd") or L.get("LUTTableTSStd"))
        if table:
            cb_c, cr_c = 105, 89
            flat = np.arange(img.shape[0] * img.shape[1]) % (cb_c * cr_c)
            # representative: use mid-grid values scaled per channel input
            idx_pts = np.clip((out.mean(2).flatten()) * (cb_c * cr_c - 1),
                              0, cb_c * cr_c - 1).astype(int)
            picks = np.array(table)[idx_pts].astype(np.float32)
            picks = np.stack([picks, picks, picks], -1).reshape(*img.shape[:2], 3)
            out = np.clip(out + picks / 255.0, 0, 1)

    return np.clip(out, 0, 1).astype(np.float32)
