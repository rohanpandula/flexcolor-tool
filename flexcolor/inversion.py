"""Shared linear-RGB contract and the corrected-X5 inversion boundary."""

from __future__ import annotations

from functools import cache, lru_cache
import hashlib
import json
import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np


MAX_RGB14 = 16383
_COLOR_CORR_RED_100 = (100,) + (0,) * 35
_LIGHTNESS_WEIGHT_PER_MILLE = 333
_C519_FOUR_POINT_KNOTS = (0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0)
_C519_GLOBAL_NEGATIVE_POINT = (158.7, 100.6)
_C519_CHANNEL_NEGATIVE_POINTS = (
    (107.5, 145.1),
    (139.9, 124.5),
    (146.7, 90.4),
)
C519_PLAIN_RGB_LUT_SHA256 = {
    0.0: "ea3b3341939865b74a3b25ca0f1cb20b937809fa0179eb3bc03ecd99e8814a0f",
    1.0: "063985e9c34f85d96d98bb82a4f5f841656f621e9528ea48e1cd8c5a291aa95c",
    1.8: "f797ea159c534dd7802b2ea5c6c49990373a4a783a94e689e52f5d32e9549308",
    2.0: "ef4730daa2c9354b5651d94e30a58e849925d14a86d98a44996f0b83d1c67532",
    2.1: "7c54f64cf2f5759fa7e9e1d19d81fd84d65c143ad69b38368fb9ed9007cfff29",
    2.2: "9f590679da58edf6fcfc2c7b130c181ac6001e275ebdf370292f3a992f5da743",
    2.4: "7f86ebb69e2f16d4f70674663d196aa86cff4cc70684870b3f4cd92fcf9437a1",
    4.0: "3c0dbd6a41aa0d0f7ee0087244fd68b0461a63b81244ba87695141b0ee29e52c",
}
_C519_PROVEN_GENERATED_GAMMAS = frozenset((1.0, 1.8, 2.0, 2.1, 2.2, 2.4, 4.0))
LIGHTNESS_8_LUT_SHA256 = (
    "19a7f04ad319a205bc62774abf86f910fc6f6f04d7a5d8557aa01dba918c68cd"
)
LIGHTNESS_13_LUT_SHA256 = (
    "b21ab4ec8fa860e1e2082c671323f9d4d3ebbcc26a8201893b66639b292826b0"
)
LIGHTNESS_15_LUT_SHA256 = (
    "c55ef08aa7272eb53852674ffc738194b9c1414283ab49458b2badcca83adf09"
)
_LIGHTNESS_LUT_SHA256 = {
    8: LIGHTNESS_8_LUT_SHA256,
    13: LIGHTNESS_13_LUT_SHA256,
    15: LIGHTNESS_15_LUT_SHA256,
}
X5_CALIBRATION_SCHEMA = "flexcolor-camera-to-x5-density"
X5_CALIBRATION_VERSION = 4
X5_MEASUREMENT_SCHEMA = "flexcolor-camera-to-x5-measurements"
X5_MEASUREMENT_VERSION = 2
LINEAR_TIFF_PREPROCESSING_REVISION = "linear-tiff-v2"
_LINEAR_SPACES = frozenset((
    "camera-isolated",
    "camera-native",
    "linear-rgb",
    "scanner-x5-rgb14",
))
_CALIBRATABLE_SPACES = _LINEAR_SPACES - {"scanner-x5-rgb14"}
_RAW_METHODS = frozenset(("demosaic", "cfa"))


@dataclass(frozen=True)
class X5Calibration:
    """Versioned zero-intercept camera-density to corrected-X5 transform."""

    version: int
    density_matrix: np.ndarray
    x5_clear_base_rgb14: np.ndarray
    rig_id: str
    source_space: str
    source_adapter: str
    camera_model: str | None
    preprocessing_revision: str
    raw_method: str | None = None

    def __post_init__(self):
        if type(self.version) is not int or self.version != X5_CALIBRATION_VERSION:
            raise ValueError(
                f"X5 calibration version must be {X5_CALIBRATION_VERSION}"
            )
        if not isinstance(self.rig_id, str) or not self.rig_id.strip():
            raise ValueError("X5 calibration rig_id must be a nonempty string")
        if (
            not isinstance(self.source_space, str)
            or self.source_space not in _CALIBRATABLE_SPACES
        ):
            raise ValueError(
                f"X5 calibration source_space must be one of "
                f"{sorted(_CALIBRATABLE_SPACES)}"
            )
        if not isinstance(self.source_adapter, str) or not self.source_adapter.strip():
            raise ValueError("X5 calibration source_adapter must be a nonempty string")
        if (
            not isinstance(self.preprocessing_revision, str)
            or not self.preprocessing_revision.strip()
        ):
            raise ValueError(
                "X5 calibration preprocessing_revision must be a nonempty string"
            )
        if self.source_space in {"camera-isolated", "camera-native"}:
            if not isinstance(self.camera_model, str) or not self.camera_model.strip():
                raise ValueError(
                    "RAW-derived X5 calibration camera_model must be a nonempty string"
                )
        elif self.camera_model is not None:
            raise ValueError(
                "X5 calibration camera_model applies only to RAW-derived input"
            )
        if self.source_space == "camera-isolated":
            if (
                not isinstance(self.raw_method, str)
                or self.raw_method not in _RAW_METHODS
            ):
                raise ValueError(
                    f"camera-isolated X5 calibration raw_method must be one of "
                    f"{sorted(_RAW_METHODS)}"
                )
        elif self.raw_method is not None:
            raise ValueError(
                "X5 calibration raw_method applies only to camera-isolated input"
            )
        try:
            matrix = np.asarray(self.density_matrix, dtype=np.float64)
        except (TypeError, ValueError) as error:
            raise ValueError("X5 density_matrix must be a numeric 3x3 array") from error
        if matrix.shape != (3, 3) or not np.all(np.isfinite(matrix)):
            raise ValueError("X5 density_matrix must be a finite numeric 3x3 array")
        if np.linalg.matrix_rank(matrix) != 3:
            raise ValueError("X5 density_matrix must have full rank")
        try:
            base = np.asarray(self.x5_clear_base_rgb14, dtype=np.float64)
        except (TypeError, ValueError) as error:
            raise ValueError(
                "x5_clear_base_rgb14 must contain three integer RGB14 codes"
            ) from error
        if (
            base.shape != (3,)
            or not np.all(np.isfinite(base))
            or np.any(base < 1)
            or np.any(base > MAX_RGB14)
            or not np.array_equal(base, np.rint(base))
        ):
            raise ValueError(
                "x5_clear_base_rgb14 must contain three integer codes in [1, 16383]"
            )
        matrix = np.array(matrix, dtype=np.float64, copy=True)
        base = np.array(base, dtype=np.uint16, copy=True)
        matrix.setflags(write=False)
        base.setflags(write=False)
        object.__setattr__(self, "density_matrix", matrix)
        object.__setattr__(self, "x5_clear_base_rgb14", base)


