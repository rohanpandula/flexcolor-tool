"""Original-source RGB8 exports with explicitly disabled Leica calibration."""

import gzip
import hashlib
import io
import json
from pathlib import Path

import numpy as np
import pytest
import tifffile

from flexcolor.cli import main
from flexcolor.scanner_fff import UnsupportedFFF, read_scanner_fff
from flexcolor.scanner_render import render_rgb8, validate_supported
from test_scanner_fff import build_synthetic_fff


BUNDLE = Path(__file__).parent / "research" / "historical_gamma_native"
CASES = json.loads((BUNDLE / "manifest.json").read_text())["captures"]


@pytest.fixture(params=CASES, ids=lambda case: f"gamma{case['gamma']}-mode{case['mode']}")
def capture(tmp_path, request):
    case = request.param
    source = tmp_path / "original.fff"
    source.write_bytes(gzip.decompress((BUNDLE / case["source_file"]).read_bytes()))
    return case, source, read_scanner_fff(source, load_ifd0_pixels=False)


def test_original_source_cli_matches_full_native_rgb8(capture, tmp_path):
    case, source, fff = capture
    retained = {}
    for entry in case["files"]:
        compressed = (BUNDLE / entry["file"]).read_bytes()
        assert hashlib.sha256(compressed).hexdigest() == entry["gzip_sha256"]
        data = gzip.decompress(compressed)
        assert len(data) == entry["bytes"]
        assert hashlib.sha256(data).hexdigest() == entry["sha256"]
        retained[entry["file"]] = data
    assert hashlib.sha256(source.read_bytes()).hexdigest() == case["source_sha256"]
    control = json.loads(retained[case["control_file"]])
    manifest = json.loads(retained[case["capture_file"]])
    assert control["source_sha256"] == manifest["source"]["sha256"] == case["source_sha256"]
    assert control["returncode"] == 0
    assert control["profiles_unchanged"] is control["original_xml_unchanged"] is True
    assert len(control["disabled"]) == 1
    disabled = control["disabled"][0]
    assert Path(disabled["path"]).name == "LUTTableleica.xml"
    assert disabled["sha256"] == control["original_xml_sha256"]
    assert control["restored"][disabled["path"]] == disabled["sha256"]
    assert manifest["success"] is True
    assert all(phase["returncode"] == 0 for phase in manifest["phases"])
    assert manifest["environment"]["FC_C519_RENDER_SETTINGS"] == "1"
    assert manifest["artifacts"]["ox_oracle.tif"]["sha256"] == case["native_tiff_sha256"]

    # Every byte outside C519 matches the already-supported FilmCurve 1 source.
    _, count, offset = fff._ifds[0][0xC519]
    offset = int.from_bytes(offset, "big")
    envelope = bytearray(source.read_bytes())
    envelope[offset:offset + count] = bytes(count)
    assert hashlib.sha256(envelope).hexdigest() == (
        "c43764c2532dfb51beecece360a9279371727159a08d59c7c6cd49380e0caa49"
    )
    native = tifffile.imread(io.BytesIO(retained[case["native_file"]]))
    assert native.dtype == np.uint8 and native.shape == (24, 40, 3)
    assert native.size == case["components"] == 2880
    assert hashlib.sha256(native.tobytes()).hexdigest() == case["native_rgb8_sha256"]
    output = tmp_path / "rendered.tif"
    main(["fff", str(source), "-o", str(output)])
    np.testing.assert_array_equal(tifffile.imread(output), native)


def test_historical_cells_reject_other_settings_and_equal_wrong_types(capture):
    case, _, fff = capture
    original = fff.settings["ImageCorrection"].copy()
    for mutation in (
        {"Gamma": 2.0}, {"Gamma": 1.0}, {"Gamma": 4.0}, {"Gamma": "1.8"},
        {"Gamma": True}, {"FilmCurve": 2.0}, {"FilmType": True}, {"Mode": True},
        {"FilmType": 2}, {"Mode": 1 - case["mode"]}, {"Mode": float(case["mode"])},
        {"Convert": 0}, {"EmbedProfile": 1}, {"ApplyUSM": False},
        {"ApplyHistogram": False}, {"Saturation": 15},
        {"InputProfile": "Flextight Input"},
    ):
        fff.settings["ImageCorrection"] = {**original, **mutation}
        with pytest.raises(UnsupportedFFF):
            validate_supported(fff)
    for key in original:
        fff.settings["ImageCorrection"] = {k: v for k, v in original.items() if k != key}
        with pytest.raises(UnsupportedFFF):
            validate_supported(fff)
    fff.settings["ImageCorrection"] = original


def test_historical_cells_reject_mixed_container_signatures(capture):
    _, _, fff = capture
    original = fff._ifds[0].copy()
    for tag, shape in ((256, (4, 1)), (257, (4, 1)), (0xB4C7, (1, 282))):
        fff._ifds[0] = {**original, tag: (*shape, original[tag][2])}
        with pytest.raises(UnsupportedFFF, match="container signature"):
            validate_supported(fff)
    fff._ifds[0] = original


@pytest.mark.parametrize("gamma", (1.8, 2.4))
def test_existing_modern_gamma_cells_keep_exact_output(tmp_path, gamma):
    case = next(case for case in CASES if case["gamma"] == gamma)
    source = tmp_path / "historical.fff"
    source.write_bytes(gzip.decompress((BUNDLE / case["source_file"]).read_bytes()))
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    modern = tmp_path / "modern.fff"
    build_synthetic_fff(modern, width=48, height=32, margins=(4, 4, 4, 4),
                        mosaic=fff.mosaic_u16, curve_gamma=(2, gamma))
    modern_fff = read_scanner_fff(modern, load_ifd0_pixels=False)
    assert modern_fff._ifds[0][256][:2] == (4, 1)
    assert modern_fff._ifds[0][0xB4C7][:2] == (1, 282)
    native = tifffile.imread(io.BytesIO(gzip.decompress((BUNDLE / case["native_file"]).read_bytes())))
    np.testing.assert_array_equal(render_rgb8(modern_fff), native)
    for curve in (1, 3):
        modern_fff.settings["ImageCorrection"].update(FilmCurve=curve, Gamma=2.2)
        with pytest.raises(UnsupportedFFF, match="container signature"):
            validate_supported(modern_fff)
