# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real edit-mode object duplicate, shape/UV flush and membership persistence.

Only the Maya READ response is synthetic. Never call an external scene worker.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    root = args.output.resolve()
    root.mkdir(parents=True)
    cmd = [str(args.blender.resolve(strict=True)), '--background', '--factory-startup', '--offline-mode',
           '--disable-autoexec', '--threads', '1', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(cmd, env=isolated_environment(root), cwd=root, stdout=stream,
                              stderr=subprocess.STDOUT, timeout=120)
    text = log.read_bytes()
    sys.stdout.buffer.write(text[-3200:])
    if proc.returncode or b'EDIT_OBJECT_DATA_OK' not in text or b'Traceback' in text:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
import bmesh
from axismeld import component_sets as groups, quick_sets as quick, set_origins, view_isolation as isolate
from axismeld.exchange import direct, native_scene
from bl_ui import space_axismeld_layout as layout


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
SOURCE = ROOT / 'synthetic.ma'
SOURCE.write_bytes(b'//Maya ASCII 2026 scene\n// Mocked source receipt only.\n')
SHA = direct.digest(SOURCE)
BASE = [(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0), (3, 0, 0), (3, 1, 0)]
FACES = [(0, 1, 2, 3), (1, 4, 5, 2)]
UV = [(i / 16, (8 - i) / 16) for i in range(8)]
EXPECTED = {'Corners': ('POINT', (0, 5)), 'Border': ('EDGE', ((0, 1), (2, 5))), 'Panel': ('FACE', (1,))}


def pick(*objects):
    C.view_layer.update()
    for obj in C.view_layer.objects:
        obj.select_set(obj in objects)
    C.view_layer.objects.active = objects[0]
    C.view_layer.update()
    assert set(C.selected_objects) == set(objects)


def seed():
    def group(name, domain='OBJECT', items=()):
        members = [dict(id='sheet', domain=domain, items=[list(v) if isinstance(v, tuple) else v for v in items])]
        return dict(id=hashlib.sha256(name.encode()).hexdigest()[:32], name=name, sourceName=name,
                    sourceHash=direct.fingerprint(members), members=members)

    mesh = dict(vertices=list(map(list, BASE)), faces=list(map(list, FACES)),
                uvs=[dict(name='Print', data=list(map(list, UV)))])
    node = dict(id='sheet', name='Sheet', type='MESH', parent=None, mesh=mesh,
                matrix=[float(i % 5 == 0) for i in range(16)])
    data = dict(version=1, nodes=[node], fps=24, start=1, end=10, materials={},
                quickSetsVersion=1, quickSets=[group('Whole'), *(group(k, *v) for k, v in EXPECTED.items())],
                isolateSetsVersion=1, isolateSets=[group('Review')])
    direct.validate(data)
    with patch.object(direct, 'read', return_value=(SOURCE, SHA, data)):
        info = native_scene.load(C, SOURCE)
    assert info['quick_sets'] == 4 and info['isolate_sets'] == 1, info
    obj = C.scene.objects['Sheet']
    assert direct.is_source_tag(obj[direct.TAG])
    assert getattr(obj, set_origins.MANIFEST).startswith(set_origins.MANIFEST_PREFIX)
    obj['artist'] = 'source and duplicate'
    obj.data['paint'] = 42
    obj.shape_key_add(name='Basis', from_mix=False)
    key = obj.shape_key_add(name='Lift', from_mix=False)
    key.data[3].co.z = .25
    key.value = 1.0
    obj.active_shape_key_index = 1
    alias = bpy.data.objects.new('Unselected', obj.data)
    obj.users_collection[0].objects.link(alias)
    alias.location.x = 7
    pick(obj)
    return obj, alias


def edit_data(obj, z, uv):
    bm = bmesh.from_edit_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.verts[0].co.z = z
    bm.faces[0].loops[0][bm.loops.layers.uv['Print']].uv = uv
    bm.normal_update()
    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)


def geometry(mesh, z, uv):
    basis, lift = mesh.shape_keys.key_blocks
    assert (basis.name, lift.name, lift.value, lift.relative_key) == ('Basis', 'Lift', 1.0, basis)
    assert [tuple(v.co) for v in basis.data] == BASE
    modified = BASE.copy()
    modified[0] = (0, 0, z)
    modified[3] = (0, 1, .25)
    assert [tuple(v.co) for v in lift.data] == modified, [tuple(v.co) for v in lift.data]
    assert [tuple(f.vertices) for f in mesh.polygons] == FACES
    assert [tuple(v.vector) for v in mesh.uv_layers['Print'].uv] == [uv, *UV[1:]]
    assert mesh['paint'] == 42


