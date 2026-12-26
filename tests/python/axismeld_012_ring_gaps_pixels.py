# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the visible child-to-highlight segment, labels, layout and return after keyboard handoff."""
from hashlib import sha256
import json
from math import hypot
from pathlib import Path
import sys

from PIL import Image


def inspect(path):
    row = json.loads(path.read_bytes())
    target = row['target']
    parent = target.rsplit('.', 1)[0]
    assert row['passed'] and row['before'] == row['after'] and not row['remaining']
    frames = {}
    for key, expected in (('root', parent), ('child', target), ('hover', target), ('return', parent)):
        meta = row[key]
        assert expected in meta['path'] and meta['owners'] == ['VIEW3D_OT_axismeld_hotbox']
        image_path = path.with_name(meta['file'])
        with Image.open(image_path) as image:
            assert list(image.size) == meta['size']
            frames[key] = sha256(image_path.read_bytes()).hexdigest()
    assert target not in row['return']['path']
    by_id = lambda level: {r[0]: r for r in row[level]['rects'] if not r[7]}
    assert by_id('root').keys() == by_id('return').keys()
    assert by_id('child').keys() == by_id('hover').keys()
    assert by_id('root').keys().isdisjoint(by_id('child').keys())
    item = by_id('hover')[row['hovered_item']]
    active = [by_id('hover')[k] for k in row['contrast']]
    scale = row['config']['scale']
    assert all(abs(r[4] - 21 * scale) < .15 for r in active)
    assert min(row['contrast'].values()) >= 10
    if item[6]:
        assert row['hover_delta'] > 8
    start = row['back']
    end = round(item[1] + item[3]/2), round(item[2] + item[4]/2)
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = hypot(dx, dy)
    ox, oy = row['hover']['offset']
    with Image.open(path.with_name(row['hover']['file'])) as source:
        image = source.convert('L')
    # Assess the last straight segment only. The bounding box of a sparse ring
    # need not include its original pivot. Exclude the bend disc and endpoint.
    contrast = []
    for i in range(round(8 * scale), round(length)-2):
        coords = [(round(start[0] - ox + (i*dx + j*dy)/length),
                   image.height - 1 - round(start[1] - oy + (i*dy - j*dx)/length)) for j in range(-3, 4)]
        if not all(0 <= x < image.width and 0 <= y < image.height for x, y in coords):
            continue
        values = [image.getpixel(p) for p in coords]
        contrast.append(max(values[2:5]) - min(values[:2] + values[5:]))
    good = sum(c >= 70 for c in contrast)
    result = dict(folder=path.parent.name, case=target, rows=len(active), enabled=sum(r[6] for r in active),
                  hover=row['hovered_item'], scale=scale, samples=len(contrast), visible=good,
                  ratio=good/len(contrast) if contrast else 0, turn=row['turn'], fitted=start, sha256=frames)
    print(path.parent.name, target, result['enabled'], result['rows'], good, len(contrast))
    return result


out = Path(sys.argv[1])
report = []
for folder in sys.argv[2:]:
    folder = out / folder
    assert json.loads(folder.with_suffix('.json').read_bytes())['passed']
    report.extend(inspect(p) for p in sorted(folder.glob('*.json')) if 'target' in json.loads(p.read_bytes()))
assert report and all(r['samples'] >= 10 and r['ratio'] >= .94 for r in report)
(out / 'rings/branches3d-pixels.json').write_text(json.dumps(report, indent=2), 'utf8')
print('RING_GAPS_PIXELS_PASS', len(report), sum(r['visible'] for r in report), sum(r['samples'] for r in report))
