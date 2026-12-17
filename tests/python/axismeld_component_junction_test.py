# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline BMesh checks for successive spokes ending at the same Knife bend.

Run beside axismeld_component_multi_bend_test.py with --background --factory-startup
--offline-mode --disable-autoexec --python-exit-code 1 --python <this file>.
"""
from pathlib import Path
import sys

import bmesh
from axismeld import component_evidence as evidence, component_extrusion as extrusion
from axismeld import component_tracking as tracking

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_component_multi_bend_test import (
    A, B, C, D, P, Q, POINT, MIX, build, cut, edge, elements, points, sentinel, split,
    straight, trade, verify, vertex,
)


# Exact dyadic splits. The asymmetry keeps the first two child areas unequal.
HUB, LOW, HIGH = (1, 1, 0), (1, -4, 0), (1, 4, 0)


def capture(bm, witnessed):
    if witnessed:
        # An independent shell triggers an authentic shared face-rank layer.
        original = build(bm, [(A, B, C, D)], A)
    else:
        for offset in (0, 12):
            bm.faces.new([bm.verts.new((x + offset, y, z)) for x, y, z in (A, B, C, D)])
        bm.normal_update()
        bm.verts.index_update()
        original = evidence.capture(bm, POINT, {'POINT': [vertex(bm, A).index]})
    for seq in elements(bm).values():
        seq.index_update()
    face, = vertex(bm, A).link_faces
    selection = {'POINT': [vertex(bm, A).index], 'FACE': [face.index],
                 'EDGE': [edge(bm, A, end).index for end in (B, D)]}
    mixed = evidence.capture(bm, MIX, selection, [(POINT, original)])
    assert original['version'] == 1 and mixed['version'] == 2 and mixed['owner'] == POINT
    assert all(('witness' in r) == witnessed for r in (original, mixed))
    return original, mixed


def fan(bm, degree, original, mixed, label):
    middle = vertex(bm, HUB)
    assert tuple(middle[points(bm)]) == (0, 0, 0)
    assert len(middle.link_faces) == len(middle.link_edges) == degree
    assert all(e.is_manifold and e.is_contiguous for e in middle.link_edges)
    plates = [(A, LOW, HUB, P), (LOW, B, Q, HUB)]
    plates.extend([(P, HUB, Q, C, D)] if degree == 3 else [(P, HUB, HIGH, D), (HUB, Q, C, HIGH)])
    expected = {'POINT': [(A,)], 'EDGE': [(A, P), (P, D), (A, LOW), (LOW, B)], 'FACE': plates}
    verify(bm, POINT, original, label + '-point', {'POINT': [(A,)]})
    verify(bm, MIX, mixed, label + '-mixed', expected)


def damage(bm, case):
    middle = vertex(bm, HUB)
    part, = vertex(bm, A).link_faces
    if case in ('rank-missing', 'rank-trade'):
        ranks = bm.faces.layers.int
        layer = ranks[extrusion.layer_name(POINT)]
        if case == 'rank-missing':
            ranks.remove(layer)
        else:
            remote = next(f for f in bm.faces if middle not in f.verts)
            assert part[layer] != remote[layer]
            part[layer], remote[layer] = remote[layer], part[layer]
    elif case == 'parent-face':
        layer = bm.faces.layers.int[tracking.layer_names(MIX, 'FACE')[1]]
        assert part[layer]
        part[layer] = 0
    elif case in ('parent-edge', 'parent-spoke'):
        layer = bm.edges.layers.int[tracking.layer_names(MIX, 'EDGE')[1]]
        left, bottom, spoke = (edge(bm, *k) for k in ((P, D), (A, LOW), (LOW, HUB)))
        assert left[layer] and bottom[layer] and left[layer] != bottom[layer] and not spoke[layer]
        other = bottom if case == 'parent-edge' else spoke
        left[layer], other[layer] = other[layer], left[layer]
    elif case == 'direction':
        part.normal_flip()
        assert not edge(bm, LOW, HUB).is_contiguous
    elif case == 'wrong-edge-interpolation':
        trade(bm, LOW, HIGH)
    elif case == 'origin-at-hub':
        # Legal old-ID inventory, but a boundary corner now claims to be the center.
        trade(bm, A, HUB)
    elif case == 'two-zero-vectors':
        vertex(bm, P)[points(bm)] = (0, 0, 0)
    elif case == 'degree-five':
        # Keep the disk, all ranks and the Euler counts valid. Only the allowed
        # valence changes. A loose edge would exercise an earlier count failure.
        straight(bm, D, middle, split(bm, P, D, .5))
        assert len(middle.link_faces) == len(middle.link_edges) == 5
    else:
        raise AssertionError(case)


def exercise(bm, witnessed):
    original, mixed = capture(bm, witnessed)
    cut(bm, A, split(bm, A, D, .25), HUB, split(bm, B, C, .25))
    straight(bm, A, split(bm, A, B, .625), vertex(bm, HUB))
    sentinel(bm, A)
    label = 'ranked' if witnessed else 'open'
    fan(bm, 3, original, mixed, label + '-three')
    straight(bm, D, vertex(bm, HUB), split(bm, D, C, .625))
    fan(bm, 4, original, mixed, label + '-four')
    cases = (('rank-missing', 'rank-trade', 'parent-edge', 'parent-spoke', 'parent-face') if witnessed else
             ('direction', 'wrong-edge-interpolation', 'origin-at-hub', 'two-zero-vectors', 'degree-five'))
    for case in cases:
        clone = bm.copy()
        try:
            damage(clone, case)
            token, record = (MIX, mixed) if case.startswith('parent-') else (POINT, original)
            verify(clone, token, record, case)
        finally:
            clone.free()


if __name__ == '__main__':
    for witnessed in (False, True):
        mesh = bmesh.new()
        try:
            exercise(mesh, witnessed)
        finally:
            mesh.free()
    print('JUNCTION_CHECKS_OK', flush=True)