@dataclass(frozen=True)
class X5CalibrationFit:
    """A fitted calibration and its residual error in optical density."""

    calibration: X5Calibration
    sample_count: int
    density_rmse: float
    density_max_abs_error: float


def fit_x5_calibration(
    camera_linear_rgb: Sequence[Sequence[float]],
    corrected_x5_rgb14: Sequence[Sequence[int]],
    camera_film_base_rgb: Sequence[float],
    x5_clear_base_rgb14: Sequence[int],
    *,
    rig_id: str,
    source_space: str,
    source_adapter: str,
    camera_model: str | None,
    preprocessing_revision: str,
    raw_method: str | None = None,
) -> X5CalibrationFit:
    """Fit the zero-intercept camera-density to corrected-X5 transform."""
    try:
        camera = np.asarray(camera_linear_rgb, dtype=np.float64)
    except (TypeError, ValueError) as error:
        raise ValueError("camera calibration samples must be a numeric Nx3 array") from error
    try:
        x5 = np.asarray(corrected_x5_rgb14, dtype=np.float64)
    except (TypeError, ValueError) as error:
        raise ValueError("corrected X5 samples must be a numeric Nx3 array") from error
    try:
        camera_base = np.asarray(camera_film_base_rgb, dtype=np.float64)
    except (TypeError, ValueError) as error:
        raise ValueError("camera film base must contain three numeric values") from error
    try:
        x5_base = np.asarray(x5_clear_base_rgb14, dtype=np.float64)
    except (TypeError, ValueError) as error:
        raise ValueError("X5 clear base must contain three integer RGB14 codes") from error

    if camera.ndim != 2 or camera.shape[1] != 3:
        raise ValueError(f"camera calibration samples must be Nx3, got {camera.shape}")
    if x5.ndim != 2 or x5.shape[1] != 3:
        raise ValueError(f"corrected X5 samples must be Nx3, got {x5.shape}")
    if camera.shape[0] != x5.shape[0]:
        raise ValueError("camera and corrected X5 samples must be paired one-to-one")
    if camera.shape[0] < 3:
        raise ValueError("at least three paired calibration samples are required")
    if (
        camera_base.shape != (3,)
        or not np.all(np.isfinite(camera_base))
        or np.any(camera_base <= 0)
        or np.any(camera_base > 1)
    ):
        raise ValueError("camera film base must contain three finite values in (0, 1]")
    if (
        x5_base.shape != (3,)
        or not np.all(np.isfinite(x5_base))
        or np.any(x5_base < 1)
        or np.any(x5_base > MAX_RGB14)
        or not np.array_equal(x5_base, np.rint(x5_base))
    ):
        raise ValueError("X5 clear base must contain three integer codes in [1, 16383]")
    if (
        not np.all(np.isfinite(camera))
        or np.any(camera <= 0)
        or np.any(camera > 1)
    ):
        raise ValueError("camera calibration samples must be finite values in (0, 1]")
    if (
        not np.all(np.isfinite(x5))
        or np.any(x5 < 1)
        or np.any(x5 > MAX_RGB14)
        or not np.array_equal(x5, np.rint(x5))
    ):
        raise ValueError(
            "corrected X5 samples must be integer codes in [1, 16383]"
        )
    if np.any(camera > camera_base):
        raise ValueError("camera calibration samples must not exceed the camera film base")
    if np.any(x5 > x5_base):
        raise ValueError("corrected X5 samples must not exceed the X5 clear base")

    density_camera = -np.log10(camera / camera_base)
    density_x5 = -np.log10(x5 / x5_base)
    try:
        coefficients, _, rank, _ = np.linalg.lstsq(
            density_camera, density_x5, rcond=None,
        )
    except np.linalg.LinAlgError as error:
        raise ValueError("could not fit the X5 density calibration") from error
    if rank != 3:
        raise ValueError("camera density calibration samples must have rank 3")

    calibration = X5Calibration(
        version=X5_CALIBRATION_VERSION,
        density_matrix=coefficients.T,
        x5_clear_base_rgb14=x5_base,
        rig_id=rig_id,
        source_space=source_space,
        source_adapter=source_adapter,
        camera_model=camera_model,
        preprocessing_revision=preprocessing_revision,
        raw_method=raw_method,
    )
    residual = density_x5 - density_camera @ calibration.density_matrix.T
    return X5CalibrationFit(
        calibration=calibration,
        sample_count=camera.shape[0],
        density_rmse=float(np.sqrt(np.mean(np.square(residual)))),
        density_max_abs_error=float(np.max(np.abs(residual))),
    )


