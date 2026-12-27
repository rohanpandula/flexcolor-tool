"""An alternate inverse of the embedded X5 profiling chart.

This estimates encoded DevD from independently scaled, white-relative XYZ.
The polynomial is not homogeneous. Its blend weight measures use of the new
fit, not certainty about the film, sensor, device or pre-inversion RGB codes.
"""

from dataclasses import dataclass
from itertools import combinations_with_replacement

import numpy as np

from . import x5_chart


_BLOCK = 32_768
_TOE = .002
_TERMS = tuple(term for n in (2, 3, 4)
               for term in combinations_with_replacement(range(3), n))


def _features(xyz):
    """31 monomials, omitting constant and first-degree terms near black."""
    roots = np.sqrt(np.sqrt(xyz))
    out = np.empty((len(xyz), len(_TERMS)), order="F")
    columns = {(i,): roots[:, i] for i in range(3)}
    for j, term in enumerate(_TERMS):
        np.multiply(columns[term[:-1]], roots[:, term[-1]], out=out[:, j])
        columns[term] = out[:, j]
    return out


def _fit(chart, train):
    features = _features(chart.xyz[train])
    # Eliminate the first coefficient so that the channel sum is one.
    design = features[:, 1:] - features[:, :1]
    target = chart.device[train] - features[:, :1]
    u, s, vt = np.linalg.svd(design, full_matrices=False)
    if len(s) < design.shape[1] or s[-1] <= s[0] * np.finfo(float).eps * max(design.shape):
        raise ValueError("X5 response fit is rank deficient")
    # ||row @ right||^2 is regression leverage. The orthonormal U drops
    # out, so no original chart rows are needed during image processing.
    right = vt.T / s
    basis = np.column_stack((right @ (u.T @ target), right))
    first = -basis.sum(axis=0)
    first[:3] += 1
    transform = np.vstack((first, basis))
    transform.setflags(write=False)
    return X5Response(transform, x5_chart._fit(chart, train))


def _smooth(value):
    t = np.clip(value, 0, 1)
    return t * t * (3 - 2 * t)


@dataclass(frozen=True)
class X5Response:
    """Fourth-root regression with a fallback to the six-term chart fit."""

    transform: np.ndarray
    fallback: x5_chart.X5Chart

    def _block(self, xyz):
        if not np.isfinite(xyz).all() or np.any(xyz < 0):
            raise ValueError("expected finite nonnegative white-normalized XYZ")
        peak = xyz.max(axis=1)
        # Below the toe continue each ray toward zero in square-root light.
        # Skip polynomial extrapolation at high values by bounding its inputs.
        bounded = np.minimum(xyz, 1.05)
        scale = np.minimum(peak, _TOE) / _TOE
        lifted = bounded / np.where(scale == 0, 1, scale)[:, None]
        projected = _features(lifted) @ self.transform
        estimate = projected[:, :3] * np.sqrt(scale[:, None])
        coords = projected[:, 3:]
        leverage_norm = np.sqrt(np.einsum("ij,ij->i", coords, coords))
        # Training-row leverage norms are at most one. Blend away from the
        # polynomial between one and two, for near-zero relative channels,
        # and when it is 1% to 4% outside the representable output interval.
        low = lifted.min(axis=1) / np.maximum(peak, _TOE)
        excess = np.maximum(estimate.max(axis=1) - 1, -estimate.min(axis=1))
        limit = np.minimum(2 - leverage_norm, 1000 * low)
        weight = _smooth(np.minimum(limit, (.04 - excess) / .03))
        weight *= _smooth((1.05 - np.minimum(peak, 1.05)) / .05)
        fallback = weight < 1
        if np.any(fallback):
            w = weight[fallback, None]
            estimate[fallback] = (w * estimate[fallback]
                                  + (1 - w) * self.fallback.predict(xyz[fallback]))
        # Ensure exact endpoint behavior after floating-point cancellation.
        estimate[np.all(xyz == 1, axis=1)] = 1
        return estimate, weight

    def evaluate(self, xyz):
        """Return encoded RGB before final clipping and the polynomial weight.

        Input is nonnegative (...,3) XYZ divided by each D50 white coordinate.
        A weight of zero selects the original bounded chart predictor. A
        weight of one can still include the low-light continuation.
        """
        values = np.asarray(xyz)
        if values.shape[-1:] != (3,) or values.dtype.kind not in "fiu":
            raise ValueError("expected real XYZ with shape (..., 3)")
        flat = values.reshape(-1, 3)
        output = np.empty(flat.shape)
        support = np.empty(len(flat))
        for start in range(0, len(flat), _BLOCK):
            rows = slice(start, start + _BLOCK)
            output[rows], support[rows] = self._block(np.asarray(flat[rows], dtype=float))
        return output.reshape(values.shape), support.reshape(values.shape[:-1])

    def unbounded(self, xyz):
        return self.evaluate(xyz)[0]

    def support(self, xyz):
        return self.evaluate(xyz)[1]

    def predict(self, xyz):
        return np.clip(self.unbounded(xyz), 0, 1)


def load_response(path):
    """Read the pinned ICC and reuse the old chart's group/duplicate split."""
    chart = x5_chart._chart(x5_chart._tags(path))
    train, _ = chart.split(x5_chart._TEST_ROWS)
    return _fit(chart, train)
