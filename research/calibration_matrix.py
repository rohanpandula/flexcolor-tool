"""Compute the two retained camera correction matrices from independent inputs.

The profile is explicit. A candidate default temperature follows from its
flash matrix and white point. One calibrated observation cannot establish
profile selection or general white balance. No executable code is loaded.
"""

import hashlib
import math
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


# Only the adjacent Robertson isotherms bracketing the two retained states.
# Reciprocal megakelvin, CIE 1960 u, v, slope. See verify_constants below.
_ISOTHERMS = (
    (175, 0.20525, 0.31647, -0.84901),
    (200, 0.21142, 0.32312, -1.01820),
    (225, 0.21807, 0.32909, -1.21680),
)


def _decode(profile, key, size):
    values = np.asarray(profile[key], dtype=np.float64)
    if values.shape != (size,) or not np.isfinite(values).all():
        raise ValueError(f"invalid profile matrix or white point {key}")
    return 1.0 + values / 2.0


def flash_xyz(profile):
    """Estimate neutral XYZ before temperature interpolation, from XML alone."""
    matrix = _decode(profile, "mf", 9).reshape(3, 3)
    white = _decode(profile, "vf", 3)
    return (matrix[:, 0] * white[0] + matrix[:, 1] * white[1]) + matrix[:, 2] * white[2]


def correlated_temperature(xyz):
    """Interpolate signed distances only between the observed isotherms."""
    xyz = np.asarray(xyz, dtype=np.float64)
    if xyz.shape != (3,) or not np.isfinite(xyz).all() or not (xyz > 0).all():
        raise ValueError("expected a finite positive XYZ triple")
    x, y, z = map(float, xyz)
    denominator = x + 15 * y + 3 * z
    if not math.isfinite(denominator):
        raise ValueError("XYZ scale exceeds the measured domain")
    u, v = 4 * x / denominator, 6 * y / denominator
    previous = None
    for reciprocal, u0, v0, slope in _ISOTHERMS:
        distance = ((v - v0) - slope * (u - u0)) / math.hypot(1, slope)
        if distance == 0:
            return 1_000_000 / reciprocal
        if previous is not None:
            left, positive = previous
            if positive > 0 > distance:
                fraction = positive / (positive - distance)
                return 1_000_000 / (left + (reciprocal - left) * fraction)
        previous = reciprocal, distance
    raise ValueError("XYZ outside the observed isotherm range")


def unambiguous_kelvin(temperature):
    """The two captures cannot distinguish truncation from nearest integer."""
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError("expected a positive finite temperature")
    low = math.floor(temperature)
    if low == 0 or temperature - low >= 0.5:
        raise ValueError("unresolved temperature rounding")
    return low


def profile_matrix(profile, kelvin):
    """One candidate interpolation, tested at the recorded 4892 K only."""
    flash, tungsten = profile["tf"], profile["tt"]
    if (any(type(t) is not int for t in (flash, tungsten, kelvin))
            or not 0 < tungsten < flash or not tungsten <= kelvin <= flash):
        raise ValueError("expected an integer temperature within the two profile anchors")

    # mf and mfd are identical in this XML. Their selection is unresolved.
    high = _decode(profile, "mf", 9).reshape(3, 3)
    low = _decode(profile, "mt", 9).reshape(3, 3)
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
    isotherms = np.asarray(_ISOTHERMS, dtype="<f8").tobytes()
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
        if data[0x6E0FB0:0x6E1010] != isotherms:
            raise ValueError(f"unexpected {label} temperature data")
        result[label] = digest
    result["coefficients_per_image"] = len(offsets)
    result["matrix_bytes_sha256"] = hashlib.sha256(expected).hexdigest()
    result["isotherm_rows_per_image"] = len(_ISOTHERMS)
    result["isotherm_bytes_sha256"] = hashlib.sha256(isotherms).hexdigest()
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
