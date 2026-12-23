# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify legacy component sets through an upgrade and stock Blender 5.3.0 round trip."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')


def read_json(path):
    return json.loads(path.read_text(encoding='utf8'))


def launch():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('blender', 'legacy', 'stock', 'output'):
        parser.add_argument('--' + key, required=True, type=Path)
    args = parser.parse_args()
    binaries = {key: getattr(args, key).resolve(strict=True) for key in ('blender', 'legacy', 'stock')}
    if len(set(binaries.values())) != 3:
        parser.error('Use three separate program paths')
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    files = {}
    report = dict(passed=False, binaries={key: digest(path) for key, path in binaries.items()},
                  files=files, stages={})
    for stage, key, output in (('create', 'legacy', 'legacy.blend'), ('upgrade', 'blender', 'upgraded.blend'),
                               ('stock', 'stock', 'stock.blend'), ('verify', 'blender', None)):
        folder = root / stage
        folder.mkdir()
        command = [str(binaries[key]), '--background', '--factory-startup', '--offline-mode',
                   '--disable-autoexec', '--python-exit-code', '1', '--python', str(Path(__file__).resolve()),
                   '--', stage]
        log = folder / 'console.log'
        with log.open('xb') as stream:
            proc = subprocess.run(command, env=isolated_environment(folder), cwd=folder,
                                  stdout=stream, stderr=subprocess.STDOUT, timeout=120)
        data = log.read_bytes()
        sys.stdout.buffer.write(data)
        if proc.returncode or b'UPGRADE_OK' not in data or b'Traceback' in data or b'Not freed memory blocks' in data:
            raise SystemExit(1)
        if output:
            path = root / output
            if stage == 'create':
                path.chmod(stat.S_IREAD)
            files[output] = digest(path)
        stage_info = read_json(folder / 'stage.json')
        stage_info['hashes'] = {name: digest(root / name) for name in files}
        if stage_info['hashes'] != files:
            raise RuntimeError('Earlier blend file changed during ' + stage)
        report['stages'][stage] = stage_info
        save_json(root / 'result.json', report)
    if report['stages']['upgrade']['scripts'] != report['stages']['verify']['scripts']:
        raise RuntimeError('Candidate changed between stages')
    report['passed'] = True
    save_json(root / 'result.json', report)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy

C = bpy.context
STAGE = sys.argv[-1]
FOLDER = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ROOT = FOLDER.parent
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(FOLDER)
C.preferences.use_preferences_save = False
KEY = 'axismeld_component_sets'
VERTS = [(0, 0, 0), (2, 0, 0), (2, 2, 0), (0, 2, 0),
         (4, 0, 0), (6, 0, 0), (6, 2, 0), (4, 2, 0),
         (8, 0, 0), (10, 0, 0), (12, 0, 0), (14, 0, 0)]
VERTS += [(x, y, z) for z in (0, 2) for x, y in ((16, 0), (18, 0), (18, 2), (16, 2))]
FACES = [(0, 1, 2, 3), (4, 5, 6, 7), (12, 15, 14, 13), (16, 17, 18, 19),
         (12, 13, 17, 16), (13, 14, 18, 17), (14, 15, 19, 18), (15, 12, 16, 19)]
# Each case describes only independent components. Check Blender's lower-dimensional closure separately.
CASES = [
    ('旧点', 'POINT', {0}, set(), set()),
    ('旧边', 'EDGE', set(), {(4, 5)}, set()),
    ('旧面', 'FACE', set(), set(), {0}),
    ('混合', 'MIXED', {10}, {(8, 9)}, {1}),
    ('借用点层', 'POINT', {11}, set(), set()),
]


