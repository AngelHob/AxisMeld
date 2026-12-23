# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check native Mesh merge proof lifetime and separation from user fields in GLB and FBX."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def launch():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    command = [str(args.blender.resolve(strict=True)), '--background', '--factory-startup',
               '--offline-mode', '--disable-autoexec', '--threads', '1', '--python-exit-code', '1',
               '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(command, cwd=root, env=isolated_environment(root), timeout=120,
                              stdout=stream, stderr=subprocess.STDOUT)
    output = log.read_bytes()
    if proc.returncode or b'MERGE_PROOF_IO_OK' not in output or b'Traceback' in output:
        sys.stdout.buffer.write(output[-3000:])
        raise SystemExit(1)
    print((root / 'result.json').read_text('utf8'))


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
import bmesh
from axismeld import component_sets as sets, menubar_runtime

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
C = bpy.context
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
KEY = 'axismeld_merge_proof'
USER = 'AMMP1:0:' + '7b' * 16 + '/42/65'
CONTROL = 'studio_mesh_note'
VALUE = 'ArtistMeshControl'
report = {'exports': {}, 'cases': []}


def passed(label):
    print('PASS', label, flush=True)
    report['cases'].append(label)


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


def action(verb, name):
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(area=area, region=region):
        token = ''
        if verb != 'CREATE':
            token, = [t for t, label, d in sets.rows(C) if label == name and d == 'POINT']
        status = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', False, action=verb, name=name, token=token,
                                               source=menubar_runtime.source_token(C))
        assert status == {'FINISHED'}, (verb, name, status)


def check(mesh, expected):
    assert mesh[KEY] == USER and mesh[CONTROL] == VALUE
    assert getattr(mesh, KEY) == expected
    system = mesh.bl_system_properties_get() or {}
    if expected:
        assert system[KEY] == expected
    else:
        assert KEY not in system.keys(), 'The last proof must be unset, not a blank system property'


def pick(mesh, coords):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(mesh)
    for v in bm.verts:
        if tuple(v.co) in coords:
            v.select_set(True)
    bm.select_flush_mode()
    assert sum(v.select for v in bm.verts) == len(coords)
    bmesh.update_edit_mesh(mesh, destructive=False, loop_triangles=False)


def fixture(bad=None):
    assert C.mode == 'OBJECT'
    assert bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0)) == {'FINISHED'}
    obj = C.object
    mesh = obj.data
    mesh[KEY], mesh[CONTROL] = USER, VALUE
    check(mesh, '')
    mode('EDIT')
    C.tool_settings.mesh_select_mode = (True, False, False)
    pair = {(-1, -1, -1), (1, -1, -1)}
    for name in ('First', 'Second'):
        pick(mesh, pair)
        action('CREATE', name)
    rows = sets._read(obj)
    assert len(rows) == 2 and rows[1][4]['owner'] == rows[0][0]
    owner = rows[0][0]
    pick(mesh, pair)
    bm = bmesh.from_edit_mesh(mesh)
    layer = bm.verts.layers.float_vector['.axm_' + owner + '_p']
    codes = []
    for v in bm.verts:
        if v.select:
            x, y, z = v[layer]
            assert x.is_integer() and y.is_integer() and z == x*x + y*y + 1
            codes.append((int(x) + 2048) | ((int(y) + 2048) << 12))
    assert len(set(codes)) == 2
    proof = f'AMMP1:0:{owner}/{codes[0]}/{codes[1]}'
    if bad is not None:
        setattr(mesh, KEY, bad)
        check(mesh, bad)
    before = getattr(obj, sets.DIRECTORY)
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(mesh)
    assert (len(bm.verts), len(bm.edges), len(bm.faces)) == (7, 11, 6)
    if bad is not None:
        assert getattr(obj, sets.DIRECTORY) == before
        check(mesh, bad)
    else:
        check(mesh, proof)
        for row in sets._read(obj):
            assert row[4]['mergeCenter'][:3] == ['AMMC1', *codes]
    mode('OBJECT')
    return obj, proof, owner


