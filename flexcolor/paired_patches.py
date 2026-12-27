"""Measure one camera/scanner pair and check a fitted X5 profile on separate patches."""

from __future__ import annotations

import filecmp
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .auto_input import load_auto_input, load_linear_source
from .inversion import (
    MAX_RGB14, camera_to_x5_rgb14, fit_x5_calibration, load_x5_calibration,
    save_x5_calibration, validate_x5_source,
)


def _unique_fields(items):
    fields = dict(items)
    if len(fields) != len(items):
        raise ValueError("duplicate field in patch manifest")
    return fields


def _read_manifest(path, checking):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    required = {"camera", "scanner", "rig_id", "base", "holdout"}
    if not isinstance(data, dict):
        raise ValueError("expected a patch manifest object")
    if checking and "train" in data:
        raise ValueError("omit train when checking an existing calibration")
    if not checking:
        required.add("train")
    if set(data) - {"preprocessing_revision"} != required:
        raise ValueError(f"expected fields {sorted(required)} and optional preprocessing_revision")
    for key in ("camera", "scanner", "rig_id", "preprocessing_revision"):
        if key in data and (not isinstance(data[key], str) or not data[key].strip()):
            raise ValueError(f"{key} must be a nonempty string")
    if not checking and (not isinstance(data["train"], list) or len(data["train"]) < 3):
        raise ValueError("train requires at least three paired patches")
    if not isinstance(data["holdout"], list) or not data["holdout"]:
        raise ValueError("holdout requires at least one separate pair")
    pairs = [data["base"], *data.get("train", []), *data["holdout"]]
    if any(not isinstance(pair, dict) or set(pair) != {"camera", "scanner"} for pair in pairs):
        raise ValueError("each pair needs a camera rectangle and a scanner rectangle")
    return data, pairs


def _measure(pixels, pairs, side):
    """Return one row for clear film, then training rows, then holdout rows."""
    height, width = pixels.shape[:2]
    ceiling = 1 if side == "camera" else MAX_RGB14
    boxes, samples = [], []
    for i, pair in enumerate(pairs):
        rect = pair[side]
        label = f"{side} patch {i} (0 is the base)"
        if (not isinstance(rect, list) or len(rect) != 4
                or any(type(n) is not int for n in rect)):
            raise ValueError(f"{label} requires integer [x, y, width, height]")
        x, y, w, h = rect
        if min(x, y) < 0 or min(w, h) < 1 or x + w > width or y + h > height:
            raise ValueError(f"{label} outside image or empty")
        if any(x < x1 and x + w > x0 and y < y1 and y + h > y0 for x0, y0, x1, y1 in boxes):
            raise ValueError(f"{label} overlaps another patch")
        boxes.append((x, y, x + w, y + h))
        patch = pixels[y:y+h, x:x+w]
        if patch.min() <= 0 or patch.max() >= ceiling:
            raise ValueError(f"{label} contains clipped samples")
        median = np.median(patch, axis=(0, 1))
        samples.append(median if side == "camera" else np.rint(median).astype(np.int64))
    values = np.asarray(samples)
    if np.any(values[1:] > values[0]):
        raise ValueError(f"{side} patch median exceeds measured clear film")
    if len(np.unique(values, axis=0)) != len(values):
        raise ValueError(f"duplicate {side} patch medians")
    return values


def _camera_step(metadata):
    """Output code spacing before conversion to normalized float32."""
    if metadata["adapter"] == "rawpy-linear" or metadata.get("sample_dtype") == "uint16":
        return 1 / 65535
    if metadata.get("sample_format") == "unsigned-integer":
        return 1 / (np.asarray(metadata["white_level"]) - metadata["black_level"])
    return 0.0


def _training_condition(rows, step, side):
    """Require three directions distinguishable above input rounding error.

    Both the measured base and each training value can move by half a code.
    Bound the absolute log error for each, then use the Frobenius norm as
    an upper bound on the perturbation of any singular value. This guard
    addresses numerical resolution only. It cannot bound sensor noise.
    """
    values = np.asarray(rows, dtype=np.float64)
    relative = (0.5 * step) / values
    if side == "camera":
        relative += np.finfo(np.float32).eps
    if np.max(relative) >= 1:
        raise ValueError(f"{side} patches have insufficient precision near zero")
    error = -np.log1p(-relative)
    uncertainty = np.linalg.norm(error[1:] + error[0])
    singular = np.linalg.svd(-np.log(values[1:] / values[0]), compute_uv=False)
    if singular[-1] <= uncertainty:
        raise ValueError(
            f"{side} training densities cannot resolve rank 3 at input precision. "
            "Choose independent colored patches"
        )
    return float(singular[0] / singular[-1])


