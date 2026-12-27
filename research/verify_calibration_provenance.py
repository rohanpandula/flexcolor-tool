"""Compare computed camera calibration against retained states and whole TIFFs.

Run: python3 -m research.verify_calibration_provenance /path/to/flexcolor-oracle
Predict temperature from an explicit XML before reading any native state or
image. Check the request and load outcome separately. All inputs are read only.
"""

import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import struct

import numpy as np
import tifffile

from flexcolor import scanner_render as render
from flexcolor.lut import load_lut
from flexcolor.scanner_fff import read_scanner_fff
from research.calibration_matrix import (
    DNG_DEFAULT_ID, PREHOOK_HASH, PROFILE_NAMES,
    correlated_temperature, flash_xyz, identity_calibration, profile_key,
    profile_matrix, requested_profile, truncate_kelvin, verify_constants,
    verify_state, xml_calibration,
)
from research.retained_capture_inventory import compare


HERE = Path(__file__).parent
XML_HASH = "8d74b1a3e1f638c5b9eba6ca4510eaaec2b56ce9313e417e86475f51118ef48f"
STATE_HASH = "8e0f36c93d84338bc56555a0d8d7f525353a346d6b887b23df982ab3bf665e6d"
CHAIN_HASH = "428bd2ac8849f7e9283433ae76908ce2a0d6398cc214f1b3a4c0d41162a4ebda"
FALLBACK_HASH = "eb1b90b95e49a903d37bc877b397b0f3c7d48898252bc3001e0fb30de9bd6557"
# The four Gamma 2.2 repeats have the same source and decoded native pixels.
EXPORTS = (
    "baseline-006", "baseline-007-no-legacy", "baseline-008-mode0",
    "baseline-009-rgb-pair", "c519-graph-001", "c519-graph-002", "c519-graph-003",
)


def checked(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"unexpected hash for {path}")
    return data


def _records():
    census = json.loads((HERE / "retained_capture_inventory.json").read_text())
    return {r["capture"]: r for r in census["records"]}


def _manifest(directory, record):
    manifest = json.loads(checked(directory / "manifest.json", record["manifest_sha256"]))
    if (manifest["success"] is not True or not manifest["phases"]
            or manifest["restored_dll_sha256"] != PREHOOK_HASH
            or any(p["returncode"] != 0 for p in manifest["phases"])
            or manifest["source"]["sha256"] != record["source_sha256"]
            or manifest["artifacts"]["ox_oracle.tif"]["sha256"] != record["native_tiff_sha256"]):
        raise ValueError(f"invalid native export provenance in {directory}")
    return manifest


def _artifact(root, record, filename, digest):
    directory = root / "evidence" / record["capture"]
    member = _manifest(directory, record)["artifacts"][filename]
    if member["sha256"] != digest:
        raise ValueError(f"unexpected retained artifact provenance in {directory}")
    data = checked(directory / filename, digest)
    if len(data) != member["bytes"]:
        raise ValueError(f"unexpected retained artifact size in {directory}")
    return data


def _exports(root, records):
    for name in EXPORTS:
        yield root / "evidence" / name, records[name]
    geometry = json.loads((HERE / "curve_geometry_inventory.json").read_text())
    record = next(r for r in geometry["native_pairs"] if r["capture"] == "capture40x32")
    manifest = json.loads((HERE / "curve_rgb16_native/manifest.json").read_text())
    yield root / "geometry" / record["capture"], {
        **record, "manifest_sha256": manifest["files"]["manifest.json"]["sha256"],
    }


def _read_export(directory, record):
    _manifest(directory, record)
    source, output = directory / "input.fff", directory / "ox_oracle.tif"
    checked(source, record["source_sha256"])
    checked(output, record["native_tiff_sha256"])
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    native = tifffile.imread(output)
    if (list(native.shape) != record["native_shape"] or str(native.dtype) != record["native_dtype"]
            or native.dtype not in (np.uint8, np.uint16)
            or hashlib.sha256(native.tobytes()).hexdigest() != record["native_pixels_sha256"]
            or fff.settings["ImageCorrection"] != record["selected_correction"]):
        raise ValueError(f"inconsistent source or decoded image in {directory}")
    identity = b"".join(struct.pack(">ii", value, 1) for value in (1, 0, 0, 0, 1, 0, 0, 0, 1))
    if (0xB4C3 not in fff._ifds[0] or fff.color_matrix1_bytes != identity
            or fff.acquisition["gains"] != (1.0, 1.0, 1.0)
            or {"ColorTemperature", "Tint", "EV"}.intersection(fff.settings["ImageCorrection"])
            or any({0xC628, 0x8769, 0x927C, 0x014A}.intersection(tags) for tags in fff._ifds)):
        raise ValueError(f"unexpected white balance or calibration selector in {directory}")
    return fff, native


