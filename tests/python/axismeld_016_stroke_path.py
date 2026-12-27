# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""python -I -B tests/python/axismeld_016_stroke_path.py"""

from math import dist, isclose
from pathlib import Path
from runpy import run_path

StrokePath = run_path(str(Path(__file__).resolve().parents[2] /
                          'scripts/modules/axismeld/uv_editor/_stroke_path.py'))['StrokePath']


def drain(stroke, budget=64):
    samples = []
    while stroke.pending:
        chunk = list(stroke.take(budget))
        assert len(chunk) <= budget
        samples.extend(chunk)
    return samples


def line(count):
    stroke = StrokePath((0, 0), 7.5)
    samples = []
    for i in range(1, count + 1):
        p = (615 * i / count, 820 * i / count)
        stroke.append(p, 'paint')
        samples.extend(stroke.take())
        stroke.append(p, 'pause')
    samples.extend(drain(stroke))
    assert len(samples) == 136 and isclose(stroke.remainder, 5, abs_tol=1.e-9)
    stroke.append(p, 'release', end=True)
    samples.extend(drain(stroke))
    assert samples[-1] == (p, samples[-2][0], 'paint')
    for i, (a, b, state) in enumerate(samples):
        assert state == 'paint' and dist(b, (i * 4.5, i * 6)) < 1.e-8
        assert dist(a, (min(615, (i + 1) * 4.5), min(820, (i + 1) * 6))) < 1.e-8


def main():
    for count in (1, 2, 100, 2000):
        line(count)
    stroke = StrokePath((1, 1), 5)
    stroke.append((1, 1), 'pause')
    assert not stroke.pending and not list(stroke.take())
    stroke.append((4, 1), 'one')
    stroke.append((4, 3), 'two')
    stroke.append((4, 3), 'repeat')
    stroke.append((4, -3), 'back', end=True)
    assert drain(stroke, 1) == [((4, 3), (1, 1), 'two'), ((4, -2), (4, 3), 'back'),
                                ((4, -3), (4, -2), 'back')]
    stroke = StrokePath((0, 0), 2)
    stroke.append((8192, 0), 'forward')
    samples = list(stroke.take())
    assert len(samples) == 64 and stroke.pending
    stroke.append((8192, 8192), 'turn', end=True)
    samples += drain(stroke)
    assert len(samples) == 8192
    assert samples[4095][0] == (8192, 0) and samples[4096][2] == 'turn'
    assert samples[-1][0] == (8192, 8192)
    assert all(dist(a, b) == 2 for a, b, _ in samples)
    print('AXISMELD_016_STROKE_PATH_PASS')


if __name__ == '__main__':
    main()
