"""FlexColor — blend of the Hasselblad/Imacon Flextight negative pipeline.

Recovered from the FlexColor 4.8.9.1 software (per-film image-setting plists +
per-sensor LUTTable color profiles). This module parses those profile formats
and can apply a film profile's tone curves to a linear scan.
"""
from . import profiles
from . import lut
from . import curves
from . import render
from . import threef
from . import icc
from . import iccapply
from . import scanner_fff
from . import engine

__all__ = ["profiles", "lut", "curves", "render", "threef", "icc",
           "iccapply", "scanner_fff", "engine"]
__version__ = "0.1.0"
