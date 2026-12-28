"""Rebuild full legacy scans from stored fields without the direct-cell presets.

The native decoded hashes and inputs are the same as the public CLI tests.
The independent TIFF read, selected graph and two-pass image traversal test
whether those settings alone explain the per-cell processing choices.
"""

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
import tifffile

from flexcolor.inversion import apply_c519_post_lut_color_controls
from flexcolor.scanner_direct import _apply_usm_rgb14_rows, _rgb14_to_gray14
from flexcolor.scanner_fff import parse_c519
from research.direct_color_recovery import selected_curve_graph
import test_scanner_direct as pins


CASES = (
    (pins._LEGACY_PUBLIC_SOURCE, pins._LEGACY_PUBLIC_NATIVE_RGB8_SHA256),
    (pins._POSITIVE_PUBLIC_SOURCE, pins._POSITIVE_PUBLIC_NATIVE_PIXEL_SHA256),
    (pins._POSITIVE_LINEAR_MASTER_PUBLIC_SOURCE, pins._POSITIVE_LINEAR_MASTER_NATIVE_PIXEL_SHA256),
    (pins._BW_PUBLIC_SOURCE, pins._BW_PUBLIC_RGB8_SHA256),
    (pins._BW_USM_PUBLIC_SOURCE, pins._BW_USM_RGB8_SHA256),
    (pins._BW_SHADOW0_PUBLIC_SOURCE, pins._BW_SHADOW0_RGB8_SHA256),
    (pins._BW_SHADOW0_GRAY127_PUBLIC_SOURCE, pins._BW_SHADOW0_GRAY127_RGB8_SHA256),
    (pins._BW_SHADOW0_GRAY2_127_PUBLIC_SOURCE, pins._BW_SHADOW0_GRAY2_127_RGB8_SHA256),
    (pins._BW_SHADOW0_HIGHLIGHT15104_PUBLIC_SOURCE, pins._BW_SHADOW0_HIGHLIGHT15104_RGB8_SHA256),
    (pins._BW_MIXED_ANCHORS_PUBLIC_SOURCE, pins._BW_MIXED_ANCHORS_RGB8_SHA256),
)


def _map_full_strip(pixels, correction, tables):
    # Complete the color pass before applying spatial operations. The public
    # renderer instead loads a rolling source window with a one-row halo.
    encoded = np.empty(pixels.shape, dtype=np.uint16)
    assert correction["ApplyCC"] is True and correction["ColorCorr"] == [0] * 36
    assert correction["ApplySliders"] is True and correction["GradationSliders"] == [0] * 3
    assert correction["ApplyDust"] is False
    for y in range(0, len(pixels), 113):
        block = pixels[y:y + 113]
        forbidden = 3 if correction["FilmType"] == 1 else 1
        assert not np.any(block & forbidden)
        mapped = tables[np.arange(3), block >> 2]
        encoded[y:y + 113] = apply_c519_post_lut_color_controls(
            mapped, saturation=correction["Saturation"], lightness=correction["Lightness"],
        )
    return encoded


def _finish(encoded, correction):
    assert correction["Mode"] in (0, 5)
    assert correction["USMRadius"] == correction["USMDarkLimit"] == 10
    assert correction["USMColFactor"] == [100, 100, 100]
    result = np.empty(encoded.shape, dtype=np.uint8)
    for y in range(0, len(encoded), 89):
        stop = min(len(encoded), y + 89)
        block = encoded[y:stop]
        if correction["ApplyUSM"]:
            start = max(0, y - 1)
            block = _apply_usm_rgb14_rows(
                encoded[start:stop + 1], halo_start=start, output_start=y,
                output_rows=stop - y, image_height=len(encoded),
                amount=correction["USMAmount"], noise_limit=correction["USMNoiseLimit"],
            )
        if correction["Mode"] == 5:
            block = _rgb14_to_gray14(block)[..., None]
        result[y:stop] = block >> 6
    return result


@pytest.mark.slow
@pytest.mark.parametrize("source,native", CASES, ids=[path.name for path, _ in CASES])
def test_stored_settings_reproduce_full_legacy_pixels(source, native):
    if not source.is_file():
        pytest.skip("legacy source or restored variant is unavailable")
    evidence = Path(__file__).parent / "research/direct_graph_composition_evidence.json"
    case, = (row for row in json.loads(evidence.read_bytes())["cases"] if row["name"] == source.name)
    with source.open("rb") as handle:
        digest = hashlib.sha256()
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    assert digest.hexdigest() == case["source_sha256"]
    with tifffile.TiffFile(source) as container:
        page = container.pages[0]
        assert container.byteorder == ">" and page.shape[2] == 3
        assert (page.compression, page.photometric, page.planarconfig, page.bitspersample) == (1, 2, 1, 16)
        assert 0xB4C3 not in page.tags and 274 not in page.tags
        assert page.rowsperstrip == page.shape[0]
        assert page.databytecounts == (page.shape[0] * page.shape[1] * 6,)
        offset, = page.dataoffsets
        # The B&W payload starts at an odd byte offset.
        strip = np.memmap(source, dtype=">u2", mode="r", offset=offset, shape=page.shape)
        settings = parse_c519(page.tags[0xC519].value)
    assert settings["CurrentIx"] == case["history_index"]
    selected = settings["ImageSettings"][settings["CurrentIx"]]
    correction = selected["ImageCorrection"]
    tables = selected_curve_graph(correction)
    assert hashlib.sha256(tables.astype("<u2").tobytes()).hexdigest() == case["expected_native_sha256"]
    source_pixels = _finish(_map_full_strip(strip, correction, tables), correction)
    description = selected["ImageDescription"]
    assert description["Mirror"] is False
    rotation = description["Rotation"]
    assert rotation in (0, 270)
    if rotation:
        before = (pins._POSITIVE_LINEAR_MASTER_SOURCE_ORIENTED_RGB8_SHA256
                  if settings["CurrentIx"] == 9 else pins._POSITIVE_PUBLIC_SOURCE_ORIENTED_RGB8_SHA256)
        assert hashlib.sha256(source_pixels).hexdigest() == before != native
    output = np.rot90(source_pixels, k=-(rotation // 90))
    assert hashlib.sha256(output.tobytes()).hexdigest() == native
