# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read active attributes across edit-mode Mesh copies without writing to any result."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys

SCRIPT = Path(__file__).resolve()
CASES = {'existing': 'ArtistFace', 'edit': 'EditFace', 'none': None}
VALUES = {'ArtistPoint': list(range(6)), 'ArtistFace': [101, 202], 'EditFace': [303, 404]}


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=(*CASES, 'all'), default='all')
    parser.add_argument('--baseline', action='store_true', help='Require direct copy mismatch, skip whole duplicate')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__ or (args.baseline and args.case == 'none'):
        parser.error('Windows with assertions required. Baseline requires an active attribute case.')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    mode = 'baseline' if args.baseline else 'candidate'
    cmd = [str(exe), '--background', '--factory-startup', '--threads', '1', '--disable-autoexec',
           '--offline-mode', '--python-exit-code', '1', '--python', str(SCRIPT), '--', args.case, mode]
    result = dict(case=args.case, mode=mode, binary=digest(exe), script=digest(SCRIPT),
                  passed=False, candidate_passed=False)
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=120))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2000:])
        trace = root / 'states.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['differences'] = [r for r in rows if r['errors']]
        result['passed'] = bool(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                                and b'COPY_ACTIVE_OK' in data and b'BLI_assert failed' not in data
                                and b'Traceback' not in data and b'Not freed memory blocks' not in data
                                and data.rstrip().endswith(b'Blender quit'))
        result['candidate_passed'] = result['passed'] and not args.baseline
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), 'utf8')
    if not result['passed']:
        raise SystemExit(1)


def describe(mesh):
    attrs = mesh.attributes
    return dict(edit=mesh.is_editmode, active=getattr(attrs.active, 'name', None),
                index=attrs.active_index, names=[a.name for a in attrs])


def setup(case):
    mesh = bpy.data.meshes.new('Source')
    mesh.from_pydata([(x, y, 0) for x in range(3) for y in range(2)], [],
                     [(0, 2, 3, 1), (2, 4, 5, 3)])
    mesh.update()
    for name, domain in [('ArtistPoint', 'POINT'), ('ArtistFace', 'FACE')]:
        layer = mesh.attributes.new(name, 'INT', domain)
        for entry, n in zip(layer.data, VALUES[name], strict=True):
            entry.value = n
    mesh.attributes.active = mesh.attributes['ArtistFace']
    obj = bpy.data.objects.new('Panel', mesh)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    if case == 'edit':
        bm = bmesh.from_edit_mesh(mesh)
        layer = bm.faces.layers.int.new('EditFace')
        for face, n in zip(bm.faces, VALUES['EditFace'], strict=True):
            face[layer] = n
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        mesh.attributes.active = mesh.attributes['EditFace']
    if case == 'none':
        mesh.attributes.active_index = -1
    C.view_layer.update()
    return obj


def measure(case, src, path, mesh):
    source = describe(src.data)
    assert source['edit'] and source['active'] == CASES[case]
    assert C.mode == 'EDIT_MESH' and C.edit_object == src
    assert mesh != src.data and not mesh.is_editmode
    target = describe(mesh)
    expected = source['active'] if source['active'] in target['names'] else None
    index = -1 if expected is None else target['names'].index(expected)
    errors = []
    if target['active'] != expected or target['index'] != index:
        errors.append('active')
    values = {name: [x.value for x in mesh.attributes[name].data]
              for name in VALUES if name in mesh.attributes}
    if any(values.get(name) != VALUES[name] for name in ('ArtistPoint', 'ArtistFace')):
        errors.append('original layers')
    if 'EditFace' in values and (case != 'edit' or values['EditFace'] != VALUES['EditFace']):
        errors.append('edit data')
    if path == 'copy' and 'EditFace' in values:
        errors.append('copy committed edits')
    if path == 'whole' and case == 'edit' and 'EditFace' not in values:
        errors.append('whole lost edits')
    row = dict(case=case, path=path, source=source, target=target, expected=expected, expected_index=index,
               values=values, errors=errors)
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(row), file=f)
    print(case, path, source['index'], target['index'], target['active'], 'expected', expected, errors, flush=True)
    return row


def trial(case):
    obj = setup(case)
    source = describe(obj.data)
    assert source['active'] == CASES[case] and (source['index'] == -1) == (case == 'none')
    rows = []
    # Calling new_from_object(original) in the previous build hits a known debug assertion.
    paths = ('copy',) if MODE == 'baseline' else ('copy', 'original', 'original_all', 'evaluated', 'to_mesh')
    for path in paths:
        if path == 'copy':
            mesh = obj.data.copy()
        elif path == 'original':
            mesh = bpy.data.meshes.new_from_object(obj)
        elif path == 'original_all':
            graph = C.evaluated_depsgraph_get()
            mesh = bpy.data.meshes.new_from_object(obj, preserve_all_data_layers=True, depsgraph=graph)
        elif path == 'evaluated':
            graph = C.evaluated_depsgraph_get()
            mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph))
        else:
            mesh = obj.to_mesh()
        try:
            rows.append(measure(case, obj, path, mesh))
        finally:
            if path == 'to_mesh':
                obj.to_mesh_clear()
            else:
                bpy.data.meshes.remove(mesh)
        assert describe(obj.data) == source
    if MODE == 'candidate':
        assert bpy.ops.object.axismeld_duplicate_from_edit('EXEC_DEFAULT') == {'FINISHED'}
        C.view_layer.update()
        other, = [o for o in C.scene.objects if o != obj]
        rows.append(measure(case, obj, 'whole', other.data))
        assert not other.select_get()
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert describe(obj.data)['active'] == CASES[case]
    return rows


def run():
    assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    assert not C.preferences.filepaths.use_scripts_auto_execute and not bpy.data.filepath
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(path).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    assert set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    assert MODE in ('baseline', 'candidate')
    rows = []
    for case in CASES if CASE == 'all' else [CASE]:
        for obj in list(C.scene.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        rows.extend(trial(case))
    errors = [r for r in rows if r['errors']]
    if MODE == 'baseline':
        assert any(r['path'] == 'copy' and r['case'] != 'none' for r in errors)
        assert all(r['case'] != 'none' and r['errors'] == ['active'] for r in errors)
    else:
        assert not errors, [(r['case'], r['path'], r['errors']) for r in errors]
    print('COPY_ACTIVE_OK', MODE, len(rows), flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh

    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    CASE, MODE = sys.argv[-2:]
    run()
