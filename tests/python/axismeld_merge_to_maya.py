# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test resolved component identities across a center merge, native export and import.

Run on a disposable factory background scene with --disable-autoexec --offline-mode
--python-exit-code 1 --python <this script> -- <empty output directory> .ma|.mb
"""
from pathlib import Path
import json
import os
import sys

import bmesh
import bpy

from axismeld import component_sets as sets, quick_sets
from axismeld.exchange import direct, native_scene


C = bpy.context
VERTS = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0),
         (0, 0, 2), (2, 0, 2), (2, 2, 2), (0, 2, 2)]
FACES = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
         (2, 3, 7, 6), (3, 0, 4, 7)]
MID = (1, 0, 0)
EXPECTED = dict(Survivor=('POINT', (MID,)), Far=('POINT', (VERTS[6],)),
                Outside=('EDGE', (VERTS[6], VERTS[7])), Base=('FACE', (MID, VERTS[2], VERTS[3])))


def enter(obj):
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = True, True, True
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(obj.data)
    for seq in bm.verts, bm.edges, bm.faces:
        seq.ensure_lookup_table()
    return bm


def point(v):
    return tuple(round(x, 5) for x in v.co)


def check(obj, bm, *, original):
    rows = sets._read(obj)
    names = set(EXPECTED) | ({'Removed', 'Collapsed'} if original else set())
    assert len(rows) == len(names) and {r[1] for r in rows} == names, rows
    assert len(bm.verts) == 7 and len(bm.faces) == 6 and len(bm.edges) == 11
    assert {point(v) for v in bm.verts} == {MID, *VERTS[2:]}
    observed = {}
    for token, name, *_ in rows:
        try:
            parts = sets.members(C, token)[obj]
        except ValueError as exc:
            assert original and name in ('Removed', 'Collapsed'), (name, str(exc))
            observed[name] = str(exc)
            continue
        assert name in EXPECTED, (name, parts)
        kind, coords = EXPECTED[name]
        assert list(parts) == [kind] and len(parts[kind]) == 1, (name, parts)
        index, = parts[kind]
        vertices = ((bm.verts[index],) if kind == 'POINT' else
                    bm.edges[index].verts if kind == 'EDGE' else bm.faces[index].verts)
        actual = sorted(point(v) for v in vertices)
        assert actual == sorted(coords), (name, actual, coords)
        observed[name] = actual
    return observed


def main():
    assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    folder, suffix = sys.argv[sys.argv.index('--') + 1:]
    out = Path(folder).resolve()
    assert out.is_relative_to(root) and suffix in {'.ma', '.mb'}
    out.mkdir(exist_ok=False)
    scene_path = out / ('merged' + suffix)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    mesh = bpy.data.meshes.new('Housing')
    mesh.from_pydata(VERTS, [], FACES)
    mesh.update()
    obj = bpy.data.objects.new('Housing', mesh)
    C.collection.objects.link(obj)
    C.view_layer.update()
    quick_sets.edit(bpy.data, C.scene, 'CREATE', name='Parts', members=[obj])
    bm = enter(obj)

    def edge(a, b):
        return next(e for e in bm.edges if {v.index for v in e.verts} == {a, b})

    # Adding a custom-data layer can invalidate BMesh element wrappers.
    groups = dict(Survivor=lambda: bm.verts[0], Removed=lambda: bm.verts[1], Far=lambda: bm.verts[6],
                  Outside=lambda: edge(6, 7), Collapsed=lambda: edge(0, 1), Base=lambda: bm.faces[0])
    for name, find in groups.items():
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(mesh)
        for seq in bm.verts, bm.edges, bm.faces:
            seq.ensure_lookup_table()
        find().select_set(True)
        sets.edit(C, 'CREATE', name=name)
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(mesh)
    bm.verts.ensure_lookup_table()
    for i in (1, 0):
        bm.verts[i].select_set(True)
        bm.select_history.add(bm.verts[i])
    bmesh.update_edit_mesh(mesh)
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(mesh)
    for seq in bm.verts, bm.edges, bm.faces:
        seq.ensure_lookup_table()
    before = check(obj, bm, original=True)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    saved = native_scene.save(C, scene_path, False, False)
    assert saved['quick_sets'] == 5 and all(any(n in w for w in saved.get('warnings', []))
                                             for n in ('Removed', 'Collapsed')), saved
    sha = direct.digest(scene_path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    loaded = native_scene.load(C, scene_path)
    assert loaded['objects'] == 1 and loaded['quick_sets'] == 5, loaded
    obj = C.scene.objects['Housing']
    (token, name, _), = quick_sets.rows(C.scene)
    assert name == 'Parts' and set(quick_sets.members(C.scene, token)) == {obj}
    after = check(obj, enter(obj), original=False)
    assert direct.digest(scene_path) == sha and {k: before[k] for k in EXPECTED} == after
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    result = dict(before=before, after=after, saved=saved, loaded=loaded, sha256=sha)
    (out / 'pass.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), 'utf8')
    print('MERGE_TO_MAYA_PASS', suffix, flush=True)


if __name__ == '__main__':
    main()
