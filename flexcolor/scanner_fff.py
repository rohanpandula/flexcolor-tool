"""Reader for Hasselblad Flextight scanner 3F/FFF files.

This module handles the **scanner subset** of the 3F format — the uncompressed
RGB16 TIFF variant produced by FlexColor 4.8.9.x for Flextight scanners
(Photo, Precision, 848, 949, X1, X5), as documented in the 3F file-format
reference.

Key differences from the camera ``.3fr`` path (handled by :mod:`threef`):

* **Uncompressed, not SGILog.** Scanner FFF files use ``Compression=1`` with
  chunky interleaved RGB16. The LogLuv codec is only used by camera raw files.
* **14-bit left-aligned.** Each 16-bit component is ``code14 << 2``; the bottom
  two bits are always zero. The effective range is 0–16383.
* **Three IFDs.** IFD 0 = full-res source raster, IFD 1 = processed RGB8
  preview, IFD 2 = reduced scanner-domain RGB16 preview.
* **Private tags.** ``0xC519`` carries the XML plist settings/history (the
  rendering recipe), ``0xB4C7`` carries acquisition context (version, ppi),
  ``0xC51A`` carries a processed RGB8 thumbnail, and ``0xB4C5`` is the legacy
  binary settings fallback.

The C519 settings record contains the complete FlexColor rendering setup:
film type, film curve, gamma, mode, contrast/brightness, histogram shadow/
gray/highlight, gradation curves, color correction, unsharp mask, ICC profile
names, and the ``CurrentIx`` selector. This is exactly the set of parameters
the engine pipeline consumes.
"""
import plistlib
import struct
from pathlib import Path

from .threef import find_tiff_offset, read_ifd

# TIFF tag IDs
T_NEWSUBFILETYPE = 0x00FE
T_IMAGEWIDTH = 0x0100
T_IMAGELENGTH = 0x0101
T_BITSPERSAMPLE = 0x0102
T_COMPRESSION = 0x0103
T_PHOTOMETRIC = 0x0106
T_STRIPOFFSETS = 0x0111
T_SAMPLESPERPIXEL = 0x0115
T_ROWSPERSTRIP = 0x0116
T_STRIPBYTECOUNTS = 0x0117
T_PLANARCONFIG = 0x011C

# Private FlexColor tags
T_B4C5 = 0xB4C5   # legacy binary settings
T_B4C7 = 0xB4C7   # version + acquisition context
T_C519 = 0xC519   # XML plist settings/history
T_C51A = 0xC51A   # processed RGB8 thumbnail


class UnsupportedFFF(ValueError):
    """Raised when a file does not match the confirmed scanner FFF subset."""


def _read_tag_raw(data, tag_entry, order):
    """Read a raw byte value from a TIFF tag entry.

    Returns the tag's value bytes, handling inline (≤4 byte) and out-of-line
    storage. ``tag_entry`` is (tag, typ, count, value_bytes_or_offset).
    """
    _TAG_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 11: 4, 12: 8}
    typ, count, raw = tag_entry[1], tag_entry[2], tag_entry[3]
    size = _TAG_SIZE.get(typ, 1) * count
    if size <= 4:
        return raw[:size]
    fmt = "<" if order else ">"
    voff = struct.unpack_from(fmt + "I", raw[:4].ljust(4, b"\x00"))[0]
    return data[voff:voff + size]


def _read_ifd_all_tags(data, off, order):
    """Read an IFD and return a dict of tag_id → (typ, count, raw_bytes).

    Unlike threef.read_ifd which decodes values, this preserves raw bytes for
    private tag parsing.
    """
    fmt = "<" if order else ">"
    count = struct.unpack_from(fmt + "H", data, off)[0]
    tags = {}
    p = off + 2
    for _ in range(count):
        tag, typ, cnt, raw = struct.unpack_from(fmt + "HHI4s", data, p)
        tags[tag] = (typ, cnt, raw)
        p += 12
    next_ifd = struct.unpack_from(fmt + "I", data, p)[0]
    return tags, next_ifd


