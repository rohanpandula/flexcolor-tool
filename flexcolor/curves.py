"""Piecewise tone-curve interpolation + application (recovered FlexColor style).

FlexColor `Gradations` are point lists (X, Y, DY) on 0..255. We interpolate
monotonically (linear per segment, same as the engine's curve tool) and apply
as a per-channel LUT to a float image in [0,1].
"""
import numpy as np


def interp_lut(points, table_size=256):
    """Build a 0..255 LUT from (X,Y,DY) points via linear interpolation."""
    if not points:
        return np.arange(table_size, dtype=np.float32)
    xs = np.array([p[0] for p in points], dtype=np.float32)
    ys = np.array([p[1] for p in points], dtype=np.float32)
    x_in = np.arange(table_size, dtype=np.float32)
    return np.interp(x_in, xs, ys).astype(np.float32)


def apply_curve(img, points):
    """Apply a single tone curve to float image in [0,1]."""
    lut = interp_lut(points, 256)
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
