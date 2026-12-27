"""Input adapters that emit explicit linear-RGB signal-space contracts."""

from __future__ import annotations

from contextlib import contextmanager
import itertools
import math
from pathlib import Path
import re
from typing import Sequence

import numpy as np

from .inversion import LINEAR_TIFF_PREPROCESSING_REVISION, LinearRGB


_AXES = ("r", "g", "b")
_AXIS_ORDERS = frozenset("".join(order) for order in itertools.permutations(_AXES))
_RAW_LINEAR_PREPROCESSING_VERSION = 1
_RGB_LIGHT_PREPROCESSING_VERSION = 2
_DNG_LINEAR_RAW_PREPROCESSING_VERSION = 1
_DNG_LINEAR_RAW = 34892
_DNG_CFA = 32803
_SUPPORTED_DNG_VERSION = (1, 7, 1, 0)
_MIN_LINEAR_RAW_DNG_VERSION = (1, 0, 0, 0)
_MIN_FLOAT_DNG_VERSION = (1, 4, 0, 0)
_LINEAR_TIFF_UPSTREAM_REVISION = re.compile(
    r"[A-Za-z0-9](?:[A-Za-z0-9._+-]{0,126}[A-Za-z0-9])?"
)
_UNHANDLED_LINEAR_TIFF_TAGS = {
    301: "TransferFunction",
    318: "WhitePoint",
    319: "PrimaryChromaticities",
    340: "SMinSampleValue",
    341: "SMaxSampleValue",
    342: "TransferRange",
    532: "ReferenceBlackWhite",
    34675: "InterColorProfile",
    40961: "ColorSpace",
    42240: "Gamma",
    50712: "LinearizationTable",
    50713: "BlackLevelRepeatDim",
    50714: "BlackLevel",
    50715: "BlackLevelDeltaH",
    50716: "BlackLevelDeltaV",
    50717: "WhiteLevel",
    50721: "ColorMatrix1",
    50722: "ColorMatrix2",
    50723: "CameraCalibration1",
    50724: "CameraCalibration2",
    50725: "ReductionMatrix1",
    50726: "ReductionMatrix2",
    50727: "AnalogBalance",
    50728: "AsShotNeutral",
    50729: "AsShotWhiteXY",
    50940: "ProfileToneCurve",
    50964: "ForwardMatrix1",
    50965: "ForwardMatrix2",
    51008: "OpcodeList1",
    51009: "OpcodeList2",
    51022: "OpcodeList3",
}
_UNHANDLED_DNG_RAW_MAPPING_TAGS = {
    50712: "LinearizationTable",
    50715: "BlackLevelDeltaH",
    50716: "BlackLevelDeltaV",
    50830: "MaskedAreas",
    51008: "OpcodeList1",
    51009: "OpcodeList2",
    51022: "OpcodeList3",
}
_CONFLICTING_DNG_RAW_COLOR_TAGS = {
    301: "TransferFunction",
    318: "WhitePoint",
    319: "PrimaryChromaticities",
    340: "SMinSampleValue",
    341: "SMaxSampleValue",
    342: "TransferRange",
    532: "ReferenceBlackWhite",
    34675: "InterColorProfile",
    40961: "ColorSpace",
    42240: "Gamma",
}


@contextmanager
def _decoded_raw(rawpy_module, path):
    """Open a RAW and translate decoder failures into the adapter contract."""
    try:
        with rawpy_module.imread(str(path)) as raw:
            yield raw
    except (
        rawpy_module.LibRawError, rawpy_module.NotSupportedError, OSError,
    ) as error:
        raise ValueError(
            f"cannot decode RAW {Path(path)}: {type(error).__name__}: {error}"
        ) from error


def _tag_text(tags, code):
    tag = tags.get(code)
    if tag is None:
        return None
    value = tag.value
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="strict")
    value = " ".join(str(value).split())
    return value or None


def _walk_tiff_pages(pages, prefix=()):
    """Yield TIFF pages and SubIFDs with stable tree paths."""
    for index, page in enumerate(pages):
        location = prefix + (index,)
        yield location, page
        if page.pages is not None:
            yield from _walk_tiff_pages(page.pages, location)


def dng_file_kind(path: str | Path) -> str:
    """Classify a .dng container without treating an RGB preview as RAW.

    ``tiff`` means that IFD0 has no DNGVersion and preserves the historical
    explicitly-declared RGB-TIFF-with-a-.dng-suffix route.  A genuine DNG is
    classified by raw PhotometricInterpretation anywhere in its IFD tree.
    Full validation remains the responsibility of the selected adapter.
    """
    try:
        import tifffile
    except ImportError as error:
        raise ImportError("DNG input needs tifffile") from error
    path = Path(path)
    try:
        with tifffile.TiffFile(path) as tiff:
            if len(tiff.pages) < 1:
                raise ValueError("TIFF has no IFD0")
            if 50706 not in tiff.pages[0].tags:  # DNGVersion
                return "tiff"
            raw_ifds = {
                (int(page.photometric), int(page.subfiletype))
                for _, page in _walk_tiff_pages(tiff.pages)
                if page.photometric is not None
                and int(page.photometric) in (_DNG_LINEAR_RAW, _DNG_CFA)
            }
    except (OSError, TypeError, ValueError) as error:
        raise ValueError(f"cannot inspect DNG {path}: {error}") from error
    if (_DNG_LINEAR_RAW, 0) in raw_ifds:
        return "linear-raw"
    if (_DNG_CFA, 0) in raw_ifds:
        return "cfa"
    if any(photometric == _DNG_LINEAR_RAW for photometric, _ in raw_ifds):
        return "linear-raw"
    if any(photometric == _DNG_CFA for photometric, _ in raw_ifds):
        return "cfa"
    return "unsupported"


def _required_dng_tag(tags, code, name):
    tag = tags.get(code)
    if tag is None:
        raise ValueError(f"DNG is missing required {name}")
    return tag


