# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Observe active attribute order before and after separating two two-quad islands."""
import argparse
import json
import os
from pathlib import Path
import sys

SCRIPT = Path(__file__).resolve()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('plain', 'tagged'), required=True)
    parser.add_argument('--separate', choices=('LOOSE', 'SELECTED'), default='LOOSE')
    parser.add_argument('--active', choices=('ArtistPoint', 'ArtistFace'), default='ArtistFace')
    parser.add_argument('--inspect-only', action='store_true', help='Observe plain Mesh copies without Separate')
    args = parser.parse_args()
    assert sys.platform == 'win32' and __debug__
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    import axismeld_partition_scale as fx
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(exe), '--background', '--factory-startup', '--threads', '1', '--disable-autoexec',
           '--offline-mode', '--python-exit-code', '1', '--python', str(SCRIPT), '--',
           str(fixtures), args.case, args.separate, args.active, 'inspect' if args.inspect_only else 'run']
    report = dict(case=args.case, active=args.active, separate=args.separate, inspect_only=args.inspect_only,
                  script=fx.digest(SCRIPT), binary=fx.digest(exe), passed=False, separation_verified=False)
    log = root / 'events.log'
    try:
        report.update(run_private(cmd, isolated_environment(root), log, timeout=120))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1800:])
        trace = root / 'states.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        report['stages'] = [r['step'] for r in rows]
        report['errors'] = [r['step'] for r in rows if r['errors']]
        final = 'before' if args.inspect_only else 'object-after'
        report['passed'] = bool(report['returncode'] == report['foreground'] == 0 and report['samples'] > 0
                                and report['stages'][-1:] == [final] and not report['errors']
                                and b'SEPARATE_ACTIVE_OK' in data and b'BLI_assert failed' not in data
                                and b'Traceback' not in data and b'Not freed memory blocks' not in data
                                and data.rstrip().endswith(b'Blender quit'))
        report['separation_verified'] = report['passed'] and not args.inspect_only
    finally:
        fx.write(root / 'result.json', report)
    if not report['passed']:
        raise SystemExit(1)


def attributes(mesh):
    attrs = mesh.attributes
    names = [a.name for a in attrs]
    index = attrs.active_index
    return dict(edit=mesh.is_editmode, active=getattr(attrs.active, 'name', None), index=index,
                indexed=names[index] if 0 <= index < len(names) else None, order=names)


def record(step):
    row = dict(step=step, mode=C.mode, objects={}, errors=[])
    for obj in list(C.scene.objects):
        mesh = obj.data
        item = row['objects'][obj.name] = attributes(mesh)
        if item['active'] != ACTIVE:
            row['errors'].append([obj.name, item['active'], ACTIVE])
        if ACTION == 'inspect' and mesh.is_editmode:
            copy = mesh.copy()
            try:
                assert not copy.users and not copy.is_editmode
                item['storage_probe'] = attributes(copy)
            finally:
                bpy.data.meshes.remove(copy)
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(row), file=f)
    print(step, [(name, s['index'], s['active'], s.get('storage_probe', {}).get('active'))
                 for name, s in row['objects'].items()], flush=True)
    ERRORS.extend(row['errors'])


def choose(key, domain):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, domain == 'EDGE', domain == 'FACE')
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    bm.select_mode = {domain}
    layer = bm.faces.layers.int['ArtistFace']
    for face in bm.faces:
        if fx.includes(key, face[layer] // 2):
            if domain == 'EDGE':
                edge, = [e for e in face.edges if all(v.co.y == 0 for v in e.verts)]
                edge.select_set(True)
            else:
                face.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def run():
    assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    assert not C.preferences.filepaths.use_scripts_auto_execute and not bpy.data.filepath
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(path).resolve().is_relative_to(ROOT)
    assert CASE in ('plain', 'tagged') and ACTION in ('inspect', 'run')
    assert CASE == 'plain' or bookmarks.available()
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    assert set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for old in list(C.scene.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    mesh = bpy.data.meshes.new('Panels')
    coords = [(4*p + x, y, 0) for p in range(2) for x in range(3) for y in range(2)]
    mesh.from_pydata(coords, [], [(i, i+2, i+3, i+1) for i in (0, 2, 6, 8)])
    mesh.update()
    for title, domain in [('ArtistPoint', 'POINT'), ('ArtistFace', 'FACE')]:
        attr = mesh.attributes.new(title, 'INT', domain)
        for i, value in enumerate(attr.data):
            value.value = i
    mesh.attributes.active = mesh.attributes[ACTIVE]
    obj = bpy.data.objects.new('Panels', mesh)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    record('object-before')
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    record('enter')
    tokens = {}
    for key, (role, title, domain) in fx.SPEC.items():
        choose(key, domain)
        record('select-' + key)
        if CASE == 'tagged':
            tokens[key] = ROLES[role].edit(C, 'CREATE', name=title)
            record('create-' + key)
    if METHOD == 'SELECTED':
        choose('stripe', 'FACE')
    record('before')
    assert not ERRORS, ERRORS
    if ACTION == 'inspect':
        return
    assert bpy.ops.mesh.separate(type=METHOD) == {'FINISHED'}
    record('separated')
    assert C.mode == 'EDIT_MESH' and len(C.scene.objects) == 2
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    C.view_layer.update()
    record('object-after')
    islands = set()
    for owner in C.scene.objects:
        data = owner.data
        faces = sorted(v.value for v in data.attributes['ArtistFace'].data)
        island = faces[0] // 2
        assert faces == [2*island, 2*island + 1]
        islands.add(island)
        points = [v.value for v in data.attributes['ArtistPoint'].data]
        assert sorted(points) == list(range(6*island, 6*island + 6))
        assert [tuple(v.co) for v in data.vertices] == [coords[i] for i in points]
        for role, module in ROLES.items():
            rows = quick._decode(getattr(owner, module.DIRECTORY), directory=module.DIRECTORY)
            assert {r[0] for r in rows} == {t for k, t in tokens.items()
                                            if fx.SPEC[k][0] == role and fx.includes(k, island)}
    assert islands == {0, 1} and not ERRORS, ERRORS


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as quick, face_bookmarks as bookmarks

    fixtures, CASE, METHOD, ACTIVE, ACTION = sys.argv[-5:]
    sys.path.insert(0, fixtures)
    import axismeld_partition_scale as fx

    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    C, ERRORS = bpy.context, []
    ROLES = dict(quick=quick, bookmark=bookmarks)
    run()
    print('SEPARATE_ACTIVE_OK', CASE, ACTION, flush=True)
