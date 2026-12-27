"""Portable arithmetic tests and optional full retained camera-state replays."""

import hashlib
import json
import os
from pathlib import Path
import struct

import numpy as np
import pytest

from flexcolor.lut import load_lut
from research import calibration_matrix as matrix
from research.verify_calibration_provenance import XML_HASH, checked, verify


EVIDENCE = json.loads((Path(__file__).parent / "research/calibration_matrix_evidence.json").read_text())


def digest(values):
    return hashlib.sha256(np.asarray(values, dtype="<f8").tobytes()).hexdigest()


def test_identity_state_is_composed_from_both_constant_matrices():
    result = matrix.correction_matrix(np.eye(3))
    assert digest(result) == EVIDENCE["identity_matrices"]["correction"]["sha256"]
    assert digest((matrix.XYZ_TO_RGB, matrix.RGB_TO_YCBCR)) == EVIDENCE["numeric_constants"]["matrix_bytes_sha256"]
    assert not np.array_equal(result, matrix._product(matrix.XYZ_TO_RGB, matrix.RGB_TO_YCBCR))


def test_interpolation_decodes_signed_coefficients_and_preserves_row_order():
    profile = {"tf": 6000, "tt": 2000, "mf": list(range(-4, 5)), "mt": [-2] * 9}
    expected = np.arange(-2, 7).reshape(3, 3) / 4
    np.testing.assert_array_equal(matrix.profile_matrix(profile, 4000), expected)
    for bad in (False, 4000.0, 0, 6001):
        with pytest.raises(ValueError, match="temperature"):
            matrix.profile_matrix(profile, bad)
    with pytest.raises(ValueError, match="matrix"):
        matrix.profile_matrix({**profile, "mt": [np.nan] * 9}, 4000)


def test_reject_an_inconsistent_temperature_or_a_changed_copy():
    state = bytearray(0x6F0)
    struct.pack_into("<d", state, 0x1F0, 5454.0)
    struct.pack_into("<I", state, 0x6EC, 5454)
    first, final = np.eye(3), matrix.correction_matrix(np.eye(3))
    state[0x644:0x68C] = first.astype("<f8").tobytes()
    for offset in (0x90, 0xD8, 0x5A4):
        state[offset:offset+72] = final.astype("<f8").tobytes()
    assert matrix.verify_state(state, first, final) == EVIDENCE["identity_matrices"]
    for offset in (0x90, 0xD8, 0x5A4, 0x644, 0x6EC, 0x1F0):
        altered = state.copy()
        altered[offset] ^= 1
        with pytest.raises(ValueError):
            matrix.verify_state(altered, first, final)


def test_leica_interpolation_and_multiplication_order():
    if "FLEXCOLOR_RE" not in os.environ:
        pytest.skip("set FLEXCOLOR_RE to the installer resource directory")
    xml = Path(os.environ["FLEXCOLOR_RE"]) / "LUTTableleica.xml"
    checked(xml, XML_HASH)
    profile = load_lut(xml)
    intermediate = matrix.profile_matrix(profile, 4892)
    final = matrix.correction_matrix(intermediate)
    retained = EVIDENCE["calibrated_matrices"]
    assert digest(intermediate) == retained["sensor_to_xyz"]["sha256"]
    assert digest(final) == retained["correction"]["sha256"]
    # Both alternatives look equivalent numerically, even at SIMD precision.
    # The raw double-precision state distinguishes them.
    high = 1 + np.asarray(profile["mf"]).reshape(3, 3) / 2
    low = 1 + np.asarray(profile["mt"]).reshape(3, 3) / 2
    naive = high + (low - high) * (108 / 2100)
    assert np.count_nonzero(naive != intermediate) == 5
    left = matrix._product(matrix.correction_matrix(np.eye(3)), intermediate)
    assert np.count_nonzero(left != final) == 4
    np.testing.assert_array_equal(left.astype("f4"), final.astype("f4"))


def test_complete_retained_exports_with_xml_and_temperature_controls():
    if "FC_ORACLE_ROOT" not in os.environ:
        pytest.skip("set FC_ORACLE_ROOT to the retained evidence directory")
    expected = {k: v for k, v in EVIDENCE.items() if k != "numeric_constants"}
    observed = verify(Path(os.environ["FC_ORACLE_ROOT"]))
    assert observed == expected
    assert len(observed["exports"]) == 8
    for case in observed["exports"]:
        branches = case["branches"]
        assert branches["aligned"]["xml_4892"]["maximum_delta"] == 0
        if case["capture"] == "capture40x32":
            assert branches["unaligned"]["xml_4892"]["differences"] == 886
        else:
            for branch in branches.values():
                assert branch["xml_4892"]["differences"] == 0
                assert all(branch["control_differences"].values())
