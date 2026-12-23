# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with the host Python and Pillow against axismeld_influence_events captures."""
import json
from math import cos, hypot, radians, sin
from pathlib import Path
import sys

from PIL import Image


def expected_rgb(weight):
    # The viewport encodes the linear overlay framebuffer as sRGB on output.
    g = max(0, 1 - weight)
    encoded = 12.92 * g if g <= .0031308 else 1.055 * g ** (1 / 2.4) - .055
    return (255, round(encoded * 255), 0)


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
    def compare(name, index, reference):
        actual = samples[name][index]
        assert max(abs(a - b) for a, b in zip(actual, reference)) <= 5, (name, index, actual, reference)

    def distance(i, j):
        return hypot(i % 7 - j % 7, i // 7 - j // 7) / 2

    for name, selected, off in (
            ('linear', (24,), 'off'), ('projected', (24,), 'off'),
            ('connected', (24,), 'off'), ('reset-ramp', (24,), 'off'),
            ('reselected', (26,), 'off'), ('EDGE', (24, 25), 'EDGE-off'),
            ('FACE', (24, 25, 31, 32), 'FACE-off')):
        for i in range(49):
            d = min(distance(i, j) for j in selected)
            if name == 'connected' and d not in (0, .5):
                # Topology distance across a diagonal can differ from volume distance.
                continue
            if d < 1:
                compare(name, i, expected_rgb(1 - d))
            elif name != 'reselected' or i != 24:
                compare(name, i, samples[off][i])
            if name in ('EDGE', 'FACE'):
                compare(name + '-restored', i, samples[off][i])
    # Same unselected screen location without proportional editing. The grid's
    # center includes the object origin, which is absent at neighboring points.
    compare('reselected', 24, samples['plain'][24])
    compare('custom-ramp', 25, (0, 0, 255))
    for i in range(49):
        w = 1 - distance(i, 24) / 1.5
        if w > 0:
            compare('larger', i, expected_rgb(w))
            compare('sharp', i, expected_rgb(w * w))
    # The yellow X handle covers the source and its horizontal neighbors during a
    # drag. Check the two unaffected rows, including half, diagonal and zero weights.
    motion = json.loads((root / 'influence-motion.json').read_text())
    assert len(motion) == 49
    for index in (17, 31, 16, 18, 30, 32, 10, 38):
        moving, idle = samples['volume'][index], samples['linear'][index]
        assert max(abs(a - b) for a, b in zip(moving, idle)) <= 4, (index, moving, idle)
        if motion[index] > .0001:
            compare('volume', index, expected_rgb(motion[index]))
    for i in (29, 30):
        r, g, b = samples['mirror-volume'][i]
        assert min(g, b) - r > 70, (i, r, g, b)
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