def _scalar(val):
    """Extract a scalar from a possibly-list tag value."""
    if isinstance(val, list):
        return val[0] if val else 0
    return val


def _get_numeric(tags, tag_id, order, data):
    """Read a numeric TIFF tag (SHORT or LONG) from raw tag entries."""
    if tag_id not in tags:
        return None
    typ, cnt, raw = tags[tag_id]
    fmt = "<" if order else ">"
    if typ == 3:  # SHORT
        if cnt == 1:
            return struct.unpack_from(fmt + "H", raw[:2].ljust(2, b"\x00"))[0]
        return list(struct.unpack_from(fmt + "%dH" % cnt, _read_tag_raw(data, (tag_id, typ, cnt, raw), order)))
    if typ == 4:  # LONG
        if cnt == 1:
            return struct.unpack_from(fmt + "I", raw[:4].ljust(4, b"\x00"))[0]
        return list(struct.unpack_from(fmt + "%dI" % cnt, _read_tag_raw(data, (tag_id, typ, cnt, raw), order)))
    return None


def _get_strip_info(tags, order, data):
    """Extract (offsets, byte_counts) from StripOffsets/StripByteCounts."""
    offs = _get_numeric(tags, T_STRIPOFFSETS, order, data)
    counts = _get_numeric(tags, T_STRIPBYTECOUNTS, order, data)
    if offs is None:
        return []
    offs = offs if isinstance(offs, list) else [offs]
    counts = counts if isinstance(counts, list) else [counts] if counts else [0] * len(offs)
    return list(zip(offs, counts))


def parse_c519(tag_bytes):
    """Parse the C519 (HasselbladXML) private tag.

    Layout::

        uint32_be  xml_length
        uint8      xml_plist[xml_length]
        uint8      padding[...]

    Returns the parsed plist dict with keys ``ImageSettings`` (list of
    settings records) and ``CurrentIx`` (selected record index).
    """
    if len(tag_bytes) < 4:
        raise ValueError("C519: record too short (%d bytes)" % len(tag_bytes))
    xml_length = struct.unpack(">I", tag_bytes[:4])[0]
    if xml_length > len(tag_bytes) - 4:
        raise ValueError("C519: declared length %d exceeds allocation %d"
                         % (xml_length, len(tag_bytes) - 4))
    xml_bytes = tag_bytes[4:4 + xml_length]
    return plistlib.loads(xml_bytes)


def parse_b4c7(tag_bytes):
    """Parse the B4C7 (version/acquisition context) private tag.

    Layout::

        uint32_be  payload_length
        uint8      payload[payload_length]

    Returns a dict with confirmed fields. Unknown fields are omitted.
    """
    if len(tag_bytes) < 4:
        raise ValueError("B4C7: record too short")
    payload_length = struct.unpack(">I", tag_bytes[:4])[0]
    if payload_length > len(tag_bytes) - 4:
        raise ValueError("B4C7: declared length exceeds allocation")
    payload = tag_bytes[4:4 + payload_length]
    info = {"payload_length": payload_length, "raw": payload}
    if len(payload) >= 25:
        info["ppi"] = struct.unpack_from(">H", payload, 23)[0]
    if len(payload) >= 27:
        info["frame_holder"] = struct.unpack_from(">H", payload, 25)[0]
    if len(payload) >= 49:
        # Software string at offset 28, NUL-terminated
        sw = payload[28:].split(b"\x00")[0]
        try:
            info["software"] = sw.decode("latin1")
        except Exception:
            info["software"] = sw.hex()
    if len(payload) >= 60:
        fx = payload[50:].split(b"\x00")[0]
        try:
            info["fx_id"] = fx.decode("latin1")
        except Exception:
            info["fx_id"] = fx.hex()
    return info


