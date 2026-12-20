# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build the original AxisMeld mesh tool icons in Blender VCO format."""

from math import cos, hypot, sin, tau
from pathlib import Path

WIRE = 'd5dee8'
DARK = '242b37'
CUT = 'f69e41'
RIDGE = 'f175bb'


class Icon:
    def __init__(self):
        self.xy = bytearray()
        self.rgba = bytearray()

    def polygon(self, color, *vertices):
        """Fan-triangulate convex shapes in painter order, winding after quantization."""
        a, *points = [(round(x), round(y)) for x, y in vertices]
        for b, c in zip(points, points[1:]):
            area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if area:
                self.xy.extend(a + (b + c if area > 0 else c + b))
                self.rgba.extend(bytes.fromhex(color + 'ff') * 3)

    def stroke(self, color, width, *path):
        for (x, y), (u, v) in zip(path, path[1:]):
            scale = width / (2 * hypot(u - x, v - y))
            dx, dy = (v - y) * scale, (x - u) * scale
            self.polygon(color, (x + dx, y + dy), (u + dx, v + dy),
                         (u - dx, v - dy), (x - dx, y - dy))

    def node(self, color, center, radius):
        x, y = center
        for fill, size in ((DARK, radius + 5), (color, radius)):
            self.polygon(fill, *((x + size * cos(i * tau / 12), y + size * sin(i * tau / 12))
                                 for i in range(12)))

    def write(self, name):
        path = Path(__file__).with_name('icons') / f'ops.mesh.axismeld_{name}.dat'
        path.write_bytes(b'VCO\x00\xff\xff\x00\x00' + self.xy + self.rgba)


def connect():
    icon = Icon()
    a, b, c = (16, 39), (119, 67), (214, 39)
    d, e, f = (41, 185), (144, 213), (239, 185)
    icon.polygon('596a7c', a, b, e, d)
    icon.polygon('394659', b, c, f, e)
    icon.stroke(WIRE, 12, a, b, c, f, e, d, a)
    icon.stroke(WIRE, 11, b, e)
    cut = [((x + u) / 2, (y + v) / 2) for (x, y), (u, v) in ((a, d), (b, e), (c, f))]
    icon.stroke(DARK, 26, *cut)
    icon.stroke(CUT, 16, *cut)
    for point in cut:
        icon.node(CUT, point, 14)
    icon.write('connect')


def crease():
    icon = Icon()
    a, b, c = (16, 46), (107, 129), (204, 36)
    d, e, f = (54, 141), (145, 224), (242, 131)
    icon.polygon('76889d', a, b, e, d)
    icon.polygon('37445a', b, c, f, e)
    icon.stroke(WIRE, 12, a, b, c, f, e, d, a)
    icon.stroke(DARK, 26, b, e)
    icon.stroke(RIDGE, 15, b, e)
    for point, radius in ((b, 10), ((126, 176), 15), (e, 21)):
        icon.node(RIDGE, point, radius)
    icon.write('crease')


def quad_draw():
    icon = Icon()
    corners = ((31, 35), (184, 53), (159, 174), (55, 206))
    icon.polygon('346957', *corners)
    icon.stroke(WIRE, 13, *corners, corners[0])
    for point in corners:
        icon.node('83eca7', point, 17)
    icon.node(CUT, (219, 214), 24)
    icon.write('quad_draw')


def append_polygon():
    icon = Icon()
    a, b = (93, 43), (108, 189)
    left, top = (17, 66), (32, 212)
    new = ((180, 29), (232, 123), (191, 221))
    icon.polygon('455365', left, a, b, top)
    icon.polygon('28758c', a, *new, b)
    icon.stroke(WIRE, 12, b, top, left, a)
    icon.stroke('98e9f7', 13, a, *new, b)
    icon.stroke(DARK, 30, a, b)
    icon.stroke(CUT, 19, a, b)
    for point in (a, b):
        icon.node(CUT, point, 16)
    for point in new:
        icon.node('98e9f7', point, 13)
    icon.write('append')


if __name__ == '__main__':
    connect()
    crease()
    quad_draw()
    append_polygon()
