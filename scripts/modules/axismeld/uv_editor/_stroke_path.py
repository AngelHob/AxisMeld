# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Distance sampling for a single UV stroke, independent of host event frequency."""

from collections import deque
from math import hypot, isfinite


class StrokePath:
    """Consume an ordered polyline in bounded slices, carrying arc length across turns."""

    def __init__(self, start, spacing):
        if not isfinite(spacing) or spacing < 1:
            raise ValueError('Invalid UV brush spacing')
        self.spacing = spacing
        self.remainder = 0.
        self._position = self._last = self._end = tuple(start)
        self._queue = deque()
        self._state = None
        self.closed = False

    def append(self, point, state, *, end=False):
        if self.closed:
            raise ValueError('UV stroke already closed')
        target = tuple(point)
        if target != self._end:
            self._queue.append((target, state))
            self._end = target
        self.closed = end

    @property
    def pending(self):
        return bool(self._queue) or (self.closed and self.remainder > 0)

    def take(self, budget=64):
        # Count short segments too. Even a burst of subpixel input must yield to the UI.
        for _ in range(budget):
            if not self._queue:
                if self.closed and self.remainder:
                    self.remainder = 0.
                    if self._end != self._last:
                        yield self._end, self._last, self._state
                        self._last = self._end
                break
            target, self._state = self._queue[0]
            x, y = self._position
            dx, dy = target[0] - x, target[1] - y
            length = hypot(dx, dy)
            needed = self.spacing - self.remainder
            if length <= needed + 1.e-9:
                self._queue.popleft()
                self._position = target
                if length < needed - 1.e-9:
                    self.remainder += length
                    continue
            else:
                t = needed / length
                self._position = x + dx * t, y + dy * t
            self.remainder = 0.
            previous, self._last = self._last, self._position
            yield self._position, previous, self._state
