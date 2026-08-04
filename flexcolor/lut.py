"""Parse FlexColor per-sensor LUTTable color profiles.

These plists ("ColorProfile", Version 2.0) hold the sensor->color calibration:
- 3x3 color matrices: `mf` (flash), `mfd` (flash daylight?), `mt` (tungsten),
- white-point arrays `vf`/`vt`,
- `tf`/`tt` temperature values,
- hard clip points `CbS`, `CbE`, `CrS`, `CrE`,
- `DivFactor`,
- four 18,690-float LUT tables: LUTTableFlashStd, LUTTableTSStd,
  LUTTableFlashRepro, LUTTableTSRepro (row-major calibration curves).
"""
import plistlib


def load_lut(path):
    with open(path, "rb") as fh:
        return plistlib.load(fh)


def matrices(d):
    return {k: d[k] for k in ("mf", "mfd", "mt") if k in d}


def white_points(d):
    return {k: d[k] for k in ("vf", "vt") if k in d}


def lut_tables(d):
    return {k: d[k] for k in (
        "LUTTableFlashStd", "LUTTableTSStd",
        "LUTTableFlashRepro", "LUTTableTSRepro") if k in d}


def clip(d):
    return {k: d[k] for k in ("CbS", "CbE", "CrS", "CrE", "DivFactor") if k in d}
