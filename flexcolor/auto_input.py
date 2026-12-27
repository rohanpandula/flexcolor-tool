"""Load one transmission negative for automatic analysis without a saved look."""

from __future__ import annotations

import mmap
from pathlib import Path
import struct

import numpy as np

from . import input_adapters as adapters
from . import scanner_fff as scanner
from .inversion import MAX_RGB14, LinearRGB
from .scanner_fff import UnsupportedFFF


def _check_direct_source(fff: scanner.ScannerFFF) -> None:
    if fff.has_b4c3_tag:
        raise UnsupportedFFF("B4C3 mosaic FFF cannot be used as direct RGB")
    scanner.validate_render_metadata(fff)
    acquisition = fff.acquisition or {}
    if (
        acquisition.get("payload_length") not in (49, 63)
        or not acquisition.get("fx_id", "").startswith("FX")
        or not acquisition.get("ppi")
    ):
        raise UnsupportedFFF("expected direct scanner FFF acquisition metadata (B4C7)")


def _check_negative(fff: scanner.ScannerFFF, monochrome: bool) -> None:
    # Check the selected record for a conflicting film or orientation declaration.
    # Cropping, endpoints, film curves and all other saved adjustments stay unused.
    if scanner.T_C519 not in fff._ifds[0]:
        return
    if not isinstance(fff.settings, dict):
        raise UnsupportedFFF("invalid scanner FFF settings selection (C519)")
    correction = fff.settings.get("ImageCorrection", {})
    description = fff.settings.get("ImageDescription", {})
    if not isinstance(correction, dict) or not isinstance(description, dict):
        raise UnsupportedFFF("invalid scanner FFF metadata (C519)")
    if "FilmType" in correction:
        film_type = correction["FilmType"]
        if type(film_type) is not int or film_type != (2 if monochrome else 1):
            if monochrome:
                raise UnsupportedFFF("expected a black-and-white negative FFF (FilmType 2)")
            message = "expected a color negative FFF (FilmType 1)"
            if film_type == 2:
                message += ". Use --monochrome for a black-and-white negative"
            raise UnsupportedFFF(message)
    if description.get("Rotation", 0) != 0 or description.get("Mirror", False) is not False:
        raise UnsupportedFFF("unsupported FFF rotation or mirror transform")


def _rgb_strip(fff: scanner.ScannerFFF, data: mmap.mmap, index: int):
    """Validate the same single-strip layout for the native and reduced rasters."""
    if index >= len(fff._ifds):
        raise UnsupportedFFF("FFF has no unprocessed IFD2 scanner preview")
    tags = fff._ifds[index]
    # The scanner reader already checks most IFD0 fields. Its general preview
    # reader permits missing tags, so enforce the complete contract on both.
    def numeric(tag, default=None):
        if tag not in tags:
            return default
        if tags[tag][:2] not in ((3, 1), (4, 1)):
            raise UnsupportedFFF(f"invalid IFD{index} scalar tag {tag:#x}")
        return scanner._get_numeric(tags, tag, fff.byteorder, data)

    width = numeric(scanner.T_IMAGEWIDTH, 0)
    height = numeric(scanner.T_IMAGELENGTH, 0)
    offset = numeric(scanner.T_STRIPOFFSETS, 0)
    size = width * height * 6
    if not (
        width > 0 and height > 0 and offset >= 8 and offset + size <= len(data)
        and numeric(scanner.T_STRIPBYTECOUNTS) == size
        and numeric(scanner.T_ROWSPERSTRIP) == height
        and numeric(scanner.T_COMPRESSION) == 1
        and numeric(scanner.T_PHOTOMETRIC) == 2
        and numeric(scanner.T_SAMPLESPERPIXEL) == 3
        and numeric(scanner.T_PLANARCONFIG, 1) == 1
        and numeric(scanner.T_ORIENTATION, 1) == 1
        and tags.get(scanner.T_BITSPERSAMPLE, ())[:2] == (3, 3)
        and scanner._get_numeric(tags, scanner.T_BITSPERSAMPLE, False, data) == [16] * 3
    ):
        raise UnsupportedFFF(f"expected an uncompressed chunky RGB16 strip in IFD{index}")
    # No implicit transfer, extra channels, tile layout, or sample reinterpretation.
    if (
        numeric(266, 1) != 1  # FillOrder
        or numeric(317, 1) != 1  # Predictor
        or tags.keys() & {322, 323, 324, 325, 338, 339}  # tiles, ExtraSamples, SampleFormat
        or tags.keys() & adapters._UNHANDLED_LINEAR_TIFF_TAGS.keys()
    ):
        raise UnsupportedFFF(f"unsupported IFD{index} sample layout or transform")
    overlaps_full = (
        offset < fff.ifd0_strip_offset + fff.ifd0_strip_byte_count
        and offset + size > fff.ifd0_strip_offset
    )
    if index == 2 and (width >= fff.width or height >= fff.height or overlaps_full):
        raise UnsupportedFFF("expected a separate reduced IFD2 scanner preview")
    return offset, (height, width, 3)