def _dng_numbers(tag, name):
    """Decode one already-type-checked numeric TIFF tag without coercion loss."""
    try:
        if isinstance(tag.value, bytes):
            values = np.frombuffer(tag.value, dtype=np.uint8).astype(np.float64)
        else:
            values = np.asarray(tag.value, dtype=np.float64).reshape(-1)
    except (TypeError, ValueError) as error:
        raise ValueError(f"DNG {name} contains malformed numeric values") from error
    if getattr(tag.dtype, "name", None) in ("RATIONAL", "SRATIONAL"):
        if values.size != int(tag.count) * 2:
            raise ValueError(f"DNG {name} contains malformed rational values")
        pairs = values.reshape(-1, 2)
        if np.any(pairs[:, 1] == 0):
            raise ValueError(f"DNG {name} contains a zero denominator")
        values = pairs[:, 0] / pairs[:, 1]
    if values.size != int(tag.count) or not np.all(np.isfinite(values)):
        raise ValueError(f"DNG {name} contains malformed numeric values")
    return values


def _checked_dng_numbers(tag, name, *, dtypes, count):
    if tag.dtype not in dtypes or int(tag.count) != count:
        type_names = "/".join(dtype.name for dtype in dtypes)
        raise ValueError(f"DNG {name} must be {type_names}[{count}]")
    return _dng_numbers(tag, name)


def _dng_integers(tag, name, *, dtypes, count):
    values = _checked_dng_numbers(
        tag, name, dtypes=dtypes, count=count,
    )
    rounded = np.rint(values)
    if not np.array_equal(values, rounded):
        raise ValueError(f"DNG {name} must contain integer values")
    return tuple(int(value) for value in rounded)


def _dng_version(tag, name, tifffile_module):
    values = _dng_integers(
        tag,
        name,
        dtypes=(tifffile_module.DATATYPE.BYTE,),
        count=4,
    )
    if any(value < 0 or value > 255 for value in values):
        raise ValueError(f"DNG {name} contains invalid version bytes")
    return values


def _dng_ascii(tag, name, tifffile_module):
    if tag.dtype != tifffile_module.DATATYPE.ASCII or int(tag.count) < 2:
        raise ValueError(f"DNG {name} must be nonempty ASCII")
    value = tag.value
    if isinstance(value, bytes):
        try:
            value = value.decode("ascii", errors="strict")
        except UnicodeDecodeError as error:
            raise ValueError(f"DNG {name} must be nonempty ASCII") from error
    else:
        try:
            str(value).encode("ascii", errors="strict")
        except UnicodeEncodeError as error:
            raise ValueError(f"DNG {name} must be nonempty ASCII") from error
    value = " ".join(str(value).replace("\x00", " ").split())
    if not value:
        raise ValueError(f"DNG {name} must be nonempty ASCII")
    return value


def _dng_short(tags, code, name, tifffile_module, *, required=True, default=None):
    tag = tags.get(code)
    if tag is None:
        if required:
            raise ValueError(f"DNG is missing required {name}")
        return default
    return _dng_integers(
        tag,
        name,
        dtypes=(tifffile_module.DATATYPE.SHORT,),
        count=1,
    )[0]


def _dng_preprocessing_revision(tifffile_module, upstream_revision):
    version = getattr(tifffile_module, "__version__", None)
    if not isinstance(version, str) or not version:
        raise ValueError("tifffile does not expose decoder-version provenance")
    revision = (
        f"dng-linearraw-v{_DNG_LINEAR_RAW_PREPROCESSING_VERSION}/"
        f"tifffile-{version}"
    )
    if upstream_revision is not None:
        if (
            not isinstance(upstream_revision, str)
            or _LINEAR_TIFF_UPSTREAM_REVISION.fullmatch(upstream_revision) is None
        ):
            raise ValueError(
                "DNG upstream preprocessing revision must be a 1-128 character "
                "ASCII token with alphanumeric ends and only letters, digits, "
                "'.', '_', '+', or '-'"
            )
        revision += f"/{upstream_revision}"
    return revision


def _dng_color_matrix(tags, tifffile_module):
    tag = _required_dng_tag(tags, 50721, "ColorMatrix1")
    values = _checked_dng_numbers(
        tag,
        "ColorMatrix1",
        dtypes=(tifffile_module.DATATYPE.SRATIONAL,),
        count=9,
    ).reshape(3, 3)
    if np.linalg.matrix_rank(values) != 3:
        raise ValueError("DNG ColorMatrix1 must have rank 3")
    return tuple(tuple(float(value) for value in row) for row in values)


def _dng_black_white_levels(tags, bits, sample_format, tifffile_module):
    repeat = tags.get(50713)
    if repeat is not None:
        repeat_dim = _dng_integers(
            repeat,
            "BlackLevelRepeatDim",
            dtypes=(tifffile_module.DATATYPE.SHORT,),
            count=2,
        )
        if repeat_dim != (1, 1):
            raise ValueError(
                "DNG LinearRaw supports only 1x1 BlackLevelRepeatDim"
            )

    black = _checked_dng_numbers(
        _required_dng_tag(tags, 50714, "per-channel BlackLevel"),
        "BlackLevel",
        dtypes=(
            tifffile_module.DATATYPE.SHORT,
            tifffile_module.DATATYPE.LONG,
            tifffile_module.DATATYPE.RATIONAL,
        ),
        count=3,
    )
    white = _checked_dng_numbers(
        _required_dng_tag(tags, 50717, "per-channel WhiteLevel"),
        "WhiteLevel",
        dtypes=(
            tifffile_module.DATATYPE.SHORT,
            tifffile_module.DATATYPE.LONG,
        ),
        count=3,
    )
    encoded_max = 1.0 if sample_format == 3 else float(2**bits - 1)
    if (
        np.any(black < 0)
        or np.any(white <= black)
        or np.any(black > encoded_max)
        or np.any(white > encoded_max)
    ):
        raise ValueError("DNG BlackLevel/WhiteLevel ranges are invalid")
    return black, white


