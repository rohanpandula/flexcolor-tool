"""Refit two trial stocks with the RVP-based HCT 4062 effective scanner weights."""

import argparse
import json
from pathlib import Path

import numpy as np

from flexcolor.x5_chart import X5_SHA256
from research import rgb_film, superia_check
from research.fit_density import _fit_target, preset
from research.hct_response import HCT_SHA
from research.unpaired_spectra import _NM, _normalized


def build(superia_pdf, pro_image_pdf, settings):
    data = json.loads(Path(__file__).with_name("hct_response.json").read_text())
    if (
        data["reference"]["archive_sha256"] != HCT_SHA
        or data["profile_sha256"] != X5_SHA256
        or data["wavelengths_nm"] != _NM[4:-8].tolist()
    ):
        raise ValueError("unexpected HCT response")
    model = data["shared_chart"]["DINS"]["spectral_reference_xyz"]["1.0"]
    scanner = np.pad(
        _normalized(np.array(model["weights_rgb_by_nm"])), ((0, 0), (4, 8))
    )
    return _station(scanner, data["check_949"]["base_rgb14"], superia_pdf, pro_image_pdf, settings)


def _station(scanner, measured, superia_pdf, pro_image_pdf, settings):
    superia = superia_check.reference(superia_pdf)
    camera = rgb_film.bands()
    stocks = {}
    for key, label, (base, mid) in [
        (
            "pro-image",
            "Kodak Pro Image 100, E-4L plot",
            rgb_film.pro_image(pro_image_pdf),
        ),
        ("ultramax", "Kodak UltraMax 400, local preset", preset(settings)[1:]),
    ]:
        trial = _fit_target(camera, base, mid, label, scanner)
        stock = {
            k: trial[k]
            for k in ("label", "camera_base", "camera_mid_ratio", "coefficients")
        }
        stock.update(
            scanner_base=trial["xyz_base"],
            scanner_mid=trial["xyz_mid"],
            ambiguity=rgb_film.ambiguity(camera, scanner, base, mid),
        )
        stocks[key] = stock
    return dict(
        scope="Experimental alternative using inferred Velvia RVP spectra. Same 949 film base anchor and assumed LED bands as the earlier preview. No measured negative midpoint.",
        scanner_profile_sha256=X5_SHA256,
        hct_sha256=HCT_SHA,
        effective_centers_nm_assumed=list(rgb_film.CENTERS),
        base_signal=(scanner @ superia[0]).round(9).tolist(),
        base_rgb14=measured,
        stocks=stocks,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("superia_pdf", "pro_image_pdf", "settings"):
        p.add_argument(key, type=Path)
    print(json.dumps(build(**vars(p.parse_args())), indent=2, allow_nan=False))
