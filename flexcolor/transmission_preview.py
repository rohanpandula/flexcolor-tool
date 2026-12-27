"""Heuristics for uncalibrated camera and linear transmission previews only.

These choices belong to this tool. They do not establish a camera-to-scanner
calibration, native crop detection, or FlexColor's own automatic white balance.
"""

import numpy as np

from .inversion import MAX_RGB14, map_rgb14_luts


def metering_area(pixels):
    """Keep a likely clear film rim and opaque holder out of the measurements.

    Look for a bright strip followed by a drop along at least three sides.
    Sampling long lines makes this insensitive to isolated dust and points
    of light. Return coordinates only. The output picture stays intact.
    """
    height, width = pixels.shape[:2]
    whole = (0, 0, width, height)
    if min(height, width) < 128:
        return whole
    sy, sx = max(1, height // 800), max(1, width // 800)
    # Red typically transmits well through the orange mask.
    sample = pixels[::sy, ::sx, 0]
    h, w = sample.shape
    reference = np.percentile(sample[h//5:4*h//5, w//5:4*w//5], 97)
    if reference <= 0:
        return whole

    def edge(plane):
        count, across = plane.shape
        lines = plane[:count//8, across//5:4*across//5]
        median = np.median(lines, axis=1)
        peak = int(median.argmax())
        if peak > count / 10 or median[peak] < reference * 1.1:
            return 0
        drop = np.flatnonzero(median[peak:] < min(0.8 * median[peak], reference))
        if not len(drop):
            return 0
        return int(peak + drop[0]) + max(2, round(count * 0.008))

    top, bottom, left, right = [edge(x) for x in (sample, sample[::-1], sample.T, sample.T[::-1])]
    if sum(bool(x) for x in (left, top, right, bottom)) < 3:
        return whole
    left, right = (sx * (x or max(2, w // 60)) for x in (left, right))
    top, bottom = (sy * (y or max(2, h // 60)) for y in (top, bottom))
    return left, top, width - left - right, height - top - bottom


def transmission_proxy(pixels, area, *, shared):
    """Scale a transmission estimate to the recovered outer negative curve."""
    x, y, w, h = area
    crop = pixels[y:y+h, x:x+w]
    # The nearest clear end of the selected image may still contain dye.
    # It is not a measurement of blank film. Bound percentile scratch space.
    sample = crop[::max(1, h // 1200), ::max(1, w // 1200)]
    base = np.percentile(sample, 99.9, axis=(0, 1))
    if np.any(base <= 0):
        raise ValueError("cannot estimate clear film from this crop")
    # Median color shadow of 90 setups projected back through y=(1-x^2)^5.
    # Use the red reference for all three when the transfer is shared.
    anchors = np.array([576] * 3 if shared else [576, 4992, 8160])
    scale = 1.0 - (anchors / MAX_RGB14) ** 0.2
    relative = np.minimum(1.0, np.arange(16384) / base[:, None])
    table = np.rint(MAX_RGB14 * np.sqrt(relative * scale[:, None])).astype(np.uint16)
    return map_rgb14_luts(pixels, table), (base / MAX_RGB14).tolist()


def estimate_gray(pixels, tables):
    """Choose a modest midtone adjustment from low-chroma pixels in the crop."""
    h, w = pixels.shape[:2]
    sample = pixels[::max(1, h // 500), ::max(1, w // 500)]
    rgb = map_rgb14_luts(sample, tables).reshape(-1, 3) / 64
    light = rgb.mean(axis=1)
    candidates = rgb[(light > 70) & (light < 190) & (np.ptp(rgb, axis=1) < 80)]
    if len(candidates) < max(32, len(rgb) // 100):
        return None
    cast = np.median(candidates - candidates.mean(axis=1, keepdims=True), axis=0)
    offsets = np.clip(cast - cast.mean(), -24, 24)
    return [128, *np.rint(128 + offsets).astype(int).tolist()]
