"""Check whether a generic camera model uniquely determines a chart prediction.

Run python3 -m research.unpaired_spectra <local.fprc> <Flextight_X5_949.icc>
with the optional colour-science package (0.4.7 for the saved report).
The local settings supply six sampled curves. Only aggregate predictions leave
this script. There are no measured X5 negatives or camera-specific readings.
"""

import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import struct

import numpy as np

from flexcolor.x5_chart import load_chart


_NM = np.arange(360, 791, 10)


def _curves(data, key, count=1):
    """Read only the observed definite-length CBOR numeric arrays in a trusted sidecar."""
    marker = bytes([0x60 + len(key)]) + key
    if data.count(marker) != 1:
        raise ValueError("missing or ambiguous spectral field")
    stream = BytesIO(data[data.index(marker) + len(marker):])

    def expect(token):
        if stream.read(len(token)) != token:
            raise ValueError("expected 44 points on the 360–790 nm grid, step 10 nm")

    if count == 3:
        expect(b"\x83")
    values = np.empty((count, len(_NM)))
    for curve in values:
        expect(b"\xa3\x68interval\x0a\x66points\x98\x2c")
        for i in range(len(_NM)):
            token = stream.read(1)
            # Some sidecars encode exact zero and one as CBOR integers.
            if token in (b"\x00", b"\x01"):
                curve[i] = token[0]
                continue
            fmt = {b"\xfa": ">f", b"\xfb": ">d"}.get(token)
            if fmt is None:
                raise ValueError("expected numeric spectral sample")
            try:
                curve[i], = struct.unpack(fmt, stream.read(struct.calcsize(fmt)))
            except struct.error as exc:
                raise ValueError("truncated spectral data") from exc
        expect(b"\x65start\x19\x01\x68")
    if not np.isfinite(values).all() or np.any(values < 0):
        raise ValueError("expected finite nonnegative spectral data")
    return values if count == 3 else values[0]


def _normalized(weights):
    white = weights.sum(axis=1, keepdims=True)
    if not np.isfinite(white).all() or np.any(white <= 0):
        raise ValueError("each channel needs nonzero clear-light response")
    return weights / white


def _settings(path):
    with Path(path).open("rb") as stream:
        data = stream.read(2**20 + 1)
    if (len(data) > 2**20 or data.count(b"dnamekSony Camera") != 1
            or data.count(b"dnameuSkier Sunray Copy Box") != 1):
        raise ValueError("expected local generic Sony and Skier settings")
    sensor = _curves(data, b"spectralSensitivities", 3)
    lamp = _curves(data, b"spectralDistribution")
    base = 10 ** -_curves(data, b"baseDensity")
    mid = 10 ** -_curves(data, b"midScaleNeutralDensity")
    return _normalized(sensor * lamp), base, mid


def _d50():
    try:
        import colour
    except ImportError as exc:
        raise RuntimeError("this offline experiment requires colour-science") from exc
    grid = colour.SpectralShape(360, 790, 10)
    observer = colour.MSDS_CMFS["CIE 1931 2 Degree Standard Observer"].copy().align(grid)
    illuminant = colour.SDS_ILLUMINANTS["D50"].copy().align(grid)
    return _normalized(observer.values.T * illuminant.values)


def _pair(camera):
    """Vary four smooth bands while keeping three modeled camera signals fixed.

    The orange envelope lies between 0.09 and 0.49. At every wavelength each
    spectrum multiplies it by a convex combination of numbers in [0.1, 0.9].
    The null-space condition applies only to the stated discrete grid.
    """
    envelope = 0.09 + 0.4 / (1 + np.exp(-(_NM - 570) / 34))
    bands = np.exp(-0.5 * ((_NM[:, None] - [420, 500, 580, 660]) / 35) ** 2)
    basis = envelope[:, None] * bands / bands.sum(axis=1, keepdims=True)
    response = camera @ basis
    if np.linalg.matrix_rank(response) != 3:
        raise ValueError("expected three independent modeled responses")
    direction = np.linalg.svd(response, full_matrices=True)[2][-1]
    direction /= direction[np.argmax(abs(direction))]  # fix sign and magnitude
    return (0.5 + np.array([[-0.4], [0.4]]) * direction) @ basis.T


def report(settings, icc):
    camera, base, mid = _settings(settings)
    xyz = _d50()
    chart = load_chart(icc)
    pair = _pair(camera)
    spectra = np.vstack((base, mid, pair))
    sony = spectra @ camera.T
    d50 = spectra @ xyz.T
    encoded = 255 * chart.predict(d50)
    if (np.any(pair <= 0) or np.any(pair >= base)
            or np.max(abs(sony[2] - sony[3])) >= 1e-12
            or np.max(abs(d50[2] - d50[3])) < 1e-4
            or np.max(abs(encoded[2] - encoded[3])) < 1):
        raise ValueError("counterexample checks failed for these settings")
    rows = {}
    for i, name in enumerate(("film_base", "mid_scale_neutral", "synthetic_a", "synthetic_b")):
        rows[name] = {
            "sony_rgb": sony[i].round(8).tolist(),
            "d50_xyz": d50[i].round(8).tolist(),
            "predicted_chart_rgb_255": encoded[i].round(5).tolist(),
        }
    return {
        "scope": "Generic Sony + Skier and CIE 1931 2° D50, each channel divided by its clear response. 360–790 nm in 10 nm steps.",
        "limits": "Synthetic transmissions only. No demonstrated stock metamers, measured X5 response or error estimate. A restricted film model could be identifiable.",
        "predictions": rows,
        "synthetic_pair": {
            "transmission_range": np.round([pair.min(), pair.max()], 8).tolist(),
            "max_fraction_of_base": round(float(np.max(pair / base)), 8),
            "max_abs_sony_difference_below": 1e-12,
            "abs_d50_difference": abs(d50[2] - d50[3]).round(8).tolist(),
            "abs_predicted_chart_difference_255": abs(encoded[2] - encoded[3]).round(5).tolist(),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("settings", type=Path)
    parser.add_argument("icc", type=Path)
    args = parser.parse_args()
    result = json.dumps(report(args.settings, args.icc), ensure_ascii=False, allow_nan=False, indent=2)
    print(re.sub(r"\[[\s\d.,]+\]", lambda m: json.dumps(json.loads(m[0])), result))
