"""Compute the two retained camera correction matrices from independent inputs.

The reader supplies two selector words. A known key names a requested
profile. A failed load has its own neutral response. The temperature
calculation takes an explicit profile. No executable code is loaded.
"""

import hashlib
import math
from pathlib import Path
import struct

import numpy as np


# These names use the spelling in the native lookup. The retained resource
# directory spells the Leica suffix with a lowercase l.
DNG_DEFAULT_ID = 7
PREHOOK_HASH = "f6f226553c7c42c9614dc712b2641eab0a38050bbc666054830a92f4e5aa3c17"
PROFILE_NAMES = {
    4: "LUTTableIxpress.xml",
    7: "LUTTableLeica.xml",
    8: "LUTTable31MP.xml",
    9: "LUTTable39MP.xml",
    0x404: "LUTTable22MPC.xml",
    0x408: "LUTTable31MPC.xml",
    0x409: "LUTTable39MPC.xml",
}
IDENTITY_BOUNDS = (-13, 54, -19, 35, 20)


def profile_key(primary, secondary):
    """Pack two unsigned state words as in 0x7052C560, C5B0 and C740."""
    if any(type(word) is not int or not 0 <= word < 2**32 for word in (primary, secondary)):
        raise ValueError("expected two unsigned 32-bit selector words")
    family = primary & 0xFF
    if family == 6:
        family = 4
    return family | (0x400 if secondary == 4 else 0)


def requested_profile(primary, secondary):
    """Return the lookup filename or None for an unlisted key, before I/O."""
    return PROFILE_NAMES.get(profile_key(primary, secondary))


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


