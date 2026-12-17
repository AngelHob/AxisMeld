# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native edit-mode Separate, with coincident quick-set and face-bookmark memberships."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys

SCRIPT = Path(__file__).resolve()
CASES = ('selected', 'loose', 'material')
MEMBERS = {'A': [101], 'B': [202], 'Both': [101, 202]}
CORNERS = {i: [(x+offset, y, 0.) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
           for i, offset in ((101, 0), (202, 3))}


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=(*CASES, 'all'), default='selected')
    parser.add_argument('--baseline', action='store_true', help='Require duplicate directory identities')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows with assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    mode = 'baseline' if args.baseline else 'candidate'
    report = dict(mode=mode, passed=False, candidate_passed=False, script=digest(SCRIPT),
                  binary=digest(exe), cases={})
    try:
        for case in CASES if args.case == 'all' else (args.case,):
            work = root / case
            work.mkdir()
            log = work / 'events.log'
            command = [str(exe), '--background', '--factory-startup', '--threads', '1',
                       '--disable-autoexec', '--offline-mode', '--python-exit-code', '1',
                       '--python', str(SCRIPT), '--', case, mode]
            status = report['cases'][case] = run_private(command, isolated_environment(work), log, timeout=120)
            data = log.read_bytes()
            sys.stdout.buffer.write(data[-1800:])
            trace = work / 'states.jsonl'
            rows = [json.loads(x) for x in trace.read_text('utf8').splitlines()] if trace.exists() else []
            status['steps'] = [r['stage'] for r in rows]
            blend = work / 'separated.blend'
            if blend.exists():
                status['file'] = digest(blend)
            status['matched'] = bool(status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
                                     and status['steps'] == ['initial', 'separated', 'reopen']
                                     and all(r['ok'] and r['mode'] == mode and r['case'] == case for r in rows)
                                     and 'file' in status and b'Traceback' not in data
                                     and f'SEPARATE_GROUPS_OK {case} {mode}'.encode() in data
                                     and data.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in data)
            (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
        report['passed'] = all(item['matched'] for item in report['cases'].values())
        report['candidate_passed'] = report['passed'] and mode == 'candidate'
    finally:
        (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    if not report['passed']:
        raise SystemExit(1)


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


def edit(objects):
    assert C.mode == 'OBJECT'
    for obj in C.scene.objects:
        obj.select_set(obj in objects)
    C.view_layer.objects.active = objects[0]
    mode('EDIT')
    C.tool_settings.mesh_select_mode = (False, False, True)
    assert set(C.objects_in_mode) == set(objects)


def choose(ids):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    bm.select_mode = {'FACE'}
    bm.select_history.clear()
    layer = bm.faces.layers.int['ArtistFace']
    for face in bm.faces:
        if face[layer] in ids:
            face.select_set(True)
            bm.select_history.add(face)
            bm.faces.active = face
    bm.select_flush_mode()
    assert sorted(f[layer] for f in bm.faces if f.select) == ids
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def resolved(role, token):
    try:
        parts = role.members(C, token)
    except set_management.SetError as ex:
        return str(ex)
    result = {}
    for obj, domains in parts.items():
        assert set(domains) == {'FACE'} and obj in C.objects_in_mode
        bm = bmesh.from_edit_mesh(obj.data)
        layer = bm.faces.layers.int['ArtistFace']
        values = [f[layer] for f in bm.faces]
        assert all(0 <= i < len(values) for i in domains['FACE'])
        result[obj.name] = sorted(values[i] for i in domains['FACE'])
    return result


def read_all(tokens):
    return {key: {name: resolved(ROLES[key], token) for name, token in groups.items()}
            for key, groups in tokens.items()}


def write(stage, ok, **data):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(case=CASE, mode=MODE, stage=stage, ok=ok, **data)), file=f)
    print(stage, ok, data.get('both'), flush=True)


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    data = bpy.data.meshes.new('TwoIslands')
    data.from_pydata(CORNERS[101]+CORNERS[202], [], [(0, 1, 2, 3), (4, 5, 6, 7)])
    data.update()
    attr = data.attributes.new('ArtistFace', 'INT', 'FACE')
    for i, value in enumerate(CORNERS):
        attr.data[i].value = value
    if CASE == 'material':
        for name in ('First', 'Second'):
            data.materials.append(bpy.data.materials.new(name))
        data.polygons[1].material_index = 1
    obj = bpy.data.objects.new('Source', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    edit([obj])
    tokens = {key: {} for key in ROLES}
    for name, ids in MEMBERS.items():
        choose(ids)
        for key, role in ROLES.items():
            tokens[key][name] = role.edit(C, 'CREATE', name=name)
    assert len({t for group in tokens.values() for t in group.values()}) == 6
    before = read_all(tokens)
    initial = {key: getattr(obj, role.DIRECTORY) for key, role in ROLES.items()}
    ok = before == {key: {name: {obj.name: ids} for name, ids in MEMBERS.items()} for key in ROLES}
    write('initial', ok, tokens=tokens, both=before, raw=initial)
    assert ok
    choose([202])
    assert bpy.ops.mesh.separate(type=CASE.upper()) == {'FINISHED'}
    mode('OBJECT')
    C.view_layer.update()
    return tokens, initial


def snapshot(tokens):
    objects = sorted(C.scene.objects, key=lambda o: o.name)
    assert len(objects) == 2 and len({o.data for o in objects}) == 2
    owners, raw, labels, singles = {}, {}, {}, {}
    for obj in objects:
        mesh = obj.data
        assert (len(mesh.vertices), len(mesh.edges), len(mesh.polygons)) == (4, 4, 1)
        face = mesh.attributes['ArtistFace'].data[0].value
        assert face in CORNERS and face not in owners.values()
        actual = [tuple(mesh.vertices[i].co) for i in mesh.polygons[0].vertices]
        assert any(actual[i:]+actual[:i] == CORNERS[face] for i in range(4))
        owners[obj.name] = face
        raw[obj.name] = {key: getattr(obj, role.DIRECTORY) for key, role in ROLES.items()}
        labels[obj.name] = {key: [row[:4] for row in quick._decode(text, directory=ROLES[key].DIRECTORY)]
                            for key, text in raw[obj.name].items()}
        edit([obj])
        singles[obj.name] = read_all(tokens)
        mode('OBJECT')
    assert CASE != 'selected' or owners['Source'] == 101
    edit(objects)
    both = read_all(tokens)
    mode('OBJECT')
    return dict(owners=owners, raw=raw, labels=labels, singles=singles, both=both)


def check(state, tokens, initial, baseline):
    owners = state['owners']
    if baseline:
        return (all(value == initial for value in state['raw'].values())
                and all(state['both']['quick'][name] == 'COPIES' and state['both']['bookmark'][name] == 'BROKEN'
                        for name in MEMBERS)
                and all(item['bookmark'][name] == 'BROKEN' for item in state['singles'].values() for name in MEMBERS))
    for key, groups in tokens.items():
        for owner, face in owners.items():
            labels = state['labels'][owner][key]
            if sorted((t, name) for t, name, _, _ in labels) != sorted(
                    (groups[name], name) for name, ids in MEMBERS.items() if face in ids):
                return False
        for name, token in groups.items():
            expected = {owner: [face] for owner, face in owners.items() if face in MEMBERS[name]}
            if state['both'][key][name] != expected:
                return False
            for owner, face in owners.items():
                if face in MEMBERS[name] and len(expected) == 1 and state['singles'][owner][key][name] != expected:
                    return False
    return True


def run():
    assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert not C.preferences.filepaths.use_scripts_auto_execute and bookmarks.available()
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    assert ROOT.name == CASE and CASE in CASES and MODE in ('baseline', 'candidate')
    C.preferences.use_preferences_save = False
    tokens, initial = setup()
    before = snapshot(tokens)
    ok = check(before, tokens, initial, MODE == 'baseline')
    write('separated', ok, **before)
    path = ROOT / 'separated.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    signature = digest(path)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    after = snapshot(tokens)
    stable = before == after and digest(path) == signature
    passed = stable and check(after, tokens, initial, MODE == 'baseline')
    write('reopen', passed, stable=stable, **after)
    assert ok and passed
    print('SEPARATE_GROUPS_OK', CASE, MODE, flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as quick, face_bookmarks as bookmarks, set_management

    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    C = bpy.context
    CASE, MODE = sys.argv[-2:]
    ROLES = dict(quick=quick, bookmark=bookmarks)
    run()
