"""Open-gate Sony amplitude in rgb_capture units. No film or scanner estimate."""
from __future__ import annotations

import json
from pathlib import Path
import re

import numpy as np

from flexcolor.input_adapters import _decoded_raw, _raw_camera_model
from research.film_meter import correct, read_map
from research.fit_rgb_groups import weights
from research.rgb_capture import _plane
from research.rgb_validation import measure_raw


def measure(paths, ratios):
    """Return (RGB air, diagnostics) for one ordered Dock flat set.

    Pass applied film pulse / reference flat pulse in RGB order, independently
    checked against the active capture sidecar. Assumes linear pulse scaling.
    Compare only to a stack corrected with these same spatial gain maps.
    Values above 1 describe hypothetical unclipped amplitudes.
    """
    import rawpy

    paths = [Path(p).expanduser() for p in paths]
    ratios = np.asarray(ratios, dtype=float)
    if ratios.shape != (3,) or not np.all(np.isfinite(ratios) & (ratios > 0)):
        raise ValueError("expected three finite positive pulse ratios in RGB order")
    if len(paths) != 3 or not re.fullmatch(r"dock_flatfield_.+__seqR\.arw", paths[0].name):
        raise ValueError("expected one RGB set of Dock flat fields")
    parent = paths[0].parent
    prefix = paths[0].name.removesuffix("__seqR.arw")
    expected = [parent / f"{prefix}__seq{ch}.arw" for ch in "RGB"]
    pfms = [parent / f"{p.name}.ffgain8_led{i}.pfm" for i, p in enumerate(paths)]
    if (paths != expected or parent.is_symlink()
            or any(p.is_symlink() or not p.is_file() for p in paths + pfms)):
        raise ValueError("expected matching RGB flat files and sibling gain maps")
    camera = "sony ilce-7cr"
    if any(_raw_camera_model(p) != camera for p in paths):
        raise ValueError("expected Sony ILCE-7CR flat fields")
    models = json.loads(Path(__file__).with_name("rgb_group_fit.json").read_text())["cameras"]
    coeff = weights(models[camera]["matrix"])
    maps = np.stack([read_map(p) for p in pfms], axis=-1)
    geometry = None
    for i, path in enumerate(paths):
        with _decoded_raw(rawpy, path) as raw:
            if measure_raw(raw, camera)[2]["dominant"] != "RGB"[i]:
                raise ValueError("flat-field RAW light order disagrees with filenames")
            plane, layout, clipped = _plane(raw, coeff[:, i])
        if geometry is None:
            geometry = layout
            h, w = plane.shape
            region = np.s_[h//4:3*h//4, w//4:3*w//4]
            stack = np.empty((h, w, 3), dtype=np.float32)
        if geometry != layout or clipped[region].any():
            raise ValueError("inconsistent or clipped flat fields")
        stack[..., i] = plane
        del plane, clipped

    # Flat fields are already in native camera coordinates. Mimic the two
    # pixels of trim register() applies at zero shift so correct() is exact.
    registration = {"shifts": {ch: (0., 0.) for ch in "RGB"}}
    corrected = correct(stack[2:-2, 2:-2], maps, registration)
    center = corrected[h//4-2:3*h//4-2, w//4-2:3*w//4-2]
    lo, mid, hi = np.percentile(center, [5, 50, 95], axis=(0, 1))
    if not np.all((lo > 0) & (hi <= 1.25 * lo) & np.isfinite(hi)):
        raise ValueError("uneven or invalid central flat-field signal")
    air = mid * ratios
    if not np.all(np.isfinite(air) & (air > 0)):
        raise ValueError("invalid extrapolated flat-field signal")
    return air, dict(camera=camera, flat_raw=[p.name for p in paths],
                     pulse_ratios=ratios.tolist(), air_rgb=air.tolist(),
                     corrected_p05=lo.tolist(), corrected_median=mid.tolist(),
                     corrected_p95=hi.tolist(), center_pixels=int(center.shape[0]*center.shape[1]),
                     evidence="projected flat, assumes linear response to pulse duration")
