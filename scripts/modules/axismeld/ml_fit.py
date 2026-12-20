# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Block-wise vertex fitting for clamped, native Blender shape key drivers."""

import math
from typing import NamedTuple

_LIMIT = 64 * 1024 * 1024
_STEP = 0.0001
_RANGE = 'Pick at least three different integer frames'
_SIZE = 'Reduce the sample count or mesh size to stay within the coordinate budget'
_NO_INPUT = 'No bone component changed enough across the sampled frames'
_FLAT = 'These samples have no learnable vertex movement'
_FAILED = 'Vertex fitting failed. Check the controls and increase regularization'


class Fitted(NamedTuple):
    channels: tuple
    bounds: tuple
    basis: object
    deltas: object
    rms: float
    maximum: float


def capacity(vertices):
    return min(64, _LIMIT // (12 * vertices)) if vertices > 0 else 0


def frame_list(start, end, count, vertices):
    if (not -1048574 <= start < end <= 1048574 or not 3 <= count <= end - start + 1):
        raise ValueError(_RANGE)
    if count > capacity(vertices):
        raise ValueError(_SIZE)
    # Inclusive, evenly spread integer samples. Never visit the same frame twice.
    return tuple(start + ((end - start) * i + (count - 1) // 2) // (count - 1) for i in range(count))


class Samples:
    """Store a bounded row per sampled frame. Do not hold references to Blender objects."""

    def __init__(self, channels, count, vertices):
        import numpy as np
        if not 1 <= len(channels) <= 16 or not 3 <= count <= capacity(vertices):
            raise ValueError(_SIZE)
        self.channels = tuple(channels)
        self.inputs = np.empty((count, len(channels)), dtype=np.float64)
        self.coords = np.empty((count, 3 * vertices), dtype=np.float32)
        self.size = 0

    def append(self, inputs, coords):
        if (self.size >= len(self.inputs) or inputs.shape != self.inputs.shape[1:] or
                coords.shape != self.coords.shape[1:]):
            raise ValueError(_FAILED)
        self.inputs[self.size] = inputs
        self.coords[self.size] = coords
        self.size += 1

    def fit_blocks(self, strength):
        """Yield progress between blocks. Return the fitted object via StopIteration.value."""
        import numpy as np
        from .ml_vertex_delta import VertexDeltaModel

        if self.size != len(self.inputs) or not 0.0 < strength <= 10.0:
            raise ValueError(_FAILED)
        low = self.inputs.min(axis=0).astype(np.float32).astype(np.float64)
        high = self.inputs.max(axis=0).astype(np.float32).astype(np.float64)
        varying = np.flatnonzero(high - low > _STEP)
        if not len(varying):
            raise ValueError(_NO_INPUT)
        channels = tuple(self.channels[i] for i in varying)
        bounds = tuple((float(low[i]), float(high[i])) for i in varying)
        columns = self.coords.shape[1]
        if (len(varying) + 1) * columns * 4 > _LIMIT:
            raise ValueError(_SIZE)

        # A native driver uses a line between the two extrema, clamped outside the interval.
        scaled = 2 * (self.inputs[:, varying] - low[varying]) / (high[varying] - low[varying]) - 1
        normalized = np.clip(scaled, -1, 1).T
        mid = normalized.mean(axis=1, keepdims=True)
        centered = normalized - mid
        basis = np.empty(columns, dtype=np.float32)
        deltas = np.empty((len(varying), columns), dtype=np.float32)
        model = VertexDeltaModel()
        total = maximum = 0.0
        moving = False
        # Blocks end at vertex boundaries so maxima are point distances, not coordinate maxima.
        step = 3 * min(8192, max(1024, 262144 // self.size))
        for first in range(0, columns, step):
            part = slice(first, min(first + step, columns))
            try:
                with np.errstate(over='raise', invalid='raise', divide='raise'):
                    targets = self.coords[:, part].T.astype(np.float64)
                    mean = targets.mean(axis=1, keepdims=True)
                    model.fit(centered, targets - mean, reg=strength)
                    # Fold the intercept into Basis; each remaining row is one relative key.
                    basis[part] = (mean - model.coef.T @ mid).ravel()
                    deltas[:, part] = model.coef
                    # Estimate the residual from the float32 positions actually stored by Blender.
                    stored = (basis[part] + deltas[:, part]).astype(np.float64)
                    stored -= basis[part]
                    moving |= bool(np.any(stored))
                    residual = normalized.T @ stored + basis[part] - targets.T
                    squared = np.square(residual.reshape(self.size, -1, 3)).sum(axis=2)
                    total += float(squared.sum())
                    maximum = max(maximum, float(squared.max()))
            except (np.linalg.LinAlgError, FloatingPointError, OverflowError) as exc:
                raise ValueError(_FAILED) from exc
            if not math.isfinite(total):
                raise ValueError(_FAILED)
            yield part.stop / columns

        if not moving:
            raise ValueError(_FLAT)
        return Fitted(channels, bounds, basis, deltas,
                      math.sqrt(total / (self.size * (columns // 3))), math.sqrt(maximum))