def _encode(corrected, gamma, dtype):
    if dtype == np.uint8:
        return render.rgb8_tail(corrected, gamma, 1)
    tables = render.c519_rgb_luts(gamma, 1)
    return np.stack([tables[c][corrected[..., c] >> 2] for c in range(3)], axis=-1) << 2


def _replay(directory, record, calibrations, predicted, control):
    fff, native = _read_export(directory, record)
    settings = fff.settings["ImageCorrection"]
    geometry = tuple(fff.acquisition[k] for k in ("raw_width", "raw_height", "left", "top", "right", "bottom"))
    descriptor = render.rebuild_native_descriptor(fff.mosaic_u16, geometry)
    lut = render.x5_949_lut0(settings["FilmCurve"])
    branches = {}
    for name, reduce_noise in (("aligned", render.reduce_aligned), ("unaligned", render.reduce_unaligned)):
        raw = render._render_descriptor_rgb16(render.ap_filter(reduce_noise(descriptor)))
        results = {}
        for label, cal in calibrations.items():
            corrected = render._correct_x5_949_simd(raw, lut, calibration=cal)
            actual = _encode(corrected, settings["Gamma"], native.dtype)
            if actual.shape != native.shape or actual.dtype != native.dtype:
                raise ValueError("unexpected shape or bit depth")
            results[label] = compare(actual, native)
        observed = results[predicted]["differences"]
        expected = 886 if name == "unaligned" and record["capture"] == "capture40x32" else 0
        if observed != expected or results[control]["differences"] == 0:
            raise ValueError(f"unexpected {name} replay in {directory}")
        branches[name] = {
            predicted: results.pop(predicted),
            "control_differences": {k: v["differences"] for k, v in results.items()},
        }
    return {k: record[k] for k in ("capture", "manifest_sha256", "source_sha256",
                                   "native_tiff_sha256", "native_shape", "native_dtype")} | {
        "film_curve": settings["FilmCurve"], "gamma": settings["Gamma"], "branches": branches,
    }


def temperature_prediction(profile):
    """Use only the selected Flash profile and a separate neutral control."""
    response = flash_xyz(profile)
    calibrated = correlated_temperature(response)
    identity = correlated_temperature(np.ones(3))
    kelvin = truncate_kelvin(calibrated)
    # Vary the white-point encoding or matrix, keeping all other inputs fixed.
    alternatives = {
        "neutral_flash_input": flash_xyz({**profile, "vf": [0, 0, 0]}),
        "unscaled_flash_input": flash_xyz({**profile, "vf": [2 * x for x in profile["vf"]]}),
        "tungsten_matrix": flash_xyz({**profile, "mf": profile["mt"]}),
        "interpolated_first": profile_matrix(profile, kelvin) @ (1 + np.asarray(profile["vf"]) / 2),
    }
    estimates = {key: round(correlated_temperature(xyz), 6) for key, xyz in alternatives.items()}
    if any(abs(t - calibrated) < 1 for t in estimates.values()):
        raise ValueError("a temperature control does not distinguish the hypothesis")
    return {
        "flash_kelvin": round(calibrated, 6), "identity_kelvin": round(identity, 6),
        "flash_integer": kelvin, "identity_integer": truncate_kelvin(identity),
        "rounding": "The default path truncates. Nearest agrees on both retained observations.",
        "alternate_kelvin": estimates,
    }


def unit_gain_prediction(profile):
    """Predict one explicit profile, with mfd as a separate selection control."""
    temperature = correlated_temperature(flash_xyz(profile))
    kelvin = truncate_kelvin(temperature)
    sensor = profile_matrix(profile, kelvin)
    alternate = correlated_temperature(flash_xyz({**profile, "mf": profile["mfd"]}))
    return {
        "mf_vf_kelvin": round(temperature, 6),
        "truncated_kelvin": kelvin,
        "mfd_vf_control_kelvin": round(alternate, 6),
        "below_tungsten_anchor": kelvin < profile["tt"],
        "sensor_to_xyz_sha256": hashlib.sha256(sensor.astype("<f8").tobytes()).hexdigest(),
    }


