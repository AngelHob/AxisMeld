# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check axismeld_edge_style_events.py captures on the host with Pillow (factory theme)."""
import json
from pathlib import Path
from statistics import median
import sys

from PIL import Image


def measure(image, points):
    (x1, y), (x2, _) = points
    y = image.height - round(y)
    columns = range(round(x1), round(x2))
    assert 0 < y - 7 and y + 7 < image.height and 0 < columns.start < columns.stop < image.width
    contrast = []
    cyan = orange = 0
    for x in columns:
        base = image.getpixel((x, y + 7))
        strip = [image.getpixel((x, row)) for row in range(y - 3, y + 4)]
        contrast.append(max(max(abs(a - b) for a, b in zip(pixel, base)) for pixel in strip))
        cyan += any(min(g, b) - r > 40 for r, g, b in strip)
        orange += any(r - b > 50 for r, g, b in strip)
    cutoff = max(12, median(contrast) * .5)
    ink = [c >= cutoff for c in contrast]
    starts = [i for i in range(1, len(ink)) if ink[i] and not ink[i-1]]
    pitch = [b - a for a, b in zip(starts, starts[1:])]
    return dict(coverage=round(sum(ink) / len(ink), 3), cyan=round(cyan / len(ink), 3),
                orange=round(orange / len(ink), 3), cycles=len(pitch), pitch=median(pitch) if pitch else 0)


def check(folder):
    samples = json.loads((folder / 'edge-samples.json').read_text())
    results = {}
    for stage, rows in samples.items():
        with Image.open(folder / (stage + '.png')) as source:
            image = source.convert('RGB')
        results[stage] = {name: measure(image, coords) for name, coords in rows.items()}
        print(stage, results[stage])
    (folder / 'edge-pixels.json').write_text(json.dumps(results, indent=2))
    for stage in ('object-on', 'object-wire-selected', 'object-wire', 'edit-on', 'edit-zoom', 'edit-wire'):
        hard, soft = results[stage]['hard'], results[stage]['soft']
        assert hard['coverage'] > .94 and hard['cyan'] < .05, (stage, hard)
        assert .4 < soft['coverage'] < .8 and soft['cycles'] >= 5, (stage, soft)
        if stage.startswith('edit'):
            assert results[stage]['selected']['orange'] > .94, stage
    assert results['object-wire-selected']['hard']['orange'] > .94
    assert results['object-wire-selected']['soft']['orange'] > .4
    assert results['object-wire']['hard']['orange'] < .05
    assert results['edit-off']['hard']['cyan'] < .05
    assert results['edit-off']['hard']['coverage'] > .94
    assert results['edit-off']['selected']['orange'] > .94
    assert results['edit-native']['hard']['cyan'] > .94
    assert results['edit-off']['soft']['coverage'] > .94
    assert abs(results['edit-on']['soft']['pitch'] - results['edit-zoom']['soft']['pitch']) <= 1
    print('AXISMELD_EDGE_PIXELS_PASS')


if __name__ == '__main__':
    check(Path(sys.argv[1]))
