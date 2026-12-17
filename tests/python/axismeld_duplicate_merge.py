# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with --python in an isolated background process. --observe checks the pre-fix refusal."""
import json
import os
from pathlib import Path
import sys

import bmesh
import bpy
from axismeld import component_sets as groups, set_management as sets

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
C.workspace['axismeld_maya_layout'] = 1
OBSERVE = '--observe' in sys.argv
A, B, MID = (-1, -1, -1), (-1, -1, 1), (-1, -1, 0)
FAR, KEEP = (1, 1, 1), (1, 1, -1)
checks = []


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def pick(*points):
    C.tool_settings.mesh_select_mode = True, False, False
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = mesh()
    bm.select_history.clear()
    for point in points:
        v, = [v for v in bm.verts if tuple(v.co) == point]
        v.select_set(True)
        bm.select_history.add(v)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def recall(token, expected, reason=''):
    pick(KEEP)
    try:
        assert groups.recall(C, token) == 0
        actual = ''
    except sets.SetError as exc:
        actual = str(exc)
    bm = mesh()
    assert actual == reason, (actual, reason)
    assert [tuple(v.co) for v in bm.verts if v.select] == [expected]
    if reason:
        assert [tuple(v.co) for v in bm.select_history] == [KEEP]


def check(loss, fault=None):
    assert bpy.ops.mesh.primitive_cube_add(size=2) == {'FINISHED'}
    original = C.object
    mode('EDIT')
    if loss:
        bm = mesh()
        faces = [f for f in bm.faces if {A, B} <= {tuple(v.co) for v in f.verts}]
        assert len(faces) == loss
        bmesh.ops.triangulate(bm, faces=faces)
        bmesh.update_edit_mesh(original.data)
    tokens = []
    for name, point in [('A', A), ('B', B), ('Far', FAR)]:
        pick(point)
        tokens.append(groups.edit(C, 'CREATE', name=name))
    mode('OBJECT')
    baseline = getattr(original, groups.DIRECTORY)
    assert bpy.ops.object.duplicate(linked=bool(loss)) == {'FINISHED'}
    copy, = C.selected_objects
    assert copy != original and (copy.data == original.data) == bool(loss)
    mode('EDIT')
    assert C.edit_object == copy
    prior = groups._read(copy)
    assert len(prior) == 3 and all(sets.valid_token(r[4]['copy']) for r in prior)
    for token, point in zip(tokens, (A, B, FAR)):
        recall(token, point)
    if fault:
        prior[0][4].update(fault)
        setattr(copy, groups.DIRECTORY, groups._encode(prior))
    raw = getattr(copy, groups.DIRECTORY)

    # B first in mesh order, A first in selection history.
    bm = mesh()
    bm.verts.index_update()
    bm.verts.sort(key=lambda v: {B: -2, A: -1}.get(tuple(v.co), v.index))
    bm.verts.index_update()
    bmesh.update_edit_mesh(copy.data)
    pick(A, B)
    assert [tuple(v.co) for v in mesh().verts if v.select] == [B, A]
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    assert [len(s) for s in (mesh().verts, mesh().edges, mesh().faces)] == [7, 11, 6]
    assert getattr(original, groups.DIRECTORY) == baseline
    proof = getattr(copy.data, groups.MERGE_PROOF)
    print('DUPLICATE_MERGE', loss, fault, proof, flush=True)
    if fault or OBSERVE:
        assert getattr(copy, groups.DIRECTORY) == raw and not proof
    else:
        assert proof.startswith(f'AMMP1:{loss}:')
        field, tag = ('mergeTriangle', 'AMMT1') if loss else ('mergeCenter', 'AMMC1')
        rows = groups._read(copy)
        for row in rows:
            assert row[4].pop(field)[0] == tag
        assert rows == prior
    if not fault:
        recall(tokens[0], KEEP, 'TOPOLOGY')
        recall(tokens[1], KEEP if OBSERVE else MID, 'TOPOLOGY' if OBSERVE else '')
        if loss and OBSERVE:
            recall(tokens[2], KEEP, 'TOPOLOGY')
        else:
            recall(tokens[2], FAR)
    elif 'copy' in fault:
        recall(tokens[1], KEEP, 'DATA')
    mode('OBJECT')
    if not fault and not OBSERVE:
        # A data-API clone carries the same occurrence and no new proof.
        alias = copy.copy()
        C.scene.collection.objects.link(alias)
        C.view_layer.update()
        alias.select_set(False)
        mode('EDIT')
        assert C.edit_object == copy
        recall(tokens[1], KEEP, 'BROKEN')
        mode('OBJECT')
    checks.append(dict(loss=loss, fault=fault, written=bool(proof)))


check(0)
check(2)
check(0, {'copy': 'F' * 32})
check(2, {'copy': 7})
check(0, {'copy': 'f' * 31})
check(2, {'unknownCopy': 'a' * 32})
with (ROOT / 'duplicate-merge.json').open('x', encoding='utf8') as stream:
    json.dump(dict(observed=OBSERVE, checks=checks), stream, indent=2)
print('DUPLICATE_MERGE_OBSERVED' if OBSERVE else 'DUPLICATE_MERGE_VERIFIED', flush=True)