def _validate_dng_raw_geometry(tags, height, width, tifffile_module):
    integer_types = (
        tifffile_module.DATATYPE.SHORT,
        tifffile_module.DATATYPE.LONG,
    )
    rational_or_integer = integer_types + (tifffile_module.DATATYPE.RATIONAL,)
    active = tags.get(50829)
    if active is not None:
        active_area = _dng_integers(
            active, "ActiveArea", dtypes=integer_types, count=4,
        )
        if active_area != (0, 0, height, width):
            raise ValueError("DNG LinearRaw supports only a full-frame ActiveArea")

    scale = tags.get(50718)
    if scale is not None:
        values = _checked_dng_numbers(
            scale,
            "DefaultScale",
            dtypes=(tifffile_module.DATATYPE.RATIONAL,),
            count=2,
        )
        if not np.array_equal(values, (1.0, 1.0)):
            raise ValueError("DNG LinearRaw does not support DefaultScale resampling")
    origin = tags.get(50719)
    if origin is not None:
        values = _checked_dng_numbers(
            origin, "DefaultCropOrigin", dtypes=rational_or_integer, count=2,
        )
        if not np.array_equal(values, (0.0, 0.0)):
            raise ValueError("DNG LinearRaw supports only a full-frame DefaultCrop")
    size = tags.get(50720)
    if size is not None:
        values = _checked_dng_numbers(
            size, "DefaultCropSize", dtypes=rational_or_integer, count=2,
        )
        if not np.array_equal(values, (float(width), float(height))):
            raise ValueError("DNG LinearRaw supports only a full-frame DefaultCrop")
    user_crop = tags.get(51125)
    if user_crop is not None:
        values = _checked_dng_numbers(
            user_crop,
            "DefaultUserCrop",
            dtypes=(tifffile_module.DATATYPE.RATIONAL,),
            count=4,
        )
        if not np.array_equal(values, (0.0, 0.0, 1.0, 1.0)):
            raise ValueError("DNG LinearRaw supports only a full-frame DefaultUserCrop")


def _validate_dng_raw_mapping(tags, tifffile_module):
    unhandled = [
        name for code, name in _UNHANDLED_DNG_RAW_MAPPING_TAGS.items()
        if code in tags
    ]
    if unhandled:
        raise ValueError(
            "DNG LinearRaw has unhandled raw-mapping metadata: "
            + ", ".join(unhandled)
        )
    conflicting = [
        name for code, name in _CONFLICTING_DNG_RAW_COLOR_TAGS.items()
        if code in tags
    ]
    if conflicting:
        raise ValueError(
            "DNG LinearRaw has conflicting color/transfer metadata: "
            + ", ".join(conflicting)
        )
    for code, count, expected, name in (
        (50974, 2, (1, 1), "SubTileBlockSize"),
        (50975, 1, (1,), "RowInterleaveFactor"),
        (52547, 1, (1,), "ColumnInterleaveFactor"),
    ):
        tag = tags.get(code)
        if tag is not None and _dng_integers(
            tag,
            name,
            dtypes=(
                tifffile_module.DATATYPE.SHORT,
                tifffile_module.DATATYPE.LONG,
            ),
            count=count,
        ) != expected:
            raise ValueError(f"DNG LinearRaw has unsupported non-default {name}")


