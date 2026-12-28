"""Check a scanner-preview hypothesis on four archived 3F files.

The estimator takes RGB14 and returns RGB14. It discards incomplete bottom
and right blocks. Factor selection is separate. For existing 3Fs prefer the
actual embedded IFD2 raster, especially where the source has low-bit residues.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np

from flexcolor.auto_levels import auto_levels
from flexcolor.scanner_fff import read_scanner_fff
from research.auto_level_histories import PUBLIC, sha256, controls


def _box(pixels, side):
    h, w = pixels.shape[:2]
    shape = (h // side, side, w // side, side, 3)
    sums = pixels.reshape(shape).sum(axis=(1, 3), dtype=np.uint32)
    return (sums // (side * side)).astype(np.uint16)


def reduce_rgb14(pixels, factor):
    """Simulate measured 4x or 8x reduction of top-left aligned RGB14 codes."""
    a = np.asarray(pixels)
    if type(factor) is not int or factor not in (4, 8):
        raise ValueError("expected preview factor 4 or 8")
    if (
        a.ndim != 3
        or a.shape[2] != 3
        or min(a.shape[:2]) < factor
        or a.dtype.kind not in "iu"
        or a.min() < 0
        or a.max() > 16383
    ):
        raise ValueError("expected an RGB14 raster with at least one complete block")
    h, w = a.shape[:2]
    area = a[: h - h % factor, : w - w % factor]
    # In the 8x examples, reducing by 2 first and 4 last preserves a
    # different set of low bits than a direct 8x mean or three 2x passes.
    return _box(_box(area, 2) if factor == 8 else area, 4)


def _check(path):
    scan = read_scanner_fff(path, validate_14bit=False)
    src, dst = scan.pixels_u14, scan.preview_rgb16
    h, w = dst.shape[:2]
    factors = [f for f in (4, 8) if (scan.height // f, scan.width // f) == (h, w)]
    if len(factors) != 1:
        raise ValueError("unexpected preview dimensions")
    factor = factors[0]
    crop = src[: h * factor, : w * factor]
    truth = dst >> 2
    reduced = reduce_rgb14(src, factor)
    repeated = _box(_box(crop, 2), 2)
    if factor == 8:
        repeated = _box(repeated, 2)
    errors = np.abs(reduced.astype(np.int32) - truth)
    mismatch = errors.any(axis=2)
    low = (scan.pixels_u16[: h * factor, : w * factor] & 2) != 0
    flagged = low.reshape(h, factor, w, factor, 3).any(axis=(1, 3, 4))
    padded = np.pad(flagged, 1)
    nearby = np.logical_or.reduce(
        [padded[y : y + h, x : x + w] for y in range(3) for x in range(3)]
    )
    opts = controls(scan.settings["ImageCorrection"])

    def endpoints(a):
        v = auto_levels(a, method="spatial", **opts)
        return np.array(v.shadow + v.highlight)

    return {
        "sha256": sha256(path),
        "full_wh": [scan.width, scan.height],
        "preview_wh": [w, h],
        "factor": factor,
        "dropped_right_bottom": [scan.width % factor, scan.height % factor],
        "words": int(dst.size),
        "expansion_mismatches": int(
            np.count_nonzero(((truth << 2) | (truth >> 12)) != dst)
        ),
        "direct_box_mismatches": int(np.count_nonzero(_box(crop, factor) != truth)),
        "repeated_2x_mismatches": int(np.count_nonzero(repeated != truth)),
        "proposed_mismatches": int(np.count_nonzero(errors)),
        "max_abs_error_rgb14": int(errors.max()),
        "blocks_with_bit_1": int(flagged.sum()),
        "blocks_with_mismatch": int(mismatch.sum()),
        "mismatched_blocks_without_bit_1": int((mismatch & ~flagged).sum()),
        "mismatched_blocks_outside_one_block_margin": int((mismatch & ~nearby).sum()),
        "spatial_full_preview_delta": (endpoints(reduced) - endpoints(truth)).tolist(),
    }


def report(public_samples, genuine):
    paths = {name: public_samples / name for name in PUBLIC}
    paths["genuine-base-mode0.fff"] = genuine
    files = {name: _check(path) for name, path in paths.items()}
    return {
        "method": "Drop incomplete right and bottom blocks. For 8x only, truncate 2x2 means in RGB14 first. Finish with truncated 4x4 means. IFD2 expansion is (v << 2) | (v >> 12). Errors compare individual RGB14 samples unless specified as blocks.",
        "limits": "Four fixtures used to choose this rule. Legacy low-bit association is descriptive. Factor and cause of low bits remain unproven. Spatial deltas use entire previews with selected controls and no crop, in RGB14 shadow then highlight order.",
        "possible_limit_if_smallest_power_of_two_long_side_floor": [
            max(max(r["preview_wh"]) for r in files.values()),
            min(max(r["full_wh"]) // (r["factor"] // 2) for r in files.values()) - 1,
        ],
        "files": files,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--public-samples", type=Path, default=os.getenv("FC_PUBLIC_SAMPLES")
    )
    p.add_argument("--genuine", type=Path, default=os.getenv("FC_SUPERIA_SAMPLE"))
    args = p.parse_args()
    if args.public_samples is None or args.genuine is None:
        p.error("provide --public-samples and --genuine")
    print(
        json.dumps(report(args.public_samples, args.genuine), indent=2, allow_nan=False)
    )
