#!/usr/bin/env python3
"""Day-5 additions: exact CPointCurve LUT (linear / Bezier) + ICC parser.

Self-contained; the ICC section skips silently if no FlexColor install is
found next to the repo (point FLEXCOLOR_RE at the extracted files to run it).
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from flexcolor import curves


def test_two_point_linear():
    pts = [(0, 0, 1), (255, 255, 1)]
    lut = curves.engine_lut(pts)
    assert lut[0] == 0 and lut[128] == 128 and lut[255] == 255
    pts = [(0, 10, 1), (255, 200, 1)]
    lut = curves.engine_lut(pts)
    assert abs(lut[0] - 10) < 1e-4 and abs(lut[255] - 200) < 1e-4
    assert abs(lut[128] - (10 + 128 * (190 / 255))) < 0.5
    print("ok: <3 pts -> linear")


def test_bezier_endpoints_exact():
    # global Bezier interpolates ONLY first and last control points
    pts = [(0, 0, 1), (90, 200, 1), (180, 20, 1), (255, 255, 1)]
    lut = curves.bezier_lut(pts)
    assert abs(lut[0] - 0) < 1e-4
    assert abs(lut[255] - 255) < 1e-4
    # midpoint of control polygon must NOT be on the curve at its x
    lin = curves.interp_lut(pts)
    diff = np.abs(lut[10:245] - lin[10:245]).max()
    assert diff > 5, "Bezier should deviate from the linear join"
    print(f"ok: >=3 pts -> Bezier (max deviation from linear join: {diff:.1f})")


def test_bezier_matches_bernstein_direct():
    # cross-check bezier_lut sampling against a hand-rolled de Casteljau
    pts = [(10, 30, 1), (120, 240, 1), (200, 60, 1), (250, 220, 1)]
    P = np.array([(p[0], p[1]) for p in pts], float)

    def decasteljau(t):
        buf = P.copy()
        for k in range(len(P) - 1):
            buf = (1 - t) * buf[:-1] + t * buf[1:]
        return buf[0]

    lut = curves.bezier_lut(pts)
    # the first sample (t=0) must equal P0 exactly
    assert abs(lut[int(round(decasteljau(0.0)[0]))] - decasteljau(0.0)[1]) < 1.5
    # t=0.5 sample
    x05, y05 = decasteljau(0.5)
    assert abs(lut[int(round(x05))] - y05) < 1.5
    print("ok: Bezier LUT agrees with de Casteljau at sampled t")


def test_normalize_segment_reattributed():
    from flexcolor import render
    # the function is now documented as a ROI clamp; behaviour unchanged
    x0, y0, x1, y1 = render.normalize_segment(10, 10, 20, 20)
    assert x1 - x0 >= 16 and y1 - y0 >= 16
    print("ok: normalize_segment kept as documented ROI clamp")


def test_icc():
    re_dir = Path(__file__).parent.parent / "hasselblad_fc4891" / "RE"
    if not re_dir.exists():
        import os
        re_dir = Path(os.environ.get("FLEXCOLOR_RE", "/nonexistent"))
    iccs = sorted(re_dir.glob("*.icc"))
    if not iccs:
        print("skip: no ICC files found (set FLEXCOLOR_RE)")
        return
    from flexcolor.icc import ICC, strip_suffix
    seen = set()
    for f in iccs:
        name = strip_suffix(f.name)
        if name in seen:
            continue
        seen.add(name)
        p = ICC(f)
        assert p.header["signature"] == "acsp"
        assert p.header["size"] <= f.stat().st_size + 1
    assert any("Flextight" in s for s in seen), "expected sensor input profiles"
    # sensor profile sanity: RGB->Lab with 515-pt TRCs and a 17-grid A2B0
    x5 = ICC(re_dir / "Flextight_X5_949.icc")
    assert x5.header["color_space"] == "RGB " or x5.header["color_space"] == "RGB"
    assert x5.tags["AToB0"]["kind"] == "lut16" and x5.tags["AToB0"]["grid"] == 17
    t = x5.trc_table("redTRC")
    assert t is not None and len(t) == 515
    m = x5.rgb_to_xyz()
    assert m is not None and abs(m[1][1] - 0.84464) < 1e-4
    # print-profile sanity: CMYK output class
    gcr = ICC(re_dir / "Hasselblad_250GCR_40K90.icc")
    assert gcr.header["class"] == "output" and gcr.header["color_space"] == "CMYK"
    print(f"ok: parsed {len(seen)} ICC profiles (sensor + print + working)")


def main():
    test_two_point_linear()
    test_bezier_endpoints_exact()
    test_bezier_matches_bernstein_direct()
    test_normalize_segment_reattributed()
    test_icc()
    print("OK: day-5 suite")


if __name__ == "__main__":
    main()
