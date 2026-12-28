"""Compare two LINEX plots and three CCD traces against disjoint ICC rows."""
import argparse
import json
from pathlib import Path

import numpy as np

from flexcolor import x5_chart
from research import ccd_variants, hct_match, hct_response, linex, linex_family, superia_check
from research.scanner_spectra import infer
from research.unpaired_spectra import _NM, _d50
from research.x5_candidate import GRID, KODAK_SHA, constrained, digitize, fixed, readout_check
from research.x5_chart_check import _errors


def folds(rows, ramp):
    """Hold out the neutral strip and split the other row labels into five groups."""
    labels = np.unique(rows[~ramp])
    return [~ramp & np.isin(rows, labels[i::5]) for i in range(5)] + [ramp]


def compare(shape, chart, xyz, spectra, film, observed, smooth):
    pred = np.empty_like(chart.device)
    results = []
    seen = np.zeros(len(xyz), int)
    for test in folds(chart.rows, chart.ramp):
        train = hct_response.split(test, xyz/chart.white, chart.xyz)
        args = shape, spectra[train], chart.device[train]
        model = constrained(*args, .1)[0] if smooth else fixed(*args)
        seen += test
        pred[test] = model.predict(spectra[test])
        results.append(dict(train=int(train.sum()), **_errors(pred[test], chart.device[test])))
    if not np.all(seen == 1):
        raise ValueError("expected disjoint coverage of the entire chart")
    args = shape, spectra, chart.device
    final = constrained(*args, .1)[0] if smooth else fixed(*args)
    return dict(crossfit=_errors(pred, chart.device), folds=results,
                full_chart_fit=final.summary(), base_test=readout_check(final.weights, film, observed))


def run(kodak, onsemi, a4, family, icc, target, folder, pdf, fff):
    ccd = {"kodak": digitize(kodak), **ccd_variants.digitize(onsemi)}
    lamps = {"a4": linex.spectrum(a4, GRID), "family": linex_family.spectrum(family, GRID)}
    keys, table = hct_match.profile(icc)
    ref, meta = hct_match.reference(target, keys)
    if (meta["archive_sha256"] != hct_response.HCT_SHA
            or not np.array_equal(hct_match.regenerate(ref[:, 3:]), table)
            or not np.array_equal(GRID, ccd_variants.GRID)):
        raise ValueError("unexpected target or wavelength grid")
    chart = x5_chart._chart(x5_chart._tags(icc))
    xyz = ref[:, :3]/100
    lib = np.concatenate([hct_response.read_batch(folder, n)[1] for n in hct_response.BATCHES])
    spectra = infer(xyz, lib, _d50()[:, 2:-1].T)
    film = superia_check.reference(pdf)[:, np.isin(_NM, GRID)]
    observed, _ = superia_check.observe(fff)
    shapes = {f"{c}_{lamp}": response * illumination for c, response in ccd.items()
              for lamp, illumination in lamps.items()}
    results = {name: {key: compare(shape, chart, xyz, spectra, film, observed, smooth)
                      for key, smooth in (("fixed", False), ("smooth", True))}
               for name, shape in shapes.items()}
    return dict(
        scope="Chart prediction only. Five color-row folds plus the neutral ramp. "
              "Full-chart fits test the 949 film base with no per-channel adjustment before evaluation. "
              "Neither lamp is an X5 measurement. No sensor suffix inferred.",
        sha256=dict(kodak=KODAK_SHA, onsemi=ccd_variants.ON_SEMI,
                    a4=linex.LINEX_SHA, family=linex_family.FAMILY_SHA,
                    target=hct_response.HCT_SHA, profile=x5_chart.X5_SHA256),
        nm=GRID.tolist(), sensor={k: v.round(6).tolist() for k, v in ccd.items()},
        emission={k: v.round(8).tolist() for k, v in lamps.items()},
        normalized_lamp_total_variation=round(float(abs(lamps["a4"]/lamps["a4"].sum()
                                                       - lamps["family"]/lamps["family"].sum()).sum()/2), 6),
        results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("kodak", "onsemi", "a4", "family", "icc", "target", "folder", "pdf", "fff"):
        parser.add_argument(key, type=Path)
    print(json.dumps(run(**vars(parser.parse_args())), indent=2, allow_nan=False))
