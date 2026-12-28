"""Cross-check HCT 4062 against the shared ICC, original Velvia samples and a 949 base.

No network, raw scan synthesis or camera/X5 pairs. The two experiments are
separate. One interpolates profile RGB. The other approximates spectra using
different slides on the same nominal film stock. Both predict the ICC's DevD.
"""

import argparse
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np

from flexcolor import monotone_x5, x5_chart
from research import hct_match, superia_check
from research.extract_wolf import NM, PATCHES
from research.scanner_spectra import D50, VISIBLE, Effective, fit, infer
from research.unpaired_spectra import _NM, _d50
from research.x5_chart_check import _errors

HCT_SHA = "ebb482e869d444d5548772a6777fca47dbe857ebd19d1de2cff0c4f0701795dd"
ORIGIN = "https://www.colorreference.de/targets/"
BATCHES = {
    "V040102": "3c59627291a4fe2a826696ad23a34dab9dc0b997717131c884b57086cf5c4c39",
    "V040220": "4e0cb259676dd67d58099cbc835a2fe26f2220f7dd17d99cd055ada7660bd89d",
    "V040221": "af778f5ba0e2e25c887498c455fed2111befcbc74ea7da7cffb19e1d075272c1",
    "V040510": "9bcd905c193efd4286ec108e80826d8866621cc3030758de3426548a2d75cddb",
    "V041214": "42b7eae5410b8b4474bc24924ed548784f2a1ad1b945ce9ae2d9946454fd8076",
    "V041215": "66ee1639271425d519c454db303709c0f4be5ffb6eea15a07828f94d28408500",
    "V041216": "6b9d3fa82f2e90a890eb49ca9eec18dbb275451a173150c9b75817f09f4f02b1",
    "V041217": "cbe9fac6e4da8eb33a4af9491e2dc8db6e384da15505080557373e7a67ca4448",
}


def read_batch(folder, name):
    path = Path(folder) / (name + ".zip")
    with path.open("rb") as handle:
        data = handle.read(400001)
    if hashlib.sha256(data).hexdigest() != BATCHES[name]:
        raise ValueError(f"unexpected archive for {name}")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        raw = z.read(f"{name}/EXTRAS/{name}.cgt")
    lines = raw.decode("ascii").splitlines()
    fields = " ".join(
        lines[lines.index("BEGIN_DATA") + 1 : lines.index("END_DATA")]
    ).split()
    rows = np.asarray(fields).reshape(288, 91)
    if rows[:, 0].tolist() != PATCHES or not np.all(rows[:, 9::2].astype(float) == NM):
        raise ValueError("unexpected IT8 patches or wavelength grid")
    xyz = rows[:, 1:4].astype(float) / 100
    spectra = rows[:, 10::2].astype(float) / 100
    ok = ((spectra > 0) & (spectra <= 1)).all(axis=1)
    return xyz[ok], spectra[ok], np.array(PATCHES)[ok]


def rms(difference):
    return round(float(np.sqrt(np.mean(difference**2))), 7)


def library(folder, cie):
    batches = {name: read_batch(folder, name) for name in BATCHES}
    xyz, spectra, ids = (np.concatenate(arrays) for arrays in zip(*batches.values()))
    names = np.concatenate([np.repeat(k, len(v[0])) for k, v in batches.items()])
    # Every fold leaves out a whole batch AND removes equivalent color
    # positions in all remaining batches before inferring the test spectra.
    groups = np.array([label.rstrip("0123456789") for label in ids])
    colors = np.unique(xyz, axis=0, return_inverse=True)[1].ravel()
    estimates = np.empty_like(spectra)
    scores = {}
    for name in batches:
        held = names == name
        for row in np.unique(groups):
            test = held & (groups == row)
            train = ~held & (groups != row) & ~np.isin(colors, colors[test])
            estimates[test] = infer(xyz[test], spectra[train], cie)
        scores[name] = dict(
            url=ORIGIN + name + ".zip",
            sha256=BATCHES[name],
            excluded=sorted(set(PATCHES) - set(ids[held])),
            rms=rms(estimates[held] - spectra[held]),
        )
    return spectra, dict(
        spectra=len(ids),
        batches=scores,
        grid_nm=[380, 780, 10],
        xyz_rms=rms(spectra @ cie * D50 - xyz),
        test="Hold out each batch and remove each tested patch row (including all GS together) from all other batches. Exclude exact XYZ duplicates. Related IT8 colors can remain.",
        transmission_rms=rms(estimates - spectra),
        transmission_absolute_p99=round(
            float(np.percentile(abs(estimates - spectra), 99)), 7
        ),
    )


def split(test, *colors):
    """Drop training duplicates under either version of the chart."""
    train = ~test
    for xyz in colors:
        groups = np.unique(xyz, axis=0, return_inverse=True)[1].ravel()
        train &= ~np.isin(groups, groups[test])
    return train


