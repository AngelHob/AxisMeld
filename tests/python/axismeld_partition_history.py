# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Separate history for two coincident catalogs on a private interactive desktop."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
ART, UV = 'ArtistCorner', 'PaintUV'
STAGES = ['initial', 'split', 'undo', 'redo', 'undo-again', 'branch', 'branch-undo', 'branch-redo']


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (fixtures / 'axismeld_separate_groups.py').resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env.pop('AXISMELD_TEST_ISOLATE_COMPONENTS', None)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--window-geometry', '40', '40', '1440', '900',
           '--python-exit-code', '1', '--python', str(SCRIPT), '--', str(helper)]
    result = dict(binary=digest(exe), helper=digest(helper), script=digest(SCRIPT), passed=False)
    try:
        result.update(run_private(cmd, env, log, timeout=150))
        text = log.read_bytes()
        trace = root / 'states.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        stages = [row['stage'] for row in rows]
        errors = {row['stage']: row['errors'] for row in rows if row['errors']}
        passed = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
                  and b'PARTITION_HISTORY_DONE' in text and b'Traceback' not in text
                  and b'Not freed memory blocks' not in text and text.rstrip().endswith(b'Blender quit')
                  and not errors and stages == STAGES)
        result.update(passed=passed, stages=stages, errors=errors)
        sys.stdout.buffer.write(text[-2600:])
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
import bmesh
from axismeld import component_sets as quick, face_bookmarks as bookmarks

helper = Path(sys.argv[-1]).resolve(strict=True)
sys.path.insert(0, str(helper.parent))
import axismeld_separate_groups as fixture

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
C = bpy.context
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert not C.preferences.filepaths.use_scripts_auto_execute and bookmarks.available()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(fixture.__file__).resolve() == helper
for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
    assert Path(path).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
fixture.C, fixture.bpy, fixture.bmesh = C, bpy, bmesh
ROLES = dict(quick=quick, bookmark=bookmarks)
CORNERS, MEMBERS = fixture.CORNERS, fixture.MEMBERS


def settle(n=8):
    for _ in range(n):
        yield


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    mesh = bpy.data.meshes.new('TwoIslands')
    mesh.from_pydata(CORNERS[101] + CORNERS[202], [], [(0, 1, 2, 3), (4, 5, 6, 7)])
    mesh.update()
    attr = mesh.attributes.new('ArtistFace', 'INT', 'FACE')
    for i, value in enumerate(CORNERS):
        attr.data[i].value = value
    uv = mesh.uv_layers.new(name=UV)
    for i, item in enumerate(uv.uv):
        item.vector = (i / 16, 1 - i / 16)
    attr = mesh.attributes.new(ART, 'FLOAT_VECTOR', 'CORNER')
    for i, item in enumerate(attr.data):
        item.vector = (i, 2, -3)
    mesh.attributes.active = attr
    obj = bpy.data.objects.new('Source', mesh)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    fixture.edit([obj])
    tokens = {role: {} for role in ROLES}
    for name, ids in MEMBERS.items():
        fixture.choose(ids)
        for role, module in ROLES.items():
            tokens[role][name] = module.edit(C, 'CREATE', name=name)
    assert len({t for groups in tokens.values() for t in groups.values()}) == 6
    fixture.choose([202])
    assert bpy.ops.ed.undo_push(message='Both catalogs before Separate') == {'FINISHED'}
    return tokens


def geometry(bm):
    face_id = bm.faces.layers.int['ArtistFace']
    artist = bm.loops.layers.float_vector[ART]
    uv = bm.loops.layers.uv[UV]
    ids = [f[face_id] for f in bm.faces]
    assert len(bm.verts) == len(bm.edges) == len(ids) * 4 and all(len(v.link_faces) == 1 for v in bm.verts)
    for face, value in zip(bm.faces, ids):
        points = [tuple(loop.vert.co) for loop in face.loops]
        assert any(points[i:] + points[:i] == CORNERS[value] for i in range(4)), points
        for loop, point in zip(face.loops, points):
            i = list(CORNERS).index(value) * 4 + CORNERS[value].index(point)
            assert tuple(loop[artist]) == (i, 2, -3) and tuple(loop[uv].uv) == (i / 16, 1 - i / 16), (value, i)
    return ids


