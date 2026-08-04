"""Parse FlexColor per-film image-setting profiles.

The per-film "curves" shipped with the Flextight software are Apple plist XML
("ImageSetting" dicts, one per film stock). The two fields that carry the film
signature are `Gradations` (7 tone curves, one per channel/zone, each a
piecewise <X,Y,DY> point list) and `EndPoints` (black/white clip), plus
`FilmType` (1 = color neg, 2 = B&W) and `Mode`.

The files ship with a `_2` (or `_N`) suffix in the installer because the CAB
repeated names; the parser strips any trailing `_<digits>`.
"""
import plistlib
from pathlib import Path


def load_profile(path):
    """Load a film profile plist into a dict."""
    with open(path, "rb") as fh:
        return plistlib.load(fh)


def strip_suffix(name):
    """'Kodak_Portra_160_NC.xml_2' -> 'Kodak_Portra_160_NC.xml'."""
    p = Path(name).stem
    tail = Path(name).suffix                  # '.xml' or '.xml_2'
    m = tail.split("_")[0]                    # 'xml'
    return f"{p}{m}"


def image_setting(d):
    """Extract the ImageSetting/ImageCorrection block."""
    return d.get("ImageSetting", {}).get("ImageCorrection", {})


def gradations(ic):
    """Return the 7 tone curves as lists of (X, Y, DY) points."""
    out = []
    for g in ic.get("Gradations", []) or []:
        pts = []
        for pt in (g.get("Points") or []):
            pts.append((pt.get("X", 0), pt.get("Y", 0), pt.get("DY", 1)))
        out.append(pts)
    return out


def summarize(ic):
    return {
        "FilmType": ic.get("FilmType"),
        "Mode": ic.get("Mode"),
        "Gamma": ic.get("Gamma"),
        "Contrast": ic.get("Contrast"),
        "Brightness": ic.get("Brightness"),
        "Saturation": ic.get("Saturation"),
        "ApplyCC": ic.get("ApplyCC"),
        "ApplyCurves": ic.get("ApplyCurves"),
        "ApplyHistogram": ic.get("ApplyHistogram"),
        "EndPoints": ic.get("EndPoints"),
        "n_gradations": len(ic.get("Gradations", []) or []),
    }
