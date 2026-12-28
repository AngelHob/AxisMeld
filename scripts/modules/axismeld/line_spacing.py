# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Parameterize a line from an explicit sequence of modeling or UV segments."""

from itertools import accumulate
from math import fsum, isfinite


def fractions(count, lengths=None):
    """Return strictly increasing positions including both fixed endpoints."""
    if not isinstance(count, int) or count < 2:
        raise ValueError("A line needs at least two points")
    segments = count - 1
    if lengths is None:
        return tuple(i / segments for i in range(count))

    weights = tuple(lengths)
    if len(weights) != segments or not all(isfinite(w) and w > 0 for w in weights):
        raise ValueError("Expected one finite, positive length per segment")
    # Scale first so a sum of finite lengths cannot overflow. Never silently
    # merge neighbors when a very short segment is lost to rounding.
    scale = max(weights)
    scaled = tuple(w / scale for w in weights)
    total = fsum(scaled)
    result = [0.0]
    for distance in accumulate(scaled[:-1]):
        position = distance / total
        if not result[-1] < position < 1.0:
            raise ValueError("Segment lengths cannot be resolved at this precision")
        result.append(position)
    result.append(1.0)
    return tuple(result)
