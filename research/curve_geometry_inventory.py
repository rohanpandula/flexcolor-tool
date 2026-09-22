"""Check retained geometry artifacts using Python only; no native execution.

Run with the external oracle root and original checkout. This records current
RGB8 admission and a pinned calibrated RGB16 experiment without broadening it.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct

import numpy as np
import tifffile

from flexcolor import scanner_render as render
from flexcolor.scanner_fff import UnsupportedFFF, read_scanner_fff


def digest(data):
    return hashlib.sha256(data).hexdigest()


def comparison(actual, expected):
    delta = actual.astype(np.int64) - expected.astype(np.int64)
    return {
        "words": int(actual.size), "differences": int(np.count_nonzero(delta)),
        "maximum_delta": int(np.abs(delta).max()),
        "actual_sha256": digest(actual.tobytes()),
        "expected_sha256": digest(expected.tobytes()),
    }


def rgb16_experiment(oracle):
    capture = oracle / "geometry/capture40x32"
    source = read_scanner_fff(capture / "input.fff")
    native = tifffile.imread(capture / "ox_oracle.tif")
    assert digest((capture / "input.fff").read_bytes()) == (
        "34e4638327aa5be566e328572fe5fd8430a39fb898164d8fa7847ca83dffdb09"
    )
    assert digest(native.tobytes()) == (
        "e1fc24f201cadf982001c85be8ce92384b47e4af9ec134ada08b457baa153c48"
    )
    assert native.shape == (32, 40, 3) and native.dtype == np.uint16
    state = (oracle / "evidence/baseline-007-no-legacy/raw-correction-state.bin").read_bytes()
    state_sha = digest(state)
    assert state_sha == "8e0f36c93d84338bc56555a0d8d7f525353a346d6b887b23df982ab3bf665e6d"
    matrix = np.frombuffer(state, dtype="<f8", count=9, offset=0x5A4).reshape(3, 3)
    bounds = struct.unpack_from("<5i", state, 0x5A0 + 0xEC)
    x0, x1, y0, y1, _ = bounds
    grid = np.frombuffer(state, dtype="<f8", offset=0x406F0).reshape(
        y1 - y0 + 1, x1 - x0 + 1, 2,
    )
    descriptor = render.rebuild_native_descriptor(source.mosaic_u16, (48, 40, 4, 4, 4, 4))
    lut0, luts = render.x5_949_lut0(4), render.c519_rgb_luts(2.0, 1)
    rows, outputs = {}, {}
    for branch, reducer in (("aligned", render.reduce_aligned),
                            ("unaligned", render.reduce_unaligned)):
        # Keep the strict all-uint16 scratch guard on the unaligned branch.
        raw = render._render_descriptor_rgb16(render.ap_filter(reducer(descriptor)))
        rows[branch] = {"demosaic_rgb16": comparison(raw, native)}
        for label, calibration in (("fallback", None),
                                   ("captured_calibration", (matrix, bounds, grid))):
            corrected = render._correct_x5_949_simd(raw, lut0, calibration=calibration)
            selected = np.stack([luts[c][corrected[..., c] >> 2] for c in range(3)], axis=-1)
            rows[branch][label] = {
                "corrected_rgb14": comparison(corrected >> 2, native >> 2),
                "selected_lut_rgb14": comparison(selected, native >> 2),
                "packed_rgb16": comparison(selected << 2, native),
            }
            outputs[branch, label] = render.rgb8_tail(corrected, 2.0, 1)
    assert rows["aligned"]["captured_calibration"]["packed_rgb16"]["differences"] == 0
    assert rows["unaligned"]["captured_calibration"]["packed_rgb16"]["differences"] == 886
    return {
        "scope": "One saved RGB16 export, explicit captured calibration and both noise branches; no automatic selection or RGB8 admission.",
        "calibration_state_sha256": state_sha,
        "native_low_two_bit_counts": np.bincount((native & 3).ravel(), minlength=4).tolist(),
        "branches": rows,
        "hypothetical_rgb8_branch_differences": {
            label: int(np.count_nonzero(outputs["aligned", label] != outputs["unaligned", label]))
            for label in ("fallback", "captured_calibration")
        },
        "packing_reference": "research/evidence/c519_threshold_v1/verify.py::replay uses (selected_lut_word << 2) & 65535",
    }


def inventory(oracle, original):
    root = oracle / "geometry"
    pairs = []
    for path in sorted(root.rglob("ox_oracle.tif")):
        source_path = path.with_name("input.fff")
        manifest = json.loads(path.with_name("manifest.json").read_text())
        source_sha, native_sha = digest(source_path.read_bytes()), digest(path.read_bytes())
        assert source_sha == manifest["source"]["sha256"]
        assert native_sha == manifest["artifacts"]["ox_oracle.tif"]["sha256"]
        assert manifest["success"] is True
        source, native = read_scanner_fff(source_path), tifffile.imread(path)
        row = {"capture": str(path.parent.relative_to(root)),
               "source_sha256": source_sha, "native_tiff_sha256": native_sha,
               "native_pixels_sha256": digest(native.tobytes()),
               "native_shape": list(native.shape), "native_dtype": str(native.dtype),
               "selected_correction": source.settings["ImageCorrection"]}
        try:
            actual = render.render_rgb8(source)
        except UnsupportedFFF as error:
            row["public_rgb8_rejection"] = str(error)
        else:
            assert native.dtype == np.uint8
            row["public_rgb8_comparison"] = comparison(actual, native)
            assert row["public_rgb8_comparison"]["differences"] == 0
        pairs.append(row)
    original_files = []
    for path in sorted(original.rglob("*")):
        if path.is_file() and path.suffix.lower() in (".fff", ".tif", ".tiff"):
            with tifffile.TiffFile(path) as image:
                page = image.pages[0]
                original_files.append({
                    "path": str(path.relative_to(original)), "sha256": digest(path.read_bytes()),
                    "shape": list(page.shape), "dtype": str(page.dtype),
                    "b4c3_present": 0xB4C3 in page.tags,
                })
    return {
        "scope": "Retained geometry directory and original checkout only; no DLL, Wine, or native execution.",
        "native_source_tiff_pair_count": len(pairs), "native_pairs": pairs,
        "geometry_fff_file_count": len(list(root.rglob("*.fff"))),
        "geometry_tiff_file_count": len(list(root.rglob("*.tif"))),
        "original_checkout_fff_tiff_file_count": len(original_files),
        "original_checkout_files": original_files,
        "rgb16_experiment": rgb16_experiment(oracle),
        "additional_public_rgb8_geometry_admitted": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle_root", type=Path)
    parser.add_argument("original_checkout", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(inventory(args.oracle_root, args.original_checkout), indent=2) + "\n"
    if args.output:
        args.output.write_text(result)
    else:
        print(result, end="")
