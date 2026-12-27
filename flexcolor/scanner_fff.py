"""Reader for Hasselblad Flextight scanner 3F/FFF files.

This module handles the **scanner subset** of the 3F format — the uncompressed
RGB16 TIFF variant produced by FlexColor 4.8.9.x for Flextight scanners
(Photo, Precision, 848, 949, X1, X5), as documented in the 3F file-format
reference.

Key differences from the camera ``.3fr`` path (handled by :mod:`threef`):

* **Uncompressed, not SGILog.** Scanner FFF files use ``Compression=1`` with
  chunky interleaved RGB16. The LogLuv codec is only used by camera raw files.
* **14-bit lookup indices.** Direct RGB uses ``component16 >> 2``. Most
  supported files have zero low bits. The observed legacy positives and
  black-and-white scans may also have a residue of two.
* **Three IFDs.** IFD 0 = full-res source raster, IFD 1 = processed RGB8
  preview, IFD 2 = reduced scanner-domain RGB16 preview.
* **Private tags.** ``0xC519`` carries the XML plist settings/history (the
  rendering recipe), ``0xB4C7`` carries acquisition context (version, ppi),
  ``0xC51A`` carries a processed RGB8 thumbnail, ``0xC621`` is DNG
  ColorMatrix1, and ``0xB4C5`` is the legacy binary settings fallback.

The C519 settings record contains the complete FlexColor rendering setup:
film type, film curve, gamma, mode, contrast/brightness, histogram shadow/
gray/highlight, gradation curves, color correction, unsharp mask, ICC profile
names, and the ``CurrentIx`` selector. This is exactly the set of parameters
the engine pipeline consumes.
"""
import plistlib
import mmap
import struct
from pathlib import Path

from .threef import find_tiff_offset

# TIFF tag IDs
T_NEWSUBFILETYPE = 0x00FE
T_IMAGEWIDTH = 0x0100
T_IMAGELENGTH = 0x0101
T_BITSPERSAMPLE = 0x0102
T_COMPRESSION = 0x0103
T_PHOTOMETRIC = 0x0106
T_STRIPOFFSETS = 0x0111
T_ORIENTATION = 0x0112
T_SAMPLESPERPIXEL = 0x0115
T_ROWSPERSTRIP = 0x0116
T_STRIPBYTECOUNTS = 0x0117
T_PLANARCONFIG = 0x011C

# Private FlexColor tags
T_B4C3 = 0xB4C3   # private full-resolution sample plane (big-endian uint16)
T_B4C5 = 0xB4C5   # legacy binary settings
T_B4C7 = 0xB4C7   # version + acquisition context
T_C519 = 0xC519   # XML plist settings/history
T_C51A = 0xC51A   # processed RGB8 thumbnail
T_C621 = 0xC621   # DNG ColorMatrix1


class UnsupportedFFF(ValueError):
    """Raised when a file does not match the confirmed scanner FFF subset."""


def validate_render_metadata(fff) -> None:
    """Reject ambiguous record selection or an extra TIFF transform."""
    # Missing CurrentIx has a captured record-zero default. A plist Boolean
    # must not become record 0 or 1 via Python's bool/int relationship.
    index = getattr(fff, "current_ix", None)
    if index is not None and (type(index) is not int or index < 0):
        raise UnsupportedFFF("unsupported exact scanner C519 history index")
    selection = getattr(fff, "settings", None)
    if selection is not None and not isinstance(selection, dict):
        raise UnsupportedFFF("unsupported exact scanner C519 settings record")
    directories = getattr(fff, "_ifds", None)
    entry = directories[0].get(T_ORIENTATION) if directories else None
    if entry is None:
        return
    kind, count, raw = entry
    order = "<" if fff.byteorder else ">"
    if (kind, count) != (3, 1) or raw[:2] != struct.pack(order + "H", 1):
        raise UnsupportedFFF("unsupported exact scanner TIFF Orientation")