def _score(camera, scanner, base, calibration):
    predicted = camera_to_x5_rgb14(camera, base, calibration).astype(np.int64)
    if predicted.min() == 0 or predicted.max() == MAX_RGB14:
        raise ValueError("calibration predicts clipped RGB14 values")
    residual = predicted - scanner
    return {
        "count": len(camera), "camera_linear_rgb": camera.tolist(),
        "measured_rgb14": scanner.tolist(), "predicted_rgb14": predicted.tolist(),
        "residual_rgb14": residual.tolist(),
        "rmse_rgb14": float(np.sqrt(np.mean(residual ** 2))),
        "max_abs_error_rgb14": int(np.abs(residual).max()),
    }


def _publish(path, calibration):
    # The shared writer replaces its target. Use a private staging directory
    # and a no-replace link so a racing creation or dangling symlink wins.
    with TemporaryDirectory(dir=path.parent) as stage:
        ready = Path(stage) / "calibration.json"
        save_x5_calibration(ready, calibration)
        os.link(ready, path)


def _run(manifest, out, check):
    data, pairs = _read_manifest(manifest, checking=check is not None)
    camera = manifest.parent / data["camera"]
    scanner = manifest.parent / data["scanner"]
    if scanner.suffix.lower() not in (".fff", ".tif", ".tiff"):
        raise ValueError("scanner requires direct FFF or corrected X5 RGB14 TIFF")
    if filecmp.cmp(camera, scanner, shallow=False):
        raise ValueError("camera and scanner inputs must be distinct")
    source = load_linear_source(
        camera, input_space="linear-rgb" if camera.suffix.lower() in (".tif", ".tiff") else None,
        preprocessing_revision=data.get("preprocessing_revision"),
    )
    metadata = source.metadata
    if metadata["adapter"] in ("linear-tiff", "dng-linearraw") and "preprocessing_revision" not in data:
        raise ValueError("TIFF or LinearRaw DNG requires a preprocessing_revision")
    if check is not None:
        calibration = load_x5_calibration(check)
        validate_x5_source(source, calibration, data["rig_id"])
    cam = _measure(source.pixels, pairs, "camera")
    camera_space = source.space
    del source  # Avoid keeping two full-resolution rasters alive.
    space = None if scanner.suffix.lower() == ".fff" else "scanner-x5-rgb14"
    pixels, scanner_space = load_auto_input(scanner, input_space=space)
    ref = _measure(pixels, pairs, "scanner")

    split = 1 + len(data.get("train", []))
    report = {
        "status": "checked" if check is not None else "analyzed",
        "exact": False, "output": None,
        "scope": "One image pair. Holdout results do not establish accuracy on other frames.",
        "rig_id": data["rig_id"], "camera_space": camera_space, "scanner_space": scanner_space,
        "preprocessing_revision": metadata["preprocessing_revision"],
        "camera_film_base_rgb": cam[0].tolist(), "measured_clear_rgb14": ref[0].tolist(),
    }
    if check is None:
        report["density_condition"] = {
            "camera": _training_condition(cam[:split], _camera_step(metadata), "camera"),
            "scanner": _training_condition(ref[:split], 1, "scanner"),
        }
        fit = fit_x5_calibration(
            cam[1:split], ref[1:split], cam[0], ref[0],
            rig_id=data["rig_id"], source_space=camera_space, source_adapter=metadata["adapter"],
            camera_model=metadata.get("camera_model"),
            preprocessing_revision=metadata["preprocessing_revision"],
        )
        calibration = fit.calibration
        report["train_density_rmse"] = fit.density_rmse
        report["train"] = _score(cam[1:split], ref[1:split], cam[0], calibration)

    model_base = calibration.x5_clear_base_rgb14.astype(np.int64)
    report["model_clear_rgb14"] = model_base.tolist()
    report["clear_residual_rgb14"] = (model_base - ref[0]).tolist()
    report["holdout"] = _score(cam[split:], ref[split:], cam[0], calibration)
    if out is not None:
        _publish(out, calibration)
        report.update(status="calibration written", output=str(out))
    return report


def run_paired_patches(manifest, out=None, *, check=None):
    """Fit or check one image pair. Only explicit output publishes a new v4 file."""
    if out is not None and check is not None:
        raise ValueError("check and output are mutually exclusive")
    try:
        path = Path(out) if out is not None else None
        if path and os.path.lexists(path):
            raise ValueError(f"output already exists: {path}")
        return _run(Path(manifest), path, check)
    except (OSError, TypeError, OverflowError, np.linalg.LinAlgError) as exc:
        raise ValueError(f"cannot calibrate patches: {exc}") from exc