def selections(*owners):
    pick(*owners)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    try:
        assert set(C.objects_in_mode) == set(owners)
        rows = groups.rows(C)
        assert len(rows) == len(EXPECTED) and {name for _, name, _ in rows} == EXPECTED.keys()
        for token, name, domain in rows:
            kind, target = EXPECTED[name]
            members = groups.members(C, token)
            assert kind == domain and set(members) == set(owners), (name, members)
            assert groups.recall(C, token) == 0
            for obj, fields in members.items():
                assert set(fields) == {domain}
                bm = bmesh.from_edit_mesh(obj.data)
                seq = dict(POINT=bm.verts, EDGE=bm.edges, FACE=bm.faces)[domain]
                indices = tuple(i for i, elem in enumerate(seq) if elem.select)
                assert indices == tuple(fields[domain]), (name, fields, indices)
                if domain == 'EDGE':
                    bm.verts.index_update()
                    seq.ensure_lookup_table()
                    indices = tuple(sorted(tuple(sorted(v.index for v in seq[i].verts)) for i in indices))
                assert indices == target, (name, target, indices)
    finally:
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def verify(stage, original):
    obj, alias, copy = (C.scene.objects[name] for name in ('Sheet', 'Unselected', 'ReviewCopy'))
    assert len(C.scene.objects) == 3 and obj.data == alias.data != copy.data
    assert obj.data.shape_keys != copy.data.shape_keys and alias.location.x == 7
    assert obj['artist'] == copy['artist'] == 'source and duplicate'
    assert (obj[direct.TAG], getattr(obj, set_origins.MANIFEST), getattr(obj, groups.DIRECTORY)) == original
    for other in (alias, copy):
        assert direct.TAG not in other and not getattr(other, set_origins.MANIFEST)
    assert not getattr(alias, groups.DIRECTORY)
    (token, name, _), = quick.rows(C.scene)
    assert name == 'Whole' and tuple(quick.members(C.scene, token)) == (obj, copy)
    (tag, label, _), = isolate.bookmarks(C.scene)
    assert label == 'Review' and {o for o in C.scene.objects if tag in getattr(o, isolate.TAGS).split()} == {obj, copy}
    originals = {row[0]: row for row in groups._read(obj)}
    copies = {row[0]: row for row in groups._read(copy)}
    assert len(originals) == 3 and set(originals) == set(copies)
    occurrences = {}
    for token, row in copies.items():
        other = originals[token]
        assert row[:4] == other[:4]
        record = dict(row[4])
        occurrences[row[1]] = record.pop('copy')
        assert record == other[4] and occurrences[row[1]]
    assert len(set(occurrences.values())) == 3
    geometry(obj.data, .75, (.625, .5))
    geometry(copy.data, .5, (.25, .75))
    selections(obj, copy)
    selections(copy)
    selections(obj)
    geometry(obj.data, .75, (.625, .5))
    geometry(copy.data, .5, (.25, .75))
    assert direct.digest(SOURCE) == SHA and not C.preferences.edit.use_duplicate_mesh
    print(stage, occurrences, flush=True)
    return occurrences


def run():
    obj, alias = seed()
    original = obj[direct.TAG], getattr(obj, set_origins.MANIFEST), getattr(obj, groups.DIRECTORY)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert set(C.objects_in_mode) == {obj} and obj.active_shape_key.name == 'Lift'
    C.tool_settings.mesh_select_mode = (True, False, False)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    for i in (0, 5):
        bm.verts[i].select_set(True)
    bm.select_flush_mode()
    del bm
    edit_data(obj, .5, (.25, .75))
    assert bpy.ops.object.axismeld_duplicate_from_edit() == {'FINISHED'}
    C.view_layer.update()
    assert C.mode == 'EDIT_MESH' and C.active_object == obj and set(C.objects_in_mode) == {obj}
    assert tuple(i for i, v in enumerate(bmesh.from_edit_mesh(obj.data).verts) if v.select) == (0, 5)
    copy, = set(C.scene.objects) - {obj, alias}
    assert not copy.select_get() and not alias.select_get()
    assert copy.data != obj.data == alias.data and not copy.data.is_editmode
    assert obj.active_shape_key.name == copy.active_shape_key.name == 'Lift'
    copy.name = 'ReviewCopy'
    geometry(copy.data, .5, (.25, .75))
    edit_data(obj, .75, (.625, .5))
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    before = verify('after', original)
    path = ROOT / 'review.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False, load_ui=False) == {'FINISHED'}
    assert verify('reopen', original) == before
    result = dict(passed=True, occurrences=before, source=SHA, blend=direct.digest(path))
    (ROOT / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')


assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
C.preferences.use_preferences_save = False
assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
C.workspace['axismeld_maya_layout'] = 1
assert layout.is_maya_panel(C)
previous = C.preferences.edit.use_duplicate_mesh
try:
    C.preferences.edit.use_duplicate_mesh = False
    with patch.object(direct, '_job', side_effect=AssertionError('Unexpected host job')):
        run()
finally:
    C.preferences.edit.use_duplicate_mesh = previous
print('EDIT_OBJECT_DATA_OK', flush=True)
