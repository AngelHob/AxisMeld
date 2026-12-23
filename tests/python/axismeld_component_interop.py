# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Round-trip component sets via stock Blender 5.3 and check mesh interchange controls."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('blender', 'stock', 'output'):
        parser.add_argument('--' + arg, required=True, type=Path)
    args = parser.parse_args()
    candidate = args.blender.resolve(strict=True)
    stock = args.stock.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    hashes = {'candidate': digest(candidate), 'stock': digest(stock)}
    for stage, binary in [('create', candidate), ('stock', stock), ('verify', candidate)]:
        folder = root / stage
        folder.mkdir()
        cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve()), '--', stage]
        log = folder / 'console.log'
        with log.open('xb') as stream:
            result = subprocess.run(cmd, env=isolated_environment(folder), cwd=folder, stdout=stream,
                                    stderr=subprocess.STDOUT, timeout=120)
        data = log.read_bytes()
        if result.returncode or b'INTEROP_OK' not in data or b'Traceback' in data:
            sys.stdout.buffer.write(data[-2400:])
            raise SystemExit(1)
        for line in data.splitlines():
            if b'INTEROP_OK' in line or b'WARNING' in line.upper() or b'EXTRA_FIELDS' in line:
                print(line.decode(errors='replace'))
        hashes[stage + '_scripts'] = json.loads((folder / 'scripts.json').read_text())
        if stage == 'verify' and hashes['create_scripts'] != hashes['verify_scripts']:
            raise RuntimeError('Candidate changed between runs')
        for file in ('source.blend', 'stock.blend'):
            if stage == 'create' and file == 'stock.blend':
                continue
            current = digest(root / file)
            if hashes.setdefault(file, current) != current:
                raise RuntimeError('Unexpected change to ' + file)
    (root / 'result.json').write_text(json.dumps(hashes, indent=2), encoding='utf8')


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
DOMAINS = ('POINT', 'EDGE', 'FACE')
FORMATS = ('fbx', 'glb', 'attributes.glb')


def snapshot(mesh):
    return dict(points=[list(v.co) for v in mesh.vertices],
                edges=[list(e.vertices) for e in mesh.edges],
                faces=[[list(f.vertices), f.material_index] for f in mesh.polygons],
                uv={uv.name: [list(item.vector) for item in uv.uv] for uv in mesh.uv_layers},
                materials=[m.name for m in mesh.materials])


def tracking(mesh):
    return {a.name: [a.domain, a.data_type, [list(v.vector) if a.data_type == 'FLOAT_VECTOR' else v.value
                                             for v in a.data]] for a in mesh.attributes if a.name.startswith('.axm_')}


def exercise(expected=None):
    from axismeld import component_sets, menubar_runtime

    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    bpy.utils.keyconfig_set(str(preset))
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    if expected is not None:
        assert [list(row) for row in component_sets.rows(C)] == expected
    for index, domain in enumerate(DOMAINS):
        name = 'Interop_' + domain
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        mask = tuple(d == domain for d in DOMAINS)
        source = menubar_runtime.source_token(C)
        if expected is None:
            C.tool_settings.mesh_select_mode = mask
            bm = bmesh.from_edit_mesh(C.edit_object.data)
            item, = [item for item in (bm.verts, bm.edges, bm.faces)[index]
                     if all(all(c == 1 for c in v.co[:3 - index])
                            for v in ((item,) if index == 0 else item.verts))]
            item.select_set(True)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(C.edit_object.data, destructive=False, loop_triangles=False)
            assert bpy.ops.mesh.axismeld_component_set(action='CREATE', name=name, source=source) == {'FINISHED'}
        else:
            token, = [key for key, label, kind in expected if label == name and kind == domain]
            assert bpy.ops.mesh.axismeld_component_set(action='SELECT', token=token, source=source) == {'FINISHED'}
            assert tuple(C.tool_settings.mesh_select_mode) == mask
            bm = bmesh.from_edit_mesh(C.edit_object.data)
            item, = [item for item in (bm.verts, bm.edges, bm.faces)[index] if item.select]
            points = sorted(tuple(v.co) for v in ((item,) if index == 0 else item.verts))
            assert points == sorted((1, y, z) for y in ((-1, 1) if index == 2 else (1,))
                                    for z in ((-1, 1) if index else (1,)))
    rows = [list(row) for row in component_sets.rows(C)]
    assert len(rows) == 3
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    return rows


def markers(rows):
    return ['.axm_', 'AMCS1:', 'axismeld_component_sets', 'Interop_', *(row[0] for row in rows)]


