"""Can three real narrowband fields predict a separate three-channel RAW field?

Fit one scalar per light on left-hand tiles of the first capture group. Test
on the right of a second group with independent exposures. The light recipe
and presence of film are unknown. No assertion of simultaneous RGB lighting.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from research.rgb_validation import read_tiles


def field(exposures):
    if len(exposures) != 4:
        raise ValueError("supply R, G, B and a reference")
    data, flags, metadata = zip(*exposures)
    if any(m["camera"] != "sony ilce-7cr" or m["crop"] != metadata[0]["crop"] for m in metadata):
        raise ValueError("expected matching Sony A7CR captures")
    if [m["dominant"] for m in metadata[:3]] != list("RGB"):
        raise ValueError("expected red, green and blue light captures in order")
    mask = ~np.any(flags, axis=0)
    # Central 60 percent in both directions. Exclude any sensor clipping.
    h, w = mask.shape
    window = np.s_[h//5:h-h//5, w//5:w-w//5]
    signals = np.stack(data[:3], axis=-1)[window]
    ref = data[3][window]
    valid = mask[window] & (ref.min(axis=2) > .01)
    return signals, ref, valid


def check(training, test):
    train, first, left = field(training)
    unseen, second, right = field(test)
    if train.shape != unseen.shape:
        raise ValueError("mismatched fields")
    half = np.arange(left.shape[1]) < left.shape[1] // 2
    left &= half
    right &= ~half
    if min(left.sum(), right.sum()) < 100:
        raise ValueError("too few usable tiles")
    response = train[left]
    def fit(x):
        b, _, rank, _ = np.linalg.lstsq(x.reshape(-1, 3), first[left].ravel(), rcond=None)
        if rank != 3 or np.min(b) <= 0:
            raise ValueError("cannot explain field as a positive combination")
        return b
    weights = fit(response)
    # Predict all three channels of the real second exposure. No fitting on it.
    target = second[right]
    predicted = unseen[right] @ weights
    # Compare against using a single spatial gain field for all channels.
    def shared(x):
        return x[:, 1, 1, None, None] * np.eye(3)
    base = shared(unseen[right]) @ fit(shared(response))

    def metric(y):
        err = abs(y / target - 1) * 100
        return {"median_pct": np.median(err, axis=0).round(5).tolist(),
                "p95_pct": np.percentile(err, 95, axis=0).round(5).tolist()}

    return {"training_tiles": int(left.sum()), "test_tiles": int(right.sum()),
            "weights": weights.round(7).tolist(), "three_fields": metric(predicted),
            "one_green_field": metric(base), "reference_repeat": metric(first[right])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs=8, type=Path, help="training R G B ref then test R G B ref")
    paths = parser.parse_args().files
    if len(set(p.resolve() for p in paths)) != 8:
        parser.error("supply eight separate exposures")
    files = [read_tiles(p) for p in paths]
    print(json.dumps(check(files[:4], files[4:]), indent=2, allow_nan=False))
