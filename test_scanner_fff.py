"""Tests for the scanner FFF reader.

Since we don't have real scanner samples (excluded by the user), these tests
build a synthetic scanner FFF file that matches the confirmed byte-level
layout from the 3F file-format reference, then validate the reader against it.

The synthetic file includes:
- Big-endian classic TIFF header
- IFD 0: native-compatible LONG dimensions and C621 identity matrix
- Full-res uncompressed RGB16 (14-bit left-aligned)
- IFD 1: reduced RGB8 preview
- IFD 2: reduced RGB16 scanner preview
- C519: XML plist settings/history
- B4C7: version/acquisition context
- C51A: processed RGB8 thumbnail

Run: python -m pytest test_scanner_fff.py -v
Or:  python test_scanner_fff.py
"""
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import plistlib

sys.path.insert(0, str(Path(__file__).parent))

import numpy as np
from flexcolor import scanner_render
from flexcolor.scanner_fff import (
    ScannerFFF, T_B4C3, UnsupportedFFF, parse_c519, parse_b4c7, parse_c51a,
    read_scanner_fff,
)


def make_14bit_value(code14):
    """Convert a 14-bit code to a left-aligned 16-bit TIFF word."""
    return (code14 & 0x3FFF) << 2


def build_synthetic_fff(
    path, width=20, height=12, margins=(1, 2, 3, 4), mosaic=None, current_ix=1,
    curve_gamma=None,
):
    """Build a synthetic scanner FFF file matching the confirmed layout.

    Creates a small image with known pixel values so tests can verify
    the reader extracts them correctly.
    """
    # --- Image data ---
    # IFD 0: full-res RGB16, 14-bit left-aligned
    # Use a simple gradient: R = x*4, G = y*4, B = (x+y)*2 (all << 2)
    pixels_u14 = np.zeros((height, width, 3), dtype=np.uint16)
    for y in range(height):
        for x in range(width):
            pixels_u14[y, x, 0] = min(x * 4, 16383)  # R
            pixels_u14[y, x, 1] = min(y * 4, 16383)  # G
            pixels_u14[y, x, 2] = min((x + y) * 2, 16383)  # B
    pixels_u16 = (pixels_u14 << 2).astype(">u2")  # big-endian
    ifd0_strip = pixels_u16.tobytes()
    mosaic_u16 = (
        np.arange(width * height, dtype=np.uint16).reshape(height, width)
        if mosaic is None else np.asarray(mosaic, dtype=np.uint16)
    )
    if mosaic_u16.shape != (height, width):
        raise ValueError(f"mosaic shape {mosaic_u16.shape} != {(height, width)}")
    b4c3_record = mosaic_u16.astype(">u2").tobytes()

    # IFD 1: reduced RGB8 preview (half size)
    pw, ph = width // 2, height // 2
    preview_rgb8 = np.zeros((ph, pw, 3), dtype=np.uint8)
    for y in range(ph):
        for x in range(pw):
            preview_rgb8[y, x] = [x * 10 & 0xFF, y * 10 & 0xFF, 128]
    ifd1_strip = preview_rgb8.tobytes()

    # IFD 2: reduced RGB16 preview (half size, scanner domain)
    preview_rgb16 = np.zeros((ph, pw, 3), dtype=">u2")
    for y in range(ph):
        for x in range(pw):
            preview_rgb16[y, x] = [make_14bit_value(x * 100),
                                   make_14bit_value(y * 100),
                                   make_14bit_value(5000)]
    ifd2_strip = preview_rgb16.tobytes()

    # --- Private tags ---
    # C519: XML plist settings
    settings = {
        "ImageSettings": [
            {
                "Name": "Test Setting 1",
                "ImageCorrection": {
                    "FilmType": 1,
                    "FilmCurve": 4,
                    "Gamma": 2.0,
                    "Mode": 1,
                    "InputProfile": "Flextight X5 & 949",
                    "RGBProfile": "sRGB Color Space Profile.icm",
                    "Convert": False,
                    "EmbedProfile": True,
                },
            },
            {
                "Name": "Test Setting 2",
                "ImageCorrection": {
                    "FilmType": 1,
                    "FilmCurve": 2,
                    "Gamma": 2.2,
                    "Mode": 1,
                    "InputProfile": "Flextight X5 & 949",
                    "RGBProfile": "sRGB Color Space Profile.icm",
                    "Convert": False,
                    "EmbedProfile": True,
                },
            },
        ],
        "CurrentIx": current_ix,
    }
    if curve_gamma is not None:
        correction = settings["ImageSettings"][current_ix]["ImageCorrection"]
        correction["FilmCurve"], correction["Gamma"] = curve_gamma
    xml_bytes = plistlib.dumps(settings, fmt=plistlib.FMT_XML)
    c519_payload = struct.pack(">I", len(xml_bytes)) + xml_bytes
    c519_allocation = c519_payload + b"\x00" * (400000 - len(c519_payload))

    # B4C7: version/acquisition context and raw-plane geometry
    b4c7_payload = bytearray(278)
    struct.pack_into(">H", b4c7_payload, 23, 6300)  # ppi
    struct.pack_into(">H", b4c7_payload, 25, 1)     # frame/holder
    b4c7_payload[28:49] = b"English v. 4.8.9 (PC)"
    b4c7_payload[50:60] = b"FX04096013"
    struct.pack_into(">6I", b4c7_payload, 74, width, height, *margins)
    struct.pack_into(">3f", b4c7_payload, 150, 1.0, 1.0, 1.0)
    struct.pack_into(">H", b4c7_payload, 276, 0)
    b4c7_record = struct.pack(">I", len(b4c7_payload)) + bytes(b4c7_payload)

    # C51A: processed thumbnail (3ch, 4x3)
    thumb_w, thumb_h = 4, 3
    c51a_header = struct.pack(">HHH", 3, thumb_w, thumb_h)
    thumb_pixels = bytes([128] * (3 * thumb_w * thumb_h))
    c51a_record = c51a_header + thumb_pixels

    # Native-proven C621 ColorMatrix1: SRATIONAL identity matrix.
    c621_matrix = b"".join(
        struct.pack(">ii", value, 1)
        for value in (1, 0, 0, 0, 1, 0, 0, 0, 1)
    )
    legacy_padding = b"\x00" * 200

    # --- Assemble the TIFF ---
    # Layout order:
    #   [TIFF header (8)] [B4C7] [pad] [C519 (400K)] [legacy pad]
    #   [IFD 0 + extra] [IFD 0 strip]
    #   [IFD 1 + extra] [IFD 1 strip]
    #   [C51A] [IFD 2 + extra] [IFD 2 strip]

    header = b"MM" + struct.pack(">H", 42) + struct.pack(">I", 0)  # IFD0 offset filled later

    # Private tags block (before IFD 0, as in real files)
    priv_block = b4c7_record + b"\x00" + c519_allocation + legacy_padding
    priv_end = len(header) + len(priv_block)

    # IFD 0 entries. C621 deliberately occupies the old B4C5 slot: this is
    # the byte-exact native-accepted container pinned by the 96x80 test.
    ifd0_entries = [
        (0x00FE, 4, 1, struct.pack(">I", 0)),          # NewSubfileType
        (0x0100, 4, 1, struct.pack(">I", width)),       # ImageWidth
        (0x0101, 4, 1, struct.pack(">I", height)),      # ImageLength
        (0x0102, 3, 3, None),                            # BitsPerSample (ext)
        (0x0103, 3, 1, struct.pack(">H", 1)),            # Compression=none
        (0x0106, 3, 1, struct.pack(">H", 2)),            # Photometric=RGB
        (0x0111, 4, 1, None),                            # StripOffsets (filled later)
        (0x0115, 3, 1, struct.pack(">H", 3)),            # SamplesPerPixel
        (0x0116, 4, 1, struct.pack(">I", height)),       # RowsPerStrip
        (0x0117, 4, 1, struct.pack(">I", len(ifd0_strip))),  # StripByteCounts
        (0xB4C3, 3, width * height, None),                # private sample plane
        (0xC621, 10, 9, None),                            # ColorMatrix1 (EOF)
        (0xB4C7, 1, len(b4c7_record), None),             # acquisition context (ext)
        (0xC519, 1, len(c519_allocation), None),          # XML settings (ext)
        (0xC51A, 1, len(c51a_record), None),              # thumbnail (ext)
    ]

    # Calculate IFD 0 size and extra data
    n_ifd0 = len(ifd0_entries)
    ifd0_size = 2 + n_ifd0 * 12 + 4
    ifd0_start = priv_end
    ifd0_extra_start = ifd0_start + ifd0_size
    ifd0_strip_start = ifd0_extra_start  # will adjust after extra

    # Build IFD 0 extra data and fill entries
    ifd0_extra = bytearray()
    ifd0_entry_data = []
    for tag, typ, cnt, val in ifd0_entries:
        if val is not None:
            ifd0_entry_data.append((tag, typ, cnt, val))
        else:
            # External data
            if tag == 0x0102:  # BitsPerSample
                ext_val = struct.pack(">3H", 16, 16, 16)
            elif tag == 0x0111:  # StripOffsets — filled later
                ext_val = None  # placeholder
                ifd0_entry_data.append((tag, typ, cnt, None))
                continue
            elif tag == 0xB4C3:
                ext_val = b4c3_record
            elif tag == 0xC621:
                # Retain the proven offsets; redirect this entry to EOF below.
                ext_val = legacy_padding
            elif tag == 0xB4C7:
                ext_val = b4c7_record
            elif tag == 0xC519:
                ext_val = c519_allocation
            elif tag == 0xC51A:
                ext_val = c51a_record
            else:
                ext_val = b"\x00" * (cnt * (2 if typ == 3 else 4))
            off_in_extra = len(ifd0_extra)
            ifd0_extra.extend(ext_val)
            ifd0_entry_data.append((tag, typ, cnt, struct.pack(">I", ifd0_extra_start + off_in_extra)))

    # Strip offset (after extra data)
    ifd0_strip_offset = ifd0_extra_start + len(ifd0_extra)
    # Fill StripOffsets
    for i, (tag, typ, cnt, val) in enumerate(ifd0_entry_data):
        if tag == 0x0111:
            ifd0_entry_data[i] = (tag, typ, cnt, struct.pack(">I", ifd0_strip_offset))

    # Build IFD 0 binary
    ifd0_bin = bytearray(struct.pack(">H", n_ifd0))
    for tag, typ, cnt, val in ifd0_entry_data:
        size = {1: 1, 3: 2, 4: 4}.get(typ, 1) * cnt
        if size <= 4:
            padded = val.ljust(4, b"\x00")[:4]
            ifd0_bin += struct.pack(">HHI", tag, typ, cnt) + padded
        else:
            ifd0_bin += struct.pack(">HHII", tag, typ, cnt, struct.unpack(">I", val)[0])
    ifd0_next = ifd0_strip_offset + len(ifd0_strip)  # → IFD 1
    ifd0_bin += struct.pack(">I", ifd0_next)

    # IFD 1 (reduced RGB8)
    ifd1_entries = [
        (0x00FE, 4, 1, struct.pack(">I", 1)),          # NewSubfileType=reduced
        (0x0100, 3, 1, struct.pack(">H", pw)),          # ImageWidth
        (0x0101, 3, 1, struct.pack(">H", ph)),          # ImageLength
        (0x0102, 3, 3, None),                            # BitsPerSample (ext)
        (0x0103, 3, 1, struct.pack(">H", 1)),            # Compression=none
        (0x0106, 3, 1, struct.pack(">H", 2)),            # Photometric=RGB
        (0x0111, 4, 1, None),                            # StripOffsets (ext/filled)
        (0x0115, 3, 1, struct.pack(">H", 3)),            # SamplesPerPixel
        (0x0116, 4, 1, struct.pack(">I", ph)),           # RowsPerStrip
        (0x0117, 4, 1, struct.pack(">I", len(ifd1_strip))),  # StripByteCounts
    ]
    ifd1_entries.sort(key=lambda e: e[0])

    ifd1_start = ifd0_next
    n_ifd1 = len(ifd1_entries)
    ifd1_size = 2 + n_ifd1 * 12 + 4
    ifd1_extra_start = ifd1_start + ifd1_size

    ifd1_extra = bytearray()
    ifd1_entry_data = []
    for tag, typ, cnt, val in ifd1_entries:
        if val is not None:
            ifd1_entry_data.append((tag, typ, cnt, val))
        else:
            if tag == 0x0102:
                ext_val = struct.pack(">3H", 8, 8, 8)
            elif tag == 0x0111:
                ifd1_entry_data.append((tag, typ, cnt, None))
                continue
            else:
                ext_val = b"\x00" * 6
            off_in_extra = len(ifd1_extra)
            ifd1_extra.extend(ext_val)
            ifd1_entry_data.append((tag, typ, cnt, struct.pack(">I", ifd1_extra_start + off_in_extra)))

    ifd1_strip_offset = ifd1_extra_start + len(ifd1_extra)
    for i, (tag, typ, cnt, val) in enumerate(ifd1_entry_data):
        if tag == 0x0111:
            ifd1_entry_data[i] = (tag, typ, cnt, struct.pack(">I", ifd1_strip_offset))

    ifd1_bin = struct.pack(">H", n_ifd1)
    for tag, typ, cnt, val in ifd1_entry_data:
        size = {1: 1, 3: 2, 4: 4}.get(typ, 1) * cnt
        if size <= 4:
            padded = val.ljust(4, b"\x00")[:4]
            ifd1_bin += struct.pack(">HHI", tag, typ, cnt) + padded
        else:
            ifd1_bin += struct.pack(">HHII", tag, typ, cnt, struct.unpack(">I", val)[0])
    ifd1_next = ifd1_strip_offset + len(ifd1_strip)
    ifd1_bin += struct.pack(">I", ifd1_next)  # next-IFD pointer → IFD 2

    # C51A goes between IFD 1 strip and IFD 2 (in this synthetic layout)
    # Actually C51A is a tag on IFD 0, stored in IFD 0's extra area.
    # But we placed it there already. Let's just put IFD 2 after IFD 1 strip.

    # IFD 2 (reduced RGB16)
    ifd2_entries = [
        (0x00FE, 4, 1, struct.pack(">I", 0)),
        (0x0100, 3, 1, struct.pack(">H", pw)),
        (0x0101, 3, 1, struct.pack(">H", ph)),
        (0x0102, 3, 3, None),
        (0x0103, 3, 1, struct.pack(">H", 1)),
        (0x0106, 3, 1, struct.pack(">H", 2)),
        (0x0111, 4, 1, None),
        (0x0115, 3, 1, struct.pack(">H", 3)),
        (0x0116, 4, 1, struct.pack(">I", ph)),
        (0x0117, 4, 1, struct.pack(">I", len(ifd2_strip))),
    ]
    ifd2_entries.sort(key=lambda e: e[0])

    ifd2_start = ifd1_next
    n_ifd2 = len(ifd2_entries)
    ifd2_size = 2 + n_ifd2 * 12 + 4
    ifd2_extra_start = ifd2_start + ifd2_size

    ifd2_extra = bytearray()
    ifd2_entry_data = []
    for tag, typ, cnt, val in ifd2_entries:
        if val is not None:
            ifd2_entry_data.append((tag, typ, cnt, val))
        else:
            if tag == 0x0102:
                ext_val = struct.pack(">3H", 16, 16, 16)
            elif tag == 0x0111:
                ifd2_entry_data.append((tag, typ, cnt, None))
                continue
            else:
                ext_val = b"\x00" * 6
            off_in_extra = len(ifd2_extra)
            ifd2_extra.extend(ext_val)
            ifd2_entry_data.append((tag, typ, cnt, struct.pack(">I", ifd2_extra_start + off_in_extra)))

    ifd2_strip_offset = ifd2_extra_start + len(ifd2_extra)
    for i, (tag, typ, cnt, val) in enumerate(ifd2_entry_data):
        if tag == 0x0111:
            ifd2_entry_data[i] = (tag, typ, cnt, struct.pack(">I", ifd2_strip_offset))

    ifd2_bin = struct.pack(">H", n_ifd2)
    for tag, typ, cnt, val in ifd2_entry_data:
        size = {1: 1, 3: 2, 4: 4}.get(typ, 1) * cnt
        if size <= 4:
            padded = val.ljust(4, b"\x00")[:4]
            ifd2_bin += struct.pack(">HHI", tag, typ, cnt) + padded
        else:
            ifd2_bin += struct.pack(">HHII", tag, typ, cnt, struct.unpack(">I", val)[0])
    ifd2_bin += struct.pack(">I", 0)  # no more IFDs

    c621_offset = ifd2_strip_offset + len(ifd2_strip)
    c621_index = next(
        index for index, (tag, _typ, _cnt, _val) in enumerate(ifd0_entry_data)
        if tag == 0xC621
    )
    struct.pack_into(">I", ifd0_bin, 2 + c621_index * 12 + 8, c621_offset)

    # Fill in IFD 0 offset in header
    header = b"MM" + struct.pack(">H", 42) + struct.pack(">I", priv_end)

    # Assemble full file
    with open(path, "wb") as f:
        f.write(header)
        f.write(priv_block)
        f.write(ifd0_bin)
        f.write(ifd0_extra)
        f.write(ifd0_strip)
        f.write(ifd1_bin)
        f.write(ifd1_extra)
        f.write(ifd1_strip)
        f.write(ifd2_bin)
        f.write(ifd2_extra)
        f.write(ifd2_strip)
        f.write(c621_matrix)

    return {
        "width": width, "height": height,
        "pw": pw, "ph": ph,
        "pixels_u14": pixels_u14,
        "mosaic_u16": mosaic_u16,
        "preview_rgb8": preview_rgb8,
        "preview_rgb16": (preview_rgb16.astype("<u2") >> 2),
        "ifd0_strip_offset": ifd0_strip_offset,
        "ifd1_strip_offset": ifd1_strip_offset,
        "ifd1_strip_size": len(ifd1_strip),
        "ifd2_strip_offset": ifd2_strip_offset,
        "ifd2_strip_size": len(ifd2_strip),
        "c621_offset": c621_offset,
    }