def probe_extras(rows):
    obj = C.active_object
    obj['studio_field'] = 'ArtistValue'
    obj['axismeld_component_sets'] = 'ArtistData'
    report = {}
    for fmt in ('fbx', 'glb'):
        path = ROOT / ('extras.' + fmt)
        if fmt == 'fbx':
            status = bpy.ops.export_scene.fbx(filepath=str(path), object_types={'MESH'}, bake_anim=False,
                                              use_custom_props=True)
        else:
            status = bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', use_selection=True,
                                               export_attributes=True, export_extras=True)
        assert status == {'FINISHED'} and path.stat().st_size
        payload = path.read_bytes()
        report[fmt] = [marker for marker in markers(rows)
                       if marker != 'axismeld_component_sets' and marker.encode() in payload]
        assert not report[fmt], (fmt, report)
        assert b'studio_field' in payload and b'ArtistValue' in payload
        if fmt == 'glb':
            assert payload[:4] == b'glTF' and payload[16:20] == b'JSON'
            size = int.from_bytes(payload[12:16], 'little')
            node, = json.loads(payload[20:20 + size])['nodes']
            assert node['extras']['studio_field'] == 'ArtistValue'
            assert node['extras']['axismeld_component_sets'] == 'ArtistData'
            assert obj.axismeld_component_sets.startswith('AMCS1:')
            report['user'] = node['extras']
    (ROOT / 'extras.json').write_text(json.dumps(report, indent=2))
    print('EXTRA_FIELDS', report, flush=True)


def export(label, rows):
    for fmt in FORMATS:
        path = ROOT / (label + '.' + fmt)
        if fmt == 'fbx':
            status = bpy.ops.export_scene.fbx(filepath=str(path), object_types={'MESH'}, bake_anim=False)
        else:
            status = bpy.ops.export_scene.gltf(filepath=str(path), export_format='GLB', use_selection=True,
                                               export_attributes=fmt == 'attributes.glb')
        assert status == {'FINISHED'} and path.stat().st_size
        payload = path.read_bytes()
        for marker in markers(rows):
            assert marker.encode() not in payload, (fmt, marker)


def compare_imports():
    reports = {}
    for fmt in FORMATS:
        for label in ('plain', 'marked'):
            assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
            path = str(ROOT / (label + '.' + fmt))
            if fmt == 'fbx':
                status = bpy.ops.import_scene.fbx(filepath=path, use_image_search=False)
            else:
                status = bpy.ops.import_scene.gltf(filepath=path)
            assert status == {'FINISHED'}
            mesh, = [o.data for o in C.scene.objects if o.type == 'MESH']
            assert not tracking(mesh) and mesh.uv_layers.active and len(mesh.materials) == 2
            reports[label, fmt] = dict(snapshot(mesh), attributes=sorted(
                (a.name, a.domain, a.data_type) for a in mesh.attributes))
        assert reports['plain', fmt] == reports['marked', fmt], fmt
    (ROOT / 'imports.json').write_text(json.dumps({k + '.' + f: v for (k, f), v in reports.items()}))


source = ROOT / 'source.blend'
stock = ROOT / 'stock.blend'
packet = ROOT / 'expected.json'
scripts = {}
if STAGE != 'stock':
    from axismeld import component_sets, component_tracking, set_management
    from bl_ui import space_axismeld_menubar
    from io_scene_gltf2.blender.com import extras
    for module in (component_sets, component_tracking, set_management, space_axismeld_menubar, extras):
        scripts[module.__name__] = digest(Path(module.__file__))
(FOLDER / 'scripts.json').write_text(json.dumps(scripts, indent=2))
if STAGE == 'create':
    mesh = C.active_object.data
    assert mesh.uv_layers.active and len(mesh.vertices) == 8
    mesh.materials.clear()
    for label in ('Red', 'Blue'):
        mesh.materials.append(bpy.data.materials.new(label))
    for face in mesh.polygons:
        face.material_index = face.index % 2
    before = snapshot(mesh)
    assert not tracking(mesh)
    export('plain', [])
    rows = exercise()
    assert snapshot(mesh) == before
    expected_layers = {f'.axm_{key}_{domain[0].lower()}' for key, _, domain in rows}
    witness = f'.axm_{rows[0][0]}_w'
    assert set(tracking(mesh)) == expected_layers | {witness}
    assert sorted(v.value for v in mesh.attributes[witness].data) == list(range(1, len(mesh.polygons) + 1))
    packet.write_text(json.dumps(dict(rows=rows, mesh=before, tracking=tracking(mesh))))
    assert bpy.ops.wm.save_as_mainfile(filepath=str(source)) == {'FINISHED'}
    export('marked', rows)
    probe_extras(rows)
    del mesh
else:
    if STAGE == 'stock':
        assert bpy.app.version[:2] == (5, 3) and 'axismeld' not in sys.modules
    path = source if STAGE == 'stock' else stock
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}
    expected = json.loads(packet.read_text())
    mesh = C.active_object.data
    assert snapshot(mesh) == expected['mesh'] and tracking(mesh) == expected['tracking']
    if STAGE == 'stock':
        assert bpy.ops.wm.save_as_mainfile(filepath=str(stock)) == {'FINISHED'}
    else:
        del mesh
        exercise(expected['rows'])
        compare_imports()
print('INTEROP_OK', STAGE, bpy.app.version_string, flush=True)