def fixture():
    data = bpy.data.meshes.new('UpgradeMesh')
    data.from_pydata(VERTS, [(8, 9)], FACES)
    uv = data.uv_layers.new(name='UV_Test')
    for i, pair in enumerate(uv.uv):
        pair.vector = (i / 32, (32 - i) / 32)
    for index, label in enumerate(('Copper', 'Steel')):
        mat = bpy.data.materials.new(label)
        mat.diffuse_color = (1 - index, .25, index, 1)
        data.materials.append(mat)
    for polygon in data.polygons:
        polygon.material_index = polygon.index % 2
    obj = bpy.data.objects.new('Upgrade', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    C.view_layer.objects.active = obj
    obj.select_set(True)
    obj[KEY] = 'ArtistData 同名字段'
    obj['studio_field'] = 781


def snapshot():
    obj = C.active_object
    assert obj.name == 'Upgrade' and obj[KEY] == 'ArtistData 同名字段' and obj['studio_field'] == 781
    data = obj.data
    assert len(data.uv_layers) == 1 and len(data.materials) == 2
    assert [f.material_index for f in data.polygons] == [0, 1] * 4
    return dict(points=[list(v.co) for v in data.vertices],
                edges=[list(e.vertices) for e in data.edges],
                faces=[[list(f.vertices), f.material_index] for f in data.polygons],
                uv={layer.name: [list(item.vector) for item in layer.uv] for layer in data.uv_layers},
                materials=[[mat.name, list(mat.diffuse_color)] for mat in data.materials],
                fields={key: obj[key] for key in (KEY, 'studio_field')})


def layers():
    return {a.name: [a.domain, a.data_type, [list(v.vector) if a.data_type == 'FLOAT_VECTOR' else v.value
                                             for v in a.data]]
            for a in C.active_object.data.attributes if a.name.startswith('.axm_')}


def packet():
    return dict(mesh=snapshot(), layers=layers(), directory=getattr(C.active_object, KEY))


def records(data):
    assert data['directory'].startswith('AMCS1:')
    return json.loads(data['directory'][6:])


def check_upgrade(old, upgraded):
    rows = records(upgraded)
    assert rows[:3] == records(old)
    owner = rows[3][0]
    assert rows[3][4]['version'] == rows[4][4]['version'] == 2
    assert rows[3][4]['owner'] == rows[4][4]['owner'] == owner
    assert rows[3][4]['witness'] == rows[4][4]['witness'] == len(FACES)
    assert all('witness' not in row[4] for row in rows[:3])
    assert set(upgraded['layers']) == set(old['layers']) | {f'.axm_{owner}_{s}' for s in 'pefw'}
    assert all(upgraded['layers'][k] == value for k, value in old['layers'].items())
    domain, kind, values = upgraded['layers'][f'.axm_{owner}_w']
    assert (domain, kind) == ('FACE', 'INT')

    # A new standalone mixed generation numbers original vertices in input order.
    rings = []
    for face in FACES:
        rings.append(min(seq[i:] + seq[:i] for seq in (face, face[::-1]) for i in range(len(seq))))
    assert values == [sorted(rings).index(ring) + 1 for ring in rings], values


def contents(parts):
    points, edges, faces = parts
    full_edges = set(edges)
    for face in faces:
        ring = FACES[face]
        full_edges.update(tuple(sorted(pair)) for pair in zip(ring, ring[1:] + ring[:1]))
    full_points = points.union(*(set(edge) for edge in full_edges))
    return full_points, full_edges, faces


def exercise(count, create_from=None):
    from axismeld import component_sets, menubar_runtime

    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    for index, (name, domain, *parts) in enumerate(CASES[:count]):
        mask = tuple(bool(ids) for ids in parts)
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        source = menubar_runtime.source_token(C)
        if create_from is not None and index >= create_from:
            C.tool_settings.mesh_select_mode = mask
            mesh = bmesh.from_edit_mesh(C.edit_object.data)
            for item in mesh.verts:
                if item.index in parts[0]:
                    item.select_set(True)
            for item in mesh.edges:
                if tuple(sorted(v.index for v in item.verts)) in parts[1]:
                    item.select_set(True)
            for item in mesh.faces:
                if item.index in parts[2]:
                    item.select_set(True)
            mesh.select_flush_mode()
            bmesh.update_edit_mesh(C.edit_object.data, destructive=False, loop_triangles=False)
            assert bpy.ops.mesh.axismeld_component_set(action='CREATE', name=name, source=source) == {'FINISHED'}
        token, = [key for key, label, kind in component_sets.rows(C) if label == name and kind == domain]
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        assert bpy.ops.mesh.axismeld_component_set(action='SELECT', token=token, source=source) == {'FINISHED'}
        assert tuple(C.tool_settings.mesh_select_mode) == mask
        mesh = bmesh.from_edit_mesh(C.edit_object.data)
        points, edges, faces = contents(parts)
        assert sorted(tuple(v.co) for v in mesh.verts if v.select) == sorted(VERTS[i] for i in points)
        for seq, rings in ((mesh.edges, edges), (mesh.faces, [FACES[i] for i in faces])):
            actual = sorted(sorted(tuple(v.co) for v in item.verts) for item in seq if item.select)
            expected = sorted(sorted(VERTS[i] for i in ring) for ring in rings)
            assert actual == expected, (name, actual, expected)
        print('RECALL', index, domain, len(points), len(edges), len(faces), flush=True)
    assert len(component_sets.rows(C)) == count
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def save(name):
    path = ROOT / name
    assert not path.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}


