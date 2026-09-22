"""Complete retained native exports for two historical descriptor widths."""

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
from flexcolor import scanner_noise, scanner_render


BUNDLE = Path(__file__).parent / "research" / "curve_geometry_native"
CASES = json.loads((BUNDLE / "manifest.json").read_text())["cases"]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_historical_geometry_native_export_or_heap_rejection(tmp_path, case):
    name = case["name"]
    source_bytes = gzip.decompress((BUNDLE / f"{name}-input.fff.gz").read_bytes())
    native_bytes = gzip.decompress((BUNDLE / f"{name}-native.tif.gz").read_bytes())
    assert hashlib.sha256(source_bytes).hexdigest() == case["source_sha256"]
    assert hashlib.sha256(native_bytes).hexdigest() == case["native_tiff_sha256"]
    source, output = tmp_path / "source.fff", tmp_path / "output.tif"
    source.write_bytes(source_bytes)
    if case["reject_scratch_dependent"]:
        with pytest.raises(SystemExit, match="allocation-dependent scratch"):
            main(["fff", str(source), "-o", str(output)])
        assert not output.exists()
        return
    assert main(["fff", str(source), "-o", str(output)]) == 0
    np.testing.assert_array_equal(tifffile.imread(output), tifffile.imread(io.BytesIO(native_bytes)))
    fff = read_scanner_fff(source, load_ifd0_pixels=False)
    fff.settings["ImageCorrection"]["Gamma"] = 2.0
    with pytest.raises(UnsupportedFFF, match="historical C519"):
        scanner_render.validate_supported(fff)
    fff.settings["ImageCorrection"]["Gamma"] = 2.2
    fff._ifds[0][256] = (4, *fff._ifds[0][256][1:])
    with pytest.raises(UnsupportedFFF, match="container signature"):
        scanner_render.validate_supported(fff)


@pytest.mark.parametrize("width", [282, 514])
def test_extended_scratch_sampling_preserves_scalar_reference(width):
    y, x = np.indices((38, width), dtype=np.uint32)
    source = (1024 + (7 * x + 13 * y) % 41).astype(np.uint16)
    # Both references explicitly use the old adjacency model in this test.
    expected = scanner_noise._reduce_unaligned_scalar(source)
    actual = scanner_noise.reduce_unaligned(source, require_scratch_invariance=False)
    np.testing.assert_array_equal(actual, expected)
