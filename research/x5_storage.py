"""Check whether three-channel 3F data can be a direct integer sqrt output."""
import argparse
import json
import math
from pathlib import Path
import struct

import numpy as np

from flexcolor.scanner_fff import read_scanner_fff
from research.scanner_encoding import MAX14, MODELS


def reachable():
    valid = np.zeros(MAX14+1, dtype=bool)
    valid[[math.isqrt(i*MAX14) for i in range(MAX14+1)]] = True
    return valid


def analyze(path):
    valid = reachable()
    scan = read_scanner_fff(path, validate_14bit=False)
    source = scan.acquisition or {}
    raw = source.get("raw", b"")
    if len(raw) < 6:
        raise ValueError("missing scanner source")
    version, _, device, model = struct.unpack_from(">BBhh", raw)
    if version not in (3, 4) or device != 0 or model not in MODELS:
        raise ValueError("unsupported scanner")
    if ((scan.settings_plist or {}).get("FCReborn") or {}).get("Simulated"):
        raise ValueError("declared simulation")
    channels = {}
    for name, plane in zip("RGB", np.moveaxis(scan.pixels_u14, -1, 0)):
        misses = ~valid[plane]
        channels[name] = dict(count=int(misses.sum()), fraction=round(float(misses.mean()), 7),
                              rows_with_misses=int(misses.any(axis=1).sum()),
                              columns_with_misses=int(misses.any(axis=0).sum()))
    return dict(model=MODELS[model], ppi=source.get("ppi"),
                height_width=list(scan.pixels_u14.shape[:2]),
                nonzero_low_bits=int(np.count_nonzero(scan.pixels_u16 & 3)),
                outside_sqrt_table=channels)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    report = dict(scope="Right shift transport words by two. Test only direct, terminal integer square root.",
                  reachable=int(reachable().sum()), scans=[analyze(p) for p in parser.parse_args().files])
    print(json.dumps(report, indent=2))
