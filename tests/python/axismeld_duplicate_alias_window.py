# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check shared-Mesh component directories across actual edit-mode undo steps.

The active Linked object owns the shared edit session. Independent remains
in Object mode. No duplicate of its Mesh or extra post-operation undo push.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('Requires the Windows private desktop runner')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    program = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(program.parent)
    root.mkdir(parents=True)
    script = Path(__file__).resolve()
    cmd = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1', '--python',
           str(script)]
    log = root / 'events.log'
    result = run_private(cmd, isolated_environment(root), log, timeout=120)
    text = log.read_bytes()
    with program.open('rb') as stream:
        binary = hashlib.file_digest(stream, 'sha256').hexdigest()
    trace = root / 'states.jsonl'
    stages = [json.loads(line)['stage'] for line in trace.read_text('utf8').splitlines()] if trace.is_file() else []
    result.update(stages=stages, binary=binary, script=hashlib.sha256(script.read_bytes()).hexdigest(),
                  passed=(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0 and len(stages) == 14
                          and b'ALIAS_WINDOW_OK' in text and b'Traceback' not in text
                          and text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text))
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-3500:])
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
import bmesh
from axismeld import component_sets as sets, component_evidence as evidence, menubar_runtime
from bl_ui import space_axismeld_layout as layout

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.edit.use_global_undo = True
PRESET = 'AxisMeld_Maya_2026'



NAMES = ('Original', 'Independent', 'Linked')
EDIT = ('Original', 'Linked')
INITIAL = {'Original': (2, 5), 'Linked': (2, 5)}
CHANGED = {'Original': (1, 6), 'Linked': (0, 7)}
ART = 'ArtistPoint'


def settle(n=4):
    for _ in range(n):
        yield


def object_named(name):
    return C.scene.objects[name]


def select(*names):
    C.view_layer.update()
    for obj in C.view_layer.objects:
        obj.select_set(obj.name in names)
    C.view_layer.objects.active = object_named(names[0])
    C.view_layer.update()
    assert {o.name for o in C.selected_objects} == set(names)


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}
    C.view_layer.update()


