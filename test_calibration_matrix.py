"""Portable arithmetic tests and optional full retained camera-state replays."""

from decimal import Decimal, localcontext
import hashlib
import json
import os
from pathlib import Path
import struct

import numpy as np
import pytest

from flexcolor.lut import load_lut
from research import calibration_matrix as matrix
from research.verify_calibration_provenance import (
    XML_HASH, _fallback_grid, _retained_request, checked, temperature_prediction, verify,
)


EVIDENCE = json.loads((Path(__file__).parent / "research/calibration_matrix_evidence.json").read_text())


def digest(values):
    return hashlib.sha256(np.asarray(values, dtype="<f8").tobytes()).hexdigest()


def test_profile_requests_use_low_primary_byte_and_entire_secondary_word():
    cases = {4: ("Ixpress", "22MPC"), 6: ("Ixpress", "22MPC"),
             7: ("Leica", None), 8: ("31MP", "31MPC"), 9: ("39MP", "39MPC")}
    for family, (ordinary, variant) in cases.items():
        for primary in (family, 0xFFFFFE00 | family):
            for secondary in (0, 1, 3, 5, 0x104, 0xFFFFFFFF):
                assert matrix.requested_profile(primary, secondary) == f"LUTTable{ordinary}.xml"
            expected = None if variant is None else f"LUTTable{variant}.xml"
            assert matrix.requested_profile(primary, 4) == expected
    assert matrix.profile_key(0x106, 4) == 0x404
    assert matrix.profile_key(7, 4) == 0x407
    for primary in set(range(256)) - cases.keys():
        assert matrix.requested_profile(primary, 0) is None
        assert matrix.requested_profile(primary, 4) is None
    for invalid in (True, -1, 2**32, 4.0, None):
        with pytest.raises(ValueError):
            matrix.requested_profile(invalid, 0)
        with pytest.raises(ValueError):
            matrix.requested_profile(7, invalid)


def test_same_requested_profile_has_two_distinct_load_outcomes():
    selection = EVIDENCE["profile_selection"]
    assert selection["secondary_words_differ"] is True
    assert selection["calibrated_request"] == selection["identity_request"]
    assert selection["lookup"] == {hex(k): v for k, v in matrix.PROFILE_NAMES.items()}
    assert sorted(name.lower() for name in selection["lookup"].values()) == sorted(
        name.lower() for name in EVIDENCE["profile_comparison"]
    )
    assert selection["dng_default_primary_without_child"] == matrix.DNG_DEFAULT_ID == 7
    state = bytearray(0x59C)
    for secondary in (0, 3, 0x104):
        struct.pack_into("<II", state, 0x594, 7, secondary)
        assert _retained_request(state, "LUTTableleica.xml") == selection["calibrated_request"]
    for pair in ((7, 4), (8, 0), (0x107, 0)):
        struct.pack_into("<II", state, 0x594, *pair)
        with pytest.raises(ValueError, match="selectors"):
            _retained_request(state, "LUTTableleica.xml")
    gate = EVIDENCE["numeric_constants"]["different_reader_success_check"]
    assert gate["installer_sha256"] != gate["prehook_sha256"]


def test_failed_profile_load_generates_each_coordinate_without_reading_a_profile():
    expected = EVIDENCE["profile_selection"]["identity_grid"]
    transform, bounds, grid = matrix.identity_calibration()
    assert digest(transform) == EVIDENCE["identity_matrices"]["correction"]["sha256"]
    assert grid.shape == (55, 68, 2)
    assert bounds == (-13, 54, -19, 35, 20)
    packed = b"".join(struct.pack("<dd", x, y) for y in range(-19, 36) for x in range(-13, 55))
    assert grid.tobytes() == packed
    state = bytearray(0x406F0) + packed
    struct.pack_into("<5i", state, 0x68C, *bounds)
    assert _fallback_grid(state)[1] == expected
    for offset in (0x68C, 0x69C, 0x406F0, -1):
        altered = state.copy()
        altered[offset] ^= 1
        with pytest.raises(ValueError, match="identity grid"):
            _fallback_grid(altered)


def test_identity_state_is_composed_from_both_constant_matrices():
    result = matrix.correction_matrix(np.eye(3))
    assert digest(result) == EVIDENCE["identity_matrices"]["correction"]["sha256"]
    assert digest((matrix.XYZ_TO_RGB, matrix.RGB_TO_YCBCR)) == EVIDENCE["numeric_constants"]["matrix_bytes_sha256"]
    assert not np.array_equal(result, matrix._product(matrix.XYZ_TO_RGB, matrix.RGB_TO_YCBCR))


def test_interpolation_decodes_signed_coefficients_and_preserves_row_order():
    profile = {"tf": 6000, "tt": 2000, "mf": list(range(-4, 5)), "mt": [-2] * 9}
    expected = np.arange(-2, 7).reshape(3, 3) / 4
    np.testing.assert_array_equal(matrix.profile_matrix(profile, 4000), expected)
    for bad in (False, 4000.0, 0, 2**31):
        with pytest.raises(ValueError, match="temperature"):
            matrix.profile_matrix(profile, bad)
    with pytest.raises(ValueError, match="matrix"):
        matrix.profile_matrix({**profile, "mt": [np.nan] * 9}, 4000)