def fit_x5_calibration_file(path: str | Path) -> X5CalibrationFit:
    """Load one exact measurement schema and fit its paired samples."""
    path = Path(path)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read X5 measurements {path}: {error}") from error
    if not isinstance(document, dict):
        raise ValueError("X5 measurements must be a JSON object")
    if document.get("schema") != X5_MEASUREMENT_SCHEMA:
        raise ValueError(f"X5 measurement schema must be {X5_MEASUREMENT_SCHEMA!r}")
    if (
        type(document.get("version")) is not int
        or document["version"] != X5_MEASUREMENT_VERSION
    ):
        raise ValueError(f"X5 measurement version must be {X5_MEASUREMENT_VERSION}")
    required = {
        "schema", "version", "camera_linear_rgb", "corrected_x5_rgb14",
        "camera_film_base_rgb", "x5_clear_base_rgb14", "source_space",
        "source_adapter", "camera_model", "preprocessing_revision", "raw_method",
        "rig_id",
    }
    if set(document) != required:
        missing = sorted(required - set(document))
        unknown = sorted(set(document) - required)
        details = []
        if missing:
            details.append(f"missing {missing}")
        if unknown:
            details.append(f"unknown {unknown}")
        raise ValueError(f"invalid X5 measurement fields: {', '.join(details)}")
    return fit_x5_calibration(
        document["camera_linear_rgb"],
        document["corrected_x5_rgb14"],
        document["camera_film_base_rgb"],
        document["x5_clear_base_rgb14"],
        rig_id=document["rig_id"],
        source_space=document["source_space"],
        source_adapter=document["source_adapter"],
        camera_model=document["camera_model"],
        preprocessing_revision=document["preprocessing_revision"],
        raw_method=document["raw_method"],
    )


def load_x5_calibration(path: str | Path) -> X5Calibration:
    """Load the exact current JSON calibration schema, rejecting extensions."""
    path = Path(path)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read X5 calibration {path}: {error}") from error
    if not isinstance(document, dict):
        raise ValueError("X5 calibration must be a JSON object")
    if document.get("schema") != X5_CALIBRATION_SCHEMA:
        raise ValueError(
            f"X5 calibration schema must be {X5_CALIBRATION_SCHEMA!r}"
        )
    if document.get("version") != X5_CALIBRATION_VERSION:
        version = document.get("version")
        if version in (1, 2):
            detail = "; older versions lack required full input provenance and rig provenance"
        elif version == 3:
            detail = "; version 3 lacks required rig provenance"
        else:
            detail = ""
        raise ValueError(
            f"X5 calibration version must be {X5_CALIBRATION_VERSION}{detail}"
        )
    required = {
        "schema", "version", "density_matrix", "x5_clear_base_rgb14",
        "source_space", "source_adapter", "camera_model",
        "preprocessing_revision", "raw_method", "rig_id",
    }
    if set(document) != required:
        missing = sorted(required - set(document))
        unknown = sorted(set(document) - required)
        details = []
        if missing:
            details.append(f"missing {missing}")
        if unknown:
            details.append(f"unknown {unknown}")
        raise ValueError(f"invalid X5 calibration fields: {', '.join(details)}")
    return X5Calibration(
        version=document["version"],
        density_matrix=document["density_matrix"],
        x5_clear_base_rgb14=document["x5_clear_base_rgb14"],
        rig_id=document["rig_id"],
        source_space=document["source_space"],
        source_adapter=document["source_adapter"],
        camera_model=document["camera_model"],
        preprocessing_revision=document["preprocessing_revision"],
        raw_method=document["raw_method"],
    )


def save_x5_calibration(
    path: str | Path,
    calibration: X5Calibration,
) -> None:
    """Write the exact current JSON calibration schema."""
    if not isinstance(calibration, X5Calibration):
        raise TypeError("calibration must be an X5Calibration")
    document = {
        "schema": X5_CALIBRATION_SCHEMA,
        "version": calibration.version,
        "density_matrix": calibration.density_matrix.tolist(),
        "x5_clear_base_rgb14": calibration.x5_clear_base_rgb14.tolist(),
        "rig_id": calibration.rig_id,
        "source_space": calibration.source_space,
        "source_adapter": calibration.source_adapter,
        "camera_model": calibration.camera_model,
        "preprocessing_revision": calibration.preprocessing_revision,
        "raw_method": calibration.raw_method,
    }
    payload = json.dumps(document, indent=2) + "\n"
    path = Path(path)
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", prefix=f".{path.name}.", suffix=".tmp",
            dir=path.parent, delete=False,
        ) as handle:
            temporary = Path(handle.name)
            handle.write(payload)
        os.replace(temporary, path)
    except (OSError, UnicodeError) as error:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise ValueError(f"cannot write X5 calibration {path}: {error}") from error


