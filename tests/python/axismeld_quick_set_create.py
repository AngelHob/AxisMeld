# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated Blender to Maya round trip, including an edit to both a group and a node.

Run AxisMeld in offline factory background mode with --disable-autoexec
--python-exit-code 1 --python <this script> -- <new output directory> .ma (or .mb).
"""

import json
from pathlib import Path
import sys

import bmesh
import bpy

from axismeld import component_sets, quick_sets
from axismeld.exchange import direct, native_scene


C = bpy.context
FRONT, BACK, HANDLE = 'Panel A', 'BackPlate', 'Holder'
MIX, DETAIL, WHOLE = '板件 组合', 'Pins', 'Assembly'
FACES = [[0, 1, 4, 3], [1, 2, 5, 4]]


def add(name, y):
    mesh = bpy.data.meshes.new(name) if y is not None else None
    if mesh:
        vertices = [(x, y + row, 0.0) for row in range(2) for x in range(3)]
        mesh.from_pydata(vertices, [], FACES)
        mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    C.collection.objects.link(obj)
    C.view_layer.update()
    return obj


def choose(*objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    C.view_layer.objects.active = objects[0]


def edit(*objects):
    choose(*objects)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, True, True)
    bpy.ops.mesh.select_all(action='DESELECT')
    result = []
    for obj in objects:
        bm = bmesh.from_edit_mesh(obj.data)
        for seq in (bm.verts, bm.edges, bm.faces):
            seq.ensure_lookup_table()
        result.append(bm)
    return result


def source():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    C.scene.frame_start, C.scene.frame_end = 1, 9
    C.scene.frame_set(4)
    front, back, handle = add(FRONT, 0), add(BACK, 3), add(HANDLE, None)
    back.parent = handle
    quick_sets.edit(bpy.data, C.scene, 'CREATE', name=WHOLE, members=[front, back, handle])
    f, b = edit(front, back)
    f.verts[0].select_set(True)
    edge = next(e for e in f.edges if {v.index for v in e.verts} == {2, 5})
    edge.select_set(True)
    b.faces[1].select_set(True)
    token = component_sets.edit(C, 'CREATE', name=MIX)
    parts = component_sets.members(C, token)
    assert tuple(parts[front]['POINT']) == (0,) and len(parts[front]['EDGE']) == 1 and tuple(parts[back]['FACE']) == (1,), parts
    bpy.ops.mesh.select_all(action='DESELECT')
    f.verts[3].select_set(True)
    component_sets.edit(C, 'CREATE', name=DETAIL)
    bpy.ops.object.mode_set(mode='OBJECT')
    choose(front)
    return front


def before():
    return [C.scene.frame_current, C.view_layer.objects.active.name, sorted(o.name for o in C.selected_objects),
            C.scene.axismeld_quick_sets, sorted((o.name, o.axismeld_component_sets, o.axismeld_quick_members)
                                               for o in C.scene.objects)]


def verify(path, *, back=BACK, detail=DETAIL, point=3, partial=False):
    _, _, data = direct.read(path)
    names = {node['id']: node['name'] for node in data['nodes']}
    assert set(names.values()) == ({FRONT} if partial else {FRONT, back, HANDLE}), names
    for node in data['nodes']:
        if node['type'] == 'MESH':
            assert node['mesh']['faces'] == FACES
    groups = {g['name']: g for g in data['quickSets']}
    assert len(groups) == len(data['quickSets'])
    actual = {name: {(names[m['id']], m['domain']): m['items'] for m in group['members']}
              for name, group in groups.items()}
    expected = {detail: {(FRONT, 'POINT'): [point]}}
    if not partial:
        expected[MIX] = {(FRONT, 'POINT'): [0], (FRONT, 'EDGE'): [[2, 5]], (back, 'FACE'): [1]}
        expected[WHOLE] = {(name, 'OBJECT'): [] for name in (FRONT, back, HANDLE)}
    assert actual == expected, (actual, expected)
    return {name: g['id'] for name, g in groups.items()}


def main():
    assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    folder, suffix = sys.argv[sys.argv.index('--') + 1:]
    assert suffix in {'.ma', '.mb'}
    out = Path(folder).resolve()
    out.mkdir(parents=True, exist_ok=False)
    full, small, patched, same = (out / (key + suffix) for key in ('all', 'one', 'changed', 'same'))
    source()
    state = before()
    created = native_scene.save(C, full, False, False)
    assert created['quick_sets'] == 3 and state == before(), created
    ids = verify(full)
    original = direct.digest(full)
    selected = native_scene.save(C, small, True, False)
    assert selected['quick_sets'] == 1 and state == before(), selected
    assert all(any(group in w for w in selected['warnings']) for group in (WHOLE, MIX)), selected
    verify(small, partial=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    imported = native_scene.load(C, full)
    assert imported['quick_sets'] == 3, imported
    assert native_scene.save(C, same, False, True)['copied'] and direct.digest(same) == original
    front, back = (C.scene.objects[name] for name in (FRONT, BACK))
    f, = edit(front)
    old = next(row[0] for row in component_sets._read(front) if row[1] == DETAIL)
    f.verts[4].select_set(True)
    new = component_sets.edit(C, 'UPDATE', token=old)
    assert new != old and tuple(component_sets.members(C, new)[front]['POINT']) == (4,)
    component_sets.edit(C, 'RENAME', token=new, name='Revised')
    bpy.ops.object.mode_set(mode='OBJECT')
    back.name = 'Shield_01'
    back.location.z += 1.25
    C.view_layer.update()
    state = before()
    saved = native_scene.save(C, patched, False, True)
    assert saved['quick_sets'] == saved['patched'] == 1 and state == before(), saved
    after = verify(patched, back=back.name, detail='Revised', point=4)
    ids['Revised'] = ids.pop(DETAIL)
    assert after == ids, (ids, after)
    assert direct.digest(full) == original
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert native_scene.load(C, patched)['quick_sets'] == 3
    assert abs(C.scene.objects['Shield_01'].location.z - 1.25) < 1.e-5
    # Existing users' groups survive another import, even when all labels collide.
    first = quick_sets.rows(C.scene)
    original_objects = set(C.scene.objects)
    second = native_scene.load(C, patched)
    assert second['quick_sets'] == 3, second
    entries = quick_sets.rows(C.scene)
    assert entries[:-1] == first and entries[-1][1] == WHOLE + '.001'
    assert set(quick_sets.members(C.scene, first[0][0])) == original_objects
    assert set(quick_sets.members(C.scene, entries[-1][0])) == set(C.selected_objects)
    assert not original_objects.intersection(C.selected_objects)
    repeated = out / ('second' + suffix)
    copy = native_scene.save(C, repeated, True, True)
    assert copy.get('copied') and direct.digest(repeated) == direct.digest(patched), copy
    report = dict(format=suffix, ids=ids, created=created, selected=selected, imported=imported,
                  saved=saved, second=second, sha256={p.name: direct.digest(p) for p in (full, small, same, patched)})
    (out / 'pass.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), 'utf8')
    print('QUICK_CREATE_PASS', suffix, flush=True)


if __name__ == '__main__':
    main()
