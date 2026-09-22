"""Native constructor and historical FilmCurve 1/3 regressions."""

import gzip
import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pytest
import tifffile

from flexcolor import scanner_curves, scanner_render
from flexcolor.scanner_fff import UnsupportedFFF, read_scanner_fff


RESEARCH = Path(__file__).parent / "research"
BUNDLE = RESEARCH / "curve_13_native"
FILM_CASES = json.loads((BUNDLE / "manifest.json").read_text())["cases"]


@pytest.mark.parametrize("case", FILM_CASES, ids=lambda case: str(case["film_curve"]))
def test_historical_film_curve_matches_native_source_and_every_output(tmp_path, case):
    curve = case["film_curve"]
    source_bytes = gzip.decompress((BUNDLE / f"filmcurve{curve}-input.fff.gz").read_bytes())
    native_bytes = gzip.decompress((BUNDLE / f"filmcurve{curve}-native.tif.gz").read_bytes())
    lut_bytes = gzip.decompress((BUNDLE / f"filmcurve{curve}-raw-lut.bin.gz").read_bytes())
    assert hashlib.sha256(source_bytes).hexdigest() == case["source_sha256"]
    assert hashlib.sha256(native_bytes).hexdigest() == case["native_tiff_sha256"]
    assert hashlib.sha256(lut_bytes).hexdigest() == case["raw_lut_sha256"]
    source = tmp_path / f"curve{curve}.fff"
    source.write_bytes(source_bytes)
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    native = tifffile.imread(io.BytesIO(native_bytes))
    np.testing.assert_array_equal(scanner_render.render_rgb8(fff), native)
    np.testing.assert_array_equal(
        scanner_render.x5_949_lut0(curve), np.frombuffer(lut_bytes, dtype="<u2"),
    )
    for key, value in (("Gamma", 2.0), ("Saturation", 15), ("FilmType", 2), ("ApplyUSM", False)):
        original = fff.settings["ImageCorrection"].copy()
        fff.settings["ImageCorrection"][key] = value
        with pytest.raises(UnsupportedFFF):
            scanner_render.validate_supported(fff)
        fff.settings["ImageCorrection"] = original
    # A modern LONG/282 container has no native FilmCurve 1/3 capture yet.
    fff._ifds[0][256] = (4, *fff._ifds[0][256][1:])
    with pytest.raises(UnsupportedFFF, match="container signature"):
        scanner_render.validate_supported(fff)


def test_point_constructor_matches_every_native_word_hash():
    evidence = json.loads((RESEARCH / "curve_point_native_evidence.json").read_text())
    for case in evidence["cases"]:
        generated = scanner_curves.point_curve_lut(tuple(case["xs"]), tuple(case["ys"]))
        assert generated.shape == (16384,)
        assert not generated.flags.writeable
        assert hashlib.sha256(generated.tobytes()).hexdigest() == case["native_sha256"]


def test_highshadow_wrapper_matches_all_native_inputs_and_endpoint_modes():
    evidence = json.loads((RESEARCH / "curve_point_native_evidence.json").read_text())["highshadow"]
    child = ((np.arange(16384, dtype=np.uint32) * 3 + 257) % 16384).astype("<u2")
    assert hashlib.sha256(child.tobytes()).hexdigest() == evidence["child_sha256"]
    for case in evidence["cases"]:
        parameters = {key: case[key] for key in (
            "shadow", "highlight", "output_shadow", "output_highlight",
            "shadow_mode", "highlight_mode",
        )}
        generated = scanner_curves.highshadow_curve_lut(child, **parameters)
        assert not generated.flags.writeable
        assert hashlib.sha256(generated.tobytes()).hexdigest() == case["native_sha256"]
    for parameters in ({"shadow": 20, "highlight": 20},
                       {"shadow": -1, "highlight": 100},
                       {"shadow": 0, "highlight": 100, "highlight_mode": 3},
                       {"shadow": 0, "highlight": 100, "output_shadow": 16384}):
        with pytest.raises(ValueError, match="high/shadow"):
            scanner_curves.highshadow_curve_lut(child, **parameters)


@pytest.mark.parametrize("xs,ys", [
    ((0, 255), (0,)),
    ((0, 255), (0, 254)),
    ((0, 0, 255), (0, 100, 255)),
    ((0, 256), (0, 255)),
    ((0, True, 255), (0, 128, 255)),
    (tuple(range(0, 251, 25)) + (255,), tuple(range(0, 251, 25)) + (255,)),
])
def test_point_constructor_rejects_unproven_or_invalid_inputs(xs, ys):
    with pytest.raises(ValueError, match="point curve"):
        scanner_curves.point_curve_lut(xs, ys)


def test_point_validation_cannot_be_bypassed_by_equal_boolean_coordinates():
    from flexcolor.inversion import _c519_four_point_lut

    for constructor, xs, ys in (
        (scanner_curves.point_curve_lut, (0, 123, 255), (0, 126, 255)),
        (_c519_four_point_lut, (0, 93, 216, 255), (0, 124, 187, 255)),
    ):
        constructor(xs, ys)
        for first in (False, 0.0):
            with pytest.raises(ValueError):
                constructor((first, *xs[1:]), ys)