def compare_profile_tables(directory, bounds, grid_bytes, *, predict=False):
    """Identify possible grid sources without selecting a profile for new scans."""
    target = np.frombuffer(grid_bytes, "<u8")
    results = {}
    for path in sorted(Path(directory).glob("LUTTable*.xml")):
        data = path.read_bytes()
        profile = plistlib.loads(data)
        limits = tuple(profile[k] for k in ("CbS", "CbE", "CrS", "CrE", "DivFactor"))
        if limits != bounds:
            raise ValueError(f"incomparable grid bounds for {path.name}")
        counts = {}
        for key in ("LUTTableFlashStd", "LUTTableFlashRepro", "LUTTableTSStd", "LUTTableTSRepro"):
            words = np.asarray(profile[key], dtype="<f8")
            if words.ndim != 1 or not words.size or not np.isfinite(words).all():
                raise ValueError(f"invalid grid {path.name} {key}")
            # Both Leica tungsten tables are one value short. Compare the
            # shared prefix without filling or re-aligning any missing value.
            shared = min(words.size, target.size)
            different = int(np.count_nonzero(words[:shared].view("<u8") != target[:shared]))
            counts[key] = {
                "words": words.size, "different_shared_words": different,
                "matches": words.size == target.size and different == 0,
            }
        results[path.name] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "same_flash_matrices": profile["mf"] == profile["mfd"],
            "tables": counts,
        }
        if predict:
            results[path.name]["unit_gain_prediction"] = unit_gain_prediction(profile)
    if not results:
        raise ValueError("no LUTTable XML files found")
    return results


def _retained_request(state, xml_name):
    """Check the no-child DNG default against the two actual correction words."""
    primary, secondary = struct.unpack_from("<II", state, 0x594)
    filename = requested_profile(primary, secondary)
    if primary != DNG_DEFAULT_ID or filename is None or filename.casefold() != xml_name.casefold():
        raise ValueError("retained selectors do not request the expected XML")
    return {
        "primary": primary, "secondary_equals_four": secondary == 4,
        "lookup_key": hex(profile_key(primary, secondary)), "requested_filename": filename,
    }


def _fallback_grid(state):
    calibration = identity_calibration()
    _, bounds, grid = calibration
    if bounds != struct.unpack_from("<5i", state, 0x68C) or grid.tobytes() != state[0x406F0:]:
        raise ValueError("unexpected identity grid or bounds")
    return calibration, {
        "bounds": list(bounds), "matching_binary64_values": int(grid.size),
        "sha256": hashlib.sha256(grid.tobytes()).hexdigest(),
    }