class TestParseC519(unittest.TestCase):

    def test_parse_valid_c519(self):
        """C519 parser should extract the plist and handle padding."""
        settings = {"ImageSettings": [{"Name": "test"}], "CurrentIx": 0}
        xml = plistlib.dumps(settings, fmt=plistlib.FMT_XML)
        record = struct.pack(">I", len(xml)) + xml + b"\x00" * 100
        result = parse_c519(record)
        self.assertEqual(result["CurrentIx"], 0)
        self.assertEqual(len(result["ImageSettings"]), 1)
        self.assertEqual(result["ImageSettings"][0]["Name"], "test")

    def test_parse_short_c519(self):
        """C519 parser should reject records shorter than 4 bytes."""
        with self.assertRaises(ValueError):
            parse_c519(b"\x00")

    def test_parse_bad_length(self):
        """C519 parser should reject lengths exceeding the allocation."""
        record = struct.pack(">I", 999999) + b"\x00" * 10
        with self.assertRaises(ValueError):
            parse_c519(record)


class TestParseB4C7(unittest.TestCase):

    def test_parse_valid_b4c7(self):
        """B4C7 parser should extract ppi and software string."""
        payload = bytearray(63)
        struct.pack_into(">H", payload, 23, 6300)
        payload[28:49] = b"English v. 4.8.9 (PC)\x00"
        payload[50:60] = b"FX04096013\x00"
        record = struct.pack(">I", 63) + bytes(payload)
        result = parse_b4c7(record)
        self.assertEqual(result["ppi"], 6300)
        self.assertEqual(result["software"], "English v. 4.8.9 (PC)")
        self.assertEqual(result["fx_id"], "FX04096013")

    def test_parse_legacy_49_byte_b4c7(self):
        """The confirmed legacy record stores its hardware ID at offset 38."""
        payload = bytearray(49)
        struct.pack_into(">H", payload, 23, 2198)
        struct.pack_into(">H", payload, 25, 101)
        payload[28:38] = b"3.9.3 Mac\x00"
        payload[38:48] = b"FX02111002"
        result = parse_b4c7(struct.pack(">I", 49) + payload)
        self.assertEqual(result["payload_length"], 49)
        self.assertEqual(result["ppi"], 2198)
        self.assertEqual(result["frame_holder"], 101)
        self.assertEqual(result["software"], "3.9.3 Mac")
        self.assertEqual(result["fx_id"], "FX02111002")


