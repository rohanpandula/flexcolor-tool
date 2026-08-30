"""Shared calibrated-linear-RGB contract and FlexColor inversion boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import numpy as np


MAX_RGB14 = 16383
_LINEAR_SPACES = frozenset((
    "camera-isolated",
    "camera-native",
    "linear-rgb",
    "scanner-x5-rgb14",
))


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
) -> tuple[np.ndarray, np.ndarray]:
    """Calibrate once, quantize to FlexColor RGB14, and apply the shared LUT tail."""
    base = (
        np.asarray(film_base, dtype=np.float32)
        if film_base is not None
        else estimate_film_base(
            source.pixels,
            rect=film_base_rect,
            percentile=film_base_percentile,
        )
    )
    calibrated = calibrate_film_base(source.pixels, base)
    rgb14 = np.rint(calibrated * MAX_RGB14).astype(np.uint16)
    encoded = map_rgb14_luts(rgb14, luts)
    return (encoded >> 6).astype(np.uint8), base
