"""Read both RGB traces in onsemi KLI-8023/D, Figure 5 (physical page 13).

https://www.onsemi.com/download/data-sheet/pdf/kli-8023-d.pdf#page=13
The legend and adjacent peak tables disagree. Use drawing style as the key.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
from scipy.ndimage import label

KODAK_2008 = "14e3e337cc4fdb7f65480d48ad29c331f374135055b58f8178ec5a675b6bc825"
ON_SEMI = "2c230a3bd29d6458b99d49fa148ddc674cd0cd78e0191066ebd06e9e3e4f0312"
GRID = np.arange(400, 711, 10)
PALETTE = ((255, 0, 0), (0, 176, 80), (0, 0, 255))


def _ticks(rgb):
    """Fit the original gray grid to 350..1100 nm and 35..0 V/(µJ/cm²)."""
    grid = np.all(rgb == 134, axis=-1)
    xtick, ytick = [np.flatnonzero(grid.sum(axis=i) > 400) for i in (0, 1)]
    if len(xtick) != 16 or len(ytick) != 8:
        raise ValueError("unexpected chart dimensions")
    x = np.polyfit(np.arange(350, 1101, 50), xtick, 1)
    y = np.polyfit(np.arange(35, -1, -5), ytick, 1)
    if (np.max(abs(np.polyval(x, np.arange(350, 1101, 50)) - xtick)) > .6
            or np.max(abs(np.polyval(y, np.arange(35, -1, -5)) - ytick)) > .6):
        raise ValueError("grid fit exceeds pixel tolerance")
    return x, y


def _trace(pixels, color):
    # Ignore the key and any crossings near the infrared rise.
    regions, n = label(np.all(pixels[:, :755] == color, axis=2), np.ones((3, 3)))
    sizes = np.bincount(regions.ravel(), minlength=n+1)
    sizes[0] = 0
    solid_y, solid_x = np.nonzero(sizes[regions] >= 30)
    x, start = np.unique(solid_x, return_inverse=True)
    # Center of stroke in each column, even where other colors obscure it.
    y = np.bincount(start, weights=solid_y) / np.bincount(start)
    dots = np.flatnonzero((sizes >= 7) & (sizes <= 16))
    dot_y, dot_x = np.nonzero(np.isin(regions, dots))
    indices = regions[dot_y, dot_x]
    xd, yd = [np.bincount(indices, weights=t, minlength=n+1)[dots] / sizes[dots]
              for t in (dot_x, dot_y)]
    order = np.argsort(xd)
    return {"solid": (x, y), "dotted": (xd[order], yd[order])}


def digitize(pdf):
    """Map 'solid' and 'dotted' to independent 3 × 32 RGB arrays on GRID."""
    source = Path(pdf).read_bytes()
    if hashlib.sha256(source).hexdigest() != ON_SEMI:
        raise ValueError("expected onsemi KLI-8023/D Rev. 3")
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "source.pdf").write_bytes(source)
        subprocess.run(["pdfimages", "-f", "13", "-l", "13", "-png", "source.pdf", "fig"],
                       cwd=tmp, check=True)
        with Image.open(base / "fig-000.png") as im:
            if im.size != (1349, 777) or im.mode != "RGB":
                raise ValueError("unexpected image source")
            rgb = np.array(im)
    xfit, yfit = _ticks(rgb)
    samples = np.polyval(xfit, GRID)
    out = {"solid": [], "dotted": []}
    for color in PALETTE:
        for style, (x, y) in _trace(rgb, color).items():
            # Only accept long spans near the baseline where differently
            # colored dots overlap. Limit the gap to about 45 nm there.
            limit = np.where(np.minimum(y[:-1], y[1:]) >= 757, 80, 21)
            if (x[0] > samples[0] or x[-1] < samples[-1] or np.any(np.diff(x) > limit)
                    or np.any(np.diff(x) <= 0)):
                raise ValueError("incomplete trace")
            values = (np.interp(samples, x, y) - yfit[1]) / yfit[0]
            out[style].append(np.maximum(0, values))
    return {k: np.array(rows) for k, rows in out.items()}


def digitize_2008(pdf):
    """Read the DAA-only color plot in Kodak MTD/PS-0219 Rev. 4.0 page 18.

    https://datasheet.datasheetarchive.com/originals/library/Datasheets-SW12/DSASW00220857.pdf
    """
    source = Path(pdf).read_bytes()
    if hashlib.sha256(source).hexdigest() != KODAK_2008:
        raise ValueError("expected Kodak MTD/PS-0219 revision 4.0")
    colors = ("rgb(100%, 0%, 0%)", "rgb(0.392151%, 100%, 0%)", "rgb(0%, 0%, 100%)")
    rows = {}
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "source.pdf").write_bytes(source)
        subprocess.run(["pdftocairo", "-f", "18", "-l", "18", "-svg", "source.pdf", "plot.svg"],
                       cwd=tmp, check=True)
        for path in ET.parse(base / "plot.svg").iter():
            d = path.get("d", "")
            color = path.get("stroke")
            if (color not in colors or d.count("M") != 1 or "C" in d
                    or d.count("L") < 47):
                continue
            pts = np.array(d[1:].replace("L", " ").split(), float).reshape(-1, 2)
            # PDF vector coordinates, y increases upward. The 350..900 nm
            # axis spans 55 steps. Poppler omits some collinear blue vertices.
            t = 55 * (pts[:, 0] - 129.901409) / (500.219685 - 129.901409)
            if (color in rows or max(abs(t - np.rint(t))) > .04
                    or min(np.diff(t)) < .9 or round(t[0]) != 0 or round(t[-1]) != 55):
                raise ValueError("unexpected Kodak curve")
            v = 35 * (pts[:, 1] - 519.189731) / (703.206285 - 519.189731)
            rows[color] = np.maximum(0, np.interp(GRID, 350+10*np.rint(t), v))
    if len(rows) != 3:
        raise ValueError("incomplete Kodak color traces")
    return np.array([rows[k] for k in colors])


def comparison(curves, rev4, rev2):
    """Check graph readings independently of the scanner or the profile fit."""
    # Rounded regression anchors in Figure 5 at 460, 540, 580, 650 nm.
    anchors = {
        "solid": [[.5, .6, 10.4, 32], [1.7, 20.5, 12.8, 1.2], [19.5, 4, 1.4, 2.2]],
        "dotted": [[.2, .3, 1.1, 29.5], [.9, 19, 10, .2], [17.6, 1.3, .1, .1]],
    }
    for style, points in anchors.items():
        np.testing.assert_allclose(curves[style][:, [6, 14, 18, 25]], points, atol=.55, rtol=0)
    np.testing.assert_allclose(rev4, rev2, atol=.04, rtol=0)

    def by_peak(a):
        return a / a.max(axis=1, keepdims=True)

    def metrics(a):
        if a.shape != (3, 32) or not np.all(np.isfinite(a) & (a >= 0) & (a <= 35)):
            raise ValueError("unexpected spectral samples")
        n = by_peak(a)
        k = np.flatnonzero(n[0] >= .5)[0]
        half = np.interp(.5, n[0, k-1:k+1], GRID[k-1:k+1])
        return {"peak_rgb": a.max(axis=1).round(3).tolist(),
                "red_rising_half_max_nm": round(float(half), 2),
                "blue_fraction_of_peak_at_650": round(float(n[2, 25]), 5),
                "peak_normalized_rms_to_2008_rgb": np.sqrt(
                    np.mean((n - by_peak(rev4))**2, axis=1)).round(5).tolist()}

    return {"max_absolute_rev4_vs_rev2": round(float(np.max(abs(rev4-rev2))), 5),
            "kodak_2008": metrics(rev4), **{k: metrics(v) for k, v in curves.items()}}


def blue_8013(pdf, curves):
    """Compare only the nine common samples in AND9196/D Table 2, column 2.

    https://www.onsemi.com/download/application-notes/pdf/and9196-d.pdf#page=4
    Normalize at 460 nm to compare shape without using lamp or glass columns.
    """
    source = Path(pdf).read_bytes()
    if hashlib.sha256(source).hexdigest() != (
            "d6c8e50eb98a2691f42cc916c6577c62aec00f3a9e27ee689de955307b693955"):
        raise ValueError("expected onsemi AND9196/D")
    data = subprocess.run(["pdftotext", "-f", "4", "-l", "5", "-layout", "-", "-"],
                          input=source, check=True, capture_output=True).stdout.decode()
    rows = [s.split() for s in data.splitlines()]
    samples = {int(r[0]): float(r[1]) for r in rows if len(r) == 7 and r[0].isdigit()
               and "E+" in r[2] and int(r[0]) in GRID}
    if sorted(samples) != [400, 410, 420, 430, 440, 450, 460, 700, 710]:
        raise ValueError("incomplete KLI-8013 comparison")
    ref = np.array([samples[k] for k in sorted(samples)]) / samples[460]
    select = np.isin(GRID, sorted(samples))
    metrics = {}
    for name, a in curves.items():
        b = a[2, select] / a[2, 6]
        metrics[name] = round(float(np.sqrt(np.mean((b - ref)**2))), 5)
    return {"common_blue_samples": len(samples), "rms_normalized_at_460": metrics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--check", type=Path, nargs=2, metavar=("KODAK_2008", "KODAK_REV2"),
                        help="check plot anchors and compare both Kodak revisions")
    parser.add_argument("--blue-8013", type=Path, help="optional onsemi AND9196/D comparison")
    args = parser.parse_args()
    traces = digitize(args.pdf)
    result = {"wavelength_nm": GRID.tolist(),
              "rgb_v_per_microjoule_per_square_cm": {
                  k: v.round(3).tolist() for k, v in traces.items()}}
    if args.check:
        from research.x5_candidate import digitize as digitize_rev2
        rev4 = digitize_2008(args.check[0])
        result["checks"] = comparison(traces, rev4, digitize_rev2(args.check[1]))
    if args.blue_8013:
        candidates = dict(traces)
        if args.check:
            candidates["kodak_2008"] = rev4
        result["partial_8013"] = blue_8013(args.blue_8013, candidates)
    print(json.dumps(result))
