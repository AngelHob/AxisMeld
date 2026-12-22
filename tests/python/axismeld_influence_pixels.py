# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with the host Python and Pillow against axismeld_influence_events captures."""
import json
from math import cos, radians, sin
from pathlib import Path
import sys

from PIL import Image


def check(root):
    coords = json.loads((root / 'influence.json').read_text())
    samples = {}
    for name, vertices in coords.items():
        with Image.open(root / (name + '.png')) as source:
            image = source.convert('RGB')

        def patch(x, y):
            x, y = round(x), image.height - round(y)
            return [image.getpixel((x + i, y + j)) for i in range(-3, 4) for j in range(-3, 4)]

        def strongest(pos):
            return max(patch(*pos), key=lambda rgb: max(rgb) - min(rgb))

        samples[name] = [strongest(p) for p in vertices]
        if name in ('plain', 'off'):
            start = 32 if name == 'plain' else 24
            (x, y), (end, _) = vertices[start:start + 2]
            colors = [strongest((x + (end - x) * i / 10, y)) for i in range(2, 9)]
            assert max(max(c) - min(c) for c in colors) < 25, (name, colors)
    (root / 'influence-pixels.json').write_text(json.dumps(samples, indent=2))
    for name, index in [('local-y', 18), ('world-y', 18), ('world-x', 30),
                        ('ambiguous', None), ('hidden', None), ('empty', None), ('plain', None)]:
        colors = samples[name]
        mirrors = [i for i, (r, g, b) in enumerate(colors) if min(g, b) - r > 70]
        assert mirrors == ([] if index is None else [index]), (name, mirrors)
        if index is not None:
            assert colors[32] == samples['plain'][32], (name, colors[32])
    for name in ('linear', 'projected', 'connected'):
        center, half, outer = samples[name][24:27]
        assert center[0] - max(center[1:]) > 90, (name, center)
        assert min(half[:2]) - half[2] > 90, (name, half)
        assert max(outer) - min(outer) < 25, (name, outer)
    # The yellow X handle covers the source and its horizontal neighbors during a
    # drag. Check the two unaffected rows, including half, diagonal and zero weights.
    for index in (17, 31, 16, 18, 30, 32, 10, 38):
        moving, idle = samples['volume'][index], samples['linear'][index]
        assert max(abs(a - b) for a, b in zip(moving, idle)) <= 4, (index, moving, idle)
    for i in (29, 30):
        r, g, b = samples['mirror-volume'][i]
        assert min(g, b) - r > 70, (i, r, g, b)
    assert samples['larger'][25][1] < samples['linear'][25][1] - 10
    assert samples['sharp'][25][0] < samples['larger'][25][0] - 10
    assert max(samples['off'][25]) - min(samples['off'][25]) < 25
    # Compare unobstructed parts of the projected ring. Mask the exact screen-space
    # edges of this deformed grid and both native axis handles; a quadrant count alone
    # confuses long tangent wires with pieces of a circle.
    x, y = coords['linear'][24]
    radius = coords['linear'][26][0] - x
    grid = coords['volume']
    edges = [(grid[i], grid[i + step]) for i in range(49) for step in (1, 7)
             if i + step < 49 and (step == 7 or i % 7 != 6)]

    def near_wire(px, py, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        u = max(0, min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / (dx * dx + dy * dy)))
        return (px - a[0] - u * dx) ** 2 + (py - a[1] - u * dy) ** 2 < 9 ** 2

    with Image.open(root / 'volume.png') as source:
        image = source.convert('L')
    crossings = checked = 0
    for angle in range(360):
        dx, dy = cos(radians(angle)), sin(radians(angle))
        px, py = x + dx * radius, y + dy * radius
        if abs(px - grid[24][0]) < 9 or abs(py - grid[24][1]) < 9:
            continue
        if any(near_wire(px, py, a, b) for a, b in edges):
            continue
        strip = [image.getpixel((round(px + dx * i), image.height - round(py + dy * i)))
                 for i in range(-4, 5)]
        checked += 1
        crossings += max(strip) - min(strip) > 20
    print('MOVE_RING_CROSSINGS', crossings, '/', checked)
    assert checked >= 60 and crossings < checked * .05, (checked, crossings)
    print('AXISMELD_INFLUENCE_PIXELS_PASS')


if __name__ == '__main__':
    check(Path(sys.argv[1]))
