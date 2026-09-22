"""Native raw metadata must not silently select an unmodeled calibration."""

import gzip
from pathlib import Path
import struct

import pytest

from flexcolor.scanner_fff import UnsupportedFFF, read_scanner_fff
from flexcolor.scanner_render import render_rgb8, render_x5_rgb14


@pytest.mark.parametrize("tag", [0xC628, 0x8769, 0x927C, 0x014A])
def test_raw_calibration_metadata_is_rejected_at_both_render_boundaries(tmp_path, tag):
    path = tmp_path / "metadata.fff"
    path.write_bytes(gzip.decompress((Path(__file__).parent / "research/evidence/"
        "c519_endpoints_one_v1/reference.fff.gz").read_bytes()))
    # This input renders successfully before the metadata-only differential.
    render_rgb8(read_scanner_fff(path))
    data = bytearray(path.read_bytes())
    old_ifd = struct.unpack_from(">I", data, 4)[0]
    count = struct.unpack_from(">H", data, old_ifd)[0]
    entries = [bytes(data[old_ifd + 2 + i * 12:old_ifd + 14 + i * 12])
               for i in range(count)]
    payload_offset = len(data)
    if tag == 0xC628:
        data.extend(struct.pack(">6I", 1, 1, 2, 1, 1, 1))
        entry = struct.pack(">HHII", tag, 5, 3, payload_offset)
    else:
        # A valid empty child IFD is enough to select native's metadata path.
        data.extend(struct.pack(">HI", 0, 0))
        entry = struct.pack(">HHII", tag, 4, 1, payload_offset)
    entries.append(entry)
    entries.sort(key=lambda item: struct.unpack_from(">H", item)[0])
    struct.pack_into(">I", data, 4, len(data))
    data.extend(struct.pack(">H", len(entries)) + b"".join(entries))
    data.extend(path.read_bytes()[old_ifd + 2 + count * 12:old_ifd + 6 + count * 12])
    path.write_bytes(data)
    fff = read_scanner_fff(path)
    for render in (render_rgb8, render_x5_rgb14):
        with pytest.raises(UnsupportedFFF, match="unproven raw calibration metadata"):
            render(fff)


def test_raw_color_matrix_mutation_is_rejected_at_both_render_boundaries(tmp_path):
    path = tmp_path / "matrix.fff"
    path.write_bytes(gzip.decompress((Path(__file__).parent / "research/evidence/"
        "c519_endpoints_one_v1/reference.fff.gz").read_bytes()))
    fff = read_scanner_fff(path)
    render_rgb8(fff)
    assert len(fff.color_matrix1_bytes) == 72
    data = bytearray(path.read_bytes())
    offset = struct.unpack(">I", fff._ifds[0][0xC621][2])[0]
    struct.pack_into(">i", data, offset, 2)  # First coefficient 1/1 → 2/1.
    path.write_bytes(data)
    mutated = read_scanner_fff(path)
    assert mutated.color_matrix1_bytes != fff.color_matrix1_bytes
    for render in (render_rgb8, render_x5_rgb14):
        with pytest.raises(UnsupportedFFF, match="identity C621 ColorMatrix1"):
            render(mutated)