@dataclass(frozen=True)
class LinearRGB:
    """Linear RGB pixels plus an explicit pre-inversion color-space contract."""

    pixels: np.ndarray
    space: str
    metadata: Mapping[str, Any]

    def __post_init__(self):
        pixels = np.asarray(self.pixels)
        if self.space not in _LINEAR_SPACES:
            raise ValueError(
                f"linear RGB space must be one of {sorted(_LINEAR_SPACES)}; "
                "narrowband stacks must remain camera-isolated until calibrated"
            )
        if pixels.ndim != 3 or pixels.shape[2] != 3:
            raise ValueError(f"linear RGB shape must be HxWx3, got {pixels.shape}")
        if pixels.dtype.kind != "f":
            raise ValueError("linear RGB pixels must use a floating dtype")
        if not np.all(np.isfinite(pixels)):
            raise ValueError("linear RGB contains non-finite values")
        if pixels.size and (float(pixels.min()) < 0.0 or float(pixels.max()) > 1.0):
            raise ValueError("linear RGB values are outside [0, 1]")
        object.__setattr__(self, "pixels", pixels)


def map_rgb14_luts(source_rgb14: np.ndarray, luts: np.ndarray) -> np.ndarray:
    """Map RGB14 through three exact 16,384-entry FlexColor tables."""
    source = np.asarray(source_rgb14)
    tables = np.asarray(luts)
    if source.ndim != 3 or source.shape[2] != 3:
        raise ValueError(f"RGB14 shape must be HxWx3, got {source.shape}")
    if source.dtype.kind not in "ui":
        raise ValueError("RGB14 source must use an integer dtype")
    if source.size and (int(source.min()) < 0 or int(source.max()) > MAX_RGB14):
        raise ValueError("RGB14 source is outside [0, 16383]")
    if tables.shape != (3, 16384) or tables.dtype.kind not in "ui":
        raise ValueError("FlexColor LUTs must be a 3x16384 integer array")
    return tables[np.arange(3), source].astype(np.uint16, copy=False)


def _compile_c519_color_controls(
    color_corr: tuple[int, ...] | list[int] | None,
    saturation: int,
) -> np.ndarray:
    """Compile native C519 ColorCorr/Saturation into three six-term rows."""
    c = (0,) * 36 if color_corr is None else tuple(color_corr)
    s = saturation
    values = (
        c[1] + c[2] + c[3],
        c[7] + c[8] + c[9] + s,
        c[13] + c[14] + c[15] + s,
        c[19] + c[20] + c[21] + s,
        c[25] + c[26] + c[27],
        c[31] + c[32] + c[33],
        c[0] + c[2] + c[4] + s,
        c[6] + c[8] + c[10],
        c[12] + c[14] + c[16] + s,
        c[18] + c[20] + c[22],
        c[24] + c[26] + c[28] + s,
        c[30] + c[32] + c[34],
        c[0] + c[1] + c[5] + s,
        c[6] + c[7] + c[11] + s,
        c[12] + c[13] + c[17],
        c[18] + c[19] + c[23],
        c[24] + c[25] + c[29],
        c[30] + c[31] + c[35] + s,
    )
    wrapped = [((value + 0x8000) & 0xFFFF) - 0x8000 for value in values]
    return np.asarray(wrapped, dtype=np.int64).reshape(3, 6)


def _apply_c519_color_controls(
    encoded: np.ndarray,
    color_corr: tuple[int, ...] | list[int] | None,
    saturation: int,
) -> np.ndarray:
    """Replay native 0x702D4B50 hue-basis correction at 14-bit precision."""
    values = np.asarray(encoded, dtype=np.int64)
    red, green, blue = (values[..., channel] for channel in range(3))
    basis = np.stack((
        np.maximum(red - np.maximum(green, blue), 0),
        np.maximum(green - np.maximum(red, blue), 0),
        np.maximum(blue - np.maximum(red, green), 0),
        np.maximum(np.minimum(green, blue) - red, 0),
        np.maximum(np.minimum(red, blue) - green, 0),
        np.maximum(np.minimum(red, green) - blue, 0),
    ), axis=-1)
    numerator = 100 * values - basis @ _compile_c519_color_controls(
        color_corr, saturation,
    ).T
    return np.clip(np.maximum(numerator, 0) // 100, 0, MAX_RGB14).astype(
        np.uint16
    )


def _c519_truncate_u14(values: np.ndarray) -> np.ndarray:
    """Apply C519's positive-domain truncate-toward-zero conversion."""
    return np.clip(np.trunc(values), 0, MAX_RGB14).astype(np.uint16)


