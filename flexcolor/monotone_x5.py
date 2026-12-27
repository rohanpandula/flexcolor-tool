"""Monotone chart estimate on color rays. Only estimates ICC DevD values."""

from dataclasses import dataclass
from itertools import combinations_with_replacement, product

import numpy as np

from flexcolor import x5_chart, x5_response


_TERMS = tuple(t for n in range(1, 6)
               for t in combinations_with_replacement(range(3), n))
_DEGREE = np.asarray([len(t) for t in _TERMS])
_CHROMA, _INTENSITY = 32, 48


def _features(values):
    roots = values ** .2
    return np.column_stack([np.prod(roots[:, t], axis=1) for t in _TERMS])


def _fit(data, train):
    # Eliminate the first coefficient to fix the prediction at white.
    values = _features(data.xyz[train])
    design = values[:, 1:] - values[:, :1]
    u, s, vt = np.linalg.svd(design, full_matrices=False)
    if len(s) < design.shape[1] or s[-1] <= s[0] * np.finfo(float).eps * max(design.shape):
        raise ValueError("X5 response fit is rank deficient")
    right = vt.T / s
    target = data.device[train] - values[:, :1]
    basis = np.column_stack((right @ (u.T @ target), right))
    first = -basis.sum(axis=0)
    first[:3] += 1
    matrix = np.vstack((first, basis))
    fallback = x5_chart._fit(data, train)

    # The largest XYZ component selects a face of the unit cube.
    # The two other coordinates are ratios to that peak. On any ray
    # only intensity changes, so interpolation preserves monotonicity.
    grid = np.ones((3, _CHROMA+1, _CHROMA+1, 3))
    axis = np.linspace(0, 1, _CHROMA+1)**2
    for i in range(3):
        grid[i, :, :, (i+1) % 3] = axis[:, None]
        grid[i, :, :, (i+2) % 3] = axis[None, :]
    grid = grid.reshape(-1, 3)
    r = np.linspace(0, 1, _INTENSITY+1)**2
    powers = r[:, None] ** (.2 * np.arange(1, 6))
    table = np.empty((len(grid), len(r), 4))
    for start in range(0, len(grid), 256):
        directions = grid[start:start+256]
        features = _features(directions)
        groups = np.stack([
            features[:, _DEGREE == n] @ matrix[_DEGREE == n] for n in range(1, 6)
        ], axis=1)
        signals = powers @ groups
        leverage = np.linalg.norm(signals[..., 3:], axis=-1)
        weight = x5_response._smooth(np.minimum(
            2 - leverage / 2, 1000 * directions.min(axis=1)[:, None]))
        baseline = fallback.predict(directions[:, None, :] * r[None, :, None])
        blend = baseline + weight[:, :, None] * (signals[..., :3] - baseline)
        part = table[start:start+len(directions)]
        part[:, :, :3] = np.maximum.accumulate(np.clip(blend, 0, 1), axis=1)
        part[:, :, 3] = weight
    table = table.reshape((3, _CHROMA+1, _CHROMA+1, len(r), 4))
    table[:, -1, -1, -1, :3] = 1
    table.setflags(write=False)
    return MonotoneX5(table, fallback.gamma)


@dataclass(frozen=True)
class MonotoneX5:
    """Return bounded chart RGB and pre-envelope polynomial weight."""

    table: np.ndarray
    gamma: np.ndarray

    def _block(self, xyz):
        if not np.isfinite(xyz).all() or np.any(xyz < 0):
            raise ValueError("expected finite nonnegative white-normalized XYZ")
        rows = np.arange(len(xyz))
        face = np.argmax(xyz, axis=1)
        peak = xyz[rows, face]
        ratios = xyz / np.where(peak > 0, peak, 1)[:, None]
        u = np.sqrt(ratios[rows, (face+1) % 3]) * _CHROMA
        v = np.sqrt(ratios[rows, (face+2) % 3]) * _CHROMA
        w = np.sqrt(np.minimum(peak, 1)) * _INTENSITY
        x = np.minimum(u.astype(int), _CHROMA-1)
        y = np.minimum(v.astype(int), _CHROMA-1)
        z = np.minimum(w.astype(int), _INTENSITY-1)
        du, dv, dw = u-x, v-y, w-z
        result = np.zeros((len(xyz), 4))
        for i, j, k in product((0, 1), repeat=3):
            weight = (du if i else 1-du) * (dv if j else 1-dv) * (dw if k else 1-dw)
            result += weight[:, None] * self.table[face, x+i, y+j, z+k]
        # Beyond the unit cube, hold chromaticity direction fixed and
        # continue each channel using the original chart model's exponent.
        # The extension is continuous, monotone and capped at device white.
        bright = peak > 1
        if np.any(bright):
            result[bright, :3] *= peak[bright, None] ** (1 / self.gamma)
        # Do not count sub-ulp interpolation error as a fallback blend.
        result[result[:, 3] > 1 - 1e-12, 3] = 1
        return np.clip(result, 0, 1)

    def evaluate(self, xyz):
        values = np.asarray(xyz)
        if values.shape[-1:] != (3,) or values.dtype.kind not in "fiu":
            raise ValueError("expected real XYZ with shape (..., 3)")
        flat = values.reshape(-1, 3)
        result = np.empty((len(flat), 4))
        for start in range(0, len(flat), 32768):
            rows = slice(start, start+32768)
            result[rows] = self._block(np.asarray(flat[rows], dtype=float))
        return result[:, :3].reshape(values.shape), result[:, 3].reshape(values.shape[:-1])

    def predict(self, xyz):
        return self.evaluate(xyz)[0]


def load_response(path):
    data = x5_chart._chart(x5_chart._tags(path))
    train, _ = data.split(x5_chart._TEST_ROWS)
    return _fit(data, train)