def inspect_mesh(obj, bm, tokens, errors):
    mesh = obj.data
    active = (getattr(mesh.attributes.active, 'name', None), getattr(mesh.uv_layers.active, 'name', None))
    raw = {k: getattr(obj, module.DIRECTORY) for k, module in ROLES.items()}
    result = dict(active=active, raw=raw, records={}, layers={})
    if active != (ART, UV):
        errors.append(f'{obj.name}: active {active}')
    try:
        ids = geometry(bm)
        result['ids'] = sorted(ids)
        required = set()
        for key, text in raw.items():
            items = quick._decode(text, directory=ROLES[key].DIRECTORY)
            labels = result['records'][key] = {}
            for token, name, slot, total, record in items:
                required.update(quick.evidence.layers(token, record))
                resolved = quick._resolve(bm, token, record, mesh=mesh)
                assert set(resolved) == {'FACE'} and all(0 <= i < len(ids) for i in resolved['FACE'])
                members = sorted(ids[i] for i in resolved['FACE'])
                assert name not in labels and token == tokens[key][name], (name, token)
                labels[name] = dict(slot=slot, total=total, members=members, copy=record.get('copy'))
            want = {k: sorted(set(ids) & set(v)) for k, v in MEMBERS.items() if set(ids).intersection(v)}
            if {k: v['members'] for k, v in labels.items()} != want:
                errors.append(f'{obj.name}: {key} members')
        for seq, store, cast in ((bm.verts, bm.verts.layers.float_vector, tuple),
                                 (bm.edges, bm.edges.layers.int, int), (bm.faces, bm.faces.layers.int, int)):
            for name in store.keys():
                if name.startswith('.axm_'):
                    layer = store[name]
                    result['layers'][name] = [cast(e[layer]) for e in seq]
        if required != result['layers'].keys():
            errors.append(f'{obj.name}: physical layers {sorted(required ^ result["layers"].keys())}')
    except (ValueError, RuntimeError, KeyError, TypeError, IndexError, AssertionError) as exc:
        errors.append(f'{obj.name}: {type(exc).__name__} {exc} at {traceback.extract_tb(exc.__traceback__)[-1].lineno}')
    return result


def snapshot(stage, tokens, moved=None, previous=None):
    C.view_layer.update()
    state, errors, details = {}, [], []
    owners = list(C.scene.objects)
    if len({o.data for o in owners}) != len(owners) or C.mode != 'EDIT_MESH':
        errors.append('mesh ownership or edit mode')
    for obj in owners:
        mesh = obj.data
        editing = mesh.is_editmode
        bm = bmesh.from_edit_mesh(mesh) if editing else bmesh.new()
        try:
            if not editing:
                bm.from_mesh(mesh)
            key = 'source' if obj.name == 'Source' else 'other'
            if key in state:
                errors.append('unexpected additional owner')
            state[key] = inspect_mesh(obj, bm, tokens, errors)
            details.append(dict(name=obj.name, edit=editing, selected=obj.select_get(),
                                faces=[i for i, f in enumerate(bm.faces) if f.select]))
        finally:
            if not editing:
                bm.free()
    expected = dict(source=sorted(i for i in CORNERS if i != moved))
    if moved is not None:
        expected['other'] = [moved]
    if {k: v.get('ids') for k, v in state.items()} != expected:
        errors.append('wrong partition')
    for key in ROLES:
        for name, ids in MEMBERS.items():
            count = sum(bool(set(group).intersection(ids)) for group in expected.values())
            rows = [v['records'].get(key, {}).get(name) for v in state.values()]
            slots = sorted((r['slot'], r['total']) for r in rows if r)
            if slots != [(0, 1)] * count:
                errors.append(f'{key} {name}: slots {slots}')
            identities = [r['copy'] for r in rows if r]
            if identities.count(None) != 1 or len(set(identities)) != count:
                errors.append(f'{key} {name}: invalid copy identities {identities}')
            if count > 1 and state['source']['records'][key][name]['copy'] is not None:
                errors.append(f'{key} {name}: original role moved')
    if previous is not None and state != previous:
        errors.append('history changed physical values, active layer or raw directories')
    if stage == 'branch' and bpy.ops.ed.redo.poll():
        errors.append('old future retained')
    row = dict(stage=stage, errors=errors, state=state, details=details, mode=C.mode,
               active=getattr(C.active_object, 'name', None), tokens=tokens)
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(row), file=stream)
    print(stage, errors, details, flush=True)
    return state


def suite():
    yield from settle(16)
    tokens = setup()
    yield from settle()
    initial = snapshot('initial', tokens)
    for branch, moved in ((False, 202), (True, 101)):
        if branch:
            assert bpy.ops.ed.redo.poll() and C.edit_object.name == 'Source'
            # No selection operator here: the new Separate itself must consume the redo branch.
            bm = bmesh.from_edit_mesh(C.edit_object.data)
            attr = bm.faces.layers.int['ArtistFace']
            bm.select_history.clear()
            for face in bm.faces:
                face.select_set(face[attr] == 101)
                if face.select:
                    bm.faces.active = face
                    bm.select_history.add(face)
            bm.select_flush_mode()
            assert [face[attr] for face in bm.faces if face.select] == [101]
            bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
            del face, attr, bm
            assert bpy.ops.ed.redo.poll(), 'selection preparation unexpectedly discarded redo'
        assert bpy.ops.mesh.separate('EXEC_DEFAULT', True, type='SELECTED') == {'FINISHED'}
        yield from settle()
        split = snapshot('branch' if branch else 'split', tokens, moved)
        prefix = 'branch-' if branch else ''
        assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from settle()
        snapshot(prefix + 'undo', tokens, previous=initial)
        assert bpy.ops.ed.redo() == {'FINISHED'}
        yield from settle()
        snapshot(prefix + 'redo', tokens, moved, split)
        if not branch:
            assert bpy.ops.ed.undo() == {'FINISHED'}
            yield from settle()
            snapshot('undo-again', tokens, previous=initial)


steps = suite()


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            next(steps)
        return .04
    except StopIteration:
        print('PARTITION_HISTORY_DONE', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
