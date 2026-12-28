"""Estimate per-light exposure from unexposed film beside the picture.

The optional flat fields are *relative* spatial gains. Never use the signal
of an open gate, a white object or the scene median as the clear film code.
"""
from __future__ import annotations

from itertools import combinations
from pathlib import Path
import re

import numpy as np

SIDES = ("top", "bottom", "left", "right")


def read_map(path):
    """Read the specific little-endian three-plane gain format from the rolls."""
    with Path(path).open("rb") as f:
        header = [f.readline(48).strip() for _ in range(3)]
        if header != [b"PF", b"768 512", b"-1"]:
            raise ValueError("unexpected flat-field map header")
        data = f.read(768*512*12+1)
    if len(data) != 768*512*12:
        raise ValueError("incomplete or oversized flat-field map")
    rgb = np.frombuffer(data, dtype="<f4").reshape(512, 768, 3)
    if (not np.all(rgb == rgb[..., :1]) or not np.all((rgb > .5) & (rgb < 2.5))):
        raise ValueError("invalid relative flat-field gains")
    return rgb[::-1, :, 0].copy()


def discover(paths, camera):
    """Use only one complete sibling gain set on named Sony sequential rolls."""
    if camera != "sony ilce-7cr" or len(paths) != 3:
        return None
    paths = [Path(p).expanduser().resolve(strict=True) for p in paths]
    parent = paths[0].parent
    if any(p.parent != parent for p in paths):
        return None
    prefix = re.escape(parent.name)
    if not all(re.fullmatch(prefix + r"-\d+__seq[RGB]\.arw", p.name, re.I) for p in paths):
        return None
    folder = parent/"flatfield"
    if not folder.is_dir():
        return None
    if folder.is_symlink():
        raise ValueError("unexpected linked flat-field directory")
    files = sorted(folder.glob("dock_flatfield_*__seq*.arw.ffgain8_led*.pfm"))
    if not files:
        return None
    root = files[0].name.split("__seq")[0]
    expected = [folder / f"{root}__seq{c}.arw.ffgain8_led{i}.pfm" for i, c in enumerate("RGB")]
    if set(files) != set(expected) or any(p.is_symlink() or not p.is_file() for p in files):
        raise ValueError("incomplete or ambiguous sibling flat fields. Omit --film-meter for the previous preview")
    return np.stack([read_map(f) for f in expected], axis=-1)


def correct(image, maps, registration, full_wh=None):
    """Resample the three gains in original camera coordinates after registration.

    full_wh optionally specifies the aligned size represented by smaller
    analysis tiles. The camera capture trims ceil(max shift) + 2 on all sides.
    """
    import cv2

    h, w = image.shape[:2]
    aw, ah = (w, h) if full_wh is None else full_wh
    shift = np.asarray([registration["shifts"][k] for k in "RGB"], dtype=float)
    if (image.shape != (h, w, 3) or maps.shape != (512, 768, 3)
            or shift.shape != (3, 2) or not np.all(abs(shift) <= 64)
            or min(aw, ah) <= 0 or not np.all((maps > .5) & (maps < 2.5))):
        raise ValueError("unexpected gain shape, range or registration")
    dx, dy = np.ceil(abs(shift).max(axis=0)) + 2
    result = np.empty_like(image, dtype=np.float32)
    for j, (sx, sy) in enumerate(shift):
        x = ((np.arange(w)+.5)*aw/w + dx+sx) * 768/(aw+2*dx) - .5
        y = ((np.arange(h)+.5)*ah/h + dy+sy) * 512/(ah+2*dy) - .5
        # Work in strips so full-size masks and three maps need not coexist.
        for i in range(0, h, 256):
            rows = slice(i, i+256)
            xx, yy = np.meshgrid(x.astype(np.float32), y[rows].astype(np.float32))
            gain = cv2.remap(maps[..., j], xx, yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            result[rows, :, j] = image[rows, :, j] * gain
    return result


def _side(image, bad):
    """Look for a coherent plateau outside a narrower, dimmer picture boundary."""
    h, w = image.shape[:2]
    region = np.s_[:int(.225*h), w//5:-w//5]
    sample = image[region]
    line = np.median(sample, axis=1)
    power = np.cbrt(np.prod(np.maximum(line, 0.), axis=1))
    valid = (~bad[region] & (abs(sample-line[:, None, :]) <= .075*line[:, None, :]).all(axis=2))
    good = (valid.mean(axis=1) >= .70) & (line.min(axis=1) > .012) & (line.max(axis=1) < .978)
    middle = line[1:-1]
    coherent = np.maximum(abs(line[:-2]-middle), abs(line[2:]-middle)) < .05*middle
    hits = np.flatnonzero(good[1:-1] & good[:-2] & good[2:] & coherent.all(axis=1))+1
    hits = hits[hits < h*.166]
    if not hits.size:
        return None
    p = int(hits[power[hits].argmax()])
    inner = power[p+3:p+max(4, int(.05*h))+3]
    flag = valid[p-1:p+2]
    signal = np.median(sample[p-1:p+2][flag], axis=0)
    if not len(inner) or np.percentile(inner, 15) > .87*np.cbrt(np.prod(signal)):
        return None
    return signal, p, float(flag.mean())


def estimate(small, bad):
    """Use a single spatially coherent RGB observation per edge. Reject conflicts."""
    h, w = small.shape[:2]
    if (small.shape != (h, w, 3) or bad.shape != (h, w) or bad.dtype != bool
            or not np.isfinite(small).all() or small.min() < 0):
        raise ValueError("expected nonnegative three-light measurements and a saturation mask")
    if min(h, w) < 96:
        return None, {"reason": "image too small for independent film strips"}
    views = (small, small[::-1], small.transpose(1, 0, 2), small.transpose(1, 0, 2)[::-1])
    flags = (bad, bad[::-1], bad.T, bad.T[::-1])
    candidates = {}
    for k, img, mask in zip(SIDES, views, flags):
        q = _side(img, mask)
        if q is not None:
            candidates[k] = q
    details = dict(sample_wh=[w, h], sides={k: dict(base_rgb=v.tolist(), line=p,
                   fraction=round(f, 5)) for k, (v, p, f) in candidates.items()})
    if not candidates:
        return None, dict(details, reason="no unclipped clear strip with a transition")
    # Use the largest mutually consistent group. Tied groups are ambiguous.
    for size in range(len(candidates), 0, -1):
        groups = []
        for group in combinations(candidates, size):
            rgb = np.array([candidates[k][0] for k in group])
            if np.all(rgb.max(axis=0) < 1.16*rgb.min(axis=0)):
                groups.append((group, np.median(rgb, axis=0)))
        if groups:
            break
    if len(groups) != 1:
        return None, dict(details, reason="conflicting strip measurements")
    selected, base = groups[0]
    center = small[h//4:-h//4, w//4:-w//4]
    center_mask = bad[h//4:-h//4, w//4:-w//4]
    if center_mask.mean() > .5 or np.any(np.percentile(center[~center_mask], 98, axis=0) > base*1.25):
        return None, dict(details, reason="picture signal incompatible with clear film")
    return base.astype(float), dict(details, used=list(selected), evidence=(
        "multiple agreeing edges" if len(selected) > 1 else "single edge, unconfirmed"))


def meter(image, saturated):
    import cv2

    h, w = image.shape[:2]
    size = (min(w, max(96, w//6)), min(h, max(96, h//6)))
    small = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    bad = (np.zeros(small.shape[:2], bool) if saturated is None else
           cv2.resize(saturated.astype(np.float32), size, interpolation=cv2.INTER_AREA) > 0)
    return estimate(small, bad)
