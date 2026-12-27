"""Benchmark the guarded X5 chart predictor against the local ICC."""

import argparse
import json
from pathlib import Path

import numpy as np

from flexcolor import x5_chart as chart
from flexcolor import x5_response as response
from research.x5_chart_check import _errors


def _comparison(data, train, test, neutral=None):
    model = response._fit(data, train)
    xyz = data.xyz[test]
    # Compare the unconstrained-in-slope quartic that had lower RMS but
    # introduced reversals near black. All three fits use identical rows.
    def features(v):
        return np.column_stack((np.sqrt(np.sqrt(v)), response._features(v)))

    coefs = chart._fit_coefficients(features(data.xyz[train]), data.device[train])
    candidates = {
        "old_root6": model.fallback.predict(xyz),
        "quartic_with_first_degree_terms": np.clip(features(xyz) @ coefs, 0, 1),
        "guarded": model.predict(xyz),
    }
    if neutral is not None:
        for name, values in (
            ("quartic_with_first_degree_terms", features(neutral) @ coefs),
            ("guarded", model.unbounded(neutral)),
        ):
            candidates[name + "_minimum_step"] = (255*np.diff(values, axis=0)).min(axis=0)
    return candidates


def _cross_validation(data, eligible):
    labels = sorted(set(data.rows[eligible]))
    groups = ["".join(labels[i::5]) for i in range(5)]
    result = {}
    for group in groups:
        train, test = data.split(group)
        test &= eligible
        for name, prediction in _comparison(data, train & eligible, test).items():
            if name not in result:
                result[name] = np.full_like(data.device, np.nan)
            result[name][test] = prediction
    scores = {name: _errors(y[eligible], data.device[eligible]) for name, y in result.items()}
    return {"row_groups": groups, "errors": scores}


def _rays(model, colors):
    values = colors[:, None, :] * np.linspace(0, 1, 129)[None, :, None] ** 2
    raw, w = model.evaluate(values)
    delta = np.diff(np.clip(raw, 0, 1), axis=1) * 255
    return {
        "rays": len(colors),
        "clipped_components": int(((raw < 0) | (raw > 1)).sum()),
        "any_fallback": int((w[:, 1:] < 1).sum()),
        "falling_steps_below_minus_0.000001": int((delta < -1e-6).sum()),
        "most_negative_or_zero_rgb8": round(min(0., float(delta.min())), 6),
    }


def check(path):
    data = chart._chart(chart._tags(path))
    train, test = data.split(chart._TEST_ROWS)
    model = response._fit(data, train)
    neutral = np.repeat((np.arange(16385) / 16384)[:, None] ** 2, 3, axis=1)
    candidates = _comparison(data, train, test, neutral)
    heldout = {k: _errors(p, data.device[test]) for k, p in candidates.items()
               if not k.endswith("minimum_step")}
    minimum = {k: values.round(7).tolist() for k, values in candidates.items()
               if k.endswith("minimum_step")}
    refs = json.loads(Path(__file__).with_name("unpaired_spectra.json").read_text())["predictions"]
    xyz = np.asarray([v["d50_xyz"] for v in refs.values()])
    fit, weight = model.evaluate(xyz)
    old = model.fallback.predict(xyz)
    controls = {name: {
        "old_rgb14": np.rint(old[i]*16383).astype(int).tolist(),
        "guarded_rgb14": np.rint(fit[i]*16383).astype(int).tolist(),
        "polynomial_weight": round(float(weight[i]), 5),
    } for i, name in enumerate(refs)}
    return {
        "scope": "X5 profile chart only. No physical gate, scanner negative, camera or native export error is measured.",
        "limits": "Model variants and guards were explored on this same profile. Reserved rows were excluded from every fit. Scores are internal diagnostics.",
        "icc_sha256": chart.X5_SHA256,
        "input": "CIED XYZ divided by 100 and media white per component.",
        "model": "31 fourth-root monomials of degrees 2 to 4. Unit white fixed. Square-root continuation below peak 0.002. Guarded blend to the old chart fit.",
        "test_rows": chart._TEST_ROWS,
        "training": int(train.sum()),
        "heldout": int(test.sum()),
        "heldout_errors": heldout,
        "training_cross_validation": _cross_validation(data, train),
        "neutral_minimum_rgb8_steps_on_16384_squared_intervals": minimum,
        "simulated_controls": controls,
        "ray_protocol": "129 steps uniform in square root of intensity. RGB8 steps are continuous. Fallback count excludes black. Intensifying chart colors up to a peak of one is a stress test outside the measured chart.",
        "chart_rays": _rays(model, data.xyz),
        "simulated_control_rays": _rays(model, xyz),
        "stress_rays": _rays(model, data.xyz / data.xyz.max(axis=1, keepdims=True)),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("icc", type=Path)
    print(json.dumps(check(parser.parse_args().icc), indent=2, allow_nan=False))