def _c519_single_point_lut(point_in: float, point_out: float) -> np.ndarray:
    """Build the native 14-bit piecewise-quadratic single-point curve."""
    point_in_f32 = np.float32(point_in)
    point_out_f32 = np.float32(point_out)
    anchor_in = np.float32(np.float64(point_in_f32) * 64.0)
    anchor_out = np.float32(np.float64(point_out_f32) * 64.0)
    delta = np.float64(anchor_in) - np.float64(anchor_out)
    left_quadratic = np.float32(
        delta / (np.float64(anchor_in) * np.float64(anchor_in))
    )
    left_linear = np.float32(1.0 - 2.0 * delta / np.float64(anchor_in))
    high_span = 16383.0 - np.float64(anchor_in)
    # Native stores 16383-anchor_out to float before subtracting high_span.
    # Keeping this unsimplified operation order changes the blue curve at one
    # observable input (16308) and is required by every captured Gamma table.
    top_minus_out = np.float32(16383.0 - np.float64(anchor_out))
    right_quadratic = np.float32(
        (np.float64(top_minus_out) - high_span) / (high_span * high_span)
    )

    source = np.arange(16384, dtype=np.float64)
    result = np.empty(16384, dtype=np.float64)
    left = source < np.float64(anchor_in)
    result[left] = (
        np.float64(left_quadratic) * source[left] * source[left]
        + np.float64(left_linear) * source[left]
    )
    offset = (
        source[~left] - np.float64(anchor_in)
    ).astype(np.float32).astype(np.float64)
    result[~left] = (
        np.float64(right_quadratic) * offset * offset
        + offset
        + np.float64(anchor_out)
    )
    # The native builder stores each completed expression to float before its
    # truncating integer conversion. That store is observable at LUT edges.
    return _c519_truncate_u14(result.astype(np.float32).astype(np.float64))


def _c519_gamma_lut(gamma: float) -> np.ndarray:
    """Build the standard CGamma child used by proven native tables."""
    # Gamma lives in a float field. Forming the exponent from a Python double
    # literal instead changes input 13389 by one code at Gamma 2.2.
    stored_gamma = float(np.float32(gamma))
    if stored_gamma >= 2.0:
        exponent = 1.0 / (stored_gamma - 1.0)
    else:
        exponent = 1.0 / (0.8 * stored_gamma - 0.6)
    source = np.arange(16384, dtype=np.float64)
    return _c519_truncate_u14(
        MAX_RGB14 * np.power(source / MAX_RGB14, exponent)
    )


def _c519_outer_negative_lut(*, enhanced_shadow: bool = False) -> np.ndarray:
    """Build the pre-composite CGammaNeg table selected by FilmType 1."""
    if type(enhanced_shadow) is not bool:
        raise ValueError("EnhancedShadow must be a Boolean")
    source = np.arange(16384, dtype=np.float64)
    # Native 0x70266578 selects 17700.0 at 0x70735130 when cfg+0x518
    # is true, otherwise 16383.0 at 0x70733988. Output still scales by 16383.
    normalized = source / (17700.0 if enhanced_shadow else MAX_RGB14)
    return _c519_truncate_u14(
        MAX_RGB14 * np.power(1.0 - normalized * normalized, 5.0)
    )


def _c519_highshadow_input(
    source: np.ndarray, shadow: int, highlight: int,
) -> np.ndarray:
    """Apply CHighShadow input normalization for default endpoints/modes."""
    result = np.empty(16384, dtype=np.uint16)
    below = source < shadow
    above = source >= highlight
    interior = ~(below | above)
    # Endpoint output bytes are 0/255 and both extrapolation modes are 1.
    result[below] = 0
    result[above] = MAX_RGB14
    scale = np.float32(MAX_RGB14 / (highlight - shadow))
    result[interior] = _c519_truncate_u14(
        (source[interior].astype(np.float64) - shadow) * np.float64(scale)
    )
    return result


def _c519_limit_rising_slope(table: np.ndarray) -> np.ndarray:
    """Replay the final one-sided +64 limiter in C519 table assembly."""
    result = table.copy()
    for index in range(1, 16384):
        limit = int(result[index - 1]) + 64
        if result[index] > limit:
            result[index] = limit
    return result


@lru_cache(maxsize=None, typed=True)
def c519_plain_rgb_luts(gamma: float, *, enhanced_shadow: bool = False) -> np.ndarray:
    """Generate one exact plain FilmType-1 C519 serializer table."""
    if gamma not in _C519_PROVEN_GENERATED_GAMMAS:
        raise ValueError(f"unsupported generated Gamma: {gamma}")
    if type(enhanced_shadow) is not bool or (enhanced_shadow and gamma != 2.2):
        raise ValueError("unsupported generated EnhancedShadow/Gamma combination")

    outer_negative = _c519_outer_negative_lut(enhanced_shadow=enhanced_shadow)
    standard_gamma = _c519_gamma_lut(gamma)
    global_negative = _c519_single_point_lut(*_C519_GLOBAL_NEGATIVE_POINT)
    lookup = standard_gamma[outer_negative]
    tables = []
    for channel_point in _C519_CHANNEL_NEGATIVE_POINTS:
        channel_negative = _c519_single_point_lut(*channel_point)
        downstream = channel_negative[global_negative]
        tables.append(_c519_limit_rising_slope(downstream[lookup]))

    result = np.stack(tables)
    digest = hashlib.sha256(
        result.astype("<u2", copy=False).tobytes()
    ).hexdigest()
    expected = (
        "0ae192e76ece3c95433b4effd15ee593a3f9f98b859b22bd452a562f974c1cdc"
        if enhanced_shadow else C519_PLAIN_RGB_LUT_SHA256[gamma]
    )
    if digest != expected:
        raise ValueError(f"bad generated Gamma {gamma:g} RGB LUT sha256: {digest}")
    result.flags.writeable = False
    return result