def mesh_fields(path):
    if path.suffix == '.glb':
        raw = path.read_bytes()
        assert raw[:4] == b'glTF' and raw[16:20] == b'JSON'
        doc = json.loads(raw[20:20 + int.from_bytes(raw[12:16], 'little')])
        mesh, = doc['meshes']
        return mesh.get('extras', {})
    from io_scene_fbx import parse_fbx
    tree, _ = parse_fbx.parse(str(path))
    objects, = [e for e in tree.elems if e.id == b'Objects']
    geom, = [e for e in objects.elems if e.id == b'Geometry' and e.props[2] == b'Mesh']
    result = {}
    for block in geom.elems:
        if block.id != b'Properties70':
            continue
        for prop in block.elems:
            if prop.id == b'P' and prop.props[0] in {KEY.encode(), CONTROL.encode()}:
                key = prop.props[0].decode()
                assert key not in result
                result[key] = prop.props[-1].decode()
    return result


def export(obj, proof, owner):
    assert C.selected_objects == [obj]
    mesh = obj.data
    directory = getattr(obj, sets.DIRECTORY)
    support = {}
    for phase in ('collision', 'private'):
        if phase == 'private':
            del mesh[KEY]
        mesh.update_tag()
        obj.update_tag()
        C.view_layer.update()
        before = dict(mesh.items())
        for fmt in ('glb', 'fbx'):
            path = ROOT / (phase + '.' + fmt)
            if fmt == 'glb':
                result = bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', use_selection=True,
                                                   export_apply=False, export_attributes=True, export_extras=True)
            else:
                result = bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True, object_types={'MESH'},
                                                  use_custom_props=True, use_mesh_modifiers=False, bake_anim=False)
            assert result == {'FINISHED'} and path.stat().st_size
            raw = path.read_bytes()
            assert proof.encode() not in raw and owner.encode() not in raw, path.name
            fields = mesh_fields(path)
            capable = fields.get(CONTROL) == VALUE
            assert support.setdefault(fmt, capable) == capable
            if not capable:
                assert fmt == 'fbx' and VALUE.encode() not in raw and KEY not in fields, fields
            elif phase == 'collision':
                assert fields.get(KEY) == USER, fields
            else:
                assert KEY not in fields and USER.encode() not in raw, fields
            assert getattr(mesh, KEY) == proof and getattr(obj, sets.DIRECTORY) == directory
            assert dict(mesh.items()) == before
            report['exports'][path.name] = dict(systemExcluded=True, meshCustomProperties=capable,
                                                userValuePresent=fields.get(KEY) == USER)
            print('EXPORT', path.name, report['exports'][path.name], flush=True)
    mesh[KEY] = USER
    check(mesh, proof)


def remove_both(obj, proof, final):
    mode('EDIT')
    action('DELETE', 'First')
    check(obj.data, proof)
    action('DELETE', 'Second')
    assert not sets.rows(C)
    check(obj.data, final)
    mode('OBJECT')
    check(obj.data, final)


original, proof, owner = fixture()
assert original.data.users == 1
export(original, proof, owner)
remove_both(original, proof, '')
passed('Last single-user reference removed')

original, proof, _ = fixture()
assert bpy.ops.object.duplicate(linked=True) == {'FINISHED'}
other = C.object
assert other != original and original.data == other.data and other.data.users == 2
unchanged = getattr(original, sets.DIRECTORY)
remove_both(other, proof, proof)
assert getattr(original, sets.DIRECTORY) == unchanged
bpy.ops.object.select_all(action='DESELECT')
original.select_set(True)
C.view_layer.objects.active = original
mode('EDIT')
pick(original.data, {(-1, 1, 1)})
action('SELECT', 'First')
bm = bmesh.from_edit_mesh(original.data)
assert [tuple(v.co) for v in bm.verts if v.select] == [(0, -1, -1)]
mode('OBJECT')
bpy.data.objects.remove(other, do_unlink=True)
assert original.data.users == 1
remove_both(original, proof, '')
passed('Shared proof retained, reusable, then removed on single user')

prefix = 'AMMP1:0:' + 'ac' * 16
for case, bad in [('future', 'AMMP2:0:unknown'), ('same-code', prefix + '/8/8'),
                  ('leading-zero', prefix + '/02/3'), ('duplicate', prefix + '/2/3,' + 'ac' * 16 + '/4/5')]:
    fixture(bad)
    passed('Malformed field retained on merge ' + case)

obj, _, _ = fixture()
bad = prefix + '/4/4'
setattr(obj.data, KEY, bad)
remove_both(obj, bad, bad)
passed('Malformed field retained on delete')
(ROOT / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
print('MERGE_PROOF_IO_OK', flush=True)