def load_dng_linear_raw(
    path: str | Path,
    *,
    upstream_preprocessing_revision: str | None = None,
) -> LinearRGB:
    """Decode one genuine three-plane LinearRaw DNG to camera-native RGB.

    This adapter applies only the explicit per-plane black/white normalization
    required by its contract.  It does not apply DNG color matrices, white
    balance, rendering profiles, transfer functions, or implicit cropping.
    """
    try:
        import tifffile
    except ImportError as error:
        raise ImportError("DNG LinearRaw input needs tifffile") from error
    preprocessing_revision = _dng_preprocessing_revision(
        tifffile, upstream_preprocessing_revision,
    )
    path = Path(path)
    try:
        tiff = tifffile.TiffFile(path)
    except (OSError, TypeError, ValueError) as error:
        raise ValueError(f"cannot read DNG {path}: {error}") from error
    with tiff:
        if len(tiff.pages) < 1:
            raise ValueError("DNG has no IFD0")
        root = tiff.pages[0]
        version = _dng_version(
            _required_dng_tag(root.tags, 50706, "DNGVersion"),
            "DNGVersion",
            tifffile,
        )
        backward_tag = root.tags.get(50707)
        backward = (
            _dng_version(backward_tag, "DNGBackwardVersion", tifffile)
            if backward_tag is not None else (version[0], version[1], 0, 0)
        )
        if not (_MIN_LINEAR_RAW_DNG_VERSION <= version <= _SUPPORTED_DNG_VERSION):
            raise ValueError(
                "DNGVersion is outside the supported 1.0.0.0 through "
                "1.7.1.0 range"
            )
        if (
            backward < _MIN_LINEAR_RAW_DNG_VERSION
            or backward > version
            or backward > _SUPPORTED_DNG_VERSION
        ):
            raise ValueError("DNGBackwardVersion requires an unsupported reader")

        orientation = _dng_short(
            root.tags, 274, "Orientation", tifffile,
        )
        if orientation != 1:
            raise ValueError("DNG LinearRaw supports only Orientation 1")
        camera_model = _dng_ascii(
            _required_dng_tag(root.tags, 50708, "UniqueCameraModel"),
            "UniqueCameraModel",
            tifffile,
        ).casefold()
        color_matrix = _dng_color_matrix(root.tags, tifffile)

        pages = list(_walk_tiff_pages(tiff.pages))
        raw_pages = []
        for location, page in pages:
            if page.photometric is None:
                continue
            photometric = int(page.photometric)
            if photometric not in (_DNG_CFA, _DNG_LINEAR_RAW):
                continue
            if location[0] != 0:
                raise ValueError(
                    "DNG raw IFD must be IFD0 or a SubIFD of IFD0"
                )
            declared_photo = _dng_short(
                page.tags, 262, "PhotometricInterpretation", tifffile,
            )
            if declared_photo != photometric:
                raise ValueError("DNG raw PhotometricInterpretation is inconsistent")
            subfile_type = _dng_integers(
                page.tags[254],
                "NewSubFileType",
                dtypes=(tifffile.DATATYPE.LONG,),
                count=1,
            )[0] if 254 in page.tags else 0
            raw_pages.append((location, page, photometric, subfile_type))
        full_raw_pages = [entry for entry in raw_pages if entry[3] == 0]
        full_linear_pages = [
            entry for entry in full_raw_pages if entry[2] == _DNG_LINEAR_RAW
        ]
        if len(full_raw_pages) != 1 or len(full_linear_pages) != 1:
            raise ValueError(
                "DNG must contain exactly one full-resolution raw IFD and it "
                "must declare LinearRaw; found "
                f"{len(full_linear_pages)} LinearRaw among "
                f"{len(full_raw_pages)} full-resolution raw IFDs"
            )
        location, page, _, _ = full_linear_pages[0]
        tags = page.tags
        if page is not root and 274 in tags:
            raw_orientation = _dng_short(
                tags, 274, "raw IFD Orientation", tifffile,
            )
            if raw_orientation != 1:
                raise ValueError("DNG LinearRaw supports only Orientation 1")

        samples = _dng_short(tags, 277, "SamplesPerPixel", tifffile)
        if samples != 3 or 338 in tags or page.extrasamples:
            raise ValueError(
                "DNG LinearRaw must contain exactly three color samples and "
                "no ExtraSamples"
            )
        plane_tag = tags.get(50710)
        if plane_tag is not None:
            plane_colors = _dng_integers(
                plane_tag,
                "CFAPlaneColor",
                dtypes=(tifffile.DATATYPE.BYTE,),
                count=3,
            )
            if plane_colors != (0, 1, 2):
                raise ValueError(
                    "DNG LinearRaw supports only red, green, blue plane order"
                )
        else:
            plane_colors = (0, 1, 2)

        bits_values = _dng_integers(
            _required_dng_tag(tags, 258, "BitsPerSample"),
            "BitsPerSample",
            dtypes=(tifffile.DATATYPE.SHORT,),
            count=3,
        )
        if len(set(bits_values)) != 1:
            raise ValueError("DNG LinearRaw requires equal BitsPerSample")
        bits = bits_values[0]
        sample_format_tag = tags.get(339)
        sample_formats = (
            _dng_integers(
                sample_format_tag,
                "SampleFormat",
                dtypes=(tifffile.DATATYPE.SHORT,),
                count=3,
            )
            if sample_format_tag is not None else (1, 1, 1)
        )
        if len(set(sample_formats)) != 1:
            raise ValueError("DNG LinearRaw requires equal SampleFormat")
        sample_format = sample_formats[0]
        if not (
            (sample_format == 1 and bits in (8, 16, 32))
            or (sample_format == 3 and bits == 32)
        ):
            raise ValueError(
                "DNG LinearRaw supports only byte-aligned uint8/uint16/uint32 "
                "or float32 samples"
            )
        if sample_format == 3 and (
            version < _MIN_FLOAT_DNG_VERSION
            or backward < _MIN_FLOAT_DNG_VERSION
        ):
            raise ValueError("float LinearRaw requires DNG 1.4 compatibility")

        planar = _dng_short(
            tags, 284, "PlanarConfiguration", tifffile,
            required=False, default=1,
        )
        if planar not in (1, 2):
            raise ValueError(
                "DNG LinearRaw PlanarConfiguration must be chunky or separate"
            )
        compression = _dng_short(tags, 259, "Compression", tifffile)
        if not (
            compression == 1
            or (
                compression == 8
                and bits == 32
                and sample_format in (1, 3)
            )
        ):
            raise ValueError(
                "DNG LinearRaw supports only uncompressed samples, or Deflate "
                "for uint32/float32"
            )
        if compression == 8 and (
            version < _MIN_FLOAT_DNG_VERSION
            or backward < _MIN_FLOAT_DNG_VERSION
        ):
            raise ValueError("Deflate LinearRaw requires DNG 1.4 compatibility")
        predictor = _dng_short(
            tags, 317, "Predictor", tifffile, required=False, default=1,
        )
        allowed_predictors = (
            (1,) if compression == 1
            else ((1, 2) if sample_format == 1 else (1, 3))
        )
        if predictor not in allowed_predictors:
            raise ValueError("DNG LinearRaw has an unsupported Predictor")
        fill_order = _dng_short(
            tags, 266, "FillOrder", tifffile, required=False, default=1,
        )
        if fill_order != 1:
            raise ValueError("DNG LinearRaw supports only FillOrder 1")

        expected_dtype = (
            np.dtype(f"uint{bits}") if sample_format == 1 else np.dtype("float32")
        )
        if page.dtype.kind != expected_dtype.kind or page.dtype.itemsize != expected_dtype.itemsize:
            raise ValueError("DNG LinearRaw decoded dtype contradicts its sample tags")
        height, width = int(page.imagelength), int(page.imagewidth)
        if height < 1 or width < 1:
            raise ValueError("DNG LinearRaw image dimensions must be positive")
        _validate_dng_raw_geometry(tags, height, width, tifffile)
        _validate_dng_raw_mapping(tags, tifffile)
        black, white = _dng_black_white_levels(
            tags, bits, sample_format, tifffile,
        )

        try:
            stored = page.asarray()
        except Exception as error:
            raise ValueError(
                f"cannot decode DNG LinearRaw IFD: {type(error).__name__}: {error}"
            ) from error
        if planar == 2:
            stored = np.moveaxis(stored, 0, -1)
        expected_shape = (height, width, 3)
        if stored.shape != expected_shape:
            raise ValueError(
                f"decoded DNG LinearRaw shape {stored.shape}; expected {expected_shape}"
            )
        if stored.dtype.kind != expected_dtype.kind or stored.dtype.itemsize != expected_dtype.itemsize:
            raise ValueError("decoded DNG LinearRaw dtype contradicts its sample tags")
        if stored.dtype.kind == "f" and not np.all(np.isfinite(stored)):
            raise ValueError("decoded DNG LinearRaw contains non-finite samples")
        pixels = np.empty(expected_shape, dtype=np.float32)
        for channel in range(3):
            normalized = (
                stored[..., channel].astype(np.float64) - black[channel]
            ) / (white[channel] - black[channel])
            pixels[..., channel] = np.clip(normalized, 0.0, 1.0)
        if not np.all(np.isfinite(pixels)):
            raise ValueError("normalized DNG LinearRaw contains non-finite samples")

        metadata = {
            "adapter": "dng-linearraw",
            "camera_model": camera_model,
            "preprocessing_revision": preprocessing_revision,
            "upstream_preprocessing_revision": upstream_preprocessing_revision,
            "path": str(path),
            "dng_version": version,
            "dng_backward_version": backward,
            "raw_ifd_path": location,
            "bits_per_sample": bits,
            "sample_format": (
                "unsigned-integer" if sample_format == 1 else "ieee-float"
            ),
            "compression": compression,
            "planar_configuration": (
                "chunky" if planar == 1 else "separate"
            ),
            "byte_order": tiff.byteorder,
            "cfa_plane_color": plane_colors,
            "black_level": tuple(float(value) for value in black),
            "white_level": tuple(float(value) for value in white),
            "color_matrix1": color_matrix,
            "color_matrix_applied": False,
            "white_balance_applied": False,
            "transfer_function_applied": False,
            "icc_profile": None,
        }
    return LinearRGB(pixels, space="camera-native", metadata=metadata)