def parse_c51a(tag_bytes):
    """Parse the C51A (processed RGB8 thumbnail) private tag.

    Layout::

        uint16_be  channels
        uint16_be  width
        uint16_be  height
        uint8      rgb[height][width][channels]

    Returns a dict with channels, width, height, and raw pixel bytes.
    """
    if len(tag_bytes) < 6:
        raise ValueError("C51A: header too short")
    channels, width, height = struct.unpack_from(">HHH", tag_bytes, 0)
    expected = 6 + channels * width * height
    if len(tag_bytes) < expected:
        raise ValueError("C51A: payload %d < expected %d"
                         % (len(tag_bytes), expected))
    return {
        "channels": channels,
        "width": width,
        "height": height,
        "pixels": tag_bytes[6:expected],
    }


class ScannerFFF:
    """A parsed Flextight scanner 3F/FFF file.

    Attributes:
        path: source file path
        width, height: full-resolution raster dimensions (IFD 0)
        pixels_u16: (H, W, 3) uint16 array of stored TIFF words (0..65532)
        pixels_u14: (H, W, 3) uint16 array of native 14-bit codes (0..16383)
        settings: parsed C519 plist (selected ImageSettings record)
        all_settings: list of all ImageSettings records
        current_ix: selected settings index
        acquisition: parsed B4C7 record
        thumbnail: parsed C51A record (or None)
        preview_rgb8: (H, W, 3) uint8 processed preview (IFD 1, or None)
        preview_rgb16: (H, W, 3) uint16 scanner preview (IFD 2, or None)
    """

    def __init__(self, path, validate_14bit=True):
        self.path = Path(path)
        self.data = self.path.read_bytes()
        self._validate_14bit = validate_14bit
        self._parse()

    def _parse(self):
        data = self.data
        off, order = find_tiff_offset(data)
        if order:
            raise UnsupportedFFF("expected big-endian (MM) TIFF, got little-endian (II)")
        self.byteorder = order
        fmt = ">"

        first_ifd_off = struct.unpack_from(fmt + "I", data, off + 4)[0]
        if first_ifd_off >= len(data):
            raise UnsupportedFFF("first IFD offset out of bounds")

        # Traverse IFD chain
        ifds = []
        ifd_off = first_ifd_off
        for _ in range(16):  # safety limit
            if ifd_off == 0 or ifd_off >= len(data):
                break
            tags, next_off = _read_ifd_all_tags(data, ifd_off, order)
            ifds.append(tags)
            ifd_off = next_off

        if len(ifds) < 1:
            raise UnsupportedFFF("no IFDs found")

        self._ifds = ifds
        self._parse_ifd0(ifds[0], order)
        if len(ifds) >= 2:
            self._parse_preview_rgb8(ifds[1], order)
        else:
            self.preview_rgb8 = None
        if len(ifds) >= 3:
            self._parse_preview_rgb16(ifds[2], order)
        else:
            self.preview_rgb16 = None

        # Parse private tags from IFD 0
        self._parse_private_tags(ifds[0], order)

    def _parse_ifd0(self, tags, order):
        data = self.data
        width = _get_numeric(tags, T_IMAGEWIDTH, order, data)
        height = _get_numeric(tags, T_IMAGELENGTH, order, data)
        compression = _get_numeric(tags, T_COMPRESSION, order, data)
        photometric = _get_numeric(tags, T_PHOTOMETRIC, order, data)
        samples = _get_numeric(tags, T_SAMPLESPERPIXEL, order, data)
        bits = _get_numeric(tags, T_BITSPERSAMPLE, order, data)
        strips = _get_strip_info(tags, order, data)

        if compression is not None and compression != 1:
            raise UnsupportedFFF("IFD 0 compression %d (expected 1/uncompressed)" % compression)
        if photometric is not None and photometric != 2:
            raise UnsupportedFFF("IFD 0 photometric %d (expected 2/RGB)" % photometric)
        if samples is not None and samples != 3:
            raise UnsupportedFFF("IFD 0 samples %d (expected 3)" % samples)
        if bits is not None:
            bits = bits if isinstance(bits, int) else (bits[0] if bits else 16)
            if bits != 16:
                raise UnsupportedFFF("IFD 0 bits %d (expected 16)" % bits)

        self.width = int(width) if width else 0
        self.height = int(height) if height else 0
        self.compression = compression
        self.photometric = photometric

        if not strips:
            raise UnsupportedFFF("IFD 0 has no strip data")
        if len(strips) != 1:
            raise UnsupportedFFF("IFD 0 has %d strips (expected 1)" % len(strips))

        strip_off, strip_count = strips[0]
        expected_bytes = self.width * self.height * 6  # 3 channels × 2 bytes
        if strip_count != expected_bytes:
            raise UnsupportedFFF("IFD 0 strip byte count %d != expected %d"
                                 % (strip_count, expected_bytes))
        if strip_off + strip_count > len(data):
            raise UnsupportedFFF("IFD 0 strip extends past end of file")

        # Read the raster: big-endian uint16, chunky RGB
        import numpy as np
        chunk = data[strip_off:strip_off + strip_count]
        self.pixels_u16 = np.frombuffer(chunk, dtype=">u2").reshape(
            self.height, self.width, 3).astype(np.uint16)
        # Also keep a native-endian copy for numpy operations
        self.pixels_u16_native = self.pixels_u16.astype("<u2")

        # Validate 14-bit alignment
        if self._validate_14bit:
            import numpy as np
            low_bits = self.pixels_u16_native & 0x0003
            if np.any(low_bits):
                count_bad = int(np.count_nonzero(low_bits))
                raise UnsupportedFFF(
                    "IFD 0: %d pixels have non-zero low bits (not 14-bit left-aligned)"
                    % count_bad)

        # Native 14-bit codes
        self.pixels_u14 = (self.pixels_u16_native >> 2).astype(np.uint16)

    def _parse_preview_rgb8(self, tags, order):
        """Parse IFD 1 — processed RGB8 preview."""
        data = self.data
        width = _get_numeric(tags, T_IMAGEWIDTH, order, data)
        height = _get_numeric(tags, T_IMAGELENGTH, order, data)
        bits = _get_numeric(tags, T_BITSPERSAMPLE, order, data)
        compression = _get_numeric(tags, T_COMPRESSION, order, data)
        strips = _get_strip_info(tags, order, data)

        if not width or not height or not strips:
            self.preview_rgb8 = None
            return
        bits_val = bits if isinstance(bits, int) else (bits[0] if bits else 8)
        if bits_val != 8 or (compression is not None and compression != 1):
            self.preview_rgb8 = None
            return
        strip_off, strip_count = strips[0]
        chunk = data[strip_off:strip_off + strip_count]
        import numpy as np
        self.preview_rgb8 = np.frombuffer(chunk, dtype=np.uint8).reshape(
            int(height), int(width), 3)

    def _parse_preview_rgb16(self, tags, order):
        """Parse IFD 2 — reduced scanner-domain RGB16 preview."""
        data = self.data
        width = _get_numeric(tags, T_IMAGEWIDTH, order, data)
        height = _get_numeric(tags, T_IMAGELENGTH, order, data)
        bits = _get_numeric(tags, T_BITSPERSAMPLE, order, data)
        compression = _get_numeric(tags, T_COMPRESSION, order, data)
        strips = _get_strip_info(tags, order, data)

        if not width or not height or not strips:
            self.preview_rgb16 = None
            return
        bits_val = bits if isinstance(bits, int) else (bits[0] if bits else 16)
        if bits_val != 16 or (compression is not None and compression != 1):
            self.preview_rgb16 = None
            return
        strip_off, strip_count = strips[0]
        chunk = data[strip_off:strip_off + strip_count]
        import numpy as np
        self.preview_rgb16 = np.frombuffer(chunk, dtype=">u2").reshape(
            int(height), int(width), 3).astype(np.uint16)

    def _parse_private_tags(self, tags, order):
        data = self.data
        # C519 — XML settings/history
        self.settings = None
        self.all_settings = None
        self.current_ix = None
        if T_C519 in tags:
            c519_bytes = _read_tag_raw(data, (T_C519,) + tags[T_C519], order)
            try:
                plist = parse_c519(c519_bytes)
                self.settings_plist = plist
                self.all_settings = plist.get("ImageSettings", [])
                self.current_ix = plist.get("CurrentIx", 0)
                if isinstance(self.current_ix, int) and 0 <= self.current_ix < len(self.all_settings):
                    self.settings = self.all_settings[self.current_ix]
            except Exception:
                self.settings_plist = None

        # B4C7 — version/acquisition context
        self.acquisition = None
        if T_B4C7 in tags:
            b4c7_bytes = _read_tag_raw(data, (T_B4C7,) + tags[T_B4C7], order)
            try:
                self.acquisition = parse_b4c7(b4c7_bytes)
            except Exception:
                pass

        # C51A — processed thumbnail
        self.thumbnail = None
        if T_C51A in tags:
            c51a_bytes = _read_tag_raw(data, (T_C51A,) + tags[T_C51A], order)
            try:
                self.thumbnail = parse_c51a(c51a_bytes)
            except Exception:
                pass

        # B4C5 — legacy settings (opaque)
        self.legacy_settings = None
        if T_B4C5 in tags:
            self.legacy_settings = _read_tag_raw(data, (T_B4C5,) + tags[T_B4C5], order)

    # -- convenience accessors --------------------------------------------

    def get_film_settings(self):
        """Extract film-related settings from the selected C519 record.

        Returns a dict with keys like FilmType, FilmCurve, Gamma, Mode,
        or None if no settings were parsed.
        """
        if not self.settings:
            return None
        ic = self.settings.get("ImageCorrection", {})
        result = {}
        for key in ("FilmType", "FilmCurve", "Gamma", "Mode"):
            if key in ic:
                result[key] = ic[key]
        return result

    def get_icc_profile_names(self):
        """Extract ICC profile names from the selected C519 record.

        Returns a dict with input/rgb/cmyk/gray profile names.
        """
        if not self.settings:
            return None
        ic = self.settings.get("ImageCorrection", {})
        result = {}
        for key in ("InputProfile", "RGBProfile", "CMYKProfile", "GrayProfile"):
            if key in ic:
                result[key] = ic[key]
        return result

    def get_histogram_points(self):
        """Extract histogram shadow/gray/highlight points.

        Returns a dict with shadow, gray, highlight arrays (4 values each).
        """
        if not self.settings:
            return None
        ic = self.settings.get("ImageCorrection", {})
        result = {}
        for key in ("HistogramShadow", "HistogramGray", "HistogramHighlight"):
            if key in ic:
                result[key] = ic[key]
        return result

    def get_unsharp_mask(self):
        """Extract unsharp mask settings."""
        if not self.settings:
            return None
        ic = self.settings.get("ImageCorrection", {})
        result = {}
        for key in ("USM", "USMAmount", "USMRadius", "USMDarkLimit",
                     "USMNoiseLimit", "USMChannelFactors"):
            if key in ic:
                result[key] = ic[key]
        return result

    def get_acquisition_ppi(self):
        """Return the scanner acquisition resolution in ppi (from B4C7)."""
        if self.acquisition and "ppi" in self.acquisition:
            return self.acquisition["ppi"]
        return None

    def summary(self):
        """Return a summary dict of the file's key properties."""
        return {
            "path": str(self.path),
            "width": self.width,
            "height": self.height,
            "pixel_range": "14-bit left-aligned (0..16383)" if self.pixels_u14 is not None else "unknown",
            "n_ifds": len(self._ifds),
            "has_settings": self.settings is not None,
            "n_settings_records": len(self.all_settings) if self.all_settings else 0,
            "current_ix": self.current_ix,
            "acquisition_ppi": self.get_acquisition_ppi(),
            "software": self.acquisition.get("software") if self.acquisition else None,
            "film_settings": self.get_film_settings(),
            "icc_profiles": self.get_icc_profile_names(),
            "has_thumbnail": self.thumbnail is not None,
            "has_legacy_settings": self.legacy_settings is not None,
        }


def read_scanner_fff(path, validate_14bit=True):
    """Convenience function: parse a scanner FFF file.

    Returns a :class:`ScannerFFF` instance.
    """
    return ScannerFFF(path, validate_14bit=validate_14bit)