"""Fit editable tone fields on estimated scanner codes for one relative print.

Keep scanner Auto endpoints and the selected Gray. This is an additional
photographic adjustment and makes no inference about factory choices.
"""
from __future__ import annotations

import math

import numpy as np

from flexcolor.auto_negative import _tables, _tone_setup
from flexcolor.inversion import _c519_single_point_lut
from flexcolor.selected_graph import selected_curve_graph
from research.scene_balance import _apply, balance


def _basis(t):
    """Eight control points define the degree-seven FlexColor Bézier."""
    return np.column_stack([math.comb(7, k)*t**k*(1-t)**(7-k) for k in range(8)])


def _curve(x, target, gray_lut, grid, basis):
    from scipy.optimize import nnls

    codes = np.arange(16384)
    desired = np.interp(target*64+31, gray_lut, codes/64)
    best = None
    for power in (.6, 1., 1.7, 2.45):
        xs = np.maximum(np.arange(8), np.rint(255*np.linspace(0, 1, 8)**power)).astype(int)
        weights = _basis(np.interp(x, basis @ xs, grid))
        # A nonnegative increment per control point guarantees a monotone
        # polygon. Favor the identity weakly and enforce the top anchor.
        matrix = weights[:, 1:] @ np.tri(7)
        delta = nnls(np.vstack([matrix, np.ones(7)*100., np.eye(7)*.32]),
                     np.r_[desired, 25500., .32*np.diff(xs)])[0]
        ys = np.rint(np.r_[0, delta.cumsum()]*255/delta.sum()).astype(int)
        approx = np.interp(weights @ ys * 64, codes, gray_lut)/64
        loss = np.mean((approx - target)**2)
        if best is None or loss < best[0]:
            points = [dict(X=x, Y=y) for x, y in zip(xs.tolist(), ys.tolist())]
            best = loss, dict(Points=points)
    return best


def fit(linear, codes, flags, setup, levels):
    """Fit marginal RGB quantiles, then rebuild the integer tables from the fields."""
    if linear.shape != codes.shape or codes.dtype != np.uint16 or codes.max() > 16383:
        raise ValueError("expected matching print region and RGB14 scanner codes")
    _, recipe = balance(linear, flags)
    h, w = codes.shape[:2]
    stride = np.s_[::max(1, h//350), ::max(1, w//350)]
    signal, sample = linear[stride], codes[stride]
    valid = (signal > 0).all(axis=2)
    if flags is not None:
        valid &= ~flags[stride]
    if valid.sum() < 1024:
        raise ValueError("too few valid samples to fit a tone curve")
    target = _apply(signal[valid], np.array(recipe["low_density_stops"], np.float32),
                    np.array(recipe["span_stops"], np.float32), recipe["slope"],
                    np.array(recipe["midtone_offset"], np.float32), recipe["chroma"])
    sample = sample[valid]
    grid = np.linspace(0., 1., 4097)
    basis = _basis(grid)
    ranks = np.linspace(.005, .995, 190)
    quantiles = np.quantile(target, ranks, axis=0)
    gray = setup["Gray"]
    pivot = sum(gray[1:])//3
    gray_luts = [_c519_single_point_lut(g, pivot) for g in gray[1:]]
    default = dict(_tone_setup(None, False), EnhancedShadow=setup.get("EnhancedShadow", False))
    identity = default["Gradations"][0]
    best = None
    for gamma in (2., 2.5, 3., 3.5, 4.):
        ungraded = _tables(dict(default, Gamma=gamma), levels)
        x = np.quantile(ungraded[np.arange(3), sample]/64, ranks, axis=0)
        fits = [_curve(x[:, c], quantiles[:, c], gray_luts[c], grid, basis) for c in range(3)]
        score = sum(loss for loss, _ in fits)
        if best is None or score < best[0]:
            channels = [curve for _, curve in fits]
            fields = dict(default, Gray=gray, Gamma=gamma, ApplyCurves=True, ApplyHistogram=True,
                          Shadow=[min(levels.shadow), *levels.shadow],
                          Highlight=[max(levels.highlight), *levels.highlight],
                          Gradations=[identity, *channels, identity, identity, identity])
            best = score, fields
    tables = selected_curve_graph(best[1])
    actual = tables[np.arange(3), sample] >> 6
    return tables, dict(method="custom print curves after scanner Auto", fields=best[1],
                        preset_gamma=setup["Gamma"], relative_print=recipe,
                        fit_rgb8_mae=float(np.abs(actual.astype(float)-target).mean()))
