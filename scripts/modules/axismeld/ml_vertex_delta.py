# SPDX-FileCopyrightText: 2026 ML Deformer Blender contributors
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Third-party source: https://github.com/SakuraEntropia/mldeformer_blender_addon
# core/linear_model.py, Git blob 7b600af08e732256084defdc0ac28c393e39629a.
# AxisMeld, 2026-12-20: adjusted file header for standalone inclusion.
# See doc/license/GPL3-license.txt and the distributed GPL-3.0-or-later.txt.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.

"""Linear model: a direct port of Unreal's Vertex Delta Model.

Unreal's ``UMLDeformerVertexDeltaModel`` maps the input vector to per-vertex
deltas through a linear transformation (one "delta matrix" per vertex),
trained with (optionally regularized) least squares.  We solve the normal
equations, which is far cheaper than pinv on a (3V, F) system::

    W^T = (X X^T + lambda I)^-1 X D^T      # X: (I, F), D: (3V, F)
"""

from __future__ import annotations

import numpy as np


class VertexDeltaModel:
    """Input (I,) -> per-vertex delta (3V,) linear map."""

    def __init__(self):
        self.coef = None  # (I, 3V)

    def fit(self, X, D, reg=1e-4):
        """X: (I, F) input matrix, D: (3V, F) vertex delta matrix."""
        X = np.asarray(X, dtype=np.float64)
        D = np.asarray(D, dtype=np.float64)
        I = X.shape[0]
        gram = X @ X.T
        gram.flat[:: I + 1] += float(reg)
        self.coef = np.linalg.solve(gram, X @ D.T)  # (I, 3V)
        return self._loss(X, D)

    def _loss(self, X, D):
        pred = self.predict(X)
        return float(np.mean((pred - D) ** 2))

    def predict(self, X):
        """X: (I, F) -> deltas (3V, F)."""
        if self.coef is None:
            raise RuntimeError("VertexDeltaModel is not trained yet")
        return self.coef.T @ np.asarray(X, dtype=np.float64)