def _load_scanner(path: Path, analysis_preview: bool, monochrome: bool | None) -> np.ndarray:
    try:
        fff = scanner.read_scanner_fff(path, load_ifd0_pixels=False)
        _check_direct_source(fff)
        if monochrome is not None:
            _check_negative(fff, monochrome)
        with path.open("rb") as source, mmap.mmap(
            source.fileno(), 0, access=mmap.ACCESS_READ,
        ) as data:
            offset, shape = _rgb_strip(fff, data, 0)
            if analysis_preview:
                offset, shape = _rgb_strip(fff, data, 2)
            words = np.ndarray(shape, dtype=">u2", buffer=data, offset=offset)
            # Legacy monochrome samples can have residue 2. Averaged IFD2
            # samples retain both fractional bits, discarded on conversion.
            if not analysis_preview:
                low = int(np.bitwise_or.reduce(words, axis=None)) & 3
                if low and not (monochrome and low == 2):
                    raise UnsupportedFFF("unsupported low bits in 14-bit IFD0 samples")
            return np.right_shift(words, 2)
    except (struct.error, IndexError, TypeError, OverflowError) as error:
        raise UnsupportedFFF(f"malformed scanner FFF metadata: {error}") from error


def load_detector_preview(path: str | Path) -> np.ndarray:
    """Read only the reduced RGB16 scanner input without selecting a film type."""
    return _load_scanner(Path(path), analysis_preview=True, monochrome=None)


def load_auto_input(
    path: str | Path, *, input_space: str | None = None, analysis_preview: bool = False,
    monochrome: bool = False,
) -> tuple[np.ndarray, str]:
    """Return native uint16 RGB14 samples and the original signal-space label.

    Monochrome selects black-and-white FFF metadata and sample rules. All
    adapters retain three channels. The optional reduced scanner raster is for
    analysis only. Scaling linear or camera RGB to 14 bits does not calibrate
    it to a scanner.
    """
    if type(monochrome) is not bool or type(analysis_preview) is not bool:
        raise ValueError("expected Boolean negative mode and preview flags")
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".fff":
        if input_space is not None:
            raise ValueError("--input-space cannot relabel a scanner FFF")
        return _load_scanner(path, analysis_preview, monochrome), "scanner-fff"
    if analysis_preview:
        raise ValueError("--use-fff-preview requires a direct scanner FFF")

    source = load_linear_source(path, input_space=input_space)
    return np.rint(source.pixels * MAX_RGB14).astype(np.uint16), source.space


def load_linear_source(
    path: str | Path, *, input_space: str | None = None, preprocessing_revision: str | None = None,
) -> LinearRGB:
    """Keep full adapter precision and provenance until camera mapping is complete."""
    path = Path(path)
    suffix = path.suffix.lower()
    kind = adapters.dng_file_kind(path) if suffix == ".dng" else None
    if suffix in (".tif", ".tiff") or kind == "tiff":
        if input_space not in ("linear-rgb", "scanner-x5-rgb14"):
            raise ValueError("TIFF input requires --input-space linear-rgb or scanner-x5-rgb14")
        source = adapters.load_linear_tiff(
            path, space=input_space, upstream_preprocessing_revision=preprocessing_revision,
        )
    elif suffix in (".arw", ".dng"):
        if kind == "unsupported":
            raise ValueError("DNG has no CFA or LinearRaw image, only unsupported IFDs")
        if input_space is not None:
            raise ValueError("--input-space cannot relabel camera-native RAW input")
        if kind == "linear-raw":
            source = adapters.load_dng_linear_raw(
                path, upstream_preprocessing_revision=preprocessing_revision,
            )
        else:
            if preprocessing_revision is not None:
                raise ValueError("preprocessing revision applies only to linear TIFF or LinearRaw DNG")
            source = adapters.load_raw_linear(path)
    else:
        raise ValueError("expected a scanner FFF, linear TIFF, ARW or DNG negative")
    if not source.pixels.size:
        raise ValueError("empty negative")
    return source


def read_scanner_tone(path: str | Path) -> dict:
    """Get a selected correction from a direct scan without reading its pixels."""
    try:
        fff = scanner.read_scanner_fff(Path(path), load_ifd0_pixels=False)
        _check_direct_source(fff)
        correction = (fff.settings or {}).get("ImageCorrection")
        if not isinstance(correction, dict):
            raise UnsupportedFFF("missing scanner tone settings (C519)")
        return correction
    except (struct.error, IndexError, TypeError, OverflowError) as error:
        raise UnsupportedFFF(f"malformed scanner tone metadata: {error}") from error
