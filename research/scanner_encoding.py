"""Check scanner IDs and a predicted 14-bit parity signature on local RGB 3F files.

From project root: PYTHONPATH=. python3 research/scanner_encoding.py [scan.fff ...]
No files runs the synthetic controls. Results follow argument order. Odd/even
imbalance can change with rounding, resizing, edits and sparse histograms.
It does not measure spectral response, system gamma, or export gamma.

Scanner ID, source record and 848 acquisition hypothesis (Flexdrum):
https://github.com/narrowstacks/flexdrum/blob/main/crates/flextight/src/model.rs#L40-L50
https://github.com/narrowstacks/flexdrum/blob/main/docs/re/3f-format.md#L459-L470
https://github.com/narrowstacks/flexdrum/blob/main/docs/re/scan-flow.md#L329-L332
"""
import json
import struct
import sys

import numpy as np

MODELS = {5: "848", 9: "2848", 10: "646", 11: "343", 12: "949", 13: "RF", 14: "X1", 15: "X5"}
MAX14 = 16383
HALF_WIDTH = 84
# For y=M*(x/M)**(1/g), dx/dy=1/2 at these predicted codes. Near them,
# each input step spans two output codes, favoring alternate histogram bins.
CENTERS = {str(g): round(MAX14 * (0.5 / g)**(1 / (g - 1))) for g in (2., 2.2)}


def parity(codes):
    hist = np.bincount(codes.ravel(), minlength=MAX14 + 1)
    result = {}
    for gamma, center in CENTERS.items():
        lo, hi = center - HALF_WIDTH, center + HALF_WIDTH
        n = int(hist[lo:hi].sum())
        odd = int(hist[lo | 1:hi:2].sum())
        result[gamma] = {"n": n, "odd": odd,
                         "imbalance": round((2 * odd - n) / n, 6) if n else None}
    return result


def controls():
    ramp = np.arange(MAX14 + 1) / MAX14
    return {str(g): parity(np.floor(MAX14 * ramp**(1 / g)).astype(int))
            for g in (1., 2., 2.2)}


def analyze(path):
    from flexcolor.scanner_fff import read_scanner_fff

    # Some legacy examples have nonzero bottom bits. Report their count
    # while applying the same right shift to all IFD0 words.
    scan = read_scanner_fff(path, validate_14bit=False)
    raw = (scan.acquisition or {}).get("raw", b"")
    if len(raw) < 6:
        raise ValueError("missing scanner source data")
    version, _, device, model = struct.unpack_from(">BBhh", raw)
    if version not in (3, 4) or device != 0:
        raise ValueError("unsupported source version or device")
    meta = getattr(scan, "settings_plist", None) or {}
    if (meta.get("FCReborn") or {}).get("Simulated"):
        raise ValueError("declared simulated scan")
    return {"b4c7_version": version, "model_id": model, "model": MODELS.get(model),
            "nonzero_low_bits": int(np.count_nonzero(scan.pixels_u16 & 3)),
            "rgb": {ch: parity(plane) for ch, plane in
                    zip("RGB", np.moveaxis(scan.pixels_u14, -1, 0))}}


def main(paths):
    scans = []
    failed = False
    for index, path in enumerate(paths, 1):
        try:
            data = analyze(path)
        except Exception as exc:
            # Preserve the other results. Exception text may contain a local path.
            data = {"error": type(exc).__name__}
            failed = True
        scans.append({"index": index, **data})
    print(json.dumps({"centers14": CENTERS, "half_width": HALF_WIDTH,
                      "imbalance": "(odd-even)/n", "floor_ramps": controls(),
                      "scans": scans}, separators=(",", ":")))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
