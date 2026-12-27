"""Compute the two retained camera correction matrices from independent inputs.

This experiment starts with a selected profile and an explicit temperature.
It cannot decide whether a source selects the Leica profile or which white
balance FlexColor would choose. No executable image is loaded or required.
"""

import hashlib
from pathlib import Path
import struct

import numpy as np


# Binary64 data in the installer and the historical reference copy. See
# verify_constants for the byte locations. The second transform has two
# shared 0.5 entries. Its rounded chroma rows do not sum to exactly zero.
XYZ_TO_RGB = (
    (1.768049, -0.490119, -0.260191),
    (-0.805970, 1.750069, 0.032788),
    (0.034066, -0.093962, 1.286342),
)
RGB_TO_YCBCR = (
    (0.2989, 0.5866, 0.1145),
    (-0.1687, -0.3312, 0.5),
    (0.5, -0.4183, -0.0816),
)


def profile_matrix(profile, kelvin):
    """One candidate interpolation, tested at the recorded 4892 K only."""
    flash, tungsten = profile["tf"], profile["tt"]
    if (any(type(t) is not int for t in (flash, tungsten, kelvin))
            or not 0 < tungsten < flash or not tungsten <= kelvin <= flash):
        raise ValueError("expected an integer temperature within the two profile anchors")

    def decode(key):
        values = np.asarray(profile[key], dtype=np.float64)
        if values.shape != (9,) or not np.isfinite(values).all():
            raise ValueError(f"invalid profile matrix {key}")
        return 1.0 + values.reshape(3, 3) / 2.0

    # mf and mfd are identical in this XML. Their selection is unresolved.
    high, low = decode("mf"), decode("mt")
    slope = (high - low) / (flash - tungsten)
    intercept = high - slope * flash
    return intercept + slope * kelvin


def _product(left, right):
    """Three rounded products with left-to-right addition, without BLAS/FMA."""
    a, b = np.asarray(left, dtype=np.float64), np.asarray(right, dtype=np.float64)
    if a.shape != (3, 3) or b.shape != (3, 3):
        raise ValueError("expected 3 by 3 matrices")
    return (a[:, 0:1] * b[0] + a[:, 1:2] * b[1]) + a[:, 2:3] * b[2]


def correction_matrix(sensor_to_xyz):
    """Compose right to left. Regrouping the products changes low bits."""
    return _product(RGB_TO_YCBCR, _product(XYZ_TO_RGB, sensor_to_xyz))


def xml_calibration(profile, kelvin):
    matrix = correction_matrix(profile_matrix(profile, kelvin))
    bounds = tuple(profile[key] for key in ("CbS", "CbE", "CrS", "CrE", "DivFactor"))
    x0, x1, y0, y1, _ = bounds
    grid = np.asarray(profile["LUTTableFlashStd"], dtype="<f8")
    return matrix, bounds, grid.reshape(y1 - y0 + 1, x1 - x0 + 1, 2)


def verify_constants(installer, prehook):
    """Optional read-only check of numeric data in two known file versions."""
    offsets = (
        *range(0x6DEC40, 0x6DEC88, 8),
        0x733E68, 0x733E60, 0x733E58, 0x733E50, 0x733E48,
        0x731EE8, 0x731EE8, 0x733E40, 0x733E38,
    )
    expected = np.asarray((XYZ_TO_RGB, RGB_TO_YCBCR), dtype="<f8").tobytes()
    result = {}
    for label, path, digest in (
        ("installer", installer, "429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4"),
        ("prehook", prehook, "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"),
    ):
        data = Path(path).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"unexpected {label} file hash")
        if b"".join(data[offset:offset+8] for offset in offsets) != expected:
            raise ValueError(f"unexpected {label} matrix constants")
        result[label] = digest
    result["coefficients_per_image"] = len(offsets)
    result["matrix_bytes_sha256"] = hashlib.sha256(expected).hexdigest()
    return result


def verify_state(state, intermediate, final):
    """Check the intermediate and all three stored copies before SIMD rounding."""
    temperature = struct.unpack_from("<I", state, 0x6EC)[0]
    if struct.unpack_from("<d", state, 0x1F0)[0] != temperature:
        raise ValueError("inconsistent retained temperatures")
    record = {"temperature": temperature}
    for name, matrix, offsets in (
        ("sensor_to_xyz", intermediate, (0x644,)),
        ("correction", final, (0x90, 0xD8, 0x5A4)),
    ):
        data = np.asarray(matrix, dtype="<f8").tobytes()
        for offset in offsets:
            if data != state[offset:offset+72]:
                raise ValueError(f"{name} differs from retained matrix at {offset:#x}")
        record[name] = {"sha256": hashlib.sha256(data).hexdigest(),
                        "matching_binary64_values_per_copy": 9,
                        "offsets": [hex(offset) for offset in offsets]}
    return record
