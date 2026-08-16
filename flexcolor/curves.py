"""Piecewise tone-curve interpolation + application (recovered FlexColor style).

FlexColor `Gradations` are point lists (X, Y, DY) on 0..255. The engine's own
LUT builder is `CPointCurve::vf7` (FlexColor.dll @0x70268d60, decompiled and
confirmed instruction-level in the Day-5 pass):

- **< 3 points**: linear fill between adjacent control points (integer DDA
  ramp: ``y0 + (x-x0)*(y1-y0)/(x1-x0)`` — same shape as ``interp_lut``).
- **>= 3 points**: a single **global Bezier curve** with the control points
  as *control polygon* — the knot vector ``[0]*n + [1]*n`` built by
  @0x70269860 with order n degenerates the Cox-de Boor basis (@0x702699e0,
  textbook recursion) to Bernstein polynomials. The engine samples
  ``(x(t), y(t))`` at ``t = k/255`` (k = 0..254) and fills the 256-entry LUT
  with linear ramps between successive samples; the tail past the last sample
  continues to 255. Control points therefore *pull* the curve (the manual's
  "gravity points") rather than lie on it — only the first and last points
  are interpolated. DY is curve-editor tangent data, never read here.
"""
import numpy as np


def interp_lut(points, table_size=256):
    """Build a 0..255 LUT from (X,Y,DY) points via linear interpolation.

    Plain linear join of the control points — use for a quick look; the
    engine's own behaviour for >= 3 points is the Bezier path (``engine_lut``).
    """
    if not points:
        return np.arange(table_size, dtype=np.float32)
    xs = np.array([p[0] for p in points], dtype=np.float32)
    ys = np.array([p[1] for p in points], dtype=np.float32)
    x_in = np.arange(table_size, dtype=np.float32)
    return np.interp(x_in, xs, ys).astype(np.float32)


def _bernstein(n, t):
    """B_{i,n}(t) for i = 0..n as an (len(t), n+1) array."""
    from math import comb
    T = np.asarray(t, dtype=np.float64)[:, None]
    i = np.arange(n + 1)[None, :]
    C = np.array([comb(n, k) for k in range(n + 1)])[None, :]
    return C * T ** i * (1.0 - T) ** (n - i)


def bezier_lut(points, size=256, samples=255):
    """Exact >=3-point path: global Bezier over all control points.

    Samples p(t) = sum_i B_{i,n-1}(t) * P_i at t = k/samples, clamps the
    sample coordinates to [0, size-1] (as the engine does), then fills the
    LUT with linear ramps between successive samples — skipping
    non-advancing samples exactly like the binary's fill loop.
    """
    P = np.array([(p[0], p[1]) for p in points], dtype=np.float64)
    n = len(P) - 1
    t = np.arange(samples, dtype=np.float64) / float(samples)
    pts = _bernstein(n, t) @ P
    pts = np.clip(pts, 0, size - 1)

    lut = np.zeros(size, dtype=np.float32)
    cx, cy = pts[0]
    if cx > 0:
        lut[:int(round(cx))] = cy          # leading edge: hold first y
    for nx, ny in pts[1:]:
        nx_i = int(round(nx))
        if nx_i > cx:                       # only advancing samples fill
            span = np.arange(int(round(cx)), nx_i)
            if len(span):
                lut[span] = cy + (span - cx) * (ny - cy) / (nx - cx)
        cx, cy = nx_i, ny
    if cx < size - 1:
        tail = np.arange(int(round(cx)), size)
        # engine tail: DDA continues from the last sample to (255, 255)
        lut[tail] = cy + (tail - cx) * ((size - 1) - cy) / max((size - 1) - cx, 1e-9)
    return lut


def engine_lut(points, size=256):
    """The engine's CPointCurve LUT: linear for <3 pts, Bezier for >=3."""
    if not points:
        return np.linspace(0, 1, size, dtype=np.float32) * (size - 1)
    if len(points) < 3:
        return interp_lut(points, size)
    return bezier_lut(points, size)


def apply_curve(img, points):
    """Apply a single tone curve to float image in [0,1]."""
    lut = engine_lut(points, 256)
    idx = np.clip(np.round(img * 255.0).astype(np.int32), 0, 255)
    return lut[idx] / 255.0


def apply_gradations(img, gradations, channels=None):
    """Apply the 7 FlexColor gradation curves.

    FlexColor's 7 gradations traditionally map to RGB channels plus refined
    zone curves. When channels is given (list of channel indices, e.g. [0,1,2])
    we apply per-channel; otherwise we apply the first curve to each channel
    (a reasonable default for an RGB scan).
    """
    out = img.astype(np.float32).copy()
    if channels is None:
        channels = [0, 1, 2]
    for ch in channels:
        pts = gradations[ch] if ch < len(gradations) else gradations[0]
        out[..., ch] = apply_curve(out[..., ch], pts)
    return out
