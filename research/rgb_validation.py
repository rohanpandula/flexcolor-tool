"""Estimate a three-light response from Bayer flats and test on independent frames.

The matrix rows are camera RGB. Columns are lamp exposures R, G, B.
Summing three measured exposures is an arithmetic test, not another photo.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from flexcolor.input_adapters import _crop_geometry, _raw_camera_model, _raw_layout, _raw_levels
from research.sony_bands import _score


def read_tiles(path, tile=64):
    """Measure before demosaic, subtract each pedestal after averaging sites."""
    import rawpy
    if tile < 2 or tile % 2:
        raise ValueError("expected even Bayer tile")
    model = _raw_camera_model(path)
    with rawpy.imread(str(path)) as raw:
        return measure_raw(raw, model, tile)


def measure_raw(raw, model, tile=64):
    """Read the same tile statistics from an already open rawpy object."""
    c = _crop_geometry(raw)
    layout = _raw_layout(raw, c)
    black, white = map(np.asarray, _raw_levels(raw))
    if np.any(white <= black):
        raise ValueError("invalid raw levels")
    y, x = c["top"], c["left"]
    h, w = c["height"] // tile, c["width"] // tile
    if min(h, w) == 0:
        raise ValueError("crop smaller than a tile")
    block = raw.raw_image[y:y+h*tile, x:x+w*tile].reshape(h, tile//2, 2, w, tile//2, 2)
    sites = block.mean(axis=(1, 4))
    maxima = block.max(axis=(1, 4))
    planes = []
    clipped = np.zeros((h, w), bool)
    for axis in "rgb":
        values = []
        for row, col in layout["positions"][axis]:
            code = layout["pattern"][row][col]
            amplitude = sites[:, row, :, col] - black[code]
            values.append(amplitude / (white[code] - black[code]))
            clipped |= maxima[:, row, :, col] >= white[code]
        planes.append(np.mean(values, axis=0))
    signals = np.stack(planes, axis=-1)
    median = np.median(signals, axis=(0, 1))
    info = dict(camera=model, tile=tile, black=black.tolist(), white=white.tolist(),
                crop=c, median_rgb=median.tolist(), dominant="RGB"[median.argmax()],
                clipped_tiles=int(clipped.sum()), tiles=int(clipped.size))
    return signals, clipped, info


def frame_tiles(exposures):
    """Accept exactly R, G, B. Keep whole central tiles with headroom on every site."""
    if len(exposures) != 3:
        raise ValueError("one exposure per light is required")
    data, flags, info = zip(*exposures)
    if len({(m["camera"], m["tile"], tuple(sorted(m["crop"].items()))) for m in info}) != 1:
        raise ValueError("different cameras, tile sizes or crops")
    stack = np.stack(data, axis=-1)
    h, w = stack.shape[:2]
    if min(h, w) < 5 or stack.shape != (h, w, 3, 3) or not np.isfinite(stack).all():
        raise ValueError("expected finite (rows, columns, RGB, light) tile means")
    center = np.s_[h//5:h-h//5, w//5:w-w//5]
    signals = stack[center]
    clipped = np.stack(flags, axis=-1)[center]
    dominant = np.diagonal(signals, axis1=-2, axis2=-1)
    typical = np.median(signals, axis=(0, 1))
    order = "".join("RGB"[i] for i in typical.argmax(axis=0))
    valid = np.all((dominant > .01) & (dominant < .90) & ~clipped, axis=-1)
    if order != "RGB" and valid.any():
        raise ValueError("expected R, G, B capture order")
    report = {"camera": info[0]["camera"], "measured_order": order,
              "center_tiles": int(valid.size), "usable_tiles": int(valid.sum()),
              "center_clipped_tiles_by_light": clipped.sum(axis=(0, 1)).tolist(),
              "center_diagonal": np.diag(typical).round(6).tolist()}
    if valid.any():
        matrix = np.median(signals[valid]/dominant[valid, None, :], axis=0)
        report["channels_by_light"] = matrix.round(8).tolist()
    return report, signals[valid]


def score_split(training, held_out, comparisons=None):
    """Fit the median frame matrix. Weight every test tile equally when scoring."""
    fitted = [f["channels_by_light"] for f in training if f["usable_tiles"]]
    usable = [(r, s) for r, s in held_out if r["usable_tiles"]]
    if not fitted or not usable:
        raise ValueError("need usable frames on both sides of the split")
    if len({r["camera"] for r in training + [r for r, _ in held_out]}) != 1:
        raise ValueError("fit separately for each camera")
    matrix = np.median(fitted, axis=0)
    stacked = np.concatenate([s for _, s in usable])
    observed = stacked.sum(axis=-1)
    truth = np.diagonal(stacked, axis1=1, axis2=2)
    refs = np.asarray([r["channels_by_light"] for r, _ in usable])
    mask = ~np.eye(3, dtype=bool)
    def compare(m):
        return {"mean_abs_offdiag_error_pp": round(float(np.mean(abs(refs-m)[:, mask])*100), 5),
                **_score(m, observed, truth)}
    return {
        "train_frames": len(fitted), "test_frames": len(usable),
        "excluded_train": len(training)-len(fitted), "excluded_test": len(held_out)-len(usable),
        "test_tiles": len(stacked), "sum_over_one_fraction": round(float((observed > 1).any(axis=1).mean()), 6),
        "matrix_rgb_by_light": matrix.round(8).tolist(),
        "condition_2": round(float(np.linalg.cond(matrix)), 5),
        "test_median_matrix_diagnostic": np.median(refs, axis=0).round(8).tolist(),
        "fit": compare(matrix), "no_separation": compare(np.eye(3)),
        "other_models": {k: compare(np.asarray(m)) for k, m in (comparisons or {}).items()},
    }


def analyze(manifest, reader=read_tiles):
    """Manifest entries have id, split ('train'/'test') and rgb keys R, G, B."""
    rows, train, test, seen = [], [], [], set()
    seen_ids, fingerprints = set(), set()
    for record in manifest:
        paths = [Path(record["rgb"][ch]).resolve() for ch in "RGB"]
        if len(set(paths)) != 3 or seen.intersection(paths):
            raise ValueError("repeated exposure in split")
        seen.update(paths)
        if record["id"] in seen_ids:
            raise ValueError("repeated frame id")
        seen_ids.add(record["id"])
        exposures = [reader(p) for p in paths]
        for samples, mask, _ in exposures:
            digest = hashlib.sha256(np.asarray(samples, dtype="<f8").tobytes())
            digest.update(np.asarray(mask, dtype=bool).tobytes())
            if digest.digest() in fingerprints:
                raise ValueError("repeated tile data in split")
            fingerprints.add(digest.digest())
        report, signals = frame_tiles(exposures)
        rows.append(dict(id=record["id"], split=record["split"], **report))
        if record["split"] == "train":
            train.append(report)
        elif record["split"] == "test":
            test.append((report, signals))
        else:
            raise ValueError("unknown split")
    comparisons = {}
    if train and train[0]["camera"] == "sony ilce-7cr":
        data = json.loads(Path(__file__).with_name("spectral_station.json").read_text())
        comparisons = {key: data[key]["channels_by_lights"] for key in ("generic_sony", "weta_proxy")}
        old = json.loads(Path(__file__).with_name("sony_bands.json").read_text())
        comparisons["earlier_triplet"] = old["nominal_span"]["left_response"]
    return {"frames": rows, "metrics": score_split(train, test, comparisons)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    print(json.dumps(analyze(json.loads(parser.parse_args().manifest.read_text())),
                     allow_nan=False, indent=2))
