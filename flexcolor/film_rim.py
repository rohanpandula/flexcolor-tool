"""Conservative clear-film candidates for camera scans of orange-mask negatives.

These are geometric and photometric heuristics. A bright rim alone does not
prove the film stock, the light source or the scanner's color response.
"""

from dataclasses import dataclass
from itertools import combinations

import numpy as np


def _edge(image, middle, bright):
    """Look inward from the left. Other edges use reversed/transposed views."""
    h, w = image.shape[:2]
    # Require a narrow, long plateau followed by a substantial drop into the
    # image. The external black holder, when present, may occupy some columns.
    strip = image[h//6:5*h//6:max(1, h//600), :w//10]
    green = np.median(strip[..., 1], axis=0)
    peak = green.max()
    if not 0.01 < peak < 0.98:
        return None
    on = green >= peak * 0.96
    bounds = np.flatnonzero(np.diff(np.r_[False, on, False])).reshape(-1, 2)
    start, stop = map(int, max(bounds, key=lambda pair: pair[1] - pair[0]))
    width = stop - start
    if width < max(12, w//500) or width > w//20 or stop > 0.08 * w:
        return None
    inside = green[stop+w//100:stop+2*(w//100)]
    if np.median(inside) > 0.8 * peak:
        return None

    # Stay well inside the plateau and avoid marked corners. A local scene
    # highlight must not qualify as a strip spanning most of the frame.
    pw = 4 * min(16, width//8)
    ph = 4 * min(64, max(8, h//128))
    x, y = (start+stop-pw)//2, (h-ph)//2
    patch = image[y:y+ph, x:x+pw]
    if not (patch.min() > 0 and patch.max() < 0.98):
        return None
    lo, rgb, hi = np.percentile(patch, (5, 50, 95), axis=(0, 1))
    # A clear orange mask usually suppresses blue even on a green-sensitive
    # camera. Reject neutral backlight and underexposed or noisy dark borders.
    red, g, blue = rgb
    if not (0.01 < blue < 0.7 * min(red, g) and 0.55 < red/g < 3):
        return None
    if np.any(rgb < np.maximum(1.25 * middle, 0.85 * bright)):
        return None
    rows = np.median(strip[:, x:x+pw], axis=1)
    if np.mean(np.all(np.abs(rows/rgb - 1) < 0.15, axis=1)) < 0.75:
        return None
    tiles = np.median(patch.reshape(4, ph//4, 4, pw//4, 3), axis=(1, 3))
    if np.any((hi-lo)/rgb > 0.20) or np.any(np.ptp(tiles, axis=(0, 1))/rgb > 0.07):
        return None
    return (x, y, pw, ph), rgb, stop


@dataclass(frozen=True)
class Rim:
    patch: tuple[int, int, int, int]
    bounds: tuple[int, int, int, int]
    evidence: str


def measure_film_rim(pixels, color=None):
    """Return a patch and metering bounds (left, top, right, bottom) or None.

    Require agreement on at least two sides. A single stable side can be
    used only with explicit camera R/G and B/G ratios from the same roll.
    A reference never supplies the exposure or overrides conflicting edges.
    """
    data = np.asarray(pixels)
    if color is not None:
        color = np.asarray(color, dtype=np.float64)
        if color.shape != (2,) or not np.all(np.isfinite(color) & (color > 0)):
            raise ValueError("--rim-color requires positive R/G and B/G ratios")
    if (data.ndim != 3 or data.shape[2] != 3 or min(data.shape[:2]) < 256
            or data.dtype.kind != "f" or not (data.min() >= 0 and data.max() <= 1)):
        return None
    h, w = data.shape[:2]
    interior = data[h//8:-h//8:max(1, h//400), w//8:-w//8:max(1, w//400)]
    middle, bright = np.percentile(interior, [50, 99], axis=(0, 1))
    if np.any(middle <= 0) or np.any(bright < 1.1 * middle):
        return None

    # Indices 0..3 correspond to left, top, right and bottom.
    candidates = {}
    for axis in (0, 1):
        plane = data.swapaxes(0, 1) if axis else data
        length = plane.shape[1]
        for reverse in (False, True):
            hit = _edge(plane[:, ::-1] if reverse else plane, middle, bright)
            if hit is None:
                continue
            (x, y, pw, ph), rgb, stop = hit
            bound = stop + max(2, length // 200)
            if reverse:
                x, bound = length - x - pw, length - bound
            area = (y, x, ph, pw) if axis else (x, y, pw, ph)
            candidates[axis + 2*reverse] = (area, rgb, bound)
    if not candidates:
        return None

    # A mismatched edge must not be resolved by picking the brighter one.
    for (_, a, _), (_, b, _) in combinations(candidates.values(), 2):
        ratio = a / b
        if np.maximum(ratio, 1/ratio).max() > 1.15 or ratio.max() / ratio.min() > 1.10:
            return None
    if len(candidates) == 1:
        if color is None:
            return None
        evidence = "single edge with roll color"
    elif (0 in candidates and 2 in candidates) or (1 in candidates and 3 in candidates):
        evidence = "opposite edges"
    else:
        evidence = "adjacent edges"

    edges = [0, 0, w, h]
    choices = []
    for i, (area, rgb, bound) in candidates.items():
        edges[i] = bound
        if color is not None and np.any(np.abs(rgb[[0, 2]] / rgb[1] / color - 1) > .05):
            return None
        choices.append((area[2] * area[3], rgb[1], area))
    return Rim(max(choices)[2], tuple(edges), evidence)


def find_film_rim(pixels):
    """Get the best clear-film patch as x, y, width, height, if available."""
    measurement = measure_film_rim(pixels)
    return measurement.patch if measurement else None
