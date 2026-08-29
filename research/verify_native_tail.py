#!/usr/bin/env python3
"""Prove the recovered RGB16-to-native-RGB8 tail against Wine captures."""

import argparse
import math
import struct
from pathlib import Path

import numpy as np
from PIL import Image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pipeline_rgb16", type=Path,
                        help="b127 pipeline-rgb16.bin capture")
    parser.add_argument("rgb_luts", type=Path,
                        help="b127 rgb-luts.bin capture")
    parser.add_argument("reference", type=Path,
                        help="native FlexColor RGB8 TIFF")
    parser.add_argument("--gamma", type=float, default=2.2)
    args = parser.parse_args()

    reference = np.asarray(Image.open(args.reference).convert("RGB"))
    height, width = reference.shape[:2]

    payload = args.pipeline_rgb16.read_bytes()
    expected = 4 + height * width * 3 * 2
    if len(payload) != expected:
        raise SystemExit(f"pipeline capture is {len(payload)} bytes; expected {expected}")
    caller = struct.unpack_from("<I", payload)[0]
    source = np.frombuffer(payload, dtype="<u2", offset=4).reshape(height, width, 3) >> 2

    lut_bytes = args.rgb_luts.read_bytes()
    if len(lut_bytes) != 3 * 16384 * 2:
        raise SystemExit(f"RGB LUT capture is {len(lut_bytes)} bytes; expected 98304")
    luts = np.frombuffer(lut_bytes, dtype="<u2").reshape(3, 16384)

    gamma = struct.unpack("<f", struct.pack("<f", args.gamma))[0]
    exponent = 1.0 / (gamma - 1.0)
    formula = np.fromiter((
        int(math.pow(min((value * 16383) // 16320, 16383) / 16383.0, exponent) * 16383.0)
        for value in range(16384)
    ), dtype=np.uint16, count=16384)
    formula8 = formula >> 6
    if not all(np.array_equal(formula8, lut >> 6) for lut in luts):
        raise SystemExit("recovered formula does not match the native LUTs at RGB8 precision")

    actual = formula8[source].astype(np.uint8)
    delta = np.abs(actual.astype(np.int16) - reference.astype(np.int16))
    differing = int(np.count_nonzero(delta))
    print(f"pipeline caller: 0x{caller:08X}")
    print(f"formula/native-LUT domain: exact ({formula8.size} inputs x 3 channels)")
    print(f"decoded RGB8: {'exact' if not differing else 'different'} "
          f"({differing}/{delta.size}, max delta {int(delta.max())})")
    return int(differing != 0)


if __name__ == "__main__":
    raise SystemExit(main())
