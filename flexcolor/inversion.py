"""Shared linear-RGB contract and the corrected-X5 inversion boundary."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np


MAX_RGB14 = 16383
X5_CALIBRATION_SCHEMA = "flexcolor-camera-to-x5-density"
X5_CALIBRATION_VERSION = 4
X5_MEASUREMENT_SCHEMA = "flexcolor-camera-to-x5-measurements"
X5_MEASUREMENT_VERSION = 2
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
    rig_id: str | None = None,
    allow_uncalibrated_preview: bool = False,
) -> tuple[np.ndarray, np.ndarray | None]:
    """Reach corrected X5 RGB14, then apply the exact shared C519 LUT tail."""
    if x5_calibration is None and rig_id is not None:
        raise ValueError("rig ID applies only with an X5 calibration")
    if source.space == "scanner-x5-rgb14":
        if x5_calibration is not None:
            raise ValueError("already-corrected X5 input cannot take an X5 calibration")
        if film_base is not None or film_base_rect is not None:
            raise ValueError("already-corrected X5 input cannot take film-base options")
        rgb14 = np.rint(source.pixels * MAX_RGB14).astype(np.uint16)
        encoded = map_rgb14_luts(rgb14, luts)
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
        if (
            source.metadata.get("preprocessing_revision")
            != x5_calibration.preprocessing_revision
        ):
            raise ValueError(
                "X5 calibration preprocessing revision "
                f"{x5_calibration.preprocessing_revision!r} does not match input "
                f"revision {source.metadata.get('preprocessing_revision')!r}"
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
    if x5_calibration is None:
        # Compatibility preview only: neutral base-relative transmission is not
        # the corrected X5 coordinate expected by the C519 serializer tables.
        calibrated = calibrate_film_base(source.pixels, base)
        rgb14 = np.rint(calibrated * MAX_RGB14).astype(np.uint16)
    else:
        rgb14 = camera_to_x5_rgb14(source.pixels, base, x5_calibration)
    encoded = map_rgb14_luts(rgb14, luts)
    return (encoded >> 6).astype(np.uint8), base
