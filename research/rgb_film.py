"""Build three-light negative density estimates using two film priors.

The three effective bands are assumptions. The scanner target uses a fit to
the shared chart, with no matched negative. Rebuild with Kodak E-4L and the
existing settings file. No file paths or source curves are embedded.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import numpy as np

from flexcolor.density import Station
from flexcolor.x5_chart import X5_SHA256
from research.fit_density import _fit_target, band_samples, preset, smooth_samples
from research.inferred_station import observer
from research.unpaired_spectra import _NM, _normalized


PAPER = "https://vklaboratori.com/wp-content/uploads/2018/07/kodak-pro-image-100.pdf#page=3"
DIGEST = "f2d1a1faa32bbbc96ab4f69ffa5ee7d99f8bc554392dcec42f715fb934d92700"
CENTERS = (655, 525, 455)
FWHM = (20, 22, 23)
SIGMA = tuple(float(w / np.sqrt(8*np.log(2))) for w in FWHM)
ALTERNATIVES = {"parts_table": CENTERS, "parts_plots": (655, 520, 465),
                "scanlight_description": (665, 525, 455)}


def pro_image(path):
    """Read Kodak E-4L, page 3, figure F009_0053AC, via vector coordinates."""
    with Path(path).open("rb") as f:
        data = f.read(50831)
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("expected Kodak Pro Image 100 E-4L")
    with TemporaryDirectory() as tmp:
        doc, svg = Path(tmp)/"film.pdf", Path(tmp)/"chart.svg"
        doc.write_bytes(data)
        subprocess.run(["pdftocairo", "-f", "3", "-l", "3", "-svg", str(doc), str(svg)],
                       check=True)
        lines = [el.get("d", "") for el in ET.parse(svg).iter()
                 if el.get("stroke-width") == "0.72" and el.get("d", "").startswith("M 22")
                 and el.get("d", "").count("L") > 190]
    if len(lines) != 2:
        raise ValueError("unexpected Poppler paths in Kodak plot")
    x = 225.218078 + (_NM-400)*(409.458636-225.218078)/300
    curves = []
    for line in lines:
        xy = np.array(line[1:].replace("L", " ").split(), float).reshape(-1, 2)
        if np.any(np.diff(xy[:, 0]) <= 0) or np.max(abs(xy[[0, -1], 0]-[225, 409])) > 3:
            raise ValueError("unexpected Kodak plot bounds")
        # Outside the plotted range hold the nearest point, including at 710 nm.
        curves.append((np.interp(x, *xy.T)-277.173913)*2.5/(461.413824-277.173913))
    base, mid = sorted(curves, key=np.mean)
    if not (np.all((base > 0) & (base < mid)) and .22 < base[_NM == 620].item() < .30):
        raise ValueError("invalid curve ordering or optical density")
    return 10**-base, 10**-mid


def bands(centers=CENTERS, sigma=SIGMA):
    return _normalized(np.exp(-.5*((_NM-np.array(centers)[:, None])/np.array(sigma)[:, None])**2))


def digitized_led(grid):
    """Five nm samples of the plotted shapes, including their peak discrepancies."""
    series = [
        (600, [.010, .013, .021, .034, .057, .092, .149, .227, .342, .536, .798,
               .998, .852, .406, .171, .074, .036, .021, .014, .011, .009]),
        (490, [.008, .032, .077, .179, .502, .886, .998, .991, .727, .248, .174,
               .134, .106, .084, .064, .048, .034, .024, .016, .007, .003]),
        (435, [.018, .052, .121, .308, .728, .992, .999, .902, .539, .218, .160,
               .124, .097, .077, .059, .043, .030, .020, .012, .004, .001]),
    ]
    return np.stack([np.interp(grid, start+np.arange(len(y))*5, y, left=0, right=0)
                     for start, y in series])


def curve_bands():
    """Integrate 5 nm plot samples against linearly interpolated film transmission."""
    grid = np.arange(380, 781, 5)
    interp = np.stack([np.interp(grid, _NM, v) for v in np.eye(len(_NM))], axis=1)
    return _normalized(digitized_led(grid) @ interp)


def station(profile):
    """Reuse the bounded density polynomial with a scanner signal target."""
    return Station(profile["label"], "", *(np.array(profile[k]) for k in (
        "camera_base", "camera_mid_ratio", "scanner_base", "scanner_mid", "coefficients")))


def ambiguity(camera, scanner, base, mid):
    """Construct two smooth transmissions indistinguishable to this camera model."""
    bumps = np.exp(-.5*((_NM-np.array([*CENTERS, 600])[:, None])/30)**2)
    # Project the 600 nm bump into the null space of the camera measurement.
    a = camera @ bumps.T
    v = bumps[3] - np.linalg.solve(a[:, :3], a[:, 3]) @ bumps[:3]
    v *= .65*np.min(np.minimum(mid, base-mid)/np.maximum(abs(v), 1e-12))
    pair = mid + np.array([[-1], [1]])*v
    if not np.all((pair > 0) & (pair <= base)):
        raise ValueError("invalid ambiguity example")
    return {
        "test": "Synthetic smooth spectra bounded by clear film. No assertion these dyes occur on this stock.",
        "max_relative_camera_difference": float(abs(np.diff(pair @ camera.T, axis=0)/(
            camera @ mid)).max()),
        "scanner_signal_change_pct_of_mid": (100*np.ptp(pair @ scanner.T, axis=0)/(scanner @ mid)).round(4).tolist(),
    }


def build_stock(label, base, mid):
    scanner = observer()
    camera = bands()
    raw = _fit_target(camera, base, mid, label, scanner)
    profile = {k: raw[k] for k in ("label", "camera_base", "camera_mid_ratio", "coefficients")}
    profile.update(scanner_base=raw["xyz_base"], scanner_mid=raw["xyz_mid"])
    fitted = station(profile)
    rng = np.random.default_rng(95842)
    results = {}
    for kind, values in [
        ("smooth", smooth_samples(rng, 1000, base, mid)),
        ("three_bands", band_samples(rng, 1000, base, mid, [455, 550, 640], [33, 37, 45])),
    ]:
        truth = (values @ scanner.T)/(scanner @ base)
        tests = {}
        for name, light in [("nominal", camera), ("sampled_curves", curve_bands()), ("parts_plots", bands(ALTERNATIVES["parts_plots"])),
                            ("scanlight_description", bands(ALTERNATIVES["scanlight_description"]))]:
            ratio = values @ light.T/(light @ base)
            pred, limited = fitted.project(ratio)
            errors = abs(np.log10(pred/fitted.target_base/truth))
            tests[name] = {
                "direct_median_abs_od": np.median(abs(np.log10(ratio/truth)), axis=0).round(5).tolist(),
                "fit_median_abs_od": np.median(errors, axis=0).round(5).tolist(),
                "fit_p95_abs_od": np.percentile(errors, 95, axis=0).round(5).tolist(),
                "bounded": int(limited.sum()),
            }
        results[kind] = tests
    profile["synthetic_1000_each"] = results
    profile["ambiguity"] = ambiguity(camera, scanner, base, mid)
    return profile


def compare_lamps(table):
    """Check three competing LED descriptions with an independent Sony sensor proxy."""
    from research.fit_rgb_groups import OFF, SONY
    from research.spectral_station import GRID, sony_table

    camera = sony_table(table)
    fit = json.loads(Path(__file__).with_name("rgb_group_fit.json").read_text())
    observed = fit["cameras"][SONY]["matrix"]
    comparisons = {}
    for name, centers in ALTERNATIVES.items():
        lamp = np.exp(-.5*((GRID-np.array(centers)[:, None])/np.array(SIGMA)[:, None])**2)
        signal = camera @ lamp.T
        proxy = signal / signal.diagonal()
        comparisons[name] = dict(
            nm=list(centers), open_gate_proxy=proxy.round(6).tolist(),
            mean_abs_difference_pp=round(float(100*abs(proxy-observed)[OFF].mean()), 5),
        )
    signal = camera @ digitized_led(GRID).T
    proxy = signal/signal.diagonal()
    comparisons["sampled_curves"] = dict(
        nm=GRID[digitized_led(GRID).argmax(axis=1)].tolist(), open_gate_proxy=proxy.round(6).tolist(),
        mean_abs_difference_pp=round(float(100*abs(proxy-observed)[OFF].mean()), 5),
    )
    return comparisons


def build(pdf, settings, table):
    return {
        "scanner_profile_sha256": X5_SHA256,
        "pro_image_sheet": PAPER, "pro_image_sha256": DIGEST,
        "effective_centers_nm_assumed": CENTERS, "effective_fwhm_nm_assumed": FWHM,
        "sony_proxy_limits": "A7R IV proxy in open gate versus measured A7CR through material. Neither the lamp nor the body is identified by these differences.",
        "sony_proxy": compare_lamps(table),
        "stocks": {
            "pro-image": build_stock("Kodak Pro Image 100, E-4L plot", *pro_image(pdf)),
            "ultramax": build_stock("Kodak UltraMax 400, local preset", *preset(settings)[1:]),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf")
    parser.add_argument("settings")
    parser.add_argument("sony_table")
    args = parser.parse_args()
    print(json.dumps(build(args.pdf, args.settings, args.sony_table), indent=2, allow_nan=False))