def _raw_camera_model(path):
    """Read a stable camera identity from a supported RAW container."""
    try:
        with Path(path).open("rb") as raw_file:
            header = raw_file.read(60)
    except OSError as error:
        raise ValueError("RAW does not expose readable camera-model provenance") from error
    if header.startswith(b"FUJIFILMCCD-RAW "):
        try:
            model = header[28:60].split(b"\0", 1)[0].decode("ascii")
        except UnicodeDecodeError as error:
            raise ValueError(
                "RAW does not expose readable camera-model provenance"
            ) from error
        model = " ".join(model.split())
        if not model:
            raise ValueError("RAW does not expose camera-model provenance")
        return f"fujifilm {model}".casefold()
    try:
        import tifffile
    except ImportError as error:
        raise ImportError("TIFF-family RAW input needs tifffile for camera provenance") from error
    try:
        with tifffile.TiffFile(path) as tiff:
            tags = tiff.pages[0].tags
            unique = _tag_text(tags, 50708)  # DNG UniqueCameraModel
            make = _tag_text(tags, 271)
            model = _tag_text(tags, 272)
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError("RAW does not expose readable camera-model provenance") from error
    identity = unique or model
    if identity and make and not identity.casefold().startswith(make.casefold()):
        identity = f"{make} {identity}"
    if not identity:
        raise ValueError("RAW does not expose camera-model provenance")
    return identity.casefold()


def _raw_preprocessing_revision(rawpy_module, adapter, cv2_module=None):
    """Bind calibration to this adapter contract and its decoder implementation."""
    rawpy_version = getattr(rawpy_module, "__version__", None)
    libraw_version = getattr(rawpy_module, "libraw_version", None)
    if not isinstance(rawpy_version, str) or not rawpy_version or not libraw_version:
        raise ValueError("rawpy does not expose decoder-version provenance")
    decoder = f"rawpy-{rawpy_version}/libraw-{'.'.join(map(str, libraw_version))}"
    if adapter == "rawpy-linear":
        version = _RAW_LINEAR_PREPROCESSING_VERSION
    elif adapter == "sony-rgb-lights":
        if cv2_module is None:
            try:
                import cv2 as cv2_module
            except ImportError as error:
                raise ImportError(
                    "RGB-light registration needs opencv-python"
                ) from error
        cv2_version = getattr(cv2_module, "__version__", None)
        if not isinstance(cv2_version, str) or not cv2_version:
            raise ValueError("opencv does not expose registration-version provenance")
        version = _RGB_LIGHT_PREPROCESSING_VERSION
        decoder += f"/opencv-{cv2_version}"
    else:
        raise ValueError(f"unknown RAW preprocessing adapter {adapter!r}")
    return f"{adapter}-v{version}/{decoder}"


def _layout_from_pattern(pattern, color_desc):
    pattern = np.asarray(pattern)
    if pattern.shape != (2, 2):
        raise ValueError(f"unsupported CFA shape {pattern.shape}; expected 2x2 Bayer")
    description = bytes(color_desc).decode("ascii", errors="strict").lower()
    positions = {axis: [] for axis in _AXES}
    codes = {axis: set() for axis in _AXES}
    for row, col in itertools.product(range(2), repeat=2):
        code = int(pattern[row, col])
        if code >= len(description) or description[code] not in _AXES:
            raise ValueError(f"unsupported CFA color code {code}")
        axis = description[code]
        positions[axis].append((row, col))
        codes[axis].add(code)
    if {axis: len(value) for axis, value in positions.items()} != {
        "r": 1, "g": 2, "b": 1,
    }:
        raise ValueError("only Bayer R=1/G=2/B=1 mosaics are supported")
    offsets = {}
    for axis in _AXES:
        sites = np.asarray(positions[axis], dtype=np.float64)
        offsets[axis] = (
            float((0.5 - sites[:, 1].mean()) / 2),
            float((0.5 - sites[:, 0].mean()) / 2),
        )
    return {
        "pattern": pattern.astype(int).tolist(),
        "positions": {axis: tuple(value) for axis, value in positions.items()},
        "codes": {axis: tuple(sorted(value)) for axis, value in codes.items()},
        "offsets": offsets,
    }


def _crop_geometry(raw):
    sizes = raw.sizes
    if bool(sizes.crop_width) != bool(sizes.crop_height):
        raise ValueError("incomplete active crop in RAW metadata")
    raw_height, raw_width = raw.raw_image.shape
    visible_raw_top = int(sizes.top_margin)
    visible_raw_left = int(sizes.left_margin)
    visible_raw_bottom = visible_raw_top + int(sizes.height)
    visible_raw_right = visible_raw_left + int(sizes.width)
    if sizes.crop_width and sizes.crop_height:
        top, left = int(sizes.crop_top_margin), int(sizes.crop_left_margin)
        height, width = int(sizes.crop_height), int(sizes.crop_width)
        if (
            min(top, left, height, width) < 0
            or top + height > raw_height
            or left + width > raw_width
        ):
            raise ValueError("invalid active crop in RAW metadata")
        bottom = min(top + height, visible_raw_bottom)
        right = min(left + width, visible_raw_right)
        top = max(top, visible_raw_top)
        left = max(left, visible_raw_left)
        height, width = bottom - top, right - left
    else:
        top, left = visible_raw_top, visible_raw_left
        height, width = int(sizes.height), int(sizes.width)
    height -= height % 2
    width -= width % 2
    visible_top = top - visible_raw_top
    visible_left = left - visible_raw_left
    if (
        min(top, left, visible_top, visible_left) < 0
        or min(height, width) < 2
        or top + height > raw_height
        or left + width > raw_width
        or visible_top + height > int(sizes.height)
        or visible_left + width > int(sizes.width)
    ):
        raise ValueError("invalid active crop in RAW metadata")
    return {
        "top": top, "left": left, "height": height, "width": width,
        "visible_top": visible_top, "visible_left": visible_left,
    }


