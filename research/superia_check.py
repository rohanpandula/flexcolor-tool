"""Check the X5 estimate against an existing Superia base without a Sony scan.

Read Fujifilm AF3-068E p. 4, plot 18 by extracting its vector curves via
Poppler. The base scan and the published film sample are different specimens.
Neither enters the fit. This does not establish the scanner's spectral response.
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

from flexcolor import monotone_x5, x5_chart, x5_response
from flexcolor.scanner_fff import read_scanner_fff
from research.scanner_spectra import D50, Effective
from research.unpaired_spectra import _d50, _NM

PDF_SHA = "90ff7f3f589d09b017782d5ca21d8e76853e937cae14c98a3f24817473605390"
PLANE_SHA = "5869552c0e793e1654657c4f4692fb2eab749094b25b82d4eb5f5b47fbdb842c"


def _trace(path):
    """Evaluate the cubic Bezier segments in the PDF's upward y coordinates."""
    sections = path.split("C")
    points = np.array([float(x) for segment in sections for x in segment.split()]).reshape(-1, 2)
    if len(points) != 3*(len(sections)-1)+1 or len(sections) < 2:
        raise ValueError("unexpected control points")
    t = np.linspace(0, 1, 101)
    bernstein = np.column_stack(((1-t)**3, 3*t*(1-t)**2, 3*t*t*(1-t), t**3))
    xy = np.vstack([bernstein @ points[i:i+4] for i in range(0, len(points)-1, 3)])
    if np.any(np.diff(xy[:, 0]) < -1e-6) or not (xy[0, 0] < 341 and xy[-1, 0] > 505):
        raise ValueError("unexpected plot bounds")
    # Read the grid centers from the vector graphic. Extrapolate the axis
    # past the 400 and 700 ticks and hold the nearest density at each end.
    ticks = [342.835938, 385.601562, 428., 468.816406]
    x = np.interp(_NM, [400, 500, 600, 700], ticks)
    x[_NM < 400] = ticks[0] + (_NM[_NM < 400]-400)*(ticks[1]-ticks[0])/100
    x[_NM > 700] = ticks[-1] + (_NM[_NM > 700]-700)*(ticks[-1]-ticks[-2])/100
    y = np.interp(x, *xy.T)
    # Values above the highest labeled grid line are capped at 3 OD.
    return np.interp(y, [165.15625, 205.8125, 245.753906, 286.410156], [0, 1, 2, 3])


def reference(pdf):
    with Path(pdf).open("rb") as handle:
        original = handle.read(263301)
    if hashlib.sha256(original).hexdigest() != PDF_SHA:
        raise ValueError("expected the original Fujifilm AF3-068E PDF")
    with TemporaryDirectory() as folder:
        local = Path(folder)/"sheet.pdf"
        svg = local.with_suffix(".svg")
        local.write_bytes(original)
        subprocess.run(["pdftocairo", "-f", "4", "-l", "4", "-svg", str(local), str(svg)], check=True)
        paths = [q.get("d") for q in ET.parse(svg).iter() if q.get("d", "").count("C") == 56
                 and q.get("d").count("M") == 2 and q.get("stroke-width") == "1"]
    if len(paths) != 1:
        raise ValueError("unexpected Poppler representation of Figure 18")
    mid, base = (_trace(segment) for segment in paths[0].split("M")[1:])
    if not np.all(mid >= base) or not (.35 < base[_NM == 620].item() < .43):
        raise ValueError("unexpected density ordering or grid")
    return 10**-np.stack([base, mid])


def observe(fff):
    plane = read_scanner_fff(fff).pixels_u14
    if (plane.shape != (1400, 1859, 3)
            or hashlib.sha256(plane.astype("<u2").tobytes()).hexdigest() != PLANE_SHA):
        raise ValueError("expected the archived Superia 800 corrected RGB14 plane")
    region = plane[100:500, 300:1500]
    blocks = np.median(region.reshape(4, 100, 6, 200, 3), axis=(1, 3))
    return np.median(region, axis=(0, 1)), np.ptp(blocks, axis=(0, 1))


def score(q, measured):
    predicted = q*16383
    anchored = measured[0]*predicted[0]/predicted[0, 0]
    return {
        "predicted_base_rgb14": predicted[0].round(1).tolist(),
        "predicted_mid_rgb14_no_reference": predicted[1].round(1).tolist(),
        "base_scaled_to_match_red": anchored.round(1).tolist(),
        "remaining_gb_relative_error_pct": (100*(anchored/measured-1))[1:].round(2).tolist(),
    }


def check(pdf, fff, icc):
    spectra = reference(pdf)
    xyz = spectra @ _d50().T
    measured, span = observe(fff)
    chart = x5_chart._chart(x5_chart._tags(icc))
    new = monotone_x5.load_response(icc)
    saved = json.loads(Path(__file__).with_name("scanner_spectra.json").read_text())
    spec = saved["sensitivity_by_smoothing"]["1.0"]
    effective = Effective(np.array(spec["weights_rgb_by_nm"]), np.array(spec["gamma"]))
    return {
        "scope": "One Superia 800 base, using a published typical specimen. No paired photo, no measured neutral, no output adjustments.",
        "limitations": "Unknown exact stock revision, age, processing, illumination and device exposure. Scaling red in code space is a diagnostic, not an exposure model.",
        "sheet_sha256": PDF_SHA, "rgb14_plane_sha256": PLANE_SHA, "base_xywh": [300, 100, 1200, 400],
        "observed_median_rgb14": measured.tolist(), "block_span_rgb14": span.tolist(),
        "xyz_relative_base_mid": xyz.round(7).tolist(),
        "previous_unit_white": score(x5_response.load_response(icc).predict(xyz), measured),
        "monotone_unit_white": score(new.predict(xyz), measured),
        "monotone_media_white": score(new.predict(xyz * D50/chart.white), measured),
        "inferred_spectral_model": score(effective.predict(spectra[:, 2:-1]), measured),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("fff", type=Path)
    parser.add_argument("icc", type=Path)
    print(json.dumps(check(**vars(parser.parse_args())), allow_nan=False, indent=2))
