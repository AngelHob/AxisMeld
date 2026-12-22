# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check cylinder shading across the edited edge, without wire overlays."""
import json
from pathlib import Path
from statistics import median
import sys

from PIL import Image


def check(root):
    (left, _), (center, y), (right, _) = json.loads((root / 'cylinder.json').read_text())
    radius = (right - left) / 2
    results = {}
    profiles = {}
    for stage in ('flat', 'smooth', 'hard', 'undo', 'redo'):
        with Image.open(root / (stage + '.png')) as source:
            image = source.convert('L')
        row = image.height - round(y)
        x = round(center)
        luminance = [median(image.getpixel((x + dx, row + offset)) for offset in range(-6, 7))
                     for dx in range(-round(radius * .9), round(radius * .9) + 1)]
        profiles[stage] = luminance
        start = len(luminance) // 2
        # Compare nearby pixels on each side, outside any antialiasing footprint.
        results[stage] = abs(luminance[start - 4] - luminance[start + 4])
    print('EDGE_CONTRAST', results)
    (root / 'profiles.json').write_text(json.dumps(profiles))
    assert results['flat'] >= 6
    assert results['smooth'] < results['flat'] * .4
    for a, b in (('flat', 'hard'), ('smooth', 'undo'), ('hard', 'redo')):
        assert max(abs(x - y) for x, y in zip(profiles[a], profiles[b])) <= 2, (a, b)
    outer = round(radius * .8)
    for dx in (-outer, outer):
        assert abs(profiles['flat'][start + dx] - profiles['smooth'][start + dx]) <= 2
    print('AXISMELD_EDGE_SHADING_PIXELS_PASS')


if __name__ == '__main__':
    check(Path(sys.argv[1]))
