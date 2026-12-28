"""Relative visible emission in OSRAM 123 D05 E, p. 2, a generic LINEX plot."""
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import numpy as np


SOURCE = ("https://web.archive.org/web/20081203104718id_/http://www.osram.com/"
          "_global/pdf/Professional/Display_Optic/Display_Systems/123D005GB_PI_LINEX.pdf")
FAMILY_SHA = "e8cb4f2d04ff9166a2ea7ed42d8eca616ed1cbae23157e4048105dfcfd6f1f13"


def _average(nm, power, grid):
    """Integrate each positive-width segment over its overlap with each band."""
    width = grid[1] - grid[0]
    bands = grid[:, None]
    keep = np.diff(nm) > 0
    x = nm[:-1][keep]
    left = np.maximum(x, bands-width/2)
    right = np.minimum(nm[1:][keep], bands+width/2)
    slope = np.diff(power)[keep] / np.diff(nm)[keep]
    height = power[:-1][keep] + ((left+right)/2 - x)*slope
    return (height*np.maximum(0, right-left)).sum(axis=1)/width


def spectrum(pdf_path, grid_nm):
    """Band means on a regular grid, with zero outside 380–780 nm.

    The plot belongs to a family brochure. It cannot identify the 150 mm
    lamp's phosphor mixture or recover absolute exposure.
    """
    grid = np.asarray(grid_nm, dtype=float)
    if (grid.ndim != 1 or grid.size < 2 or not np.all(np.isfinite(grid))
            or grid[1] <= grid[0] or not np.allclose(np.diff(grid), grid[1]-grid[0])):
        raise ValueError("expected regularly spaced increasing wavelengths in nm")
    with Path(pdf_path).open("rb") as stream:
        data = stream.read(473962)
    if hashlib.sha256(data).hexdigest() != FAMILY_SHA:
        raise ValueError("expected OSRAM 123 D05 E LINEX family brochure")
    with TemporaryDirectory() as folder:
        pdf, svg = Path(folder)/"family.pdf", Path(folder)/"family.svg"
        pdf.write_bytes(data)
        subprocess.run(["pdftocairo", "-f", "2", "-l", "2", "-svg", str(pdf), str(svg)],
                       check=True)
        # Use the visible chart's clipping outline, excluding the UV inset.
        paths = [el.get("d") for el in ET.parse(svg).iter()
                 if el.get("clip-rule") and el.get("d", "").count("L") == 408]
    if len(paths) != 1:
        raise ValueError("missing LINEX visible spectrum outline")
    # Two cubic segments round a step at 695 nm. The first is vertical.
    before, vertical, rest = paths[0].split("C")
    arc, after = rest.split("L", 1)
    start = np.array(vertical.split(), float)[-2:]
    t = np.linspace(0., 1., 65)[:, None]
    a, b, end = np.array(arc.split(), float).reshape(3, 2)
    curve = (1-t)**3*start + 3*(1-t)**2*t*a + 3*(1-t)*t**2*b + t**3*end
    xy = np.vstack((np.array(before[1:].replace("L", " ").split(), float).reshape(-1, 2),
                    curve, np.array(after.replace("L", " ").split(), float).reshape(-1, 2)))
    # The final two vertices close the polygon along its baseline.
    wave = 380 + (xy[:-2, 0]-318.753906)*400/(580.675781-318.753906)
    power = (761.640625-xy[:-2, 1])/(761.640625-658.742188)
    if (np.any(np.diff(wave) < 0) or np.count_nonzero(np.diff(wave)) != 267
            or not np.allclose([wave[0], wave[-1], wave[power.argmax()]], [380, 780, 543], atol=.2)
            or power.min() < 0 or abs(power.max()-1) > .001):
        raise ValueError("unexpected LINEX visible spectrum geometry")
    return _average(wave, power, grid)
