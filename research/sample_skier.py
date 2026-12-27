"""Read the relative spectrum on the Skier Sunray Copy Box 3 vendor chart.

Source https://www.kphoto.com.tw/index.php?category_id=57&product_id=27475&route=product%2Fproduct
Chart https://www.kphoto.com.tw/image/catalog/Product/AAA5/AAA520B_8.jpg
Keep the source local. The vendor does not supply raw values, units, a test
protocol, a revision or permission to redistribute their illustration.
"""
import hashlib
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

CHART_SHA256 = '55a8fc5b7aa377a4fbc5a3f9ec486c84af0261b6bcef276c204bfa6d28894296'


def sample_chart(path, grid, threshold=120, shift_px=0, floor_px=0):
    """Return peak-normalized power, set to zero outside the chart."""
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != CHART_SHA256:
        raise ValueError("unexpected Skier chart")
    with Image.open(BytesIO(data)) as photo:
        rgb = np.asarray(photo.convert('RGB'), dtype=float)
    # Centers of eleven white x-ticks in rows 505-507, labelled 380 to 780 nm.
    ticks = np.arange(380, 781, 40)
    centers = []
    for x in np.rint(np.linspace(570, 927, len(ticks))).astype(int):
        xs = np.arange(x - 2, x + 3)
        centers.append(np.average(xs, weights=rgb[505:508, xs].mean((0, 2))))
    line = np.polyfit(ticks, centers, 1)
    if np.max(np.abs(np.polyval(line, ticks) - centers)) > 0.2:
        raise ValueError('unexpected tick spacing')
    # Chart has colored bars, neutral grid over black, baseline near row 502.
    # Skip the vertical frame and take the nearest samples at both ends.
    xs = np.arange(574, 926)
    mask = np.ptp(rgb[225:502, xs], axis=2) >= threshold
    if not np.all(mask.any(axis=0)):
        raise ValueError('unreadable bar')
    height = (502 - 225 - np.argmax(mask, axis=0)).astype(float)
    height = np.maximum(0, height - floor_px)
    nm = np.asarray(grid)
    power = np.interp(np.polyval(line, nm) + shift_px, xs, height / height.max())
    return np.where((nm >= 380) & (nm <= 780), power, 0)


if __name__ == '__main__':
    import sys
    grid = np.arange(360, 791, 10)
    print('nm,light')
    for nm, y in zip(grid, sample_chart(sys.argv[1], grid)):
        print(f'{nm},{y:.5f}')
