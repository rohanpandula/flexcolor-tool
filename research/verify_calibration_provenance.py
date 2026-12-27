"""Compare computed camera calibration against retained states and whole TIFFs.

Run: python3 -m research.verify_calibration_provenance /path/to/flexcolor-oracle
The profile and temperature are explicit experimental inputs, never inferred
from a filename, source fingerprint, or C519 setting. All inputs are read only.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct

import numpy as np
import tifffile

from flexcolor import scanner_render as render
from flexcolor.lut import load_lut
from flexcolor.scanner_fff import read_scanner_fff
from research.calibration_matrix import (
    correction_matrix, profile_matrix, verify_constants, verify_state, xml_calibration,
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


def _exports(root):
    census = json.loads((HERE / "retained_capture_inventory.json").read_text())
    records = {r["capture"]: r for r in census["records"]}
    for name in EXPORTS:
        yield root / "evidence" / name, records[name]
    geometry = json.loads((HERE / "curve_geometry_inventory.json").read_text())
    record = next(r for r in geometry["native_pairs"] if r["capture"] == "capture40x32")
    manifest = json.loads((HERE / "curve_rgb16_native/manifest.json").read_text())
    yield root / "geometry" / record["capture"], {
        **record, "manifest_sha256": manifest["files"]["manifest.json"]["sha256"],
    }


def _read_export(directory, record):
    manifest = json.loads(checked(directory / "manifest.json", record["manifest_sha256"]))
    if (manifest["success"] is not True or not manifest["phases"]
            or any(p["returncode"] != 0 for p in manifest["phases"])
            or manifest["source"]["sha256"] != record["source_sha256"]
            or manifest["artifacts"]["ox_oracle.tif"]["sha256"] != record["native_tiff_sha256"]):
        raise ValueError(f"invalid native export provenance in {directory}")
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
    return fff, native


def _encode(corrected, gamma, dtype):
    if dtype == np.uint8:
        return render.rgb8_tail(corrected, gamma, 1)
    tables = render.c519_rgb_luts(gamma, 1)
    return np.stack([tables[c][corrected[..., c] >> 2] for c in range(3)], axis=-1) << 2


def _replay(directory, record, calibrations):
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
        observed = results["xml_4892"]["differences"]
        expected = 886 if name == "unaligned" and record["capture"] == "capture40x32" else 0
        if observed != expected or results["fallback"]["differences"] == 0:
            raise ValueError(f"unexpected {name} replay in {directory}")
        branches[name] = {
            "xml_4892": results.pop("xml_4892"),
            "control_differences": {k: v["differences"] for k, v in results.items()},
        }
    return {k: record[k] for k in ("capture", "manifest_sha256", "source_sha256",
                                   "native_tiff_sha256", "native_shape", "native_dtype")} | {
        "film_curve": settings["FilmCurve"], "gamma": settings["Gamma"], "branches": branches,
    }


def verify(root, installer=None):
    root = Path(root)
    evidence = root / "evidence"
    state = checked(evidence / "baseline-007-no-legacy/raw-correction-state.bin", STATE_HASH)
    fallback_state = checked(evidence / "c519-filmcurve3-raw/capture/raw-correction-state.bin", FALLBACK_HASH)
    pair_data = checked(evidence / "baseline-009-rgb-pair/R11D3DEC0.bin", CHAIN_HASH)
    pairs = np.frombuffer(pair_data, dtype="<u2").reshape(3, 24, 40, 3)
    xml = root / "wineprefix/drive_c/FlexColor/Colormaps/LUTTableleica.xml"
    checked(xml, XML_HASH)
    profile = load_lut(xml)
    # No matrix, LUT, or grid values from the retained state enter the renderer.
    # The temperature is fixed independently of the target pixels.
    calibration = xml_calibration(profile, 4892)
    matrix, bounds, grid = calibration
    calibrated = verify_state(state, profile_matrix(profile, 4892), matrix)
    fallback = verify_state(fallback_state, np.eye(3), correction_matrix(np.eye(3)))
    if calibrated["temperature"] != 4892 or fallback["temperature"] != 5454:
        raise ValueError("unexpected retained temperature")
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
    mismatch = int(np.count_nonzero(wrong != pairs[1]))
    if mismatch != 2763:
        raise ValueError("unexpected fallback control")
    controls = {f"xml_{t}": xml_calibration(profile, t) for t in (4891, 4893, 5000)}
    exports = [_replay(directory, record, {"xml_4892": calibration, **controls, "fallback": None})
               for directory, record in _exports(root)]
    result = {
        "scope": "Explicit Leica XML at 4892 K. One calibrated state and one identity control. No automatic profile, temperature, noise or scalar selection.",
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
    if installer is not None:
        result["numeric_constants"] = verify_constants(installer, root / "FlexColor.dll.prehook")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle_root", type=Path)
    parser.add_argument("--installer", type=Path, help="Also verify numeric constants in both local files as data")
    args = parser.parse_args()
    print(json.dumps(verify(args.oracle_root, args.installer), indent=2))
