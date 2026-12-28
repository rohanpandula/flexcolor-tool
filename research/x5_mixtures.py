"""Do all nine sequential camera signals determine a scanner response?

Stress test with synthetic spatial mixtures of measured slide patches. A
modeled clear negative sits in front of both mixtures. No physical X5 data.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

from research import hct_response, rgb_film, spectral_station, superia_check
from research.unpaired_spectra import _normalized


def pair(camera, objective):
    """Two nonnegative area averages with matched camera readings."""
    n = len(objective)
    matrix = np.column_stack((np.ones(n), camera))
    # Orthonormal constraints avoid poorly scaled weak camera channels.
    u, s, _ = np.linalg.svd(matrix, full_matrices=False)
    if s[-1] < s[0]*1e-12:
        raise ValueError("camera constraints are dependent")
    a = np.vstack((np.c_[u.T, -u.T], np.r_[np.ones(n), np.zeros(n)]))
    result = linprog(np.r_[-objective, objective], A_eq=a, b_eq=np.r_[np.zeros(len(s)), 1.],
                     options={"primal_feasibility_tolerance": 1e-9,
                              "dual_feasibility_tolerance": 1e-9})
    if not result.success:
        raise ValueError("no simultaneous match")
    area = result.x.reshape(2, n)
    readings = area @ camera
    if (area.min() < -1e-10 or np.max(abs(area.sum(axis=1)-1)) > 1e-9
            or np.max(abs(readings[0]-readings[1])) > 1e-9):
        raise ValueError("failed to reproduce a matched pair")
    return area


def run(folder, sensor, pdf):
    batches = {n: hct_response.read_batch(folder, n) for n in hct_response.BATCHES}
    library = np.concatenate([s for _, s, _ in batches.values()])
    names = [n + "." + patch for n, (_, _, ids) in batches.items() for patch in ids]
    data = json.loads(Path(__file__).with_name("x5_candidate.json").read_text())
    shape = np.array(data["trials"]["DINS"]["0.01"]["common_shape"])
    scan = _normalized(np.array(data["kodak_typical_rgb"]) * shape)
    base = superia_check.reference(pdf)[0, 2:-1]
    stacked = library * base
    sensor_rgb = spectral_station.sony_table(sensor)
    lamp = rgb_film.digitized_led(spectral_station.GRID)
    camera = np.vstack([spectral_station.weights(sensor_rgb, power)[:, 2:-1] for power in lamp])
    nine = stacked @ _normalized(camera).T
    scanner = stacked[:, 2:-7] @ scan.T
    net_white = base[2:-7] @ scan.T
    anchor = np.array(data["observed_949_base"])
    output = {}
    for i, ch in enumerate("RGB"):
        area = pair(nine, scanner[:, i])
        readings = area @ nine
        codes = np.sqrt((anchor**2-35*16383) * (area @ scanner) / net_white + 35*16383)
        output[ch] = dict(
            patch_fractions=[{names[j]: float(row[j]) for j in np.flatnonzero(row)} for row in area],
            estimated_rgb14=codes.round(3).tolist(),
            max_relative_nine_error=float(np.max(abs(readings[0]/readings[1]-1))),
            separation_rgb14=round(float(codes[0, i]-codes[1, i]), 3))
    return dict(scope="Synthetic averages of measured RVP patches behind a modeled Superia base. "
                      "A7R IV sensor proxy, sampled LED plots and candidate scanner. "
                      "Maximize linear channel separation. No observed camera or scanner error.",
                spectra=len(names), constraints=9, sensor_sha256=spectral_station.SONY_SHA256,
                cases=output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "sensor", "pdf"):
        p.add_argument(name, type=Path)
    print(json.dumps(run(**vars(p.parse_args())), indent=2, allow_nan=False))