def _raw_layout(raw, crop):
    if raw.raw_pattern is None or np.asarray(raw.raw_pattern).shape != (2, 2):
        raise ValueError("only standard 2x2 Bayer RAW files are supported")
    colors = raw.raw_colors[
        crop["top"]:crop["top"] + crop["height"],
        crop["left"]:crop["left"] + crop["width"],
    ]
    return _layout_from_pattern(colors[:2, :2], raw.color_desc)


def _raw_levels(raw):
    black = tuple(map(float, raw.black_level_per_channel))
    camera_white = raw.camera_white_level_per_channel
    white = (
        tuple(map(float, camera_white))
        if camera_white is not None
        else (float(raw.white_level),) * len(black)
    )
    if len(black) < 4 or len(white) < 4:
        raise ValueError("RAW does not expose four Bayer black/white levels")
    return black, white


def _linear_postprocess_kwargs(rawpy_module, white_level, black_level=0):
    """The regression-locked no-WB/no-matrix/no-gamma RawPy contract."""
    return {
        "demosaic_algorithm": rawpy_module.DemosaicAlgorithm.AHD,
        "output_color": rawpy_module.ColorSpace.raw,
        "user_wb": [1, 1, 1, 1],
        "use_camera_wb": False,
        "use_auto_wb": False,
        "user_flip": 0,
        # LibRaw applies user_sat after black subtraction. Its scale step is
        # intentional: this maps (raw - black) / (white - black) onto uint16.
        "user_sat": int(white_level - black_level),
        "gamma": (1, 1),
        "no_auto_bright": True,
        "output_bps": 16,
    }


def _postprocessed_active_crop(pixels, crop):
    """Extract the declared active RAW crop and require its exact RGB shape."""
    top, left = crop["visible_top"], crop["visible_left"]
    height, width = crop["height"], crop["width"]
    active = pixels[top:top + height, left:left + width]
    expected = (height, width, 3)
    if active.shape != expected:
        raise ValueError(
            f"postprocessed RAW active crop has shape {active.shape}; "
            f"expected {expected}"
        )
    return active


def _normalized_cells(raw, crop, layout):
    image = raw.raw_image[
        crop["top"]:crop["top"] + crop["height"],
        crop["left"]:crop["left"] + crop["width"],
    ].astype(np.float32)
    cells = image.reshape(
        crop["height"] // 2, 2, crop["width"] // 2, 2,
    ).transpose(0, 2, 1, 3)
    black, white = _raw_levels(raw)
    normalized = np.empty_like(cells, dtype=np.float32)
    for row, col in itertools.product(range(2), repeat=2):
        code = int(layout["pattern"][row][col])
        span = white[code] - black[code]
        if span <= 0:
            raise ValueError(f"invalid black/white levels for CFA code {code}")
        normalized[..., row, col] = np.clip(
            (cells[..., row, col] - black[code]) / span, 0.0, 1.0
        )
    return normalized


def _raw_summary(path):
    try:
        import rawpy
    except ImportError as error:
        raise ImportError("Sony/DNG input needs rawpy") from error
    camera_model = _raw_camera_model(path)
    preprocessing_revision = _raw_preprocessing_revision(
        rawpy, "sony-rgb-lights",
    )
    with _decoded_raw(rawpy, path) as raw:
        crop = _crop_geometry(raw)
        layout = _raw_layout(raw, crop)
        cells = _normalized_cells(raw, crop, layout)
        medians = {}
        maxima = {}
        clipped = {}
        black, white = _raw_levels(raw)
        raw_crop = raw.raw_image[
            crop["top"]:crop["top"] + crop["height"],
            crop["left"]:crop["left"] + crop["width"],
        ]
        color_crop = raw.raw_colors[
            crop["top"]:crop["top"] + crop["height"],
            crop["left"]:crop["left"] + crop["width"],
        ]
        for axis in _AXES:
            planes = [cells[..., row, col] for row, col in layout["positions"][axis]]
            sample = np.mean(planes, axis=0, dtype=np.float32).reshape(-1)[::64]
            medians[axis] = float(np.median(sample))
            maxima[axis] = float(max(float(plane.max()) for plane in planes))
            clipped[axis] = sum(
                int(np.count_nonzero(raw_crop[color_crop == code] >= white[code]))
                for code in layout["codes"][axis]
            )
        ranked = sorted(medians.values(), reverse=True)
        ratio = ranked[0] / max(ranked[1], 1e-12) if ranked[0] > 0 else 0.0
        return {
            "path": str(Path(path)),
            "camera_model": camera_model,
            "preprocessing_revision": preprocessing_revision,
            "raw_shape": tuple(raw.raw_image.shape),
            "crop": crop,
            "pattern": layout["pattern"],
            "color_desc": bytes(raw.color_desc),
            "black": black,
            "white": white,
            "positions": layout["positions"],
            "offsets": layout["offsets"],
            "median_response": medians,
            "max_response": maxima,
            "clipped": clipped,
            "dominant_axis": max(_AXES, key=medians.get),
            "dominance_ratio": float(ratio),
        }


def _assign_axis_summaries(summaries, axis_order="auto", min_dominance_ratio=1.1):
    if axis_order == "auto":
        if any(summary["dominance_ratio"] < min_dominance_ratio for summary in summaries):
            raise ValueError("ambiguous automatic RGB-light assignment")
        assigned = {summary["dominant_axis"]: summary for summary in summaries}
        if set(assigned) != set(_AXES):
            raise ValueError("RGB-light inputs do not have unique dominant axes")
        return assigned
    if axis_order not in _AXIS_ORDERS:
        raise ValueError(f"axis order must be auto or one of {sorted(_AXIS_ORDERS)}")
    assigned = dict(zip(axis_order, summaries))
    if any(
        summary["dominance_ratio"] >= min_dominance_ratio
        and summary["dominant_axis"] != axis
        for axis, summary in zip(axis_order, summaries)
    ):
        raise ValueError(
            "explicit RGB-light axis order contradicts strong native-axis response"
        )
    return assigned


