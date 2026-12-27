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
from research.verify_calibration_provenance import XML_HASH, checked, temperature_prediction, verify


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


def test_default_temperature_uses_the_decoded_flash_response_before_interpolation():
    # A deliberately asymmetric synthetic matrix distinguishes row and column
    # order. No temperature, interpolated state or reference pixels are given.
    profile = {"mf": [-2, 0, -2, -2, -2, 0, 0, -2, -2], "vf": [1, 0, 2]}
    np.testing.assert_array_equal(matrix.flash_xyz(profile), [1, 2, 1.5])
    for invalid in ([0, 1], [1, np.nan, 0], [[0, 0, 0]]):
        with pytest.raises(ValueError, match="white point"):
            matrix.flash_xyz({**profile, "vf": invalid})


def test_identity_temperature_is_scale_invariant_and_the_central_isotherm_matches():
    identity = matrix.correlated_temperature([1, 1, 1])
    assert identity == pytest.approx(5454.02764322717, abs=1e-9)
    assert matrix.unambiguous_kelvin(identity) == EVIDENCE["identity_matrices"]["temperature"]
    assert matrix.correlated_temperature([512, 512, 512]) == identity
    u, v = 0.21142, 0.32312
    xyz = [3 * u, 2 * v, 4 - u - 10 * v]
    assert matrix.correlated_temperature(xyz) == pytest.approx(5000, abs=1e-9)
    assert digest(matrix._ISOTHERMS) == EVIDENCE["numeric_constants"]["isotherm_bytes_sha256"]


def test_temperature_rejects_extrapolation_and_unresolved_rounding():
    for xyz in ([1, 1], [1, 0, 1], [1, 1, np.inf], [1, 1, 0.1], [1, 1, 3]):
        with pytest.raises(ValueError):
            matrix.correlated_temperature(xyz)
    assert matrix.unambiguous_kelvin(4892.499999) == 4892
    for value in (4892.5, 4892.9, 0, -1, np.nan, np.inf):
        with pytest.raises(ValueError):
            matrix.unambiguous_kelvin(value)


def test_leica_interpolation_and_multiplication_order():
    if "FLEXCOLOR_RE" not in os.environ:
        pytest.skip("set FLEXCOLOR_RE to the installer resource directory")
    xml = Path(os.environ["FLEXCOLOR_RE"]) / "LUTTableleica.xml"
    checked(xml, XML_HASH)
    profile = load_lut(xml)
    prediction = temperature_prediction(profile)
    assert prediction == EVIDENCE["temperature_prediction"]
    assert prediction["flash_integer"] == 4892
    assert all(abs(t - 4892) > 1 for t in prediction["alternate_kelvin"].values())
    intermediate = matrix.profile_matrix(profile, prediction["flash_integer"])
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
    additional = {"numeric_constants", "profile_comparison"}
    expected = {k: v for k, v in EVIDENCE.items() if k not in additional}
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


def test_profile_comparison_keeps_both_identical_flash_candidates_and_every_negative():
    from research.verify_calibration_provenance import compare_profile_tables

    observed = EVIDENCE["profile_comparison"]
    directory = Path(os.environ["FLEXCOLOR_RE"]) if "FLEXCOLOR_RE" in os.environ else None
    if directory and all((directory / name).is_file() for name in observed):
        # Independently compare the installed files with the pinned Flash grid.
        profile = load_lut(directory / "LUTTableleica.xml")
        target = np.asarray(profile["LUTTableFlashStd"], dtype="<f8").tobytes()
        actual = compare_profile_tables(directory, tuple(EVIDENCE["bounds"]), target)
        assert {name: actual[name] for name in observed} == observed
    records = {(name, table): info for name, row in observed.items()
               for table, info in row["tables"].items()}
    assert len(records) == 28
    assert {key for key, row in records.items() if row["matches"]} == {
        ("LUTTableleica.xml", "LUTTableFlashStd"), ("LUTTableleica.xml", "LUTTableFlashRepro"),
    }
    short = [row for row in records.values() if row["words"] != 18690]
    assert short == [{"words": 18689, "different_shared_words": 18688, "matches": False}] * 2
    other = [row["different_shared_words"] for row in records.values()
             if not row["matches"] and row["words"] == 18690]
    assert len(other) == 24 and min(other) == 18679


def test_profile_comparison_requires_exact_length_and_bits(tmp_path):
    import plistlib

    from research.verify_calibration_provenance import compare_profile_tables

    filename = "LUTTableTest.xml"
    profile = {
        "CbS": 0, "CbE": 0, "CrS": 0, "CrE": 0, "DivFactor": 1,
        "mf": [0] * 9, "mfd": [0] * 9,
        "LUTTableFlashStd": [0.0, 1.0], "LUTTableFlashRepro": [-0.0, 1.0],
        "LUTTableTSStd": [0.0], "LUTTableTSRepro": [0.0, 1.0, 2.0],
    }
    (tmp_path / filename).write_bytes(plistlib.dumps(profile))
    result = compare_profile_tables(tmp_path, (0, 0, 0, 0, 1), struct.pack("<dd", 0, 1))
    tables = result[filename]["tables"]
    assert [key for key, row in tables.items() if row["matches"]] == ["LUTTableFlashStd"]
    assert tables["LUTTableFlashRepro"]["different_shared_words"] == 1
    for name in ("LUTTableTSStd", "LUTTableTSRepro"):
        assert tables[name]["different_shared_words"] == 0
