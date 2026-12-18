# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV marking targets in logical pixels. No Blender imports or event handlers."""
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

    def distance(self, x, y):
        return (max(0, abs(x - self.x) - self.width / 2) ** 2 +
                max(0, abs(y - self.y) - self.height / 2) ** 2)


class Ring:
    """Match the measured four-view center, retaining the holes for absent directions."""

    def __init__(self, origin, bounds, directions, rows, width):
        self.origin = origin
        center = width('AxisMeld') + 40
        buttons = []
        for direction in DIRECTIONS:
            key = directions.get(direction, '')
            w = max(84, width(key) + 16) if key else 84
            x = ((center + w) / 2 + (8 if len(direction) == 1 else -8))
            x *= int('E' in direction) - int('W' in direction)
            y = (56 if len(direction) == 1 else 28) * (int('N' in direction) - int('S' in direction))
            buttons.append(Box(key, x, y, w, 24))
        left, bottom, right, top = bounds
        self.bounds = bounds
        low_x = left + 6 - min(b.x - b.width / 2 for b in buttons)
        high_x = right - 6 - max(b.x + b.width / 2 for b in buttons)
        if high_x < low_x or top - bottom < 148:
            raise ValueError('No room for a marking menu')
        x = min(high_x, max(origin[0], low_x))
        y = min(top - 74, max(origin[1], bottom + 74 + 18 * len(rows)))
        self.center = Box('', x, y, center, 28)
        self.buttons = tuple(b._replace(x=x + b.x, y=y + b.y) for b in buttons)
        self.rows = []
        if rows and y - 74 - 18 * len(rows) >= bottom:
            w = max(136, max(map(width, rows)) + 30)
            cx = min(right - 6 - w / 2, max(left + 6 + w / 2, x))
            if w <= right - left - 12:
                self.rows = [Box(key, cx, y - 83 - 18 * i, w, 18) for i, key in enumerate(rows)]

    def hit(self, x, y):
        left, bottom, right, top = self.bounds
        if not (left <= x <= right and bottom <= y <= top):
            return None
        ox, oy = self.origin
        if (x - ox) ** 2 + (y - oy) ** 2 <= 12 ** 2 or self.center.contains(x, y):
            return None
        for b in (*self.rows, *self.buttons):
            if b.contains(x, y):
                return b if b.key else None
        # Keep all inner gaps inert. Only extend a gesture beyond the visible
        # ring, resolving against all eight slots, even if some are absent.
        dx, dy = abs(x - self.center.x), abs(y - self.center.y)
        if dx < self.center.width / 2 - 8 and dy < 44:
            return None
        if dy < 68 and dx < self.center.width / 2 + 92:
            return None
        if self.rows and y < self.center.y - 68 and dx < self.rows[0].width / 2 + 4:
            return None
        # Extend the actual row before comparing distances. A wide diagonal
        # must never steal a horizontal stroke from a shorter button or a gap.
        for b in self.buttons:
            if abs(y - b.y) <= b.height / 2 and (
                    b.x <= self.center.x and x < b.x - b.width / 2 or
                    b.x >= self.center.x and x > b.x + b.width / 2):
                return b if b.key else None
        low = min(b.x - b.width / 2 for b in self.buttons)
        high = max(b.x + b.width / 2 for b in self.buttons)
        px = min(high, max(x, low))
        py = min(self.center.y + 68, max(y, self.center.y - 68))
        b = min(self.buttons, key=lambda b: (b.distance(px, py), (px - b.x) ** 2 + (py - b.y) ** 2))
        return b if b.key else None