def _assign_rgb_lights(paths, axis_order, min_dominance_ratio):
    resolved = tuple(Path(path).expanduser().resolve() for path in paths)
    if len(resolved) != 3 or len(set(resolved)) != 3:
        raise ValueError("RGB-light input requires three distinct RAW paths")
    summaries = tuple(_raw_summary(path) for path in resolved)
    first = summaries[0]
    for summary in summaries[1:]:
        for key in (
            "camera_model", "preprocessing_revision", "raw_shape", "crop",
            "pattern", "color_desc", "black", "white",
        ):
            if summary[key] != first[key]:
                raise ValueError(f"RGB-light RAW capture mismatch in {key}")
    return _assign_axis_summaries(summaries, axis_order, min_dominance_ratio), summaries


def _decode_rgb_light(path, axis):
    try:
        import rawpy
    except ImportError as error:
        raise ImportError("Sony/DNG input needs rawpy") from error
    with _decoded_raw(rawpy, path) as raw:
        crop = _crop_geometry(raw)
        layout = _raw_layout(raw, crop)
        cells = _normalized_cells(raw, crop, layout)
        direct = np.mean(
            [cells[..., row, col] for row, col in layout["positions"][axis]],
            axis=0,
            dtype=np.float32,
        )
        black, white = _raw_levels(raw)
        used_codes = {code for codes in layout["codes"].values() for code in codes}
        used_levels = {(black[code], white[code]) for code in used_codes}
        if len(used_levels) != 1:
            raise ValueError("demosaic adapter requires equal Bayer black/white levels")
        black_level, white_level = used_levels.pop()
        demosaiced = raw.postprocess(
            **_linear_postprocess_kwargs(rawpy, white_level, black_level)
        ).astype(np.float32) / 65535.0
        height, width = crop["height"], crop["width"]
        active = _postprocessed_active_crop(demosaiced, crop)
        gray = active.mean(axis=2, dtype=np.float32).reshape(
            height // 2, 2, width // 2, 2,
        ).mean(axis=(1, 3), dtype=np.float32)
        return direct, gray, layout["offsets"][axis]


