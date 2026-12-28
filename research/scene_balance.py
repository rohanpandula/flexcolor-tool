"""Automatic relative print from a linear three-light negative, before any X5 model."""
from __future__ import annotations

import numpy as np

from flexcolor.auto_negative import _crop

_Y = np.array([.2126, .7152, .0722], dtype=np.float32)


def _samples(image, mask):
    import cv2

    h, w = image.shape[:2]
    if min(h, w) < 48:
        raise ValueError("choose a picture region at least 48 pixels across")
    scale = min(1., 760 / max(h, w))
    size = (max(1, round(w*scale)), max(1, round(h*scale)))
    # Area reduction makes isolated grain and pinholes less influential.
    # Reject a whole reduced cell if even one contributing pixel saturated.
    small = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    valid = (small > 0).all(axis=-1)
    if mask is not None:
        valid &= cv2.resize(mask.astype(np.float32), size, interpolation=cv2.INTER_AREA) == 0
    if valid.mean() < .75 or valid.sum() < 1024:
        raise ValueError("too few unclipped picture cells for automatic balance")
    return small[valid].astype(float), int(valid.size - valid.sum())


def _tone(x, slope):
    x = np.clip(x, 0., 1.)
    return x / (slope + (1-slope)*x)


def _midtone(rgb):
    # Favor the less colorful half of the mids. No neutral subject is guaranteed.
    y = rgb @ _Y
    mids = rgb[(y > .12) & (y < .88)]
    if len(mids) < max(256, .08*len(rgb)):
        return np.zeros(3), 0
    chroma = np.linalg.norm(mids - mids.mean(axis=1, keepdims=True), axis=1)
    patch = mids[chroma <= min(.18, np.percentile(chroma, 45))]
    if len(patch) < max(128, .04*len(rgb)):
        return np.zeros(3), 0
    neutral = np.median(patch, axis=0)
    offset = neutral - neutral.mean()
    # A common scale keeps the offsets zero-sum and the curves monotone.
    return offset * min(1., .08 / max(1e-9, abs(offset).max())), len(patch)


def _apply(linear, low, span, slope, offset, chroma):
    x = (-np.log2(np.maximum(linear, 1e-12)) - low) / span
    z = _tone(x, slope)
    z -= 4*z*(1-z)*offset
    y = (z @ _Y)[..., None]
    z = y + chroma*(z-y)
    return np.rint(4 + 245*z).astype(np.uint8)


def balance(image, saturated=None, render=False, *, meter=None):
    """Fit on the picture only. Return an RGB8 rendering and an auditable recipe.

    Multiplying any one light by a positive constant translates its optical
    densities and both fitted endpoints equally. It cancels before tone and
    color decisions. This symmetry also precludes inferring absolute exposure.
    """
    image = np.asarray(image)
    if (image.ndim != 3 or image.shape[2] != 3 or image.dtype.kind != "f"
            or not np.isfinite(image).all() or (image < 0).any()):
        raise ValueError("expected finite nonnegative floating point RGB")
    if saturated is not None and (saturated.shape != image.shape[:2] or saturated.dtype != bool):
        raise ValueError("expected a matching boolean saturation mask")
    sample, rejected = _samples(_crop(image, meter), None if saturated is None else _crop(saturated, meter))
    density = -np.log2(sample)
    low, p10, p90, high = np.percentile(density, [.5, 10, 90, 99.65], axis=0)
    span = high - low
    if span.min() < .28 or np.median(p90 - p10) < .15:
        raise ValueError("too little picture variation for automatic balance, possibly blank film")
    x = (density-low)/span
    middle = float(np.median(x @ _Y))
    # Keep dark scenes darker than daylight. Bound the slope at both ends.
    target = float(np.interp(middle, [0., .14, .40, .55, 1.], [.19, .33, .426, .52, .78]))
    m = np.clip(middle, .01, .99)
    slope = float(np.clip(m*(1-target) / ((1-m)*target), .20, 2.))
    offset, count = _midtone(_tone(x, slope))
    # Thin negatives make small color differences and grain much more visible.
    chroma = float(np.interp(np.median(span), [1., 2.5, 4.5], [.68, .82, .90]))
    params = (low.astype(np.float32), span.astype(np.float32), slope, offset.astype(np.float32), chroma)
    check = _apply(sample, *params)
    details = dict(
        method="relative picture density", exact=False, physical_x5_calibration=False,
        scanner_auto_applied=False, clear_film_required=False,
        low_density_stops=low.tolist(), span_stops=span.tolist(), median_fraction=middle,
        aim_fraction=target, slope=slope, midtone_offset=offset.tolist(), chroma=chroma,
        neutral_candidate_cells=count, metered_cells=len(sample), discarded_cells=rejected,
        median_y_preview=round(float(np.median(check @ _Y)), 3))
    result = None
    if render:
        result = np.empty(image.shape, dtype=np.uint8)
        block = max(1, 262144//image.shape[1])
        for i in range(0, len(image), block):
            result[i:i+block] = _apply(image[i:i+block], *params)
    return result, details