def _c519_four_point_basis(index: int, order: int, t: float) -> float:
    """Replay native 0x702699E0 for the fixed four-point clamped curve."""
    if order == 1:
        return float(
            _C519_FOUR_POINT_KNOTS[index]
            <= t
            < _C519_FOUR_POINT_KNOTS[index + 1]
        )
    left = 0.0
    left_span = (
        _C519_FOUR_POINT_KNOTS[index + order - 1]
        - _C519_FOUR_POINT_KNOTS[index]
    )
    if left_span:
        left = (
            (t - _C519_FOUR_POINT_KNOTS[index])
            / left_span
            * _c519_four_point_basis(index, order - 1, t)
        )
    right = 0.0
    right_span = (
        _C519_FOUR_POINT_KNOTS[index + order]
        - _C519_FOUR_POINT_KNOTS[index + 1]
    )
    if right_span:
        right = (
            (_C519_FOUR_POINT_KNOTS[index + order] - t)
            / right_span
            * _c519_four_point_basis(index + 1, order - 1, t)
        )
    return left + right


@cache
def _c519_four_point_lut(
    xs: tuple[int, int, int, int], ys: tuple[int, int, int, int],
) -> np.ndarray:
    """Build native's exact 16,384-entry four-control-point curve."""
    if (
        type(xs) is not tuple
        or type(ys) is not tuple
        or len(xs) != 4
        or len(ys) != 4
        or any(type(value) is not int for value in (*xs, *ys))
        or any(value < 0 or value > 255 for value in (*xs, *ys))
        or xs[0] != 0
        or xs[-1] != 255
        or ys[0] != 0
        or ys[-1] != 255
        or any(left >= right for left, right in zip(xs, xs[1:]))
    ):
        raise ValueError("unsupported C519 four-point curve")
    lut = np.full(16384, -1, dtype=np.int32)
    previous_x = previous_y = 0
    t = 0.0
    step = 1.0 / 16383.0
    for sample in range(16383):
        weights = tuple(
            _c519_four_point_basis(index, 4, t) for index in range(4)
        )
        x = sum(math.trunc(64 * point * weight) for point, weight in zip(xs, weights))
        y = sum(math.trunc(64 * point * weight) for point, weight in zip(ys, weights))
        if sample and x > previous_x:
            dx, dy = x - previous_x, y - previous_y
            for offset in range(dx + 1):
                lut[previous_x + offset] = previous_y + math.trunc(offset * dy / dx)
        previous_x, previous_y = x, y
        t += step
    if previous_x < MAX_RGB14:
        dx, dy = MAX_RGB14 - previous_x, MAX_RGB14 - previous_y
        for offset in range(dx + 1):
            lut[previous_x + offset] = previous_y + math.trunc(offset * dy / dx)
    if np.any(lut < 0):
        raise ValueError("native C519 four-point LUT has unassigned entries")
    result = lut.astype(np.uint16)
    result.flags.writeable = False
    return result


@cache
def c519_lightness_lut(lightness: int = 15) -> np.ndarray:
    """Build an exact proven native 16,384-entry positive-Lightness curve."""
    if type(lightness) is not int or lightness not in _LIGHTNESS_LUT_SHA256:
        raise ValueError(f"unsupported Lightness: {lightness}")
    q = math.trunc(lightness * 250 / 100)
    result = _c519_four_point_lut(
        (0, 2, 50, 255), (0, (q + 2) & 0xFF, 50, 255),
    )
    digest = hashlib.sha256(result.astype("<u2", copy=False).tobytes()).hexdigest()
    if digest != _LIGHTNESS_LUT_SHA256[lightness]:
        raise ValueError(f"bad Lightness {lightness} LUT sha256: {digest}")
    return result


def _apply_c519_lightness(encoded: np.ndarray, lightness: int) -> np.ndarray:
    """Replay 0x702D4720: weighted scalar curve delta and upper-only clamp."""
    source = np.asarray(encoded, dtype=np.uint16)
    widened = source.astype(np.int32)
    scalar = (
        _LIGHTNESS_WEIGHT_PER_MILLE * np.sum(widened, axis=-1, dtype=np.int32)
        // 1000
    )
    delta = c519_lightness_lut(lightness)[scalar].astype(np.int32) - scalar
    return np.minimum(source.astype(np.int32) + delta[..., None], MAX_RGB14).astype(
        np.uint16
    )


def apply_c519_post_lut_color_controls(
    encoded: np.ndarray,
    *,
    saturation: int = 0,
    color_corr: tuple[int, ...] | list[int] | None = None,
    lightness: int = 0,
) -> np.ndarray:
    """Apply the exact proven C519 controls that follow the channel LUTs."""
    source = np.asarray(encoded)
    if source.ndim != 3 or source.shape[2] != 3:
        raise ValueError(f"post-LUT RGB14 shape must be HxWx3, got {source.shape}")
    if source.dtype.kind not in "ui":
        raise ValueError("post-LUT RGB14 source must use an integer dtype")
    if source.size and (int(source.min()) < 0 or int(source.max()) > MAX_RGB14):
        raise ValueError("post-LUT RGB14 source is outside [0, 16383]")
    if type(saturation) is not int or saturation not in (0, 6, 15):
        raise ValueError(f"unsupported Saturation: {saturation}")
    if color_corr is not None:
        try:
            color_corr_signature = tuple(color_corr)
        except TypeError as error:
            raise ValueError("unsupported ColorCorr") from error
        if color_corr_signature != _COLOR_CORR_RED_100:
            raise ValueError("unsupported ColorCorr")
    if saturation and color_corr is not None:
        raise ValueError("unsupported combined Saturation and ColorCorr")
    if type(lightness) is not int or lightness not in (0, 8, 13, 15):
        raise ValueError(f"unsupported Lightness: {lightness}")
    proven_combination = (
        saturation == 15 and color_corr is None and lightness == 8
    )
    if lightness and (saturation or color_corr is not None) and not proven_combination:
        raise ValueError("unsupported combined Lightness controls")

    result = source.astype(np.uint16, copy=False)
    if saturation or color_corr is not None:
        result = _apply_c519_color_controls(result, color_corr, saturation)
    if lightness:
        result = _apply_c519_lightness(result, lightness)
    return result


