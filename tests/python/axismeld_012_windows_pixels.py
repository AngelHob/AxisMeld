# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Host-side validation of the frozen menus in axismeld_012_windows.py; requires Pillow."""
import json
from pathlib import Path
import re
import sys

from PIL import Image, ImageChops


def rgb(path):
    with Image.open(path) as image:
        return image.convert('RGB')


def compare(directory, *, stage_filter=None):
    info = json.loads((directory / 'frames.json').read_bytes())
    assert info['scale'] == 1.0, 'Expected default test DPI'
    x, y = info['center']
    assert info['tones'] and set(info['tones']) <= {'root', 'shell'}
    if stage_filter is not None:
        assert stage_filter in info['tones'], (stage_filter, info['tones'])
    for stage in info['tones']:
        if stage_filter is not None and stage != stage_filter:
            continue
        image = rgb(directory / (stage + '.png'))
        cx, cy = x, image.height-1-y
        if (directory / (stage + '-wgc.txt')).exists():
            # This optional diagnostic accepts an already captured single-window image.
            bounds = re.search(r'left (-?\d+) top (-?\d+); client (\d+)x(\d+)',
                               (directory / (stage + '-wgc.txt')).read_text())
            assert bounds
            left, top, width, height = map(int, bounds.groups())
            assert (width, height) == image.size
            window = rgb(directory / (stage + '-win.bmp'))
            clients = (window.crop((left, top, left+width, top+height)),
                       rgb(directory / (stage + '-client.bmp')))
        else:
            clients = [rgb(directory / (stage + suffix + '.bmp')) for suffix in ('', '-whole')]
            for suffix, captured in zip(('', '-whole'), clients):
                after = rgb(directory / (stage + '-released' + suffix + '.bmp'))
                assert captured.size == after.size and ImageChops.difference(captured, after).getbbox()
        for captured in clients:
            assert captured.size == image.size
            assert ImageChops.difference(captured, image).getbbox() is None, stage
            direction = -1 if stage == 'root' else 1
            points = [(cx+i*direction, cy) for i in range(9, 92)]
            if stage == 'shell':
                points += [(cx+104, cy+i) for i in range(10, 43)]
            ink = sum(max(min(captured.getpixel((u+dx, v+dy))) for dx, dy in ((0, 0), (0, 1), (-1, 0))) > 175
                      for u, v in points)
            assert ink >= len(points)*.95, (stage, ink, len(points))
            px = cx + 104*direction
            py = cy + (56 if stage == 'shell' else 0)
            label = captured.crop((px-32, py-8, px+32, py+8))
            blue = sum(b-r > 60 and b-g > 20 for r, g, b in label.get_flattened_data())
            assert blue > 180, (stage, blue)
        print(directory.name, stage, image.size, len(clients), 'exact, stroke', ink, '/', len(points), 'blue', blue)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) < 2:
        raise SystemExit('Pass one or more private playback directories. Do not use -O.')
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', choices=('root', 'shell'))
    parser.add_argument('folders', type=Path, nargs='+')
    args = parser.parse_args()
    for folder in args.folders:
        compare(folder, stage_filter=args.stage)
