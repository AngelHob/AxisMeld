# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""AM_POLY_016=edit_dialogs via axismeld_object_modeling_events.py, on a test desktop."""

from math import dist

import bmesh
import bpy

from axismeld import hotbox_runtime, transform_components
from axismeld_016_polygon_cases import CUBE, FACES


def _select(domain, selected):
    ctx = bpy.context
    ctx.tool_settings.mesh_select_mode = tuple(i == domain for i in range(3))
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_all(action='DESELECT')
    mesh = ctx.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    seq = (bm.verts, bm.edges, bm.faces)[domain]
    seq.ensure_lookup_table()
    for i in selected:
        seq[i].select_set(True)
        bm.select_history.add(seq[i])
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, destructive=False)
    ctx.view_layer.update()


def _snapshot():
    # Return only values. A live BMesh variable in the test would hide the lifetime bug.
    bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    return (tuple(tuple(v.co) for v in bm.verts), len(bm.edges),
            tuple(tuple(v.index for v in f.verts) for f in bm.faces),
            tuple(tuple(v.select for v in seq) for seq in (bm.verts, bm.edges, bm.faces)))


def _correct(command, before, after):
    coords, edges, faces, _ = after
    if command.startswith('mesh.wedge_face'):
        return (len(coords), edges, len(faces)) == (16, 32, 18) and max(p[2] for p in coords) > 1
    if command.startswith('mesh.bridge_faces'):
        return ((len(coords), edges, len(faces)) == (16, 28, 14)
                and sum(min(f) < 8 <= max(f) for f in faces) == 4)
    selected = before[3][0]
    return (before[1:] == after[1:] and
            all(abs(dist(a, b) - (.25 if chosen else 0)) < 1e-5
                for a, b, chosen in zip(coords, before[0], selected, strict=True)))


def run(override, seed, nodes, dispatch, baseline, undo_to, settle, event, record):
    ctx = bpy.context
    two_boxes = tuple((x + dx, y, z) for dx in (-2, 2) for x, y, z in CUBE)
    caps = FACES + tuple(tuple(v + 8 for v in face) for face in FACES)
    cases = [
        ('mesh.wedge_face', 2, [5], 'context.modeling_face.wedge'),
        ('mesh.bridge_faces', 2, [2, len(FACES) + 4], 'context.modeling_face_menu.bridge'),
        *(('mesh.transform_components', i, [0], f'context.modeling_{part}_menu.transform')
          for i, part in enumerate(('vertex', 'edge', 'face'))),
    ]
    previous = transform_components._LAST.copy()
    failures = []
    try:
        for base, domain, selected, row in cases:
            bridge = base == 'mesh.bridge_faces'
            transform_components._LAST[domain] = dict(transform_components._DEFAULTS, z=.25)
            # Plain Bridge executes immediately. Its options button owns the dialog.
            suffixes = ('.options',) if bridge else ('', '.options')
            runs = [(route, suffix, 'confirm') for route in ('menu', 'hotbox') for suffix in suffixes]
            runs.extend([('menu', '.options', 'cancel'), ('menu', '.options', 'changed')])
            for route, suffix, outcome in runs:
                key = base + suffix
                seed(coordinates=two_boxes if bridge else CUBE, faces=caps if bridge else FACES)
                yield from settle(2)
                with override():
                    _select(domain, selected)
                    r = ctx.region
                    point = r.x + r.width // 2, r.y + r.height // 2
                event('MOUSEMOVE', 'NOTHING', point)
                yield from settle(3)
                original = baseline(key)
                before = _snapshot()
                if route == 'menu':
                    result = dispatch('menu', key)
                else:
                    item = nodes()[row + suffix]
                    assert item['command'] == key and item['enabled'], item
                    with override():
                        result = hotbox_runtime.dispatch(ctx, key)
                assert 'RUNNING_MODAL' in result, (key, result)
                yield from settle(5)
                if outcome == 'changed':
                    with override():
                        bpy.ops.mesh.select_all(action='DESELECT')
                    before = _snapshot()
                    assert not any(before[3][0])
                button = 'ESC' if outcome == 'cancel' else 'RET'
                event(button)
                event(button, 'RELEASE')
                yield from settle(6)
                after = _snapshot()
                ok = _correct(key, before, after) if outcome == 'confirm' else before == after
                if ok and outcome == 'confirm':
                    yield from undo_to(original, key)
                    assert _snapshot() == before, key
                record(command=key, domain=domain, route=route, outcome=outcome, ok=ok,
                       counts=[len(after[0]), after[1], len(after[2])])
                if not ok:
                    failures.append((key, domain, route, outcome))
    finally:
        transform_components._LAST.clear()
        transform_components._LAST.update(previous)
    assert not failures, failures