def apply_c519_rgb14_tail(
    corrected_x5_rgb14: np.ndarray,
    luts: np.ndarray,
    *,
    saturation: int = 0,
    color_corr: tuple[int, ...] | list[int] | None = None,
    lightness: int = 0,
) -> np.ndarray:
    """Run the shared corrected-X5 RGB14 through the exact C519 color tail."""
    return apply_c519_post_lut_color_controls(
        map_rgb14_luts(corrected_x5_rgb14, luts),
        saturation=saturation,
        color_corr=color_corr,
        lightness=lightness,
    )


def calibrate_film_base(
    linear_rgb: np.ndarray,
    film_base: Sequence[float],
) -> np.ndarray:
    """Normalize unequal RGB illumination so clear film base maps to neutral 1."""
    pixels = np.asarray(linear_rgb, dtype=np.float32)
    base = np.asarray(film_base, dtype=np.float32)
    if (
        base.shape != (3,)
        or not np.all(np.isfinite(base))
        or np.any(base <= 0)
        or np.any(base > 1)
    ):
        raise ValueError("film base must contain three finite values in (0, 1]")
    return np.clip(pixels / base, 0.0, 1.0).astype(np.float32, copy=False)


def camera_to_x5_rgb14(
    linear_rgb: np.ndarray,
    film_base: Sequence[float],
    calibration: X5Calibration,
) -> np.ndarray:
    """Map base-relative camera transmission into corrected X5 RGB14 codes."""
    transmission = calibrate_film_base(linear_rgb, film_base).astype(
        np.float64, copy=False,
    )
    density_camera = -np.log10(
        np.maximum(transmission, np.finfo(np.float64).tiny)
    )
    density_x5 = density_camera @ calibration.density_matrix.T
    if not np.all(np.isfinite(density_x5)):
        raise ValueError("X5 calibration produced non-finite density values")
    with np.errstate(over="ignore", under="ignore"):
        corrected = (
            calibration.x5_clear_base_rgb14.astype(np.float64)
            * np.power(10.0, -density_x5)
        )
    return np.rint(np.clip(corrected, 0.0, MAX_RGB14)).astype(np.uint16)