def choose(points):
    C.tool_settings.mesh_select_mode = (True, False, False)
    for name, indices in points.items():
        mesh = object_named(name).data
        bm = bmesh.from_edit_mesh(mesh)
        bm.select_mode = {'VERT'}
        bm.select_history.clear()
        bm.faces.active = None
        for i, v in enumerate(bm.verts):
            v.select_set(i in indices)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def operator(action, token='', name='', expected='FINISHED'):
    status = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', True, action=action, token=token, name=name,
                                           source=menubar_runtime.source_token(C), owners=sets.signature(C))
    print('OP', action, status, flush=True)
    assert status == {expected}, (action, status)


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for ob in list(C.scene.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    ob = C.active_object
    ob.name = 'Original'
    attr = ob.data.attributes.new(ART, 'INT', 'POINT')
    for i, item in enumerate(attr.data):
        item.value = 800 + i
    ob.data.attributes.active = attr
    mode('EDIT')
    choose({'Original': INITIAL['Original']})
    operator('CREATE', name='Corners')
    mode('OBJECT')
    original = getattr(ob, sets.DIRECTORY)
    for source, target, linked in (('Original', 'Independent', False), ('Independent', 'Linked', True)):
        select(source)
        assert bpy.ops.object.duplicate('EXEC_DEFAULT', True, linked=linked) == {'FINISHED'}
        new, = C.selected_objects
        assert new != object_named(source) and (new.data == object_named(source).data) == linked
        new.name = target
    assert getattr(ob, sets.DIRECTORY) == original
    copies = {n: sets._read(object_named(n))[0][4].get('copy') for n in NAMES}
    assert copies['Original'] is None and len(set(copies.values())) == 3
    return copies


def layers(mesh):
    bm = bmesh.from_edit_mesh(mesh)
    tracked = {}
    for seq, store, vector in ((bm.verts, bm.verts.layers.float_vector, True),
                               (bm.edges, bm.edges.layers.int, False), (bm.faces, bm.faces.layers.int, False)):
        for name in sorted(store.keys()):
            if name.startswith('.axm_'):
                assert name not in tracked
                layer = store[name]
                tracked[name] = [tuple(e[layer]) if vector else e[layer] for e in seq]
    artist = bm.verts.layers.int.get(ART)
    return dict(layers=tracked, active=getattr(mesh.attributes.active, 'name', None),
                artist=[v[artist] for v in bm.verts] if artist else None,
                vertices=[tuple(v.co) for v in bm.verts],
                size=(len(bm.verts), len(bm.edges), len(bm.faces)),
                selected=tuple(i for i, v in enumerate(bm.verts) if v.select))


def snapshot():
    C.view_layer.update()
    return dict(active=C.view_layer.objects.active.name, edit=sorted(o.name for o in C.objects_in_mode),
                selected=sorted(o.name for o in C.scene.objects if o.select_get()),
                directories={n: getattr(object_named(n), sets.DIRECTORY) for n in NAMES},
                meshes={n: layers(object_named(n).data) for n in EDIT})


def check(stage, copies, label, expected, partial=False):
    state = snapshot()
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as log:
        log.write(json.dumps(dict(stage=stage, **state)) + '\n')
    print('CHECK', stage, state['active'], state['edit'], state['selected'],
          {n: len(raw) for n, raw in state['directories'].items()},
          {n: sorted(v['layers']) for n, v in state['meshes'].items()}, flush=True)
    assert C.mode == 'EDIT_MESH' and state['active'] == 'Linked'
    assert state['edit'] == sorted(EDIT) and state['selected'] == sorted(EDIT if partial else NAMES)
    assert object_named('Independent').mode == 'OBJECT'
    assert object_named('Linked').data == object_named('Independent').data != object_named('Original').data
    for mesh in state['meshes'].values():
        assert mesh['artist'] == list(range(800, 808)) and mesh['active'] == ART
        assert mesh['size'] == (8, 12, 6)
    if not label:
        assert not sets.rows(C) and not any(state['directories'].values())
        assert not any(m['layers'] for m in state['meshes'].values())
        return state
    (token, name, domain), = sets.rows(C)
    assert (name, domain) == (label, 'POINT')
    for n in NAMES:
        (uid, title, slot, count, record), = sets._read(object_named(n))
        assert uid == token and title == label and record['domain'] == 'POINT'
        assert record.get('copy') == copies[n], (n, record.get('copy'), copies)
        key = 'Linked' if n == 'Independent' else n
        mesh = object_named(n).data
        assert evidence.layers(token, record) == set(state['meshes'][key]['layers'])
        resolved = evidence.resolve(bmesh.from_edit_mesh(mesh), token, record)
        assert resolved == {'POINT': expected[key]}, (stage, n, resolved)
    members = sets.members(C, token)
    assert {o.name: parts for o, parts in members.items()} == {n: {'POINT': expected[n]} for n in EDIT}
    # No undo entry from this readback. Restore the original live selection
    # before inspecting the operator's own undo/redo boundary.
    choose({n: () for n in EDIT})
    assert sets.recall(C, token) == 0
    assert {n: layers(object_named(n).data)['selected'] for n in EDIT} == expected
    choose({n: m['selected'] for n, m in state['meshes'].items()})
    assert snapshot() == state
    return state


def suite():
    yield from settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(PRESET, 'keyconfig'))
    C.window.workspace['axismeld_maya_layout'] = 1
    yield from settle(10)
    assert layout.is_maya_panel(C)
    copies = setup()
    select('Linked', 'Original')
    mode('EDIT')
    partial = check('partial', copies, 'Corners', INITIAL, True)
    operator('RENAME', sets.rows(C)[0][0], 'Forbidden', expected='CANCELLED')
    assert check('partial-refused', copies, 'Corners', INITIAL, True) == partial
    mode('OBJECT')
    select('Linked', 'Independent', 'Original')
    mode('EDIT')
    yield from settle()
    label, points = 'Corners', INITIAL
    for action, target, updated in (('RENAME', 'Review', INITIAL),
                                    ('UPDATE', 'Review', CHANGED),
                                    ('DELETE', '', {})):
        if action == 'UPDATE':
            choose(updated)
        before = check(action + '-before', copies, label, points)
        token = sets.rows(C)[0][0]
        assert bpy.ops.ed.undo_push(message='Baseline ' + action) == {'FINISHED'}
        operator(action, token, target if action == 'RENAME' else '')
        yield from settle()
        after = check(action + '-after', copies, target, updated)
        assert before['directories'] != after['directories']
        for n in EDIT:
            assert before['meshes'][n]['selected'] == after['meshes'][n]['selected']
            assert before['meshes'][n]['vertices'] == after['meshes'][n]['vertices']
        if action == 'RENAME':
            assert before['meshes'] == after['meshes'] and sets.rows(C)[0][0] == token
        if action == 'UPDATE':
            assert sets.rows(C)[0][0] != token
        assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from settle()
        assert check(action + '-undo', copies, label, points) == before
        assert bpy.ops.ed.redo() == {'FINISHED'}
        yield from settle()
        assert check(action + '-redo', copies, target, updated) == after
        label, points = target, updated
    mode('OBJECT')
    for n in NAMES:
        obj = object_named(n)
        assert not getattr(obj, sets.DIRECTORY)
        assert not any(k.startswith('.axm_') for k in obj.data.attributes.keys())
        assert [item.value for item in obj.data.attributes[ART].data] == list(range(800, 808))


steps = suite()


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            next(steps)
        return .035
    except StopIteration:
        print('ALIAS_WINDOW_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.6)
