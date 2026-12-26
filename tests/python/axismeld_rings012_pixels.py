# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure UV line/halo contrast across saved segments, including highlighted buttons."""
import json
from math import hypot
from pathlib import Path
import sys

from PIL import Image

root = Path(sys.argv[1])
report = json.loads((root / 'checks.json').read_text('utf8'))
probes = {}
for row in report['samples']:
    if row['stage'] != 'highlight' or row['key'] not in ('Q', 'W'):
        continue
    name = row['theme'] + '-' + row['key'] + '.png'
    image = Image.open(root / name).convert('L')
    ox, oy = report['regions'][name]
    scale = row['scale']
    points = [(x * scale + ox, y * scale + oy) for x, y in (*row['center'], row['cursor'])]
    segments = probes[name] = []
    for (x, y), (u, v) in zip(points, points[1:]):
        dx, dy = u - x, v - y
        length = hypot(dx, dy)
        good = []
        # Sample through the pen and both sides of the outline. Skip the bend
        # discs and stop 2 px before the endpoint of the highlighted button.
        for i in range(round(8 * scale), round(length) - (2 if segments else round(8 * scale))):
            line = [image.getpixel((round(x + (i * dx + j * dy) / length),
                                    image.height - 1 - round(y + (i * dy - j * dx) / length)))
                    for j in range(-3, 4)]
            middle = line[2:5]
            edge = line[:2] + line[5:]
            contrast = max(middle) - min(edge) if row['theme'] == 'dark' else max(edge) - min(middle)
            good.append(contrast >= 70)
        segments.append({'samples': len(good), 'contrast_ratio': sum(good) / len(good)})
print(json.dumps(probes, indent=2))
assert len(probes) == 4 and all(len(parts) == 2 and min(p['contrast_ratio'] for p in parts) > .95
                                for parts in probes.values())