class TestParseC51A(unittest.TestCase):

    def test_parse_valid_c51a(self):
        """C51A parser should extract thumbnail dimensions and pixels."""
        w, h, ch = 4, 3, 3
        header = struct.pack(">HHH", ch, w, h)
        pixels = bytes([128] * (ch * w * h))
        result = parse_c51a(header + pixels)
        self.assertEqual(result["channels"], 3)
        self.assertEqual(result["width"], 4)
        self.assertEqual(result["height"], 3)
        self.assertEqual(len(result["pixels"]), 36)

    def test_parse_truncated_c51a(self):
        """C51A parser should reject truncated payloads."""
        header = struct.pack(">HHH", 3, 100, 100)
        with self.assertRaises(ValueError):
            parse_c51a(header + b"\x00" * 10)


class TestScannerFFF(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="fff_test_")
        cls.fff_path = os.path.join(cls.tmpdir, "test.fff")
        cls.expected = build_synthetic_fff(cls.fff_path, width=20, height=12)

    def test_open_and_dimensions(self):
        """Reader should parse the TIFF and report correct dimensions."""
        fff = read_scanner_fff(self.fff_path)
        self.assertEqual(fff.width, self.expected["width"])
        self.assertEqual(fff.height, self.expected["height"])

    def test_reader_does_not_require_path_read_bytes(self):
        """Large scanner files are mapped instead of copied into Python bytes."""
        original = Path.read_bytes
        try:
            Path.read_bytes = lambda _self: (_ for _ in ()).throw(
                AssertionError("Path.read_bytes must not be used")
            )
            fff = read_scanner_fff(self.fff_path, load_ifd0_pixels=False)
        finally:
            Path.read_bytes = original
        self.assertEqual((fff.width, fff.height), (20, 12))
        self.assertIsNone(fff.data)

    def test_14bit_validation(self):
        """All pixel values should have zero low bits."""
        fff = read_scanner_fff(self.fff_path)
        import numpy as np
        low_bits = fff.pixels_u16_native & 0x0003
        self.assertEqual(int(np.count_nonzero(low_bits)), 0)

    def test_pixel_values_correct(self):
        """Extracted 14-bit codes should match the synthetic input."""
        fff = read_scanner_fff(self.fff_path)
        expected_u14 = self.expected["pixels_u14"]
        np.testing.assert_array_equal(fff.pixels_u14, expected_u14)

    def test_b4c3_mosaic(self):
        """B4C3 stays full 16-bit and B4C7 margins select the active plane."""
        fff = read_scanner_fff(self.fff_path)
        np.testing.assert_array_equal(fff.mosaic_u16, self.expected["mosaic_u16"])
        np.testing.assert_array_equal(
            fff.active_mosaic_u16, self.expected["mosaic_u16"][2:-4, 1:-3])
        np.testing.assert_array_equal(
            fff.active_pixels_u14, self.expected["pixels_u14"][2:-4, 1:-3])

    def test_b4c3_mosaic_is_a_lazy_read_only_big_endian_file_view(self):
        """The full sample plane stays on disk and its active crop stays a view."""
        path = Path(self.tmpdir) / "mapped-b4c3.fff"
        mosaic = (np.arange(8 * 6, dtype=np.uint16).reshape(6, 8) * 257 + 2)
        build_synthetic_fff(
            path, width=8, height=6, margins=(1, 1, 2, 1), mosaic=mosaic,
        )

        fff = read_scanner_fff(path, load_ifd0_pixels=False)

        self.assertIsNone(fff.data)
        self.assertIsInstance(fff.mosaic_u16, np.memmap)
        self.assertEqual(fff.mosaic_u16.dtype, np.dtype(">u2"))
        self.assertFalse(fff.mosaic_u16.flags.writeable)
        self.assertEqual(Path(fff.mosaic_u16.filename).resolve(), path.resolve())
        self.assertIsInstance(fff.active_mosaic_u16, np.memmap)
        self.assertTrue(np.shares_memory(fff.mosaic_u16, fff.active_mosaic_u16))
        np.testing.assert_array_equal(fff.mosaic_u16, mosaic)
        np.testing.assert_array_equal(fff.active_mosaic_u16, mosaic[1:-1, 1:-2])

    def test_descriptor_rebuild_does_not_copy_the_mapped_b4c3_plane(self):
        """Descriptor tiles read the mapped byte order without a full-plane cast."""
        fff = read_scanner_fff(self.fff_path, load_ifd0_pixels=False)
        original_asarray = np.asarray
        mapped_coercions = []

        def record_asarray(value, *args, **kwargs):
            if value is fff.mosaic_u16:
                mapped_coercions.append(
                    kwargs.get("dtype", args[0] if args else None)
                )
            return original_asarray(value, *args, **kwargs)

        with mock.patch.object(scanner_render.np, "asarray", record_asarray):
            mapped = scanner_render.rebuild_native_descriptor(
                fff.mosaic_u16, (20, 12, 1, 2, 3, 4),
            )
        eager = scanner_render.rebuild_native_descriptor(
            self.expected["mosaic_u16"], (20, 12, 1, 2, 3, 4),
        )

        self.assertEqual(mapped_coercions, [None])
        np.testing.assert_array_equal(mapped, eager)

    def test_out_of_bounds_b4c3_allocation_remains_unavailable(self):
        """An invalid contiguous span is not exposed as a partial mapping."""
        path = Path(self.tmpdir) / "bad-b4c3-offset.fff"
        build_synthetic_fff(path, width=20, height=12)
        data = bytearray(path.read_bytes())
        ifd_offset = struct.unpack_from(">I", data, 4)[0]
        entry_count = struct.unpack_from(">H", data, ifd_offset)[0]
        for index in range(entry_count):
            entry_offset = ifd_offset + 2 + index * 12
            if struct.unpack_from(">H", data, entry_offset)[0] == T_B4C3:
                struct.pack_into(">I", data, entry_offset + 8, len(data) - 1)
                break
        else:
            self.fail("synthetic IFD has no B4C3 tag")
        path.write_bytes(data)

        fff = read_scanner_fff(path, load_ifd0_pixels=False)

        self.assertTrue(fff.has_b4c3_tag)
        self.assertIsNone(fff.mosaic_u16)
        self.assertIsNone(fff.active_mosaic_u16)

    def test_three_ifds(self):
        """File should have three IFDs."""
        fff = read_scanner_fff(self.fff_path)
        self.assertEqual(len(fff._ifds), 3)

    def test_preview_rgb8(self):
        """IFD 1 should be a reduced RGB8 preview."""
        fff = read_scanner_fff(self.fff_path)
        self.assertIsNotNone(fff.preview_rgb8)
        expected_shape = (self.expected["ph"], self.expected["pw"], 3)
        self.assertEqual(fff.preview_rgb8.shape, expected_shape)
        self.assertEqual(fff.preview_rgb8.dtype, np.uint8)

    def test_preview_rgb16(self):
        """IFD 2 should be a reduced RGB16 scanner-domain preview."""
        fff = read_scanner_fff(self.fff_path)
        self.assertIsNotNone(fff.preview_rgb16)
        expected_shape = (self.expected["ph"], self.expected["pw"], 3)
        self.assertEqual(fff.preview_rgb16.shape, expected_shape)

    def test_truncated_previews_raise_unsupported_fff(self):
        """Malformed optional preview strips should not leak numpy errors."""
        for ifd in (1, 2):
            with self.subTest(ifd=ifd):
                path = Path(self.tmpdir) / f"truncated-ifd{ifd}.fff"
                expected = build_synthetic_fff(path, width=20, height=12)
                end = expected[f"ifd{ifd}_strip_offset"] + expected[f"ifd{ifd}_strip_size"] - 1
                path.write_bytes(path.read_bytes()[:end])
                with self.assertRaisesRegex(UnsupportedFFF, f"IFD {ifd} strip"):
                    read_scanner_fff(path)

    def test_c519_settings_parsed(self):
        """C519 should yield the selected ImageSettings record."""
        fff = read_scanner_fff(self.fff_path)
        self.assertIsNotNone(fff.settings, "no settings parsed")
        self.assertEqual(fff.current_ix, 1)
        ic = fff.settings["ImageCorrection"]
        self.assertEqual(ic["FilmType"], 1)
        self.assertEqual(ic["FilmCurve"], 2)  # second record (CurrentIx=1)
        self.assertEqual(ic["Gamma"], 2.2)

    def test_c519_all_records(self):
        """Both settings records should be available."""
        fff = read_scanner_fff(self.fff_path)
        self.assertEqual(len(fff.all_settings), 2)
        self.assertEqual(fff.all_settings[0]["Name"], "Test Setting 1")
        self.assertEqual(fff.all_settings[1]["Name"], "Test Setting 2")

    def test_b4c7_acquisition(self):
        """B4C7 should yield ppi and software version."""
        fff = read_scanner_fff(self.fff_path)
        self.assertIsNotNone(fff.acquisition)
        self.assertEqual(fff.acquisition["payload_length"], 278)
        self.assertEqual(fff.acquisition["ppi"], 6300)
        self.assertEqual(fff.acquisition["software"], "English v. 4.8.9 (PC)")
        self.assertEqual(fff.acquisition["raw_width"], self.expected["width"])
        self.assertEqual(fff.acquisition["orientation"], 0)

    def test_c51a_thumbnail(self):
        """C51A should yield a processed thumbnail."""
        fff = read_scanner_fff(self.fff_path)
        self.assertIsNotNone(fff.thumbnail)
        self.assertEqual(self.thumbnail_dimensions(fff), (4, 3, 3))

    def thumbnail_dimensions(self, fff):
        return (fff.thumbnail["width"], fff.thumbnail["height"],
                fff.thumbnail["channels"])

    def test_film_settings_accessor(self):
        """get_film_settings should extract film parameters."""
        fff = read_scanner_fff(self.fff_path)
        fs = fff.get_film_settings()
        self.assertEqual(fs["FilmType"], 1)
        self.assertEqual(fs["FilmCurve"], 2)
        self.assertEqual(fs["Gamma"], 2.2)

    def test_icc_profile_names(self):
        """get_icc_profile_names should extract profile references."""
        fff = read_scanner_fff(self.fff_path)
        names = fff.get_icc_profile_names()
        self.assertEqual(names["InputProfile"], "Flextight X5 & 949")
        self.assertEqual(names["RGBProfile"], "sRGB Color Space Profile.icm")

    def test_acquisition_ppi(self):
        """get_acquisition_ppi should return the B4C7 ppi."""
        fff = read_scanner_fff(self.fff_path)
        self.assertEqual(fff.get_acquisition_ppi(), 6300)

    def test_summary(self):
        """summary() should return a dict with key properties."""
        fff = read_scanner_fff(self.fff_path)
        s = fff.summary()
        self.assertEqual(s["width"], 20)
        self.assertEqual(s["height"], 12)
        self.assertTrue(s["has_settings"])
        self.assertEqual(s["n_settings_records"], 2)
        self.assertEqual(s["current_ix"], 1)
        self.assertEqual(s["acquisition_ppi"], 6300)

    def test_reject_non_14bit(self):
        """Reader should reject data with non-zero low bits when validate=True."""
        bad_path = os.path.join(self.tmpdir, "bad.fff")
        expected = build_synthetic_fff(bad_path, width=4, height=2)
        data = bytearray(Path(bad_path).read_bytes())
        data[expected["ifd0_strip_offset"] + 1] |= 1
        Path(bad_path).write_bytes(data)
        with self.assertRaisesRegex(UnsupportedFFF, "non-zero low bits"):
            read_scanner_fff(bad_path)

    def test_reject_little_endian(self):
        """Reader should reject little-endian TIFF."""
        # Create a minimal little-endian TIFF
        bad_path = os.path.join(self.tmpdir, "le.fff")
        with open(bad_path, "wb") as f:
            f.write(b"II" + struct.pack("<H", 42) + struct.pack("<I", 8))
            f.write(struct.pack("<H", 0))  # empty IFD
        with self.assertRaises(UnsupportedFFF):
            read_scanner_fff(bad_path)

    def test_reject_compressed(self):
        """Reader should reject compressed IFD 0."""
        bad_path = os.path.join(self.tmpdir, "compressed.fff")
        # Minimal TIFF with compression=5 (LZW)
        with open(bad_path, "wb") as f:
            f.write(b"MM" + struct.pack(">H", 42) + struct.pack(">I", 8))
            # IFD with Compression=5
            f.write(struct.pack(">H", 1))  # 1 entry
            f.write(struct.pack(">HHI", 0x0103, 3, 1))  # Compression
            f.write(struct.pack(">H", 5) + b"\x00\x00")  # LZW
            f.write(struct.pack(">I", 0))  # next IFD
        with self.assertRaises(UnsupportedFFF):
            read_scanner_fff(bad_path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