def test_sensor_matrix_extrapolates_from_mf_and_caps_only_above_8000():
    profile = {"tf": 6000, "tt": 4000, "mf": [2] * 9, "mfd": [8] * 9, "mt": [0] * 9}
    for kelvin, expected in [(2000, 0), (4000, 1), (6000, 2), (7000, 2.5),
                             (8000, 3), (8001, 3), (50000, 3)]:
        np.testing.assert_array_equal(matrix.profile_matrix(profile, kelvin), expected)
    for bad in (4000, 3000, False):
        with pytest.raises(ValueError):
            matrix.profile_matrix({**profile, "tf": bad}, 4000)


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
    assert matrix.truncate_kelvin(identity) == EVIDENCE["identity_matrices"]["temperature"]
    assert matrix.correlated_temperature([512, 512, 512]) == identity
    u, v = 0.21142, 0.32312
    xyz = [3 * u, 2 * v, 4 - u - 10 * v]
    assert matrix.correlated_temperature(xyz) == pytest.approx(5000, abs=1e-9)
    assert digest(matrix._ISOTHERMS[:3]) == EVIDENCE["numeric_constants"]["isotherm_bytes_sha256"]
    assert digest(matrix._ISOTHERMS) == EVIDENCE["numeric_constants"]["profile_rows_sha256"]


def test_temperature_domain_and_truncation_at_and_above_half_kelvin():
    for xyz in ([1, 1], [1, 0, 1], [1, 1, np.inf], [1, 1, 3]):
        with pytest.raises(ValueError):
            matrix.correlated_temperature(xyz)
    assert matrix.correlated_temperature([3, 1, 0.1]) == 1_000_000 / 600
    assert matrix.truncate_kelvin(matrix.correlated_temperature([1, 1, 0.1])) == 2936
    for value in (4892, 4892.499999, 4892.5, 4892.999999):
        assert matrix.truncate_kelvin(value) == 4892
    for value in (True, 0.5, 0, -1, 2**31, np.nan, np.inf):
        with pytest.raises(ValueError):
            matrix.truncate_kelvin(value)


def _decimal_prediction(profile, key):
    # Independent XYZ-to-uv formula and signed distance ratio, using decimal
    # arithmetic to avoid the binary64 rounding of the research implementation.
    with localcontext() as ctx:
        ctx.prec = 70
        white = [1 + Decimal(str(v)) / 2 for v in profile["vf"]]
        coefficients = [1 + Decimal(str(v)) / 2 for v in profile[key]]
        x, y, z = [sum(w * c for w, c in zip(white, coefficients[i:i+3]))
                   for i in (0, 3, 6)]
        denominator = x + 15 * y + 3 * z
        u, v = 4 * x / denominator, 6 * y / denominator
        previous = None
        for row in matrix._ISOTHERMS:
            t, u0, v0, slope = map(Decimal, map(str, row))
            d = (v - v0 - slope * (u - u0)) / (1 + slope**2).sqrt()
            if d <= 0:
                t0, d0 = previous
                return 1_000_000 / (t0 + (t - t0) * d0 / (d0 - d))
            previous = t, d
        return Decimal(1_000_000) / 600


def test_profile_temperature_predictions_against_high_precision_controls():
    if "FLEXCOLOR_RE" not in os.environ:
        pytest.skip("set FLEXCOLOR_RE to the installer resource directory")
    directory = Path(os.environ["FLEXCOLOR_RE"])
    for filename, row in EVIDENCE["profile_comparison"].items():
        profile = load_lut(directory / filename)
        expected = row["unit_gain_prediction"]
        temperature = _decimal_prediction(profile, "mf")
        assert int(temperature) == expected["truncated_kelvin"]
        assert float(round(temperature, 6)) == expected["mf_vf_kelvin"]
        alternate = _decimal_prediction(profile, "mfd")
        assert float(round(alternate, 6)) == expected["mfd_vf_control_kelvin"]
        assert (alternate == temperature) == row["same_flash_matrices"]


def test_static_profile_and_temperature_regions_and_constants():
    if "FC_ORACLE_ROOT" not in os.environ or "FLEXCOLOR_RE" not in os.environ:
        pytest.skip("set FC_ORACLE_ROOT and FLEXCOLOR_RE for the archived images")
    observed = matrix.verify_constants(Path(os.environ["FLEXCOLOR_RE"]) / "FlexColor.dll",
                                       Path(os.environ["FC_ORACLE_ROOT"]) / "FlexColor.dll.prehook")
    assert observed == EVIDENCE["numeric_constants"]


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


@pytest.mark.slow
def test_complete_retained_exports_with_xml_and_temperature_controls():
    if "FC_ORACLE_ROOT" not in os.environ:
        pytest.skip("set FC_ORACLE_ROOT to the retained evidence directory")
    additional = {"numeric_constants", "profile_comparison"}
    expected = {k: v for k, v in EVIDENCE.items() if k not in additional}
    observed = verify(Path(os.environ["FC_ORACLE_ROOT"]))
    assert observed == expected
    for branch in observed["identity_export"]["branches"].values():
        assert branch["identity"]["differences"] == 0
        assert branch["control_differences"]["xml_4892"] > 0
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
        actual = compare_profile_tables(directory, tuple(EVIDENCE["bounds"]), target, predict=True)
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
