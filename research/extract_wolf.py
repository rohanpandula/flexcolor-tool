"""Read Wolf Faust's Velvia Set 9 and Marcel John Appelhans's Imacon 848 TIFFs.

Use the two original archives listed at https://www.colorreference.de/testdata/
and pass their common directory and a *new* output .npz filename. The images
are scaled, edited FlexColor 4.5 exports, with different Photoshop XMP labels.
Neither a raw signal nor an X5 capture is established. No profiles are applied.
"""
from __future__ import annotations

import argparse
import hashlib
import io
from pathlib import Path
import re
import zipfile

import cv2
import numpy as np

# URLs under https://www.colorreference.de/testdata/
#   testscan9cgt.zip
#   scans/Imacon%20848.zip
ARCHIVES = {
    "testscan9cgt.zip": "6fe6f76cbaaf9c3d2c8ee883409c0c2de9d42dfab77eb9e2fb49d96d0d81496f",
    "Imacon 848.zip": "bd62ceac9d42784ee74cea0bd3183c3a49511bbcfa3add8c45918dfcda4c943c",
}
NM = np.arange(380, 781, 10)
PATCHES = [f"{row}{i}" for row in "ABCDEFGHIJKL" for i in range(1, 23)]
PATCHES += [f"GS{i}" for i in range(24)]

# Measured edges of the 22 by 12 color grid on each pinned TIFF in pixels
# followed by the y center of its separate bottom strip. GS0 and GS23 are
# one cell to the left and right of the grid. Only slide 5 has a gray ramp.
GRIDS = (
    (77, 58, 921, 523, 602),
    (52, 49, 905, 516, 594),
    (75, 50, 918, 516, 594),
    (50, 48, 903, 515, 593),
    (54, 60, 905, 527, 605),
)


def checked_archive(path: Path) -> zipfile.ZipFile:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != ARCHIVES[path.name]:
        raise ValueError(f"Unexpected SHA-256 for {path.name}")
    return zipfile.ZipFile(io.BytesIO(data))


def reference(data: bytes) -> tuple[np.ndarray, np.ndarray]:
    lines = data.decode("ascii").splitlines()
    tokens = " ".join(lines[lines.index("BEGIN_DATA") + 1:lines.index("END_DATA")]).split()
    # Each row spans several lines. Columns after Lab and LCh alternate
    # wavelength (nm) and spectral transmission (percent).
    rows = np.asarray(tokens).reshape(288, 91)
    if rows[:, 0].tolist() != PATCHES or not np.all(rows[:, 9::2].astype(float) == NM):
        raise ValueError("Unexpected Set 9 patch order or spectral grid")
    xyz = rows[:, 1:4].astype(float) / 100
    transmission = rows[:, 10::2].astype(float) / 100
    if not (0 <= transmission.min() <= transmission.max() <= 1):
        raise ValueError("Invalid Set 9 spectral transmission")
    return xyz, transmission


def measure(data: bytes, slide: int, radius: int) -> dict[str, np.ndarray]:
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
    if image is None or image.dtype != np.uint16 or image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("Expected 16-bit RGB TIFF")
    profile = re.search(rb"<photoshop:ICCProfile>([^<]+)</photoshop:ICCProfile>", data)
    if profile is None:
        raise ValueError("Missing XMP label")
    x0, y0, x1, y1, bottom = GRIDS[slide - 1]
    dx, dy = (x1 - x0) / 22, (y1 - y0) / 12
    points = [(x0 + (i + .5) * dx, y0 + (j + .5) * dy) for j in range(12) for i in range(22)]
    points.extend((x0 + (i - .5) * dx, bottom) for i in range(24))
    centers = np.rint(points).astype(int)
    # Sample full-precision encoded RGB without rescaling the TIFF. A
    # 17 by 17 window stays well inside a typical 38 by 39 pixel cell.
    samples = np.stack([
        image[y-radius:y+radius+1, x-radius:x+radius+1, ::-1] for x, y in centers
    ]).reshape(288, (2 * radius + 1) ** 2, 3)
    rgb = np.median(samples, axis=1)
    return {
        "centers": centers,
        "rgb": rgb / 65535,
        "mad": np.median(np.abs(samples - rgb[:, None, :]), axis=1) / 65535,
        "rail_fraction": np.mean((samples == 0) | (samples == 65535), axis=1),
        "xmp_profile": np.repeat(profile.group(1).decode("ascii"), 288),
    }


def extract(folder: Path, radius: int = 8) -> dict[str, np.ndarray]:
    if not 1 <= radius <= 12:
        raise ValueError("Set 9 sampling radius must be between 1 and 12")
    slides = []
    with checked_archive(folder / "testscan9cgt.zip") as refs, checked_archive(folder / "Imacon 848.zip") as scans:
        for slide in range(1, 6):
            xyz, transmission = reference(refs.read(f"Testscan9-{slide}.cgt"))
            row = measure(scans.read(f"Imacon 848/testscan9_{slide}.tif"), slide, radius)
            row.update(xyz=xyz, transmission=transmission, slide=np.full(288, slide), patch=np.asarray(PATCHES))
            slides.append(row)
    return {"nm": NM, **{k: np.concatenate([s[k] for s in slides]) for k in slides[0]}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--radius", type=int, default=8)
    args = parser.parse_args()
    arrays = extract(args.folder, args.radius)
    with args.output.open("xb") as f:
        np.savez_compressed(f, **arrays)


if __name__ == "__main__":
    main()
