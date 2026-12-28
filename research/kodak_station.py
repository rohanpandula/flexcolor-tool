"""Trial film fit for the KLI-8023 hypothesis. Keep it separate from defaults."""
import argparse
import json
from pathlib import Path

import numpy as np

from flexcolor.x5_chart import X5_SHA256
from research.hct_station import HCT_SHA, _station
from research.unpaired_spectra import _NM, _normalized


def build(superia_pdf, pro_image_pdf, settings):
    data = json.loads(Path(__file__).with_name("x5_candidate.json").read_text())
    if (data["hct"] != HCT_SHA or data["profile"] != X5_SHA256
            or data["grid_nm"] != _NM[4:-8].tolist()):
        raise ValueError("unexpected chart or spectral grid")
    shape = np.array(data["trials"]["DINS"]["0.01"]["common_shape"])
    scanner = _normalized(np.array(data["kodak_typical_rgb"]) * shape)
    model = _station(np.pad(scanner, ((0, 0), (4, 8))), data["observed_949_base"],
                     superia_pdf, pro_image_pdf, settings)
    model.update(scope="Candidate KLI-8023 with fitted illumination and assumed 35-count offset. "
                       "Anchored to a 949 base. No X5 raw or film midpoint measurements.",
                 candidate_sha256=data["sha256_kodak"], smooth=.01, offset=35)
    return model


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("superia_pdf", "pro_image_pdf", "settings"):
        p.add_argument(key, type=Path)
    print(json.dumps(build(**vars(p.parse_args())), indent=2, allow_nan=False))
