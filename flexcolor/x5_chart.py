"""Estimate X5 profile RGB from the color patches in one local input ICC.

XYZ is D50-relative, divided by each white component so that white is
(1, 1, 1). The result estimates the device codes used in the chart.
Physical transmission, negative film and raw sensor codes remain unverified.
"""

from dataclasses import dataclass
import hashlib
from pathlib import Path
import struct

import numpy as np


X5_SHA256 = "f6d1e40f3551843ecc141ac7b27b809b1d92fb2ba1d5bb02d25bf717a16831b7"
_TEST_ROWS = "DINS"
_BLOCK = 131072


@dataclass(frozen=True)
class _Chart:
    xyz: np.ndarray
    device: np.ndarray
    white: np.ndarray
    rows: np.ndarray
    ramp: np.ndarray

    def split(self, test_rows):
        """Exclude both whole rows and matching rounded XYZ from the fit."""
        test = np.isin(self.rows, list(test_rows))
        _, group = np.unique(self.xyz, axis=0, return_inverse=True)
        group = group.ravel()
        train = ~np.isin(group, group[test])
        return train, test


def _tags(path):
    # Check the exact image before interpreting offsets, table sizes or text.
    with Path(path).open("rb") as stream:
        data = stream.read(113192 + 1)
    if hashlib.sha256(data).hexdigest() != X5_SHA256:
        raise ValueError("expected the original Flextight X5 & 949 ICC (SHA-256 mismatch)")
    count = struct.unpack_from(">I", data, 128)[0]
    return {name: data[start:start + size] for name, start, size in
            struct.iter_unpack(">4sII", data[132:132 + 12 * count])}


def _samples(tag, fields):
    lines = tag[8:].decode("ascii").splitlines()
    columns = lines[lines.index("BEGIN_DATA_FORMAT") + 1].split()
    values = lines[lines.index("BEGIN_DATA") + 1:lines.index("END_DATA")]
    rows = [line.split() for line in values]
    if columns != ["SampleID", "SAMPLE_NAME", *fields] or len(rows) != 528:
        raise ValueError("unexpected X5 chart layout")
    keys = [(row[0], row[1]) for row in rows]
    return keys, np.asarray([row[2:] for row in rows], dtype=np.float64)


def _chart(tags):
    keys, device = _samples(tags[b"DevD"], ("RGB_R", "RGB_G", "RGB_B"))
    references, cie = _samples(tags[b"CIED"], ("XYZ_X", "XYZ_Y", "XYZ_Z", "LAB_L", "LAB_A", "LAB_B"))
    if keys != references or len({label for _, label in keys}) != len(keys):
        raise ValueError("unpaired X5 chart measurements")
    white = np.frombuffer(tags[b"wtpt"], dtype=">i4", count=3, offset=8) / 65536.0
    # CIED is absolute XYZ on a 0..100 scale. Normalize each axis by
    # media white separately. Keep rounding excursions slightly above 1.
    xyz = cie[:, :3] / 100 / white
    rows = np.array([label[0] for _, label in keys])
    ramp = np.array([label[0] >= "B" and 26 <= int(label[1:]) <= 28 for _, label in keys])
    return _Chart(xyz, device / 255, white, rows, ramp)


def _fit_gamma(y, device):
    """Minimize device-code squared error on the selected near-neutral ramp."""
    grid = np.linspace(1.4, 2.6, 1201)
    expected = np.power(y[:, None], 1 / grid)
    error = np.sum((expected[:, :, None] - device[:, None, :]) ** 2, axis=0)
    return grid[error.argmin(axis=0)]


def _features(xyz):
    # All terms scale linearly with exposure. Taking square roots first
    # avoids overflowing intermediate products for high input values.
    x, y, z = np.sqrt(xyz).T
    return np.column_stack((xyz, x * y, y * z, x * z))


def _fit_coefficients(features, target):
    """Force unit white by eliminating the Y coefficient before least squares."""
    y = features[:, 1:2]
    design = np.delete(features, 1, axis=1) - y
    solution, _, rank, _ = np.linalg.lstsq(design, target - y, rcond=None)
    if rank != design.shape[1]:
        raise ValueError("X5 chart fit is rank deficient")
    return np.insert(solution, 1, 1 - solution.sum(axis=0), axis=0)


@dataclass(frozen=True)
class X5Chart:
    """Fitted chart response. The six coefficient rows are X,Y,Z,√XY,√YZ,√XZ."""

    gamma: np.ndarray
    coefficients: np.ndarray

    def linear(self, xyz):
        """Return signed, unclipped fitted signals for nonnegative (...,3) XYZ."""
        values = np.asarray(xyz)
        if values.shape[-1:] != (3,) or values.dtype.kind not in "fiu":
            raise ValueError("expected real XYZ with shape (..., 3)")
        result = np.empty(values.shape, dtype=np.float64)
        inputs = values.reshape(-1, 3)
        outputs = result.reshape(-1, 3)
        for start in range(0, len(inputs), _BLOCK):
            block = np.asarray(inputs[start:start + _BLOCK], dtype=np.float64)
            if not np.isfinite(block).all() or np.any(block < 0):
                raise ValueError("expected finite nonnegative white-normalized XYZ")
            out = outputs[start:start + _BLOCK]
            np.einsum("ni,ij->nj", _features(block), self.coefficients, out=out)
            if not np.isfinite(out).all():
                raise ValueError("XYZ exceeds the chart model's numerical range")
        return result

    def predict(self, xyz):
        """Estimate normalized encoded DevD values, bounded between 0 and 1."""
        result = self.linear(xyz)
        np.clip(result, 0, 1, out=result)
        return np.power(result, 1 / self.gamma, out=result)


def _fit(chart, train):
    ramp = train & chart.ramp
    gamma = _fit_gamma(chart.xyz[ramp, 1], chart.device[ramp])
    coefficients = _fit_coefficients(_features(chart.xyz[train]), chart.device[train] ** gamma)
    gamma.setflags(write=False)
    coefficients.setflags(write=False)
    return X5Chart(gamma, coefficients)


def load_chart(path):
    """Fit a model from the pinned local ICC, reserving entire rows for testing."""
    chart = _chart(_tags(path))
    train, _ = chart.split(_TEST_ROWS)
    return _fit(chart, train)