def estimate_film_base(
    linear_rgb: np.ndarray,
    *,
    rect: tuple[int, int, int, int] | None = None,
    percentile: float = 99.9,
) -> np.ndarray:
    """Estimate clear-film RGB from a patch median or a sampled high percentile."""
    pixels = np.asarray(linear_rgb, dtype=np.float32)
    if pixels.ndim != 3 or pixels.shape[2] != 3:
        raise ValueError(f"linear RGB shape must be HxWx3, got {pixels.shape}")
    if rect is not None:
        x, y, width, height = rect
        if min(x, y) < 0 or min(width, height) <= 0:
            raise ValueError("film-base rectangle must have nonnegative origin and positive size")
        patch = pixels[y:y + height, x:x + width]
        if patch.shape[:2] != (height, width):
            raise ValueError("film-base rectangle extends outside the image")
        base = np.median(patch.reshape(-1, 3), axis=0)
    else:
        if not np.isfinite(percentile) or not 50.0 <= percentile <= 100.0:
            raise ValueError("film-base percentile must be between 50 and 100")
        flat = pixels.reshape(-1, 3)
        stride = max(1, len(flat) // 1_000_000)
        base = np.percentile(flat[::stride], percentile, axis=0)
    if np.any(base <= 0) or not np.all(np.isfinite(base)):
        raise ValueError("could not estimate a finite positive film base")
    return np.asarray(base, dtype=np.float32)


def render_linear_rgb8(
    source: LinearRGB,
    luts: np.ndarray,
    *,
    film_base: Sequence[float] | None = None,
    film_base_rect: tuple[int, int, int, int] | None = None,
    film_base_percentile: float = 99.9,
    x5_calibration: X5Calibration | None = None,
    preview_x5_clear_base: Sequence[float] | None = None,
    rig_id: str | None = None,
    allow_uncalibrated_preview: bool = False,
    saturation: int = 0,
    color_corr: tuple[int, ...] | list[int] | None = None,
    lightness: int = 0,
) -> tuple[np.ndarray, np.ndarray | None]:
    """Reach corrected X5 RGB14, then apply the exact shared C519 LUT tail."""
    if x5_calibration is None and rig_id is not None:
        raise ValueError("rig ID applies only with an X5 calibration")
    if x5_calibration is not None and preview_x5_clear_base is not None:
        raise ValueError(
            "X5 calibration and preview X5 clear base are mutually exclusive"
        )
    preview_base = None
    if preview_x5_clear_base is not None:
        try:
            preview_base = np.asarray(preview_x5_clear_base, dtype=np.float64)
        except (TypeError, ValueError) as error:
            raise ValueError(
                "preview X5 clear base must contain three numeric values"
            ) from error
        if (
            preview_base.shape != (3,)
            or not np.all(np.isfinite(preview_base))
            or np.any(preview_base < 0)
            or np.any(preview_base > MAX_RGB14)
        ):
            raise ValueError(
                "preview X5 clear base must contain three finite values in [0, 16383]"
            )
    if source.space == "scanner-x5-rgb14":
        if x5_calibration is not None:
            raise ValueError("already-corrected X5 input cannot take an X5 calibration")
        if preview_base is not None:
            raise ValueError(
                "already-corrected X5 input cannot take a preview X5 clear base"
            )
        if film_base is not None or film_base_rect is not None:
            raise ValueError("already-corrected X5 input cannot take film-base options")
        rgb14 = np.rint(source.pixels * MAX_RGB14).astype(np.uint16)
        encoded = apply_c519_rgb14_tail(
            rgb14,
            luts,
            saturation=saturation,
            color_corr=color_corr,
            lightness=lightness,
        )
        return (encoded >> 6).astype(np.uint8), None

    if x5_calibration is not None:
        if not isinstance(rig_id, str) or not rig_id.strip():
            raise ValueError("X5 calibration requires an explicit nonempty rig ID")
        if rig_id != x5_calibration.rig_id:
            raise ValueError(
                f"X5 calibration rig ID {x5_calibration.rig_id!r} "
                f"does not match caller rig ID {rig_id!r}"
            )
        if source.space != x5_calibration.source_space:
            raise ValueError(
                f"X5 calibration source space {x5_calibration.source_space!r} "
                f"does not match input space {source.space!r}"
            )
        if source.metadata.get("adapter") != x5_calibration.source_adapter:
            raise ValueError(
                f"X5 calibration source adapter {x5_calibration.source_adapter!r} "
                f"does not match input adapter {source.metadata.get('adapter')!r}"
            )
        preprocessing_revision = source.metadata.get("preprocessing_revision")
        linear_tiff_prefix = f"{LINEAR_TIFF_PREPROCESSING_REVISION}/"
        if (
            source.metadata.get("adapter") == "linear-tiff"
            and (
                not isinstance(preprocessing_revision, str)
                or not preprocessing_revision.startswith(linear_tiff_prefix)
                or preprocessing_revision == linear_tiff_prefix
            )
        ):
            raise ValueError(
                "X5 calibration with linear TIFF input requires an explicit "
                "upstream preprocessing revision"
            )
        if (
            source.metadata.get("adapter") == "dng-linearraw"
            and (
                not isinstance(
                    source.metadata.get("upstream_preprocessing_revision"), str,
                )
                or not source.metadata["upstream_preprocessing_revision"]
            )
        ):
            raise ValueError(
                "X5 calibration with LinearRaw DNG input requires an explicit "
                "upstream preprocessing revision"
            )
        if (
            preprocessing_revision != x5_calibration.preprocessing_revision
        ):
            raise ValueError(
                "X5 calibration preprocessing revision "
                f"{x5_calibration.preprocessing_revision!r} does not match input "
                f"revision {preprocessing_revision!r}"
            )
        if (
            source.space in {"camera-isolated", "camera-native"}
            and source.metadata.get("camera_model") != x5_calibration.camera_model
        ):
            raise ValueError(
                f"X5 calibration camera model {x5_calibration.camera_model!r} "
                f"does not match input camera model "
                f"{source.metadata.get('camera_model')!r}"
            )
        if (
            source.space == "camera-isolated"
            and source.metadata.get("method") != x5_calibration.raw_method
        ):
            raise ValueError(
                f"X5 calibration raw method {x5_calibration.raw_method!r} "
                f"does not match input raw method {source.metadata.get('method')!r}"
            )

    if film_base is not None and film_base_rect is not None:
        raise ValueError(
            "film-base values and film-base rectangle are mutually exclusive"
        )
    if (
        x5_calibration is not None
        and film_base is None
        and film_base_rect is None
    ):
        raise ValueError("X5 calibration requires an explicit measured film base")
    if (
        preview_base is not None
        and film_base is None
        and film_base_rect is None
    ):
        raise ValueError(
            "base-anchored X5 preview requires an explicit measured film base"
        )
    if (
        film_base is None
        and film_base_rect is None
        and not allow_uncalibrated_preview
    ):
        raise ValueError(
            "whole-frame film-base estimation is uncalibrated and requires "
            "explicit preview opt-in"
        )

    base = (
        np.asarray(film_base, dtype=np.float32)
        if film_base is not None
        else estimate_film_base(
            source.pixels,
            rect=film_base_rect,
            percentile=film_base_percentile,
        )
    )
    if x5_calibration is not None:
        rgb14 = camera_to_x5_rgb14(source.pixels, base, x5_calibration)
    else:
        # Compatibility preview only: neutral base-relative transmission is not
        # the corrected X5 coordinate expected by the C519 serializer tables.
        calibrated = calibrate_film_base(source.pixels, base)
        endpoint = MAX_RGB14 if preview_base is None else preview_base
        rgb14 = np.rint(calibrated * endpoint).astype(np.uint16)
    encoded = apply_c519_rgb14_tail(
        rgb14,
        luts,
        saturation=saturation,
        color_corr=color_corr,
        lightness=lightness,
    )
    return (encoded >> 6).astype(np.uint8), base