def chart_fit(chart, train, test):
    if not np.any(train & chart.ramp):
        # The fallback gamma estimator needs a ramp. Select its 30 least
        # chromatic training patches by relative XYZ, never test labels.
        chroma = np.ptp(chart.xyz, axis=1) / chart.xyz.mean(axis=1)
        subset = np.flatnonzero(train)[np.argsort(chroma[train])[:30]]
        chart = replace(chart, ramp=np.isin(np.arange(len(train)), subset))
    model = monotone_x5._fit(chart, train)
    report = _errors(model.predict(chart.xyz[test]), chart.device[test])
    report["equal_relative_xyz_018_predictions_rgb8"] = (
        (model.predict(np.full(3, 0.18)) * 255).round(3).tolist()
    )
    return report


def transfer(model, superia, measured):
    """Keep the chart gain for the unanchored test. Then show power ambiguity."""
    signals = superia @ model.weights.T
    tests = {}
    for label, exponent in (("chart_power", model.gamma), ("sqrt", 2.0)):
        pred = 16383 * signals ** (1 / exponent)
        tests[label] = dict(
            base_rgb14=pred[0].round(1).tolist(),
            error_pct=(100 * (pred[0] / measured - 1)).round(3).tolist(),
        )
    tests["anchored_mid_rgb14_unverified"] = {
        str(power): (measured * (signals[1] / signals[0]) ** (1 / power))
        .round(1)
        .tolist()
        for power in (2.0, 2.2)
    }
    return tests


def benchmark(icc, target, folder, pdf, fff):
    keys, cie_table = hct_match.profile(icc)
    ref, meta = hct_match.reference(Path(target), keys)
    if meta["archive_sha256"] != HCT_SHA or not np.array_equal(
        hct_match.regenerate(ref[:, 3:]), cie_table
    ):
        raise ValueError("expected an exact match to HCT 4062")
    chart = x5_chart._chart(x5_chart._tags(icc))
    original = replace(chart, xyz=ref[:, :3] / 100 / chart.white)
    cie = _d50()[:, 2:-1].T
    spectra, diagnostics = library(folder, cie)
    hct = infer(ref[:, :3] / 100, spectra, cie)
    icc_hct = infer(cie_table[:, :3] / 100, spectra, cie)
    sample = superia_check.reference(pdf)[:, np.isin(_NM, NM[VISIBLE])]
    measured, span = superia_check.observe(fff)
    previous = json.loads(Path(__file__).with_name("scanner_spectra.json").read_text())
    old = previous["sensitivity_by_smoothing"]["1.0"]
    old_model = Effective(np.array(old["weights_rgb_by_nm"]), np.array(old["gamma"]))
    results = {}
    for label, test in (
        ("DINS", np.isin(chart.rows, list(x5_chart._TEST_ROWS))),
        ("near_neutral_strip", chart.ramp),
    ):
        train = split(test, original.xyz, chart.xyz)
        trials = {}
        for penalty in (0.2, 1.0, 10.0):
            model = fit(hct[train], chart.device[train], penalty)
            entry = dict(
                **model.summary(),
                errors=_errors(model.predict(hct[test]), chart.device[test]),
            )
            if label == "DINS":
                entry["base_check"] = transfer(model, sample, measured)
                if penalty == 1.0:
                    entry["weights_rgb_by_nm"] = model.weights.round(9).tolist()
            trials[str(penalty)] = entry
        alt = fit(icc_hct[train], chart.device[train])
        results[label] = dict(
            train=int(train.sum()),
            test=int(test.sum()),
            removed_duplicates=int((~(train | test)).sum()),
            empirical_icc_xyz=chart_fit(chart, train, test),
            empirical_reference_xyz=chart_fit(original, train, test),
            spectral_reference_xyz=trials,
            spectral_icc_xyz_smooth_1=_errors(
                alt.predict(icc_hct[test]), chart.device[test]
            ),
        )
    return dict(
        scope="Device RGB from one shared slide profile. No provenance for its hardware or raw encoding. The only physical negative check is a single 949 base.",
        profile_sha256=x5_chart.X5_SHA256,
        reference=meta,
        prior=diagnostics,
        wavelengths_nm=NM[VISIBLE].tolist(),
        check_949=dict(
            sheet_sha256=superia_check.PDF_SHA,
            plane_sha256=superia_check.PLANE_SHA,
            base_rgb14=measured.tolist(),
            block_span_rgb14=span.tolist(),
            assumptions="Typical Superia 800, unknown process and exposure. The anchored results force an exact base at both powers. No measured midpoint.",
            previous_prior=transfer(old_model, sample, measured),
            previous_chart_error=old["x5_heldout"],
        ),
        shared_chart=results,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("icc", "target", "folder", "pdf", "fff"):
        parser.add_argument(name, type=Path)
    print(json.dumps(benchmark(**vars(parser.parse_args())), indent=2, allow_nan=False))
