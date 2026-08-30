"""Shared linear-RGB contract and the corrected-X5 inversion boundary."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np


MAX_RGB14 = 16383
X5_CALIBRATION_SCHEMA = "flexcolor-camera-to-x5-density"
X5_CALIBRATION_VERSION = 1
_LINEAR_SPACES = frozenset((
    "camera-isolated",
    "camera-native",
    "linear-rgb",
    "scanner-x5-rgb14",
))


@dataclass(frozen=True)
class X5Calibration:
    """Versioned zero-intercept camera-density to corrected-X5 transform."""

    version: int
    density_matrix: np.ndarray
    x5_clear_base_rgb14: np.ndarray

    def __post_init__(self):
        if type(self.version) is not int or self.version != X5_CALIBRATION_VERSION:
            raise ValueError(
                f"X5 calibration version must be {X5_CALIBRATION_VERSION}"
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


def load_x5_calibration(path: str | Path) -> X5Calibration:
    """Load the exact version-1 JSON calibration schema, rejecting extensions."""
    path = Path(path)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read X5 calibration {path}: {error}") from error
    if not isinstance(document, dict):
        raise ValueError("X5 calibration must be a JSON object")
    required = {
        "schema", "version", "density_matrix", "x5_clear_base_rgb14",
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
    if document["schema"] != X5_CALIBRATION_SCHEMA:
        raise ValueError(
            f"X5 calibration schema must be {X5_CALIBRATION_SCHEMA!r}"
        )
    return X5Calibration(
        version=document["version"],
        density_matrix=document["density_matrix"],
        x5_clear_base_rgb14=document["x5_clear_base_rgb14"],
    )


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


def calibrate_film_base(
    linear_rgb: np.ndarray,
    film_base: Sequence[float],
) -> np.ndarray:
    """Normalize unequal RGB illumination so clear film base maps to neutral 1."""
    pixels = np.asarray(linear_rgb, dtype=np.float32)
    base = np.asarray(film_base, dtype=np.float32)
    if base.shape != (3,) or not np.all(np.isfinite(base)) or np.any(base <= 0):
        raise ValueError("film base must contain three finite positive values")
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
) -> tuple[np.ndarray, np.ndarray | None]:
    """Reach corrected X5 RGB14, then apply the exact shared C519 LUT tail."""
    if source.space == "scanner-x5-rgb14":
        if x5_calibration is not None:
            raise ValueError("already-corrected X5 input cannot take an X5 calibration")
        if film_base is not None or film_base_rect is not None:
            raise ValueError("already-corrected X5 input cannot take film-base options")
        rgb14 = np.rint(source.pixels * MAX_RGB14).astype(np.uint16)
        encoded = map_rgb14_luts(rgb14, luts)
        return (encoded >> 6).astype(np.uint8), None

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

    base = (
        np.asarray(film_base, dtype=np.float32)
        if film_base is not None
        else estimate_film_base(
            source.pixels,
            rect=film_base_rect,
            percentile=film_base_percentile,
        )
    )
    if x5_calibration is None:
        # Compatibility preview only: neutral base-relative transmission is not
        # the corrected X5 coordinate expected by the C519 serializer tables.
        calibrated = calibrate_film_base(source.pixels, base)
        rgb14 = np.rint(calibrated * MAX_RGB14).astype(np.uint16)
    else:
        rgb14 = camera_to_x5_rgb14(source.pixels, base, x5_calibration)
    encoded = map_rgb14_luts(rgb14, luts)
    return (encoded >> 6).astype(np.uint8), base
