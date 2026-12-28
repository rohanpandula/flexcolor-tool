"""Read-only validation of two 3F settings representations and preview estimates."""

import json
import os
from pathlib import Path
import struct

import pytest

from research import legacy_auto_check as audit

SAVED = json.loads(Path(audit.__file__).with_suffix(".json").read_text())


def record(name, points, triplets):
    header = b"\x01" + name + b"\0" + bytes(8) + b"\t" + bytes(26) + b"\x0b"
    curves = b"".join(b"\0\x03\x01" + struct.pack(">H", n) + bytes(6 * n) + b"\xff\xff" for n in points)
    raw = header + curves + bytes(2) + struct.pack(">f", 2.0) + triplets
    return struct.pack(">I", len(raw)) + raw


def test_decode_variable_names_and_points_without_xml():
    one = record(b"A", [2] * 7, bytes(range(12)))
    raw = bytes([1, 9, 255, 2, 8, 254, 3, 7, 253, 4, 6, 252])
    two = record(b"Second", [4, 2, 2, 2, 2, 2, 3], raw)
    data = struct.pack(">II", 1, 2) + one + two
    ix, rows = audit.decode(data)
    assert ix == 1 and len(rows) == 2
    assert rows[0] == (2.0, 8 + len(one) - 12, bytes(range(12)))
    assert rows[1] == (2.0, len(data) - 12, raw)
    assert audit.legacy_fields(raw) == {
        "Shadow": [64, 128, 192, 256],
        "Gray": [9, 8, 7, 6],
        "Highlight": [16320, 16256, 16192, 16128],
    }
    for broken in (
        data[:7],
        data[:-1],
        struct.pack(">I", 2) + data[4:],
        data.replace(b"\0\x03\x01", b"\0\x03\x02", 1),
    ):
        with pytest.raises(ValueError):
            audit.decode(broken)


def test_archive_score_separates_serialization_from_levels():
    assert SAVED["checked_records"] == 39
    assert SAVED["spatial_exact_rgb14_records"] == SAVED["histogram_exact_rgb14_records"] == 0
    assert SAVED["spatial_exact_byte_records"] == 1 and SAVED["histogram_exact_byte_records"] == 0
    bw = SAVED["files"]["black&white.fff"]
    assert bw["methods"]["spatial"]["exact_byte_indexes"] == [8]
    match = next(r for r in bw["examples"] if r["index"] == 8)
    assert match["offset"] == 4033
    assert [v >> 6 for v in match["spatial_rgb14"]] == match["saved_rgb8"]
    assert [v >> 6 for v in match["histogram_rgb14"]] != match["saved_rgb8"]
    assert match["gray_rgb8"] == match["previous_gray_rgb8"] == [94, 92, 90]
    edited = SAVED["files"]["color_negative.fff"]["examples"][1]
    assert edited["index"] == 1 and edited["spatial_minus_saved_bytes"] == [-1, -2, -2, -1, -2, -1]
    assert edited["gray_rgb8"] == edited["previous_gray_rgb8"] == [133, 143, 124]


def test_rebuild_legacy_against_xml_and_pixels():
    public, genuine = os.getenv("FC_PUBLIC_SAMPLES"), os.getenv("FC_SUPERIA_SAMPLE")
    if not public or not genuine:
        pytest.skip("needs three public scans and preserved 949 fixture")
    assert audit.report(public, genuine) == SAVED
