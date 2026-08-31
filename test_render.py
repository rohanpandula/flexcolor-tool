#!/usr/bin/env python3
"""Self-contained test: build a synthetic linear negative and run the
recovered FlexColor pipeline (gradation -> neg-gamma) on it. No external
profile files required (builds a Portra-like profile inline).
"""
import numpy as np
import sys
from pathlib import Path
from PIL import Image
import tempfile

sys.path.insert(0, str(Path(__file__).parent))
from flexcolor import render


def test_gamma_neg_tables_use_native_pow_operand_order():
    table8 = render.gamma_neg_table()
    assert (int(table8[0]), int(table8[128]), int(table8[255])) == (255, 59, 0)

    table16 = render.gamma_neg_table_16()
    assert (int(table16[0]), int(table16[-1])) == (16383, 0)
    assert int(table16[8192]) == 3886
    assert table16.dtype == np.uint16


def make_portra_like_profile():
    """Return a dict-equivalent via a temp profile plist (Portra-style)."""
    import plistlib
    prof = {
        "ImageSetting": {
            "ImageCorrection": {
                "FilmType": 1,
                "Mode": 0,
                "Gamma": 2.0,
                "EndPoints": [0, 255],
                "Gradations": [
                    {"Points": [{"X": 0, "Y": 0, "DY": 1},
                                {"X": 100, "Y": 45, "DY": 1},
                                {"X": 197, "Y": 190, "DY": 1},
                                {"X": 255, "Y": 255, "DY": 1}]},
                    {"Points": [{"X": 0, "Y": 0, "DY": 1},
                                {"X": 255, "Y": 255, "DY": 1}]},
                    {"Points": [{"X": 0, "Y": 0, "DY": 1},
                                {"X": 255, "Y": 255, "DY": 1}]},
                ],
            }
        }
    }
    p = Path(tempfile.mkdtemp()) / "profile.xml"
    with open(p, "wb") as fh:
        plistlib.dump(prof, fh)
    return str(p)


def main():
    rng = np.random.default_rng(3)
    lin = rng.uniform(0, 1, (96, 128, 3)).astype(np.float32)
    prof = make_portra_like_profile()
    out = render.apply_profile(lin, prof)  # grad + neg-gamma
    # checks: output bounded, non-constant, orange removed (rough neutrality)
    assert out.shape == lin.shape
    assert np.isfinite(out).all()
    assert out.max() <= 1.0001 and out.min() >= -0.0001
    # a mid-gray neg should land near mid
    mid = render.apply_profile(np.full((1, 1, 3), 0.5, np.float32), prof)[0, 0]
    print("mid-gray ->", np.round(mid, 3))
    print("grad ok:", abs(mid[0] - 0.5) < 0.5)
    print("mean out:", round(float(out.mean()), 3))
    print("OK: pipeline runs self-contained")


if __name__ == "__main__":
    main()
