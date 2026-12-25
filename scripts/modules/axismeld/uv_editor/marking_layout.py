# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV marking targets in logical pixels. No Blender imports or event handlers."""
from math import hypot
from typing import NamedTuple

DIRECTIONS = ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')


class Box(NamedTuple):
    key: str
    x: float
    y: float
    width: float
    height: float

    def contains(self, x, y):
        return abs(x - self.x) <= self.width / 2 and abs(y - self.y) <= self.height / 2


class Ring:
    """Match the four-view geometry and bisect the rays of the displayed targets."""

    def __init__(self, origin, bounds, directions, rows, width):
        self.origin = origin
        center = width('AxisMeld') + 40
        buttons = []
        for direction in DIRECTIONS:
            key = directions.get(direction, '')
            # Text-only measurement; native drawing supplies arrows and mask radios.
            decorated = key.startswith((':', '/')) or key in ('vertex', 'edge', 'face', 'uv', 'island')
            w = max(84, width(key) + (36 if decorated else 16)) if key else 84
            x = ((center + w) / 2 + (8 if len(direction) == 1 else -8))
            x *= int('E' in direction) - int('W' in direction)
            y = (55 if len(direction) == 1 else 29) * (int('N' in direction) - int('S' in direction))
            buttons.append(Box(key, x, y, w, 21))
        left, bottom, right, top = bounds
        self.bounds = bounds
        low_x = left + 6 - min(b.x - b.width / 2 for b in buttons)
        high_x = right - 6 - max(b.x + b.width / 2 for b in buttons)
        if high_x < low_x or top - bottom < 148:
            raise ValueError('No room for a marking menu')
        x = min(high_x, max(origin[0], low_x))
        y = min(top - 74, max(origin[1], bottom + 74 + 18 * len(rows)))
        self.center = Box('', x, y, center, 24)
        self.buttons = tuple(b._replace(x=x + b.x, y=y + b.y) for b in buttons)
        self.rows = []
        if rows and y - 74 - 18 * len(rows) >= bottom:
            w = max(136, max(map(width, rows)) + 30)
            cx = min(right - 6 - w / 2, max(left + 6 + w / 2, x))
            if w <= right - left - 12:
                self.rows = [Box(key, cx, y - 83 - 18 * i, w, 18) for i, key in enumerate(rows)]

        # Cache unit vectors per layout, including the measured label widths.
        self.rays = []
        for direction, b in zip(DIRECTIONS, self.buttons):
            if not b.key:
                continue
            dx, dy = b.x - x, b.y - y
            length = hypot(dx, dy)
            priority = 3 if 'E' in direction else 2 if 'S' in direction else 1 if 'W' in direction else 0
            self.rays.append((dx / length, dy / length, priority, b))

    def hit(self, x, y, *, blind=False):
        left, bottom, right, top = self.bounds
        if not (left <= x <= right and bottom <= y <= top):
            return None
        if blind:
            dx, dy = x - self.origin[0], y - self.origin[1]
            if dx * dx + dy * dy <= 12 ** 2:
                return None
            # Before draw, no list or shifted label can intercept a stroke.
            tangent = 2 ** .5 - 1
            ns = '' if abs(dy) <= abs(dx) * tangent else 'N' if dy > 0 else 'S'
            ew = '' if abs(dx) <= abs(dy) * tangent else 'E' if dx > 0 else 'W'
            b = self.buttons[DIRECTIONS.index(ns + ew)]
            return b if b.key else None

        for b in (*self.rows, *self.buttons):
            if b.key and b.contains(x, y):
                return b
        if self.center.contains(x, y) or not self.rays:
            return None
        dx, dy = x - self.center.x, y - self.center.y
        return max(self.rays, key=lambda ray: (dx * ray[0] + dy * ray[1], ray[2]))[3]
