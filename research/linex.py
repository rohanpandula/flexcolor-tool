"""Digitize OSRAM FO 5042 (March 2003), p. 2. This A4 lamp is an X5 proxy."""
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import numpy as np


SOURCE = "https://datasheet.datasheetarchive.com/originals/library/Datasheet-049/DSA00101801.pdf"
LINEX_SHA = "de264fb42b35d0fd005216458b89df310014dcf1d844c8d97937a025e0beb8cc"


def spectrum(path, grid_nm):
    """Mean relative intensity per centered, equal-width wavelength band.

    Integrate the drawn polyline exactly inside each bin. Assume zero power
    outside its plotted support. No absolute radiometric scale is available.
    """
    grid = np.asarray(grid_nm, dtype=float)
    if (grid.ndim != 1 or grid.size < 2 or not np.all(np.isfinite(grid))
            or grid[1] <= grid[0] or not np.allclose(np.diff(grid), grid[1]-grid[0])):
        raise ValueError("expected regularly spaced increasing wavelengths in nm")
    with Path(path).open("rb") as stream:
        data = stream.read(558352)
    if hashlib.sha256(data).hexdigest() != LINEX_SHA:
        raise ValueError("expected OSRAM FO 5042, LINEX LX24T3/956/A4")
    with TemporaryDirectory() as folder:
        pdf, svg = Path(folder)/"lamp.pdf", Path(folder)/"lamp.svg"
        pdf.write_bytes(data)
        subprocess.run(["pdftocairo", "-f", "2", "-l", "2", "-svg", str(pdf), str(svg)],
                       check=True)
        lines = [el.get("d", "") for el in ET.parse(svg).iter()
                 if el.get("stroke") == "rgb(0%, 0%, 50.196838%)"]
    if not lines:
        raise ValueError("missing blue spectrum in OSRAM chart")
    # Poppler splits this polyline into multiple paths with common endpoints.
    xy = np.unique(np.concatenate([
        np.array(d.replace("M", " ").replace("L", " ").split(), float).reshape(-1, 2)
        for d in lines
    ]), axis=0)
    # Chart frame in PDF points. Vertical coordinates increase upwards.
    wave = 350 + (xy[:, 0]-120.71875)*500/(540.601562-120.71875)
    power = (xy[:, 1]-420)*6/(647.21875-420)
    if (len(wave) != 192 or np.any(np.diff(wave) <= 0) or np.min(power) < 0
            or not np.allclose([wave[0], wave[-1], wave[power.argmax()], power.max()],
                               [380.23, 780.19, 544.13, 5.013], atol=.05)):
        raise ValueError("unexpected OSRAM spectrum vertices")
    width = grid[1]-grid[0]
    edges = np.clip(np.r_[grid-width/2, grid[-1]+width/2], wave[0], wave[-1])
    nodes = np.union1d(edges, wave)
    y = np.interp(nodes, wave, power)
    area = np.r_[0, np.cumsum(np.diff(nodes)*(y[1:]+y[:-1])/2)]
    return np.diff(area[np.searchsorted(nodes, edges)])/width