def verify(root, installer=None, profiles=None):
    root = Path(root)
    xml = root / "wineprefix/drive_c/FlexColor/Colormaps/LUTTableleica.xml"
    checked(xml, XML_HASH)
    profile = load_lut(xml)
    prediction = temperature_prediction(profile)
    kelvin = prediction["flash_integer"]
    calibration = xml_calibration(profile, kelvin)
    matrix, bounds, grid = calibration

    records = _records()
    state = _artifact(root, records["baseline-007-no-legacy"], "raw-correction-state.bin", STATE_HASH)
    fallback_record = records["c519-filmcurve3-raw/capture"]
    fallback_state = _artifact(root, fallback_record, "raw-correction-state.bin", FALLBACK_HASH)
    pair_data = _artifact(root, records["baseline-009-rgb-pair"], "R11D3DEC0.bin", CHAIN_HASH)
    pairs = np.frombuffer(pair_data, dtype="<u2").reshape(3, 24, 40, 3)
    calibrated = verify_state(state, profile_matrix(profile, kelvin), matrix)
    neutral, neutral_grid = _fallback_grid(fallback_state)
    fallback = verify_state(fallback_state, np.eye(3), neutral[0])
    if (calibrated["temperature"] != kelvin
            or fallback["temperature"] != prediction["identity_integer"]):
        raise ValueError("predicted temperature differs from the retained state")
    if bounds != struct.unpack_from("<5i", state, 0x68C) or grid.tobytes() != state[0x406F0:]:
        raise ValueError("calibration grid or bounds differ from the XML")
    if (profile["mf"] != profile["mfd"]
            or profile["LUTTableFlashStd"] != profile["LUTTableFlashRepro"]):
        raise ValueError("expected indistinguishable Flash variants")
    if any(np.array_equal(matrix.ravel(), profile[key]) for key in ("mf", "mfd", "mt")):
        raise ValueError("a raw XML matrix unexpectedly matches")
    lut = render.x5_949_lut0(2)
    np.testing.assert_array_equal(lut, np.frombuffer(state, dtype="<u2", count=65536, offset=0x6F0))
    actual = render._correct_x5_949_simd(pairs[0], lut, calibration=calibration)
    np.testing.assert_array_equal(actual, pairs[1])
    np.testing.assert_array_equal(actual, pairs[2])
    wrong = render._correct_x5_949_simd(pairs[0], lut)
    np.testing.assert_array_equal(wrong, render._correct_x5_949_simd(pairs[0], lut, calibration=neutral))
    mismatch = int(np.count_nonzero(wrong != pairs[1]))
    if mismatch != 2763:
        raise ValueError("unexpected fallback control")
    controls = {f"xml_{t}": xml_calibration(profile, t)
                for t in (kelvin - 1, kelvin + 1, profile["tf"])}
    predicted = f"xml_{kelvin}"
    candidates = {predicted: calibration, **controls, "fallback": None}
    exports = [_replay(directory, record, candidates, predicted, "fallback")
               for directory, record in _exports(root, records)]
    identity_export = _replay(
        root / "evidence" / fallback_record["capture"], fallback_record,
        {"identity": neutral, predicted: calibration}, "identity", predicted,
    )
    result = {
        "scope": "One retained Leica calibration and one neutral control. Other keys and temperatures have no native validation. No general FFF, white balance, noise or scalar selection.",
        "profile_selection": {
            "lookup": {hex(key): name for key, name in PROFILE_NAMES.items()},
            "dng_default_primary_without_child": DNG_DEFAULT_ID,
            "state_word_offsets": ["0x594", "0x598"],
            "calibrated_request": _retained_request(state, xml.name),
            "identity_request": _retained_request(fallback_state, xml.name),
            "secondary_words_differ": state[0x598:0x59C] != fallback_state[0x598:0x59C],
            "identity_grid": neutral_grid,
            "restored_dll_sha256": PREHOOK_HASH,
            "limits": "The secondary word is observed only. The prehook differs at the reader success check. A filename request does not establish that the XML loaded.",
        },
        "temperature_prediction": prediction,
        "identity_export": identity_export,
        "identity_manifest_sha256": fallback_record["manifest_sha256"],
        "xml_sha256": XML_HASH, "calibration_state_sha256": STATE_HASH,
        "fallback_state_sha256": FALLBACK_HASH, "chain_sha256": CHAIN_HASH,
        "calibrated_matrices": calibrated, "identity_matrices": fallback,
        "bounds": list(bounds), "xml_flash_std_grid_values_equal": int(grid.size),
        "xml_matrix_direct_equality": False,
        "calibrated_words": int(actual.size), "differing_words": 0,
        "rgb16_sha256": hashlib.sha256(actual.astype("<u2").tobytes()).hexdigest(),
        "identity_fallback_differing_words": mismatch,
        "exports": exports,
    }
    if profiles is not None:
        result["profile_comparison"] = compare_profile_tables(
            profiles, struct.unpack_from("<5i", state, 0x68C), state[0x406F0:], predict=True,
        )
        expected = sorted(name.casefold() for name in PROFILE_NAMES.values())
        if sorted(name.casefold() for name in result["profile_comparison"]) != expected:
            raise ValueError("installed profiles differ from the filename table")
    if installer is not None:
        result["numeric_constants"] = verify_constants(installer, root / "FlexColor.dll.prehook")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle_root", type=Path)
    parser.add_argument("--installer", type=Path, help="Verify constants and static regions in both local files")
    parser.add_argument("--profiles", type=Path, help="Compare installed grids and predict unit-gain temperatures")
    args = parser.parse_args()
    print(json.dumps(verify(args.oracle_root, args.installer, args.profiles), indent=2))
