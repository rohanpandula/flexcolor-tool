"""Verify the retained calibrated raw correction and its fallback counterexample.

Run: python3 -m research.verify_calibration_provenance /path/to/flexcolor-oracle
The calibration remains external; this does not admit new FFF metadata.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct

import numpy as np

from flexcolor.lut import load_lut
from flexcolor.scanner_render import _correct_x5_949_simd, x5_949_lut0


def verify(root):
    root = Path(root)
    evidence = root / "evidence"
    state = (evidence / "baseline-007-no-legacy/raw-correction-state.bin").read_bytes()
    pair_data = (evidence / "baseline-009-rgb-pair/R11D3DEC0.bin").read_bytes()
    # The fixed coefficients outside matrix/grid must be this proven state.
    assert hashlib.sha256(state).hexdigest() == (
        "8e0f36c93d84338bc56555a0d8d7f525353a346d6b887b23df982ab3bf665e6d"
    )
    assert hashlib.sha256(pair_data).hexdigest() == (
        "428bd2ac8849f7e9283433ae76908ce2a0d6398cc214f1b3a4c0d41162a4ebda"
    )
    pairs = np.frombuffer(pair_data, dtype="<u2").reshape(3, 24, 40, 3)
    matrix = np.frombuffer(state, dtype="<f8", count=9, offset=0x5A4).reshape(3, 3)
    bounds = struct.unpack_from("<5i", state, 0x5A0 + 0xEC)
    x0, x1, y0, y1, _ = bounds
    grid = np.frombuffer(state, dtype="<f8", offset=0x406F0).reshape(
        y1 - y0 + 1, x1 - x0 + 1, 2,
    )
    xml = root / "wineprefix/drive_c/FlexColor/Colormaps/LUTTableleica.xml"
    assert hashlib.sha256(xml.read_bytes()).hexdigest() == (
        "8d74b1a3e1f638c5b9eba6ca4510eaaec2b56ce9313e417e86475f51118ef48f"
    )
    profile = load_lut(xml)
    assert bounds == tuple(profile[key] for key in ("CbS", "CbE", "CrS", "CrE", "DivFactor"))
    np.testing.assert_array_equal(
        grid.reshape(-1), np.asarray(profile["LUTTableFlashStd"], dtype="<f8"),
    )
    # XML color matrices and white points are inputs, but their conversion to
    # this captured raw-correction matrix has not been established.
    assert all(not np.array_equal(matrix.reshape(-1), np.asarray(profile[key]))
               for key in ("mf", "mfd", "mt"))
    lut = x5_949_lut0(2)
    np.testing.assert_array_equal(
        lut, np.frombuffer(state, dtype="<u2", count=65536, offset=0x6F0),
    )
    actual = _correct_x5_949_simd(pairs[0], lut, calibration=(matrix, bounds, grid))
    np.testing.assert_array_equal(actual, pairs[1])
    fallback = _correct_x5_949_simd(pairs[0], lut)
    mismatch = int(np.count_nonzero(fallback != pairs[1]))
    assert mismatch == 2763, "calibration negative control unexpectedly changed"
    return {
        "calibrated_words": int(actual.size),
        "differing_words": 0,
        "rgb16_sha256": hashlib.sha256(actual.astype("<u2").tobytes()).hexdigest(),
        "identity_fallback_differing_words": mismatch,
        "bounds": list(bounds),
        "xml_sha256": hashlib.sha256(xml.read_bytes()).hexdigest(),
        "xml_flash_std_grid_values_equal": int(grid.size),
        "xml_matrix_direct_equality": False,
        "scope": "captured SIMD boundary and XML bounds/grid; matrix derivation, metadata selection and scalar path unproven",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle_root", type=Path)
    print(json.dumps(verify(parser.parse_args().oracle_root), indent=2))
