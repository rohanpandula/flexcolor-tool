"""Score candidate color pipelines against stored 3F preview pixels.

Runs only on the four identified files. Never edits a history or reads
user photographs from a directory listing. Scores IFD1, not an export.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import numpy as np

from flexcolor.inversion import apply_c519_post_lut_color_controls
from flexcolor.scanner_direct import _apply_usm_rgb14_rows
from flexcolor.scanner_fff import read_scanner_fff
from flexcolor.selected_graph import selected_curve_graph
from research.display_rgb import display_transform

SOURCES = {
    "949_variant": "bb2fc7096ee7ac32f5f022e39031d8f913bf0a7f705b80a9f11099ac29bf7ab4",
    "color_negative.fff": "e15fbef9a35c8647860ef0fdbfb63a7cca27669cfd3377e397d32ddc99f7a976",
    "black&white.fff": "c1d8c860377587e538d9dc1ab73fa1bce0bf52bc5467f13dae12dbf491c1af39",
    "color_positive.fff": "17ad0258bf6f3da2d8e821b60b79d2f9b0957c29ab6c7e454566d3b1fc3517bb",
}


def score(a, b):
    """All components equally weighted. No spatial matching, crop or fit."""
    if (
        a.dtype != np.uint8
        or b.dtype != np.uint8
        or a.shape != b.shape
        or a.ndim != 3
        or a.shape[-1] != 3
        or not a.size
    ):
        raise ValueError("expected matching nonempty RGB8 rasters")
    delta = a.astype(np.int32) - b
    err = np.abs(delta)
    return dict(
        components=err.size,
        exact=int(np.count_nonzero(err == 0)),
        within_one=int(np.count_nonzero(err <= 1)),
        mae=round(float(err.mean()), 6),
        rmse=round(float(np.sqrt(np.mean(delta**2))), 6),
        maximum=int(np.max(err)),
        bias_rgb=delta.mean(axis=(0, 1)).round(6).tolist(),
    )


def sharpen(a, setup):
    return _apply_usm_rgb14_rows(
        a,
        halo_start=0,
        output_start=0,
        output_rows=len(a),
        image_height=len(a),
        amount=setup["USMAmount"],
        noise_limit=setup["USMNoiseLimit"],
    )


def probe(key, path, display):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SOURCES[key]:
            raise ValueError(f"unexpected 3F input for {key}")
    scan = read_scanner_fff(path, validate_14bit=False)
    ref = scan.preview_rgb8
    pixels = scan.preview_rgb16 >> 2
    saved = scan.settings["ImageCorrection"]
    bw = key == "black&white.fff"
    negative = key == "color_negative.fff"
    rows = {}
    for identity in [False, True] if negative else [False]:
        # Historical preview hypothesis only. Never alters a scan or the camera recipe.
        setup = dict(saved, Gray=[128] * 4) if identity else saved
        label = "neutral_gray_" if identity else "saved_gray_"
        tone = selected_curve_graph(setup)[np.arange(3), pixels]
        rows[label + "tone"] = score((tone >> 6).astype("u1"), ref)
        controls = apply_c519_post_lut_color_controls(
            tone, saturation=setup["Saturation"], lightness=setup["Lightness"]
        )
        for usm in [False, True] if saved["ApplyUSM"] else [False]:
            code = sharpen(controls, setup) if usm else controls
            name = label + "color" + ("_usm" if usm else "")
            rows[name] = score((code >> 6).astype("u1"), ref)
            # The positive uses a different input profile. Never substitute one.
            if not (negative or bw):
                continue
            managed = display.convert(code)
            if bw:
                luma = managed @ [0.2125, 0.7154, 0.0721]
                managed = np.repeat(luma.astype("u2")[:, :, None], 3, axis=2)
            rows[name + "_srgb"] = score((managed >> 8).astype("u1"), ref)
    return dict(
        source_sha256=SOURCES[key],
        history=scan.current_ix,
        acquisition_software=scan.acquisition["software"],
        size_wh=list(ref.shape[1::-1]),
        gray=saved["Gray"],
        convert=saved["Convert"],
        input_profile=saved["InputProfile"]["Name"],
        output_profile=saved["RGBProfile"]["Name"],
        saturation=saved["Saturation"],
        lightness=saved["Lightness"],
        usm=saved["USMAmount"] if saved["ApplyUSM"] else None,
        scores=rows,
    )


def verify(archive, samples, variant):
    with display_transform(archive) as display:
        return dict(
            target="stored IFD1 against IFD2 at matching coordinates",
            engine_version=display.version,
            confirms_native_export=False,
            confirms_x5=False,
            cases={
                name: probe(
                    name, variant if name == "949_variant" else samples / name, display
                )
                for name in SOURCES
            },
        )


if __name__ == "__main__":
    result = verify(
        Path(os.environ["FLEXCOLOR_RE"]),
        Path(os.environ["FC_PUBLIC_SAMPLES"]),
        Path(os.environ["FC_SUPERIA_SAMPLE"]),
    )
    print(json.dumps(result, indent=2, allow_nan=False))
