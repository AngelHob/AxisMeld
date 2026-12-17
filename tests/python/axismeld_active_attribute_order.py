# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Preserve the artist's active corner attribute when serializing or leaving Edit Mode."""
import json
import os
from pathlib import Path
import sys

import bpy
import bmesh


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
C = bpy.context
ART = 'ArtistCorners'
UV = 'SurfaceUV'
errors = []


def snapshot(kind, phase, mesh):
    active = mesh.attributes.active
    name = active.name if active else None
    expected = None if kind == 'none' else ART
    keys = list(mesh.attributes.keys())
    passed = name == expected and ART in keys and UV in keys
    record = dict(kind=kind, phase=phase, active=name, expected=expected, index=mesh.attributes.active_index,
                  layers=keys, passed=passed)
    if not mesh.is_editmode:
        assert len(mesh.loops) == 12
        assert [tuple(v.vector) for v in mesh.attributes[ART].data] == [(i, 2, -3) for i in range(12)]
        assert mesh.uv_layers.active.name == UV
        assert [tuple(v.vector) for v in mesh.uv_layers[UV].uv] == [(i / 16, 1 - i / 16) for i in range(12)]
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(record), file=stream)
    print('ACTIVE', kind, phase, name, record['index'], passed, flush=True)
    if not passed:
        errors.append((kind, phase, name))


def new_panels(kind):
    vertices = [(3 * n + x, y, 0) for n in range(3) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    mesh = bpy.data.meshes.new('Panels')
    mesh.from_pydata(vertices, [], [tuple(range(i, i + 4)) for i in range(0, 12, 4)])
    mesh.update()
    for domain in ('POINT', 'FACE'):
        attr = mesh.attributes.new('Artist' + domain, 'INT', domain)
        for i, item in enumerate(attr.data):
            item.value = 100 + i
    uv = mesh.uv_layers.new(name=UV)
    for i, item in enumerate(uv.uv):
        item.vector = (i / 16, 1 - i / 16)
    attr = mesh.attributes.new(ART, 'FLOAT_VECTOR', 'CORNER')
    for i, item in enumerate(attr.data):
        item.vector = (i, 2, -3)
    mesh.attributes.active = attr
    if kind == 'none':
        mesh.attributes.active_index = -1
    return mesh


def build(kind):
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    mesh = new_panels(kind)
    obj = bpy.data.objects.new('Active', mesh)
    C.scene.collection.objects.link(obj)
    other = bpy.data.objects.new('Linked', mesh)
    C.scene.collection.objects.link(other)
    C.view_layer.update()
    for owner in (obj, other):
        owner.select_set(True)
    C.view_layer.objects.active = obj
    snapshot(kind, 'before', mesh)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, False, True)
    snapshot(kind, 'entered', mesh)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(mesh)
    bm.select_mode = {'FACE'}
    bm.faces.ensure_lookup_table()
    bm.faces[0].select_set(True)
    bm.faces.active = bm.faces[0]
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh)
    if kind in {'quick', 'dual'}:
        from axismeld import component_sets
        component_sets.edit(C, 'CREATE', name='Quick')
    if kind in {'face', 'dual'}:
        from axismeld import face_bookmarks
        face_bookmarks.edit(C, 'CREATE', name='Panel')
    if kind == 'native':
        # An ordinary additional INT layer in a domain before the corner domain.
        old = mesh.attributes.active.name
        bm.faces.layers.int.new('ArtistMaterial')
        bmesh.update_edit_mesh(mesh)
        mesh.attributes.active = mesh.attributes[old]
    assert mesh.users == 2 and other.data == obj.data
    snapshot(kind, 'edited', mesh)
    path = ROOT / (kind + '.blend')
    assert not path.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, compress=False) == {'FINISHED'}
    assert C.mode == 'EDIT_MESH' and not bpy.data.filepath
    snapshot(kind, 'after-save', mesh)
    with bpy.data.libraries.load(str(path)) as (src, dest):
        assert 'Panels' in src.meshes
        dest.meshes = ['Panels']
    saved, = dest.meshes
    assert saved and saved != mesh and not saved.is_editmode
    snapshot(kind, 'mesh-from-file', saved)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert mesh.users == 2 and other.data == obj.data
    snapshot(kind, 'left-edit', mesh)


if __name__ == '__main__':
    kinds = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else ['plain', 'native', 'quick', 'face', 'dual', 'none']
    assert __debug__ and bpy.app.background and not bpy.data.filepath
    assert kinds and set(kinds) <= {'plain', 'quick', 'face', 'dual', 'none', 'native'}
    assert len(set(kinds)) == len(kinds) and not (ROOT / 'states.jsonl').exists()
    for kind in kinds:
        build(kind)
    assert not errors, errors
    print('ACTIVE_ORDER_OK', kinds, flush=True)
