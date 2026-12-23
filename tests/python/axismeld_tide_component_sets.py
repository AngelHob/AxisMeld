# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Round-trip component sets on a private copy of the Tide07 vehicle library."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys


FILES = ('assets/Tide07.blend', 'assets/WithSets.blend', 'assets/Clean.blend')
STAGES = ('create', 'reopen', 'clean')
TARGETS = ('Hull_Pressure', 'Flexible hose')
DOMAINS = ('POINT', 'EDGE', 'FACE')


def digest(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def inventory(root):
    files = {}
    for path in sorted(root.rglob('*')):
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f'Unexpected link: {path}')
        if stat.S_ISREG(info.st_mode):
            files[path.relative_to(root).as_posix()] = digest(path)
        elif not stat.S_ISDIR(info.st_mode):
            raise ValueError(f'Unexpected entry: {path}')
    return files


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def launch():
    script = Path(__file__).resolve()
    sys.path.insert(0, str(script.parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--project', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    source = args.project.resolve(strict=True)
    root = args.output.resolve()
    if (root.exists() or args.output.is_symlink() or root.is_relative_to(source) or
            Path(os.path.abspath(args.output)).is_relative_to(Path(os.path.abspath(args.project))) or
            root.is_relative_to(binary.parent)):
        parser.error('Use a new folder outside the source and installation')
    before = inventory(source)
    if not {FILES[0], 'textures/HullMark.png', 'shots/Tide07.blend'} <= before.keys() or set(FILES[1:]) & before.keys():
        parser.error('Expected the original Tide07 project')
    root.mkdir(parents=True)
    write(root / 'source-before.json', before)
    project = root / 'project'
    report = dict(binary=digest(binary), script=digest(script), sourceFiles=len(before), stages={}, passed=False)
    try:
        shutil.copytree(source, project, symlinks=True)
        assert inventory(project) == before
        for stage in STAGES:
            work = root / stage
            work.mkdir()
            cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--threads', '4', '--python-exit-code', '1', '--python', str(script), '--', stage]
            log = work / 'events.log'
            with log.open('xb') as stream:
                proc = subprocess.run(cmd, cwd=work, env=isolated_environment(work), stdout=stream,
                                      stderr=subprocess.STDOUT, timeout=180)
            data = log.read_bytes()
            sys.stdout.buffer.write(data)
            assert not proc.returncode and data.rstrip().endswith(b'Blender quit') and b'TIDE_COMPONENT_PASS' in data
            assert not any(w in data.lower() for w in (b'traceback', b'not freed memory blocks', b'error: python'))
            report['stages'][stage] = read(work / 'checks.json')
        first, second, final = report['stages'].values()
        assert first['modules'] == second['modules'] == final['modules']
        assert first['output'] == second['input'] == digest(project / FILES[1])
        assert second['output'] == final['input'] == digest(project / FILES[2])
        assert first['input'] == before[FILES[0]]
        assert first['sets'] == second['sets']
        report['roundTrip'] = True
    finally:
        after = inventory(source)
        write(root / 'source-after.json', after)
        copied = inventory(project)
        report['sourceUnchanged'] = before == after
        report['copyUnchanged'] = all(copied.get(k) == v for k, v in before.items())
        report['newFiles'] = sorted(copied.keys() - before.keys())
        report['inputsUnchanged'] = report['binary'] == digest(binary) and report['script'] == digest(script)
        report['passed'] = bool(report.get('roundTrip') and report['sourceUnchanged'] and report['copyUnchanged']
                                and report['inputsUnchanged'] and report['newFiles'] == sorted(FILES[1:]))
        write(root / 'result.json', report)
        print('TIDE_COMPONENT_RESULT', root / 'result.json', report['passed'])
    assert report['passed']


if not __debug__:
    raise SystemExit('Run without Python optimization')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_sets, component_tracking, menubar_runtime, set_management
from bl_ui import space_axismeld_menubar


C = bpy.context
D = bpy.data
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
PROJECT = WORK.parent / 'project'


def fingerprint(values):
    return hashlib.sha256(json.dumps(values, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def snapshot():
    rows = {}
    for obj in D.objects:
        if obj.type != 'MESH':
            continue
        mesh = obj.data
        assert not obj.library and not mesh.library and mesh.uv_layers.active and mesh.materials
        rows[obj.name] = {
            'mesh': mesh.name, 'size': [len(mesh.vertices), len(mesh.edges), len(mesh.polygons), len(mesh.loops)],
            'coordinates': fingerprint([tuple(v.co) for v in mesh.vertices]),
            'edges': fingerprint([tuple(e.vertices) for e in mesh.edges]),
            'polygons': fingerprint([tuple(p.vertices) for p in mesh.polygons]),
            'uv': [[layer.name, layer.active_render, fingerprint([tuple(v.vector) for v in layer.uv])]
                   for layer in mesh.uv_layers],
            'activeUV': mesh.uv_layers.active.name,
            'groups': [g.name for g in obj.vertex_groups],
            'weights': fingerprint([[(g.group, g.weight) for g in v.groups] for v in mesh.vertices]),
            'slots': [[s.link, s.material.name] for s in obj.material_slots],
            'materialIndices': fingerprint([p.material_index for p in mesh.polygons]),
        }
    assert len(rows) == len(D.meshes) == 170 and len(D.materials) == 12 and rows[TARGETS[1]]['groups']
    return rows


def compare(label, baseline):
    state = snapshot()
    write(WORK / (label + '.json'), state)
    assert state.keys() == baseline.keys()
    diff = {k: [field for field, value in row.items() if baseline[k][field] != value]
            for k, row in state.items() if row != baseline[k]}
    assert not diff, diff


def action(verb, token='', name=''):
    source = menubar_runtime.source_token(C)
    assert source and bpy.ops.mesh.axismeld_component_set(action=verb, token=token, name=name, source=source) == {'FINISHED'}


def selection(domain, indices=None):
    mode = tuple(d == domain for d in DOMAINS)
    if indices is not None:
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = mode
    assert tuple(C.tool_settings.mesh_select_mode) == mode
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    seq = (bm.verts, bm.edges, bm.faces)[DOMAINS.index(domain)]
    if indices is not None:
        seq.ensure_lookup_table()
        for i in indices:
            seq[i].select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(C.edit_object.data, destructive=False, loop_triangles=False)
    return [i for i, element in enumerate(seq) if element.select]


def exercise(obj, create):
    assert bpy.ops.object.select_all(action='DESELECT') == {'FINISHED'}
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert C.edit_object == obj and len(C.objects_in_mode) == 1
    if create:
        assert not component_sets.rows(C)
        for domain in DOMAINS:
            assert selection(domain, [0, 4, 8]) == [0, 4, 8]
            action('CREATE', name='潮汐 ' + domain)
    rows = component_sets.rows(C)
    assert [r[2] for r in rows] == list(DOMAINS)
    for token, name, domain in rows:
        assert name == '潮汐 ' + domain
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        action('SELECT', token)
        assert selection(domain) == [0, 4, 8]
    if not create:
        for token, name, domain in rows:
            assert selection(domain, [1, 5, 9]) == [1, 5, 9]
            action('UPDATE', token)
            new, = [key for key, label, d in component_sets.rows(C) if label == name and d == domain]
            # The old token can still name a shared point layer, but never a live set.
            assert new != token and token not in {key for key, _, _ in component_sets.rows(C)}
            assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
            action('SELECT', new)
            assert selection(domain) == [1, 5, 9]
            action('DELETE', new)
        assert not component_sets.rows(C)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    layers = {attr.name for attr in obj.data.attributes if attr.name.startswith('.axm_')}
    expected = {component_tracking.layer_names(token, d)[-1] for token, _, d in rows}
    assert len(expected) == 3
    witness = f'.axm_{rows[0][0]}_w'
    if create and len(obj.data.polygons) <= 65536:
        probe = bmesh.new()
        try:
            probe.from_mesh(obj.data)
            if (len(obj.data.loops) <= 262144 and
                    any(all(e.is_manifold and e.is_contiguous for e in f.edges) for f in probe.faces)):
                expected.add(witness)
                assert sorted(v.value for v in obj.data.attributes[witness].data) == list(range(1, len(probe.faces) + 1))
        finally:
            probe.free()
    assert layers == (expected if create else set())
    return rows


def check_clean():
    for obj in D.objects:
        if obj.type == 'MESH':
            assert not getattr(obj, component_sets.DIRECTORY)
            assert not any(a.name.startswith('.axm_') for a in obj.data.attributes)


def suite(stage):
    assert bpy.app.background and not bpy.app.online_access and not D.filepath
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
    runtime = Path(bpy.app.binary_path).resolve().parent
    modules = (component_sets, component_tracking, menubar_runtime, set_management, space_axismeld_menubar)
    paths = {m.__name__: Path(m.__file__).resolve(strict=True) for m in modules}
    assert all(path.is_relative_to(runtime) for path in paths.values())
    C.preferences.use_preferences_save = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    index = STAGES.index(stage)
    path = PROJECT / FILES[index]
    assert path.resolve(strict=True) == path
    report = dict(input=digest(path), modules={name: digest(f) for name, f in paths.items()})
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert Path(D.filepath).resolve() == path and not D.libraries
    texture = Path(bpy.path.abspath(D.images['HullMark.png'].filepath)).resolve(strict=True)
    assert texture == PROJECT / 'textures/HullMark.png'
    if stage == 'create':
        check_clean()
        baseline = snapshot()
        write(WORK / 'before.json', baseline)
    else:
        baseline = read(WORK.parent / 'create/before.json')
        compare('before', baseline)
    report['meshCount'] = len(baseline)
    report['materials'] = len(D.materials)
    report['targets'] = {k: baseline[k] for k in TARGETS}
    if stage != 'clean':
        area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
        with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
            report['sets'] = {name: exercise(D.objects[name], stage == 'create') for name in TARGETS}
        compare('after', baseline)
        target = PROJECT / FILES[index + 1]
        assert target.resolve() == target and not target.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(target), relative_remap=True) == {'FINISHED'}
        report['output'] = digest(target)
    if stage != 'create':
        check_clean()
    write(WORK / 'checks.json', report)
    print('TIDE_COMPONENT_PASS', stage, flush=True)


suite(sys.argv[-1])
