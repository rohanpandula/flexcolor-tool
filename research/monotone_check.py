"""Validate exposure behavior and profile prediction on the local X5 chart."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from flexcolor import monotone_x5, x5_chart, x5_response
from research.x5_chart_check import _errors
from research.x5_response_check import _rays


def _cross_validation(source, eligible):
    rows = sorted(set(source.rows[eligible]))
    groups = ["".join(rows[i::5]) for i in range(5)]
    pred = np.full_like(source.device, np.nan)
    for group in groups:
        train, test = source.split(group)
        model = monotone_x5._fit(source, train & eligible)
        pred[test] = model.predict(source.xyz[test])
    if not np.all(np.isfinite(pred[eligible])):
        raise ValueError("incomplete cross validation")
    return {"groups": groups, "pooled": _errors(pred[eligible], source.device[eligible])}


def check(icc):
    data = x5_chart._chart(x5_chart._tags(icc))
    train, test = data.split(x5_chart._TEST_ROWS)
    model = monotone_x5._fit(data, train)
    old = x5_response._fit(data, train)
    u = data.xyz / data.xyz.max(axis=1, keepdims=True)
    neutral = np.repeat((np.arange(16385) / 16384)[:, None] ** 2, 3, axis=1)
    neutral_min = (np.diff(model.predict(neutral), axis=0)*255).min(axis=0)
    return {
        "scope": "Device codes on the X5/949 ICC chart. No validation of actual negatives.",
        "limits": "Model and guard choices explored on this same profile. Row groups excluded from each fit. Scores are internal diagnostics.",
        "protocol": "55 monomials in fifth roots, 3 faces of 33 by 33 directions and 49 increasing intensities. No 848 or Sony inputs.",
        "heldout_rows": x5_chart._TEST_ROWS, "training": int(train.sum()),
        "previous": _errors(old.predict(data.xyz[test]), data.device[test]),
        "monotone": _errors(model.predict(data.xyz[test]), data.device[test]),
        "training_cross_validation": _cross_validation(data, train),
        "neutral_minimum_rgb8_steps": neutral_min.round(8).tolist(),
        "stress": "129 steps per color through peak 1. The monotone table bounds outputs before testing.",
        "previous_stress": _rays(old, u), "monotone_stress": _rays(model, u),
        "monotone_extended_stress": _rays(model, u*4),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("icc", type=Path)
    print(json.dumps(check(parser.parse_args().icc), indent=2, allow_nan=False))
