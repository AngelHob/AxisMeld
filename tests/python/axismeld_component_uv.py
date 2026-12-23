# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Apply seams and materials through component sets, unwrap, subdivide and round-trip."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


STAGES = ('create', 'reopen', 'clean')
FILES = ('Edited.blend', 'Clean.blend')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def launch():
    script = Path(__file__).resolve()
    sys.path.insert(0, str(script.parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    if root.is_relative_to(exe.parent) or root.exists() or args.output.is_symlink():
        parser.error('Use a new directory outside the installation')
    root.mkdir(parents=True)
    result = dict(passed=False, binary=digest(exe), script=digest(script), stages={})
    try:
        for stage in STAGES:
            work = root / stage
            work.mkdir()
            command = [str(exe), '--background', '--factory-startup', '--disable-autoexec', '--offline-mode',
                       '--threads', '4', '--python-exit-code', '1', '--python', str(script), '--', stage]
            log = work / 'events.log'
            with log.open('xb') as stream:
                run = subprocess.run(command, cwd=work, env=isolated_environment(work), stdout=stream,
                                     stderr=subprocess.STDOUT, timeout=120)
            data = log.read_bytes()
            sys.stdout.buffer.write(data)
            assert not run.returncode and data.rstrip().endswith(b'Blender quit') and b'COMPONENT_UV_PASS' in data
            assert not any(w in data.lower() for w in (b'traceback', b'not freed memory blocks', b'error: python'))
            result['stages'][stage] = read(work / 'checks.json')
        first, second, third = result['stages'].values()
        assert first['modules'] == second['modules'] == third['modules']
        assert first['output'] == second['input'] == digest(root / FILES[0])
        assert second['output'] == third['input'] == digest(root / FILES[1])
        assert first['geometry'] == second['geometry'] == third['geometry']
        assert result['binary'] == digest(exe) and result['script'] == digest(script)
        result['passed'] = True
    finally:
        write(root / 'result.json', result)
        print('COMPONENT_UV_RESULT', root / 'result.json', result['passed'])


if not __debug__:
    raise SystemExit('Run without Python optimization')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import bmesh
from axismeld import component_sets, component_tracking, menubar_runtime
from bl_ui import space_axismeld_menubar
from mathutils import Vector


C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
ROOT = WORK.parent


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def flush():
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def rim(edge):
    a, b = edge.verts
    return a.co.z == b.co.z == 1 and any(a.co[i] == b.co[i] and abs(a.co[i]) == 1 for i in (0, 1))


def roof(face):
    return all(v.co.z == 1 for v in face.verts)


def action(verb, token='', name=''):
    source = menubar_runtime.source_token(C)
    assert source and bpy.ops.mesh.axismeld_component_set(action=verb, source=source, name=name, token=token) == {'FINISHED'}


def recall(token, domain, count):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    action('SELECT', token)
    assert tuple(C.tool_settings.mesh_select_mode) == (False, domain == 'EDGE', domain == 'FACE')
    elements, match = (mesh().edges, rim) if domain == 'EDGE' else (mesh().faces, roof)
    assert sum(e.select for e in elements) == count and all(e.select == match(e) for e in elements)


def validate_uv(bm):
    layer = bm.loops.layers.uv.active
    for f in bm.faces:
        uv = [loop[layer].uv.copy() for loop in f.loops]
        assert abs(sum(a.cross(b) for a, b in zip(uv, uv[1:] + uv[:1]))) > 1e-7
        assert f.material_index == int(roof(f))
    for e in bm.edges:
        assert e.seam == rim(e)
        for vert in e.verts:
            a, b = [loop[layer].uv for f in e.link_faces for loop in f.loops if loop.vert == vert]
            assert ((a - b).length > 1e-5) == e.seam


def create():
    obj = C.active_object
    obj.data.materials.clear()
    for name in ('Hull', 'Roof'):
        obj.data.materials.append(bpy.data.materials.new(name))
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    for domain, match in (('EDGE', rim), ('FACE', roof)):
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = (False, domain == 'EDGE', domain == 'FACE')
        bm = mesh()
        for item in bm.edges if domain == 'EDGE' else bm.faces:
            if match(item):
                item.select_set(True)
        bm.select_flush_mode()
        flush()
        action('CREATE', name=domain)
    edge, face = component_sets.rows(C)
    recall(edge[0], 'EDGE', 4)
    assert bpy.ops.mesh.mark_seam(clear=False) == {'FINISHED'}
    recall(face[0], 'FACE', 1)
    obj.active_material_index = 1
    assert bpy.ops.object.material_slot_assign() == {'FINISHED'}
    assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    assert bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=0.02) == {'FINISHED'}
    validate_uv(mesh())
    recall(face[0], 'FACE', 1)
    bm = mesh()
    uv = bm.loops.layers.uv.active
    top, = [f for f in bm.faces if f.select]
    center = sum((loop[uv].uv for loop in top.loops), Vector((0, 0))) / len(top.loops)
    for loop in top.loops:
        loop[uv].uv = loop[uv].uv.lerp(center, 0.25)
    flush()
    validate_uv(bm)
    original = {tuple(f.normal): [(tuple(loop.vert.co), tuple(loop[uv].uv)) for loop in f.loops] for f in bm.faces}
    assert len(original) == 6
    assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    assert bpy.ops.mesh.subdivide(number_cuts=1, smoothness=0) == {'FINISHED'}
    bm = mesh()
    uv = bm.loops.layers.uv.active
    # Each new corner is an old corner or the mean of two/four old corners on its original side.
    for f in bm.faces:
        corners = original[tuple(f.normal)]
        for loop in f.loops:
            refs = [Vector(value) for co, value in corners if all(x == 0 or x == y for x, y in zip(loop.vert.co, co))]
            assert len(refs) in (1, 2, 4)
            expected = sum(refs, Vector((0, 0))) / len(refs)
            assert (loop[uv].uv - expected).length < 1e-5
    return component_sets.rows(C)


def snapshot():
    assert C.mode == 'OBJECT'
    data = C.active_object.data
    assert (len(data.vertices), len(data.edges), len(data.polygons), len(data.loops)) == (26, 48, 24, 96)
    assert [m.name for m in data.materials] == ['Hull', 'Roof']
    return dict(vertices=[list(v.co) for v in data.vertices],
                edges=[[list(e.vertices), e.use_seam] for e in data.edges],
                faces=[[list(f.vertices), f.material_index] for f in data.polygons],
                uvName=data.uv_layers.active.name,
                uv=[list(v.vector) for v in data.uv_layers.active.uv])


def clean():
    assert not getattr(C.active_object, component_sets.DIRECTORY)
    assert not any(a.name.startswith('.axm_') for a in C.active_object.data.attributes)


def suite(stage):
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
    runtime = Path(bpy.app.binary_path).resolve().parent
    modules = (component_sets, component_tracking, menubar_runtime, space_axismeld_menubar)
    paths = {m.__name__: Path(m.__file__).resolve(strict=True) for m in modules}
    assert all(path.is_relative_to(runtime) for path in paths.values())
    report = dict(modules={name: digest(path) for name, path in paths.items()})
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    index = STAGES.index(stage)
    reference = ROOT / 'create' / 'geometry.json'
    if index:
        source = ROOT / FILES[index - 1]
        report['input'] = digest(source)
        assert bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False) == {'FINISHED'}
        assert snapshot() == read(reference)
    if stage != 'clean':
        area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
        with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
            if not index:
                rows = create()
                write(WORK / 'sets.json', rows)
            else:
                assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
                rows = component_sets.rows(C)
                assert [list(row) for row in rows] == read(ROOT / 'create/sets.json')
            recall(rows[0][0], 'EDGE', 8)
            recall(rows[1][0], 'FACE', 4)
            validate_uv(mesh())
            if index:
                for token, _, _ in rows:
                    action('DELETE', token)
                assert not component_sets.rows(C)
                validate_uv(mesh())
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        target = ROOT / FILES[index]
        assert not target.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(target)) == {'FINISHED'}
        report['output'] = digest(target)
    if index:
        clean()
    state = snapshot()
    assert sum(e[1] for e in state['edges']) == 8 and sum(f[1] for f in state['faces']) == 4
    write(WORK / 'geometry.json', state)
    assert state == read(reference)
    report.update(geometry=digest(WORK / 'geometry.json'), seams=8, roofFaces=4, uvCorners=len(state['uv']))
    write(WORK / 'checks.json', report)
    print('COMPONENT_UV_PASS', stage, flush=True)


suite(sys.argv[-1])
