"""Measure relative CFA responses in a public three-exposure Sony negative.

Run python3 -m research.sony_bands ARW_DIRECTORY [LOCAL_FPRC]. The optional
sidecar supplies only a generic Sony sensitivity curve for an illustrative
comparison. It cannot identify the fixture light, the rig or its wavelengths.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from flexcolor.input_adapters import _crop_geometry, _raw_camera_model, _raw_levels
from research.unpaired_spectra import _NM, _curves


_SOURCE = "https://github.com/rohanpandula/TriRGB/releases/tag/negpy-rgb-sample-1"
_HASHES = {
    "DSC00448.ARW": "b6796a6977b04504a268061a2c96a9ae4d09a5588a85e9046e967b301df2ea61",
    "DSC00449.ARW": "42a74335c2645aad1c2af684724e5a265b220ef3d78008a7daca403ac0ecfa0b",
    "DSC00450.ARW": "07cfbe42172f81e20b008e440a161a5275ae03df28e0e159d09e0b0378a74af7",
}
_TILE = 48
_BLACK = 512
_NOMINAL = 16380
_CAMERA = 15360
_WAVELENGTHS = [665, 525, 455]


def _tile_means(mosaic):
    """Average the RGGB sites separately, combining green at equal weight."""
    h, w = mosaic.shape
    if h % _TILE or w % _TILE:
        raise ValueError("expected whole 48-pixel tiles")
    cells = mosaic.reshape(h//_TILE, _TILE//2, 2, w//_TILE, _TILE//2, 2)
    sites = cells.mean(axis=(1, 4)).transpose(0, 2, 1, 3).reshape(h//_TILE, w//_TILE, 4)
    # Average before subtraction. Negative fluctuations around the black
    # pedestal must not be truncated, especially in the less sensitive sites.
    return np.stack([sites[..., 0], sites[..., 1:3].mean(axis=2), sites[..., 3]], axis=-1)


def _read(path, axis):
    with path.open("rb") as f:
        digest = hashlib.sha256()
        for chunk in iter(lambda: f.read(1024*1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != _HASHES[path.name]:
        raise ValueError("incorrect Sony sample SHA-256")
    import rawpy

    if _raw_camera_model(path) != "sony ilce-7cr":
        raise ValueError("expected a Sony ILCE-7CR")
    with rawpy.imread(str(path)) as raw:
        c = _crop_geometry(raw)
        if ((c["top"], c["left"], c["height"], c["width"]) != (20, 32, 6336, 9504)
                or bytes(raw.color_desc) != b"RGBG" or raw.raw_pattern.tolist() != [[0, 1], [3, 2]]
                or _raw_levels(raw) != ((_BLACK,)*4, (_CAMERA,)*4)
                or raw.white_level != _NOMINAL):
            raise ValueError("unexpected Sony mosaic, alignment or levels")
        pixels = raw.raw_image[20:20+6336, 32:32+9504]
        means = _tile_means(pixels) - _BLACK
        if np.median(means, axis=(0, 1)).argmax() != axis:
            raise ValueError("fixture order disagrees with dominant channel")
        stats = {
            "name": path.name, "sha256": digest.hexdigest(), "dominant": "RGB"[axis],
            "peak_dn": int(pixels.max()), "at_or_above_camera_white": int((pixels >= _CAMERA).sum()),
            "at_or_below_black_pedestal": int((pixels <= _BLACK).sum()),
        }
        if stats["at_or_above_camera_white"]:
            raise ValueError("clipped Sony fixture")
    return means, stats


def _profile(settings):
    with Path(settings).open("rb") as stream:
        data = stream.read(2**20 + 1)
    if len(data) > 2**20 or data.count(b"dnamekSony Camera") != 1:
        raise ValueError("expected local generic Sony settings")
    sensor = _curves(data, b"spectralSensitivities", 3)
    bands = np.array([np.interp(_WAVELENGTHS, _NM, channel) for channel in sensor])
    if np.min(np.diag(bands)) <= 0:
        raise ValueError("invalid generic Sony diagonal")
    return bands / np.diag(bands)


def _score(matrix, observed, truth):
    if np.linalg.matrix_rank(matrix) < 3:
        raise ValueError("band matrix lacks three independent responses")
    prediction = np.linalg.solve(matrix, observed.T).T
    if not np.allclose(prediction @ matrix.T, observed, atol=1e-12, rtol=1e-12):
        raise ValueError("band inversion did not reconstruct its input")
    error = np.abs(prediction / truth - 1) * 100
    return {
        "median_pct": np.median(error, axis=0).round(5).tolist(),
        "p95_pct": np.percentile(error, 95, axis=0).round(5).tolist(),
        "max_pct": error.max(axis=0).round(5).tolist(),
        "nonpositive_predictions": (prediction <= 0).sum(axis=0).tolist(),
    }


def _evaluate(signals, comparison=None):
    """Rows index Sony R, G, B. Columns index the isolated light exposures."""
    if (signals.ndim != 4 or signals.shape[-2:] != (3, 3)
            or not np.all(np.isfinite(signals))):
        raise ValueError("expected finite (height, width, 3, 3) tile data")
    dominant = np.diagonal(signals, axis1=2, axis2=3)
    usable = (dominant.min(axis=-1) > .01) & (dominant.max(axis=-1) < .9)
    left_side = np.arange(signals.shape[1]) < signals.shape[1]//2
    train, test = usable & left_side, usable & ~left_side
    if not train.any() or not test.any():
        raise ValueError("need usable tiles in both halves")

    def response(mask):
        return np.median(signals[mask] / dominant[mask, None, :], axis=0)

    matrix = response(train)
    # This is the sum of independent measured channels, never M @ truth.
    # Only the left half informs the fitted inverse. No image registration
    # is necessary for this arithmetic test on the same sensor coordinates.
    mixed = signals[test].sum(axis=-1)
    truth = dominant[test]
    result = {
        "left_tiles": int(train.sum()), "right_tiles": int(test.sum()),
        "excluded": int((~usable).sum()),
        "left_response": matrix.round(8).tolist(),
        "right_response_diagnostic": response(test).round(8).tolist(),
        "condition_2": round(float(np.linalg.cond(matrix)), 7),
        "synthetic_sum_peak": mixed.max(axis=0).round(7).tolist(),
        "right_errors": _score(matrix, mixed, truth),
        "right_without_separation": _score(np.eye(3), mixed, truth),
    }
    if comparison is not None:
        result["generic_sony_scenario"] = {
            "assumed_impulses_nm": _WAVELENGTHS,
            "assumption": "Linear interpolation at illustrative wavelengths. Actual lamp spectrum unknown.",
            "response": comparison.round(8).tolist(),
            "right_errors": _score(comparison, mixed, truth),
        }
    return result


def report(folder, settings=None):
    frames, stats = zip(*(_read(Path(folder)/name, i) for i, name in enumerate(_HASHES)))
    signals = np.stack(frames, axis=-1)
    comparison = _profile(settings) if settings is not None else None
    result = _evaluate(signals / (_NOMINAL-_BLACK), comparison)
    alternate = _evaluate(signals / (_CAMERA-_BLACK))
    return {
        "source": _SOURCE, "files": list(stats),
        "scope": "One real negative, three separate exposures. The three sensor triplets are summed synthetically.",
        "limits": "Relative channel responses only. No simultaneous or empty exposure, absolute transmission, spectral identification, white light or X5 calibration. No independent scene.",
        "measurement": "48x48 active RGGB tile means less black, divided by nominal span. Require all diagonal entries strictly between 0.01 and 0.90. Pedestal counts include noise and are retained.",
        "model": "Median ratio to each exposure's dominant channel. Rows are sensor RGB, columns are exposures. Fit on left only. Report absolute percent error of recovered right diagonal signals, in RGB order.",
        "active_hw": [6336, 9504], "tile_hw": [_TILE, _TILE],
        "black_dn": _BLACK, "nominal_white_dn": _NOMINAL, "camera_white_dn": _CAMERA,
        "nominal_span": result,
        "camera_span_check": {k: alternate[k] for k in ("left_tiles", "right_tiles", "right_errors")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("settings", type=Path, nargs="?")
    print(json.dumps(report(**vars(parser.parse_args())), allow_nan=False, indent=2))