def _registration_feature(plane, max_edge=1200):
    try:
        import cv2
    except ImportError as error:
        raise ImportError("RGB-light registration needs opencv-python") from error
    scale = min(1.0, max_edge / max(plane.shape))
    small = cv2.resize(plane, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    lo, hi = np.percentile(small, (1, 99))
    small = np.clip(
        (small - lo) / max(float(hi - lo), 1e-6), 0.0, 1.0,
    ).astype(np.float32, copy=False)
    gx = cv2.Sobel(small, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(small, cv2.CV_32F, 0, 1, ksize=3)
    return cv2.magnitude(gx, gy), scale


def _estimate_shift(reference, moving):
    import cv2

    ref, scale = _registration_feature(reference)
    mov, moving_scale = _registration_feature(moving)
    if ref.shape != mov.shape or abs(scale - moving_scale) > 1e-9:
        raise ValueError("registration proxies do not share geometry")
    window = cv2.createHanningWindow((ref.shape[1], ref.shape[0]), cv2.CV_32F)
    (dx, dy), response = cv2.phaseCorrelate(ref, mov, window)
    return (dx / scale, dy / scale), float(response)


def _align(plane, shift):
    import cv2

    dx, dy = shift
    matrix = np.asarray(((1, 0, -dx), (0, 1, -dy)), dtype=np.float32)
    return cv2.warpAffine(
        plane, matrix, (plane.shape[1], plane.shape[0]),
        flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
    )


def load_rgb_light_stack(
    paths: Sequence[str | Path],
    *,
    axis_order: str = "auto",
    method: str = "demosaic",
    min_dominance_ratio: float = 1.1,
    min_registration_response: float = 0.2,
    max_registration_shift: float = 64.0,
) -> LinearRGB:
    """Decode, identify, register, and stack three narrowband Bayer RAWs.

    Registration shifts are measured in half-resolution adapter-output pixels.
    """
    if method not in ("demosaic", "cfa"):
        raise ValueError("RGB-light method must be demosaic or cfa")
    if not math.isfinite(max_registration_shift) or max_registration_shift < 0:
        raise ValueError("max registration shift must be finite and nonnegative")
    assigned, summaries = _assign_rgb_lights(
        paths, axis_order, min_dominance_ratio,
    )
    direct, gray, offsets = {}, {}, {}
    for axis in _AXES:
        direct[axis], gray[axis], offsets[axis] = _decode_rgb_light(
            assigned[axis]["path"], axis,
        )
    shifts = {"r": (0.0, 0.0)}
    responses = {"r": 1.0}
    for axis in ("g", "b"):
        shifts[axis], responses[axis] = _estimate_shift(gray["r"], gray[axis])
        if (
            not all(math.isfinite(value) for value in (*shifts[axis], responses[axis]))
            or responses[axis] < min_registration_response
        ):
            raise ValueError(f"unreliable {axis.upper()} registration")
        if max(map(abs, shifts[axis])) > max_registration_shift:
            raise ValueError(
                f"{axis.upper()} registration shift exceeds configured maximum"
            )
    if method == "demosaic":
        alignment_shifts = shifts
        sources = gray
    else:
        alignment_shifts = {
            axis: (shifts[axis][0] + offsets[axis][0], shifts[axis][1] + offsets[axis][1])
            for axis in _AXES
        }
        sources = direct
    planes = [_align(sources[axis], alignment_shifts[axis]) for axis in _AXES]
    margin_x = math.ceil(
        max(abs(value[0]) for value in alignment_shifts.values())
    ) + 2
    margin_y = math.ceil(
        max(abs(value[1]) for value in alignment_shifts.values())
    ) + 2
    if margin_x * 2 >= planes[0].shape[1] or margin_y * 2 >= planes[0].shape[0]:
        raise ValueError("registration leaves no common image")
    pixels = np.stack(
        [plane[margin_y:-margin_y, margin_x:-margin_x] for plane in planes],
        axis=2,
    ).astype(np.float32, copy=False)
    return LinearRGB(
        pixels,
        space="camera-isolated",
        metadata={
            "adapter": "sony-rgb-lights",
            "camera_model": summaries[0]["camera_model"],
            "preprocessing_revision": summaries[0]["preprocessing_revision"],
            "method": method,
            "axis_assignment": {axis: assigned[axis]["path"] for axis in _AXES},
            "dominance_ratio": {
                axis: assigned[axis]["dominance_ratio"] for axis in _AXES
            },
            "registration_shift": shifts,
            "registration_shift_units": "half-resolution output pixels",
            "registration_response": responses,
            "source_summaries": summaries,
            "icc_profile": None,
        },
    )


def load_raw_linear(path: str | Path, *, fixed_scale: bool = False) -> LinearRGB:
    """Decode one Bayer ARW/DNG to linear camera-native RGB without a look."""
    try:
        import rawpy
    except ImportError as error:
        raise ImportError("Sony/DNG input needs rawpy") from error
    path = Path(path)
    camera_model = _raw_camera_model(path)
    preprocessing_revision = _raw_preprocessing_revision(rawpy, "rawpy-linear")
    with _decoded_raw(rawpy, path) as raw:
        crop = _crop_geometry(raw)
        black, white = _raw_levels(raw)
        layout = _raw_layout(raw, crop)
        used_codes = {code for codes in layout["codes"].values() for code in codes}
        used_levels = {(black[code], white[code]) for code in used_codes}
        if len(used_levels) != 1:
            raise ValueError("raw adapter requires equal Bayer black/white levels")
        black_level, white_level = used_levels.pop()
        as_shot = getattr(raw, "camera_whitebalance", None)
        options = _linear_postprocess_kwargs(rawpy, white_level, black_level)
        if fixed_scale:
            # Disable per-image white-level changes for density and flat ratios.
            options["adjust_maximum_thr"] = 0.0
            preprocessing_revision += "/fixed-white"
        pixels = raw.postprocess(**options).astype(np.float32) / 65535.0
        pixels = _postprocessed_active_crop(pixels, crop)
    return LinearRGB(
        pixels,
        space="camera-native",
        metadata={
            "adapter": "rawpy-linear",
            "camera_model": camera_model,
            "as_shot_gains_rgb": tuple(as_shot[:3]) if as_shot is not None else None,
            **({"decoder_levels": (black_level, white_level)} if fixed_scale else {}),
            "preprocessing_revision": preprocessing_revision,
            "path": str(path),
            "icc_profile": None,
        },
    )


def load_linear_tiff(
    path: str | Path,
    *,
    space: str = "linear-rgb",
    upstream_preprocessing_revision: str | None = None,
) -> LinearRGB:
    """Load a single interleaved RGB TIFF in a declared transmission or X5 space."""
    if space not in ("linear-rgb", "scanner-x5-rgb14"):
        raise ValueError(
            "linear TIFF input space must be linear-rgb or scanner-x5-rgb14"
        )
    preprocessing_revision = LINEAR_TIFF_PREPROCESSING_REVISION
    if upstream_preprocessing_revision is not None:
        if space != "linear-rgb":
            raise ValueError(
                "linear TIFF upstream preprocessing revision applies only to "
                "linear-rgb input"
            )
        if (
            not isinstance(upstream_preprocessing_revision, str)
            or _LINEAR_TIFF_UPSTREAM_REVISION.fullmatch(
                upstream_preprocessing_revision
            ) is None
        ):
            raise ValueError(
                "linear TIFF upstream preprocessing revision must be a 1-128 "
                "character ASCII token with alphanumeric ends and only letters, "
                "digits, '.', '_', '+', or '-'"
            )
        preprocessing_revision += f"/{upstream_preprocessing_revision}"
    try:
        import tifffile
    except ImportError as error:
        raise ImportError("linear TIFF input needs tifffile") from error
    path = Path(path)
    with tifffile.TiffFile(path) as tiff:
        if len(tiff.pages) != 1:
            raise ValueError("linear TIFF must contain exactly one image page")
        page = tiff.pages[0]
        if 50706 in page.tags:
            raise ValueError("linear TIFF has DNGVersion. Use the original .dng as RAW input")
        if page.subfiletype != 0 or 330 in page.tags:
            raise ValueError("linear TIFF requires one full-resolution image without SubIFDs")
        if page.photometric != tifffile.PHOTOMETRIC.RGB:
            raise ValueError(
                "linear TIFF must declare RGB PhotometricInterpretation"
            )
        if page.samplesperpixel != 3 or page.extrasamples:
            raise ValueError("linear TIFF requires exactly three RGB samples per pixel")
        # A separate-plane image three pixels wide also has a trailing axis
        # of length three. Shape alone cannot establish RGB channel order.
        if page.planarconfig != tifffile.PLANARCONFIG.CONTIG:
            raise ValueError("linear TIFF requires interleaved RGB. Separate planes are unsupported")
        orientation = page.tags.get(274)
        if orientation is not None and int(orientation.value) != 1:
            raise ValueError(
                "linear TIFF Orientation must be 1; rotated metadata is unsupported"
            )
        unhandled = [
            name for code, name in _UNHANDLED_LINEAR_TIFF_TAGS.items()
            if code in page.tags
        ]
        if unhandled:
            raise ValueError(
                "linear TIFF has unhandled color/transfer metadata: "
                + ", ".join(unhandled)
            )
        if page.dtype == np.dtype(np.uint16) and page.bitspersample != 16:
            raise ValueError("linear TIFF uint16 samples require 16 BitsPerSample")
        pixels = page.asarray()
    if pixels.ndim != 3 or pixels.shape[2] != 3:
        raise ValueError(f"linear TIFF must be HxWx3 RGB, got {pixels.shape}")
    if pixels.dtype == np.uint16:
        if space == "scanner-x5-rgb14":
            if pixels.size and int(pixels.max()) > 16383:
                raise ValueError(
                    "corrected X5 uint16 TIFF must store RGB14 codes in [0, 16383]"
                )
            linear = pixels.astype(np.float32) / 16383.0
        else:
            linear = pixels.astype(np.float32) / 65535.0
    elif pixels.dtype.kind == "f":
        linear = pixels.astype(np.float32, copy=False)
    else:
        raise ValueError("linear TIFF must contain 16-bit or float RGB samples")
    return LinearRGB(
        linear,
        space=space,
        metadata={
            "adapter": "linear-tiff",
            "preprocessing_revision": preprocessing_revision,
            "path": str(path),
            "declared_space": space,
            "sample_dtype": pixels.dtype.name,
            "sample_encoding": (
                "uint16-rgb14-code"
                if space == "scanner-x5-rgb14" and pixels.dtype == np.uint16
                else "normalized-linear"
            ),
            "icc_profile": None,
        },
    )
