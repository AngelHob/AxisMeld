# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in factory background with -- <repository root> after --python <script>."""
import sys
from pathlib import Path

import bpy

C = bpy.context
if not bpy.app.background or bpy.data.filepath or C.mode != 'OBJECT':
    raise RuntimeError('Use a fresh factory background process')
sys.path.insert(0, str(Path(sys.argv[sys.argv.index('--') + 1]) / 'tests/python'))
from axismeld_mesh_actions import edit, fixture, require, stamp


def grid(rows, extra=''):
    verts = [(x, y, 0) for y in rows for x in range(5)]
    faces = [(i, i + 1, i + 6, i + 5) for y in range(len(rows) - 1)
             for i in range(5 * y, 5 * y + 4)]
    if extra == 'pole':
        faces.remove((12, 13, 18, 17))
        faces.extend([(12, 13, 18), (12, 18, 17)])
    elif extra == 'border':
        verts.extend([(-1, 2, 0), (-1, 3, 0)])
        faces.append((25, 10, 15, 26))
    return verts, faces


def check_grid(rows):
    bm = edit()
    verts, faces = grid(rows)
    expected = {frozenset(verts[i] for i in face) for face in faces}
    actual = {frozenset(tuple(v.co) for v in face.verts) for face in bm.faces}
    require((len(bm.verts), len(bm.edges), len(bm.faces)) ==
            (len(verts), 4 * len(rows) + 5 * (len(rows) - 1), len(faces)), 'Unexpected V/E/F')
    require(actual == expected and all(len(f.verts) == 4 for f in bm.faces), 'Unexpected quad layout')


def history():
    return tuple(tuple(tuple(v.co) for v in edge.verts) for edge in edit().select_history)


def case(action, extra=''):
    print('LOOP_START', action, extra or 'regular', flush=True)
    duplicate = action == 'LOOP_DUPLICATE'
    ends = {(2, 2, 0), (1, 2, 0) if duplicate else (2, 1, 0)}
    with fixture(grid(range(5), extra), 'EDGE', lambda e: {tuple(v.co) for v in e.verts} == ends):
        bm = edit()
        seed, = [e for e in bm.edges if e.select]
        bm.select_history.add(seed)
        if extra:
            co = (2, 2, 0) if extra == 'pole' else (0, 2, 0)
            v = next(v for v in bm.verts if tuple(v.co) == co)
            require(v.is_manifold and v.is_boundary == (extra == 'border') and
                    len(v.link_edges) == (5 if extra == 'pole' else 4), 'Invalid valence fixture')
        op = bpy.ops.mesh.axismeld_loop_action
        require(op.poll(), 'Operator unavailable before execution')
        before = stamp(), history()
        result = op('EXEC_DEFAULT', action=action)
        if extra:
            require(result == {'CANCELLED'}, (action, extra, result))
            require((stamp(), history()) == before, 'Refusal changed geometry or selection')
        else:
            require(result == {'FINISHED'}, (action, result))
            check_grid((0, 1, 1.5, 2, 2.5, 3, 4) if duplicate else (0, 1.5, 3, 4))
    print('LOOP_PASS', action, extra or 'regular', flush=True)


area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
region = next(r for r in area.regions if r.type == 'WINDOW')
with C.temp_override(area=area, region=region):
    for action in ('LOOP_DUPLICATE', 'RING_COLLAPSE'):
        case(action)
        case(action, 'pole')
    case('RING_COLLAPSE', 'border')
print('LOOP_VALENCE_PASS 5', flush=True)
