"""Investigate the camera picker and continuous (pre-UI) temperature and tint.

This is an offline calculation for camera-back samples. It does not detect
neutral objects, infer camera IDs or convert Sony raw pixels to scanner codes.
"""

import argparse
import json
import math
from pathlib import Path
import plistlib

import numpy as np

from flexcolor.lut import load_lut
from research.calibration_matrix import (
    _ISOTHERMS, _decode, profile_matrix, requested_profile, truncate_kelvin,
)

# Extend the unit-gain brackets to cover the retained identity-profile cases.
# The 90 row provides a margin for the quantized 10000 K control.
ROWS = (
    (90, 0.18880, 0.28997, -0.44278),
    (100, 0.19032, 0.29326, -0.47888),
    (125, 0.19462, 0.30141, -0.58204),
    (150, 0.19962, 0.30921, -0.70471),
    *_ISOTHERMS,
)


def picker_gains(rgb14):
    """0x70024AD2..0x70024B52, conditional camera branch only."""
    if (len(rgb14) != 3 or any(type(v) is not int or not 1 <= v <= 16383 for v in rgb14)):
        raise ValueError("expected three positive 14-bit channel values")
    peak = max(rgb14)
    return tuple(peak / value for value in rgb14)


def _coordinates(gains, profile):
    gains = np.asarray(gains, dtype=np.float64)
    if gains.shape != (3,) or not np.isfinite(gains).all() or np.any(gains <= 0):
        raise ValueError("expected three finite positive gains")
    # The common scale passes through a 32-bit temporary. Model the
    # decoded flash matrix directly, omitting the two inverse operations.
    with np.errstate(over="ignore", under="ignore"):
        white = float(np.float32(gains.min())) / gains
    if profile is None:
        xyz = white
    else:
        matrix = _decode(profile, "mf", 9).reshape(3, 3)
        weighted = matrix * _decode(profile, "vf", 3)
        xyz = (weighted[:, 0] * white[0] + weighted[:, 1] * white[1]) + weighted[:, 2] * white[2]
    if not (np.isfinite(xyz).all() and np.all(xyz > 0)):
        raise ValueError("white point outside the modeled range")
    x, y, z = map(float, xyz)
    x, y = x / (x + y + z), y / (x + y + z)
    d = 1.5 - x + 6 * y
    return 2 * x / d, 3 * y / d


def balance_from_gains(gains, profile=None):
    """Project the measured white onto the interpolated isotherm direction."""
    u, v = _coordinates(gains, profile)
    previous = None
    for reciprocal, u0, v0, slope in ROWS:
        length = math.sqrt(1 + slope * slope)
        du, dv = 1 / length, slope / length
        distance = (v - v0) * du - (u - u0) * dv
        if distance <= 0 or reciprocal == ROWS[-1][0]:
            if previous is None:
                raise ValueError("temperature above modeled range")
            left, lu, lv, ldu, ldv, positive = previous
            weight = -min(distance, 0.0) / (positive - min(distance, 0.0))
            right = 1 - weight
            kelvin = 1_000_000 / (left * weight + reciprocal * right)
            # Use the unrounded interpolation weight, even after Kelvin truncation.
            a = ldu * weight + du * right
            b = ldv * weight + dv * right
            norm = math.sqrt(a * a + b * b)
            tint = ((u - (lu * weight + u0 * right)) * (a / norm)
                    + (v - (lv * weight + v0 * right)) * (b / norm))
            return {"kelvin": truncate_kelvin(kelvin), "continuous_kelvin": kelvin,
                    "tint": tint, "low_temperature_clamped": distance > 0}
        previous = reciprocal, u0, v0, du, dv, distance
    raise ValueError("invalid temperature bracket")


def lookup(directory, primary, secondary):
    """Resolve one camera-state pair. File absence is never a silent fallback."""
    name = requested_profile(primary, secondary)
    if name is None:
        raise ValueError("unlisted camera profile key")
    matches = [p for p in Path(directory).iterdir()
               if p.is_file() and p.name.casefold() == name.casefold()]
    if len(matches) != 1:
        raise ValueError(f"expected one {name} file, found {len(matches)}")
    return matches[0]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--gains", type=float, nargs=3)
    options.add_argument("--picker-rgb14", type=int, nargs=3)
    settings = parser.add_mutually_exclusive_group(required=True)
    settings.add_argument("--profile", type=Path, help="explicit camera LUTTable XML")
    settings.add_argument("--identity", action="store_true", help="identity control")
    settings.add_argument("--profiles", type=Path, help="LUTTable folder for known selector words")
    parser.add_argument("--ids", nargs=2, type=int, metavar=("PRIMARY", "SECONDARY"))
    args = parser.parse_args()
    try:
        if bool(args.ids) != bool(args.profiles):
            parser.error("use --ids and --profiles together")
        path = lookup(args.profiles, *args.ids) if args.ids else args.profile
        profile = load_lut(path) if path else None
        gains = args.gains or picker_gains(args.picker_rgb14)
        report = balance_from_gains(gains, profile)
        report["profile"] = path.name if path else "identity"
        if profile is not None:
            report["sensor_matrix"] = profile_matrix(profile, report["kelvin"]).tolist()
    except (KeyError, OSError, ValueError, plistlib.InvalidFileException) as error:
        parser.error(str(error))
    print(json.dumps({"exact": False, "gains": gains, **report}, indent=2))