def _read_tag_raw(data, tag_entry, order):
    """Read a raw byte value from a TIFF tag entry.

    Returns the tag's value bytes, handling inline (≤4 byte) and out-of-line
    storage. ``tag_entry`` is (tag, typ, count, value_bytes_or_offset).
    """
    _TAG_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}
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
    if len(payload) == 49:
        fx = payload[38:].split(b"\x00")[0]
        try:
            info["fx_id"] = fx.decode("latin1")
        except Exception:
            info["fx_id"] = fx.hex()
    elif len(payload) >= 60:
        fx = payload[50:].split(b"\x00")[0]
        try:
            info["fx_id"] = fx.decode("latin1")
        except Exception:
            info["fx_id"] = fx.hex()
    if len(payload) >= 98:
        fields = struct.unpack_from(">6I", payload, 74)
        for key, value in zip(
            ("raw_width", "raw_height", "left", "top", "right", "bottom"),
            fields,
        ):
            info[key] = value
    if len(payload) >= 162:
        info["gains"] = struct.unpack_from(">3f", payload, 150)
    if len(payload) >= 278:
        info["orientation"] = struct.unpack_from(">H", payload, 276)[0]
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
        pixels_u16: (H, W, 3) uint16 array of stored TIFF words (0..65532),
            or None when RGB rasters were not requested
        pixels_u14: (H, W, 3) uint16 array of native 14-bit codes (0..16383),
            or None when RGB rasters were not requested
        active_pixels_u14: pixels_u14 cropped by B4C7 left/top/right/bottom
        settings: parsed C519 plist (selected ImageSettings record)
        all_settings: list of all ImageSettings records
        current_ix: selected settings index
        acquisition: parsed B4C7 record
        thumbnail: parsed C51A record (or None)
        preview_rgb8: (H, W, 3) uint8 processed preview (IFD 1, or None)
        preview_rgb16: (H, W, 3) uint16 scanner preview (IFD 2, or None)
        mosaic_u16: read-only, big-endian (H, W) uint16 B4C3 view. Genuine
            out-of-line payloads are memory-mapped directly from ``path``.
    """

    def __init__(self, path, validate_14bit=True, load_ifd0_pixels=True):
        self.path = Path(path)
        self._validate_14bit = validate_14bit
        self._load_ifd0_pixels = load_ifd0_pixels
        try:
            with self.path.open("rb") as source:
                self._file_size = self.path.stat().st_size
                if not self._file_size:
                    raise UnsupportedFFF("empty file")
                mapped = mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ)
                try:
                    self.data = mapped
                    self._parse()
                finally:
                    self.data = None
                    mapped.close()
        except OSError as error:
            raise UnsupportedFFF(f"cannot read FFF: {error}") from error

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
        self.preview_rgb8 = None
        self.preview_rgb16 = None
        if self._load_ifd0_pixels:
            if len(ifds) >= 2:
                self._parse_preview_rgb8(ifds[1], order)
            if len(ifds) >= 3:
                self._parse_preview_rgb16(ifds[2], order)

        # Parse private tags from IFD 0
        self._parse_private_tags(ifds[0], order)
        if not self._load_ifd0_pixels:
            self.data = None

    def _parse_ifd0(self, tags, order):
        data = self.data
        width = _get_numeric(tags, T_IMAGEWIDTH, order, data)
        height = _get_numeric(tags, T_IMAGELENGTH, order, data)
        compression = _get_numeric(tags, T_COMPRESSION, order, data)
        photometric = _get_numeric(tags, T_PHOTOMETRIC, order, data)
        samples = _get_numeric(tags, T_SAMPLESPERPIXEL, order, data)
        bits = _get_numeric(tags, T_BITSPERSAMPLE, order, data)
        rows_per_strip = _get_numeric(tags, T_ROWSPERSTRIP, order, data)
        planar = _get_numeric(tags, T_PLANARCONFIG, order, data)
        strips = _get_strip_info(tags, order, data)

        if compression is not None and compression != 1:
            raise UnsupportedFFF("IFD 0 compression %d (expected 1/uncompressed)" % compression)
        if photometric is not None and photometric != 2:
            raise UnsupportedFFF("IFD 0 photometric %d (expected 2/RGB)" % photometric)
        if samples is not None and samples != 3:
            raise UnsupportedFFF("IFD 0 samples %d (expected 3)" % samples)
        if planar is not None and planar != 1:
            raise UnsupportedFFF("IFD 0 planar configuration %d (expected chunky)" % planar)
        bits_per_sample = tuple(bits) if isinstance(bits, list) else (bits,) * 3
        if bits is not None:
            if bits_per_sample != (16, 16, 16):
                raise UnsupportedFFF(
                    "IFD 0 bits %r (expected 16/16/16)" % (bits_per_sample,)
                )

        self.width = int(width) if width else 0
        self.height = int(height) if height else 0
        self.compression = compression
        self.photometric = photometric
        self.ifd0_bits_per_sample = bits_per_sample
        self.ifd0_samples_per_pixel = samples
        self.ifd0_rows_per_strip = rows_per_strip
        self.ifd0_planar_config = planar

        if not strips:
            raise UnsupportedFFF("IFD 0 has no strip data")
        if len(strips) != 1:
            raise UnsupportedFFF("IFD 0 has %d strips (expected 1)" % len(strips))

        strip_off, strip_count = strips[0]
        self.ifd0_strip_offset = int(strip_off)
        self.ifd0_strip_byte_count = int(strip_count)
        expected_bytes = self.width * self.height * 6  # 3 channels × 2 bytes
        if strip_count != expected_bytes:
            raise UnsupportedFFF("IFD 0 strip byte count %d != expected %d"
                                 % (strip_count, expected_bytes))
        if strip_off + strip_count > len(data):
            raise UnsupportedFFF("IFD 0 strip extends past end of file")

        self.pixels_u16 = None
        self.pixels_u16_native = None
        self.pixels_u14 = None
        if not self._load_ifd0_pixels:
            return

        import numpy as np
        stored = np.frombuffer(
            data, dtype=">u2", count=strip_count // 2, offset=strip_off,
        )
        count_bad = 0
        if (self._validate_14bit and stored.size
                and int(np.bitwise_or.reduce(stored)) & 0x0003):
            count_bad = int(np.count_nonzero(stored & 0x0003))
        if count_bad:
            del stored
            raise UnsupportedFFF(
                "IFD 0: %d pixels have non-zero low bits (not 14-bit left-aligned)"
                % count_bad)

        # Read the raster: big-endian uint16, chunky RGB
        self.pixels_u16 = stored.reshape(
            self.height, self.width, 3).astype(np.uint16)
        # Also keep a native-endian copy for numpy operations
        self.pixels_u16_native = self.pixels_u16.astype("<u2")

        # Native 14-bit codes
        self.pixels_u14 = (self.pixels_u16_native >> 2).astype(np.uint16)
        del stored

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
        expected = int(height) * int(width) * 3
        if len(strips) != 1 or strip_count != expected or strip_off + strip_count > len(data):
            raise UnsupportedFFF("IFD 1 strip does not match its RGB8 dimensions")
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
        expected = int(height) * int(width) * 6
        if len(strips) != 1 or strip_count != expected or strip_off + strip_count > len(data):
            raise UnsupportedFFF("IFD 2 strip does not match its RGB16 dimensions")
        chunk = data[strip_off:strip_off + strip_count]
        import numpy as np
        self.preview_rgb16 = np.frombuffer(chunk, dtype=">u2").reshape(
            int(height), int(width), 3).astype(np.uint16)

    def _parse_private_tags(self, tags, order):
        data = self.data
        self.has_b4c3_tag = T_B4C3 in tags
        self.color_matrix1_bytes = None
        if tags.get(T_C621, ())[:2] == (10, 9):
            self.color_matrix1_bytes = _read_tag_raw(data, (T_C621,) + tags[T_C621], order)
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

        geometry = self.acquisition or {}
        raw_width = int(geometry.get("raw_width", self.width))
        raw_height = int(geometry.get("raw_height", self.height))
        left = int(geometry.get("left", 0))
        right = int(geometry.get("right", 0))
        top = int(geometry.get("top", 0))
        bottom = int(geometry.get("bottom", 0))
        self.active_pixels_u14 = None
        if (self.pixels_u14 is not None
                and (raw_width, raw_height) == (self.width, self.height)
                and left + right < raw_width and top + bottom < raw_height):
            self.active_pixels_u14 = self.pixels_u14[
                top:raw_height - bottom, left:raw_width - right]

        # B4C3 — private full-resolution sample plane. Unlike scanner RGB words, these
        # are native 16-bit samples and must not be shifted down by two bits.
        self.mosaic_u16 = None
        self.active_mosaic_u16 = None
        if T_B4C3 in tags:
            typ, count, raw = tags[T_B4C3]
            if typ == 3 and count == raw_width * raw_height:
                import numpy as np
                mosaic_size = count * 2
                if mosaic_size <= 4:
                    mosaic_bytes = raw[:mosaic_size]
                    self.mosaic_u16 = np.frombuffer(
                        mosaic_bytes, dtype=">u2",
                    ).reshape(raw_height, raw_width)
                else:
                    mosaic_offset = struct.unpack_from(">I", raw)[0]
                    if mosaic_offset + mosaic_size <= len(data):
                        self.mosaic_u16 = np.memmap(
                            self.path,
                            mode="r",
                            dtype=">u2",
                            offset=mosaic_offset,
                            shape=(raw_height, raw_width),
                        )
                if (self.mosaic_u16 is not None
                        and left + right < raw_width
                        and top + bottom < raw_height):
                    self.active_mosaic_u16 = self.mosaic_u16[
                        top:raw_height - bottom, left:raw_width - right]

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
            "pixel_range": "14-bit left-aligned (0..16383)",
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
            "has_mosaic": self.mosaic_u16 is not None,
            "has_b4c3_tag": self.has_b4c3_tag,
            "active_mosaic_size": (
                (self.active_mosaic_u16.shape[1], self.active_mosaic_u16.shape[0])
                if self.active_mosaic_u16 is not None else None
            ),
        }

    def mapped_ifd0_u16(self):
        """Return a read-only, big-endian view of the single IFD0 RGB strip."""
        import numpy as np

        return np.memmap(
            self.path,
            mode="r",
            dtype=">u2",
            offset=self.ifd0_strip_offset,
            shape=(self.height, self.width, 3),
        )


def read_scanner_fff(path, validate_14bit=True, load_ifd0_pixels=True):
    """Convenience function: parse a scanner FFF file.

    Disabling ``load_ifd0_pixels`` keeps B4C3/private metadata only and releases
    the unused IFD RGB rasters and backing file bytes after parsing.

    Returns a :class:`ScannerFFF` instance.
    """
    return ScannerFFF(
        path,
        validate_14bit=validate_14bit,
        load_ifd0_pixels=load_ifd0_pixels,
    )