# Robertson rows covering the seven installed unit-gain predictions. The first
# three bracket the retained Leica and identity states. Each row gives
# reciprocal megakelvin, CIE 1960 u, v and slope. See verify_constants below.
_ISOTHERMS = (
    (175, 0.20525, 0.31647, -0.84901),
    (200, 0.21142, 0.32312, -1.01820),
    (225, 0.21807, 0.32909, -1.21680),
    (250, 0.22511, 0.33439, -1.4512),
    (275, 0.23247, 0.33904, -1.7298),
    (300, 0.24010, 0.34308, -2.0637),
    (325, 0.24702, 0.34655, -2.4681),
    (350, 0.25591, 0.34951, -2.9641),
    (375, 0.26400, 0.35200, -3.5814),
    (400, 0.27218, 0.35407, -4.3633),
    (425, 0.28039, 0.35577, -5.3762),
    (450, 0.28863, 0.35714, -6.7262),
    (475, 0.29685, 0.35823, -8.5955),
    (500, 0.30505, 0.35907, -11.324),
    (525, 0.31320, 0.35968, -15.628),
    (550, 0.32129, 0.36011, -23.325),
    (575, 0.32931, 0.36038, -40.770),
    (600, 0.33724, 0.36051, -116.45),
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
    """Estimate Kelvin on the installed profiles' 175 to 600 reciprocal scale."""
    xyz = np.asarray(xyz, dtype=np.float64)
    if xyz.shape != (3,) or not np.isfinite(xyz).all() or not (xyz > 0).all():
        raise ValueError("expected a finite positive XYZ triple")
    x, y, z = map(float, xyz)
    total = x + y + z
    if not math.isfinite(total):
        raise ValueError("XYZ scale exceeds the measured domain")
    x, y = x / total, y / total
    denominator = 1.5 - x + 6 * y
    u, v = 2 * x / denominator, 3 * y / denominator
    previous = None
    for reciprocal, u0, v0, slope in _ISOTHERMS:
        length = math.sqrt(1 + slope * slope)
        distance = (v - v0) * (1 / length) - (u - u0) * (slope / length)
        if distance == 0:
            return 1_000_000 / reciprocal
        if distance < 0:
            if previous is None:
                raise ValueError("XYZ above the modeled temperature range")
            left, positive = previous
            weight = -distance / (positive - distance)
            return 1_000_000 / (left * weight + reciprocal * (1 - weight))
        previous = reciprocal, distance
    # 0x705971CD stops at the last row and clips positive distance to zero.
    return 1_000_000 / _ISOTHERMS[-1][0]


def truncate_kelvin(temperature):
    """0x7059722F truncates before an optional UI conversion, off here."""
    if isinstance(temperature, bool) or not 1 <= temperature < 2**31:
        raise ValueError("expected a finite temperature in signed integer range")
    return math.trunc(temperature)


def profile_matrix(profile, kelvin):
    """Apply the flash-anchored interpolation from 0x7052A8F0."""
    flash, tungsten = profile["tf"], profile["tt"]
    if (any(type(t) is not int for t in (flash, tungsten, kelvin))
            or not 0 < tungsten < flash < 2**31 or not 0 < kelvin < 2**31):
        raise ValueError("expected positive integer temperatures and ordered anchors")

    # 0x7052C250 reads mt and mf. Extrapolation stops at 8000 K.
    high = _decode(profile, "mf", 9).reshape(3, 3)
    low = _decode(profile, "mt", 9).reshape(3, 3)
    slope = (high - low) / (flash - tungsten)
    intercept = high - slope * flash
    return intercept + slope * min(kelvin, 8000)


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


def identity_calibration():
    """Reconstruct the neutral first grid built on a failed profile load."""
    x0, x1, y0, y1, _ = IDENTITY_BOUNDS
    x = np.arange(x0, x1 + 1, dtype="<f8")
    y = np.arange(y0, y1 + 1, dtype="<f8")
    grid = np.stack(np.meshgrid(x, y), axis=-1).astype("<f8", copy=False)
    return correction_matrix(np.eye(3)), IDENTITY_BOUNDS, grid


def _region_hashes(data, ranges):
    """Hash selected code as data using file offsets in the two pinned images."""
    return {
        name: {"file_offset": hex(start), "end_exclusive": hex(end),
               "sha256": hashlib.sha256(data[start:end]).hexdigest()}
        for name, start, end in ranges
    }


def _profile_regions(data):
    """Check data used by the reader, filename selection and missing-file path."""
    def word(offset):
        return struct.unpack_from("<I", data, offset)[0]

    if word(0x535EE2) != DNG_DEFAULT_ID:
        raise ValueError("unexpected DNG default selector")
    keys = (0x529AA5, 0x529AB7, 0x529AD7, 0x529B06, 0x529B2B, 0x529B50, 0x529B75)
    names = (0x529A95, 0x529ABC, 0x529ADC, 0x529AF7, 0x529B19, 0x529B3E, 0x529B63)
    # The seven names in these images have 20-byte slots starting at 0x71c314.
    for i, ((key, filename), k, n) in enumerate(zip(PROFILE_NAMES.items(), keys, names, strict=True)):
        offset = 0x71C314 + 20 * i
        if (word(k) != key or word(n) != 0x7071D914 + 20 * i
                or data[offset:offset+20].split(b"\0", 1)[0] != filename.encode("ascii")):
            raise ValueError("unexpected profile lookup entry")
    if tuple(struct.unpack_from("<i", data, 0x52AAAB + 10 * i)[0]
             for i in range(5)) != IDENTITY_BOUNDS:
        raise ValueError("unexpected identity grid bounds")
    return _region_hashes(data, (
        ("c621_reader_mode", 0x33AF27, 0x33AFE1),
        ("reader_dispatch", 0x33B05A, 0x33B087),
        ("b4c7_mode_check", 0x33CC8E, 0x33CCD2),
        ("reader_init", 0x535F80, 0x535F8A),
        ("dng_default_id", 0x535EDC, 0x535EE6),
        ("child_directories", 0x2E3D0F, 0x2E3D85),
        ("nested_selector", 0x536B53, 0x536BAD),
        ("camera_constructor_call", 0x33B18A, 0x33B1CD),
        ("camera_primary", 0x31CE26, 0x31CE2F),
        ("selector_accessors", 0x341CD0, 0x341D57),
        ("camera_arguments", 0x3415F3, 0x34160B),
        ("correction_setup", 0x23F73D, 0x23F75D),
        ("correction_arguments", 0x23FB1C, 0x23FBB4),
        ("correction_constructor_call", 0x3233AA, 0x3233C6),
        ("correction_selectors", 0x31F302, 0x31F34F),
        ("profile_key", 0x52BB40, 0x52BB87),
        ("profile_cache", 0x52B0D6, 0x52B156),
        ("filename_request", 0x529DB0, 0x529DD5),
        ("filename_lookup", 0x529A6A, 0x529C18),
        ("filename_data", 0x71C314, 0x71C3A0),
        ("xml_load", 0x529E55, 0x529EFF),
        ("identity_white_and_matrices", 0x52A9C7, 0x52AAD7),
        ("identity_grid", 0x52AAD7, 0x52AC35),
    ))


def _temperature_regions(data):
    return _region_hashes(data, (
        ("xml_field_mapping", 0x529EFF, 0x52A0FE),
        ("coefficient_decoder", 0x529990, 0x5299F9),
        ("converter_setup", 0x5967E0, 0x596858),
        ("profile_request", 0x52B960, 0x52B9AA),
        ("matrix_selector", 0x52B270, 0x52B2B4),
        ("flash_matrix_and_white", 0x52B482, 0x52B650),
        ("inverse_matrix", 0x2FD1B0, 0x2FD25A),
        ("matrix_vector_product", 0x2FD7B0, 0x2FD803),
        ("temperature_from_gains", 0x5964C0, 0x59670F),
        ("truncate_integer", 0x61B7C0, 0x61B86B),
        ("default_temperature_call", 0x23FC30, 0x23FCBC),
        ("explicit_or_default_temperature", 0x341648, 0x341676),
        ("sensor_matrix_call", 0x31FDF7, 0x31FE3A),
        ("sensor_matrix_setup", 0x52B9B0, 0x52BA39),
        ("sensor_matrix_inputs", 0x52B650, 0x52B84A),
        ("sensor_matrix_interpolation", 0x529CF0, 0x529D67),
    ))


def verify_constants(installer, prehook):
    """Optional read-only check of numeric data and static region identities."""
    offsets = (
        *range(0x6DEC40, 0x6DEC88, 8),
        0x733E68, 0x733E60, 0x733E58, 0x733E50, 0x733E48,
        0x731EE8, 0x731EE8, 0x733E40, 0x733E38,
    )
    expected = np.asarray((XYZ_TO_RGB, RGB_TO_YCBCR), dtype="<f8").tobytes()
    isotherms = np.asarray(_ISOTHERMS, dtype="<f8").tobytes()
    # The archived reader continues after a failed DNG read. Keep this
    # known difference separate from the shared numerical evidence.
    gate = {"file_offset": "0x33b087", "end_exclusive": "0x33b08d"}
    result = {}
    for label, path, digest in (
        ("installer", installer, "429d3992ec6315b1cfc1a474f22e87010fefdac6eeb48483e5eceab05c79a2e4"),
        ("prehook", prehook, PREHOOK_HASH),
    ):
        data = Path(path).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"unexpected {label} file hash")
        if b"".join(data[offset:offset+8] for offset in offsets) != expected:
            raise ValueError(f"unexpected {label} matrix constants")
        if data[0x6E0FB0:0x6E11F0] != isotherms:
            raise ValueError(f"unexpected {label} temperature data")
        gate[label + "_sha256"] = hashlib.sha256(data[0x33B087:0x33B08D]).hexdigest()
        for name, regions in (("temperature_regions", _temperature_regions(data)),
                              ("profile_regions", _profile_regions(data))):
            if label == "installer":
                result[name] = regions
            elif result[name] != regions:
                raise ValueError(f"{name} differ between the two images")
        result[label] = digest
    if gate["installer_sha256"] == gate["prehook_sha256"]:
        raise ValueError("expected different DNG reader success checks")
    result["different_reader_success_check"] = gate
    result["coefficients_per_image"] = len(offsets)
    result["matrix_bytes_sha256"] = hashlib.sha256(expected).hexdigest()
    # Keep the original three-row evidence alongside the wider prediction range.
    result["isotherm_rows_per_image"] = 3
    result["isotherm_bytes_sha256"] = hashlib.sha256(isotherms[:3 * 32]).hexdigest()
    result["profile_rows_per_image"] = len(_ISOTHERMS)
    result["profile_rows_sha256"] = hashlib.sha256(isotherms).hexdigest()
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