def open_scene(name):
    path = ROOT / name
    if name == 'legacy.blend':
        assert not path.stat().st_mode & stat.S_IWRITE
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}


info = dict(version=bpy.app.version_string, scripts={})
if STAGE == 'stock':
    assert bpy.app.version == (5, 3, 0) and 'axismeld' not in sys.modules
else:
    from axismeld import component_sets, component_tracking, set_management
    from bl_ui import space_axismeld_menubar
    modules = [component_sets, component_tracking, set_management, space_axismeld_menubar]
    if STAGE != 'create':
        from axismeld import component_evidence, component_extrusion, component_local
        modules.extend((component_evidence, component_extrusion, component_local))
    info['scripts'] = {m.__name__: digest(Path(m.__file__)) for m in modules}
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))

if STAGE == 'create':
    fixture()
    before = snapshot()
    exercise(3, create_from=0)
    old = packet()
    assert old['mesh'] == before
    assert set(old['layers']) == {f'.axm_{item[0]}_{suffix}' for item, suffixes in
                                  zip(records(old), ('p', 'pe', 'pf')) for suffix in suffixes}
    assert all(item[4]['version'] == 1 and 'topology' not in item[4] for item in records(old))
    save_json(ROOT / 'legacy.json', old)
    save('legacy.blend')
elif STAGE == 'upgrade':
    old = read_json(ROOT / 'legacy.json')
    open_scene('legacy.blend')
    assert packet() == old
    exercise(3)
    assert packet() == old
    exercise(5, create_from=3)
    upgraded = packet()
    assert upgraded['mesh'] == old['mesh']
    check_upgrade(old, upgraded)
    save_json(ROOT / 'upgraded.json', upgraded)
    save('upgraded.blend')
else:
    upgraded = read_json(ROOT / 'upgraded.json')
    check_upgrade(read_json(ROOT / 'legacy.json'), upgraded)
    if STAGE == 'stock':
        open_scene('upgraded.blend')
        assert snapshot() == upgraded['mesh'] and layers() == upgraded['layers']
        save('stock.blend')
    else:
        assert STAGE == 'verify'
        open_scene('stock.blend')
        assert packet() == upgraded
        exercise(5)
        assert packet() == upgraded

info['trackingLayers'] = len(layers())
info['userFields'] = snapshot()['fields']
save_json(FOLDER / 'stage.json', info)
print('UPGRADE_OK', STAGE, info['version'], info['trackingLayers'], flush=True)
