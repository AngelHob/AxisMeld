# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise edit duplicate, move/escape, set cleanup and edit undo with real UI events."""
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
    parser.add_argument('--observe', action='store_true', help='Record the first component copy and undo')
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
           str(script)] + (['--', '--observe'] if args.observe else [])
    log = root / 'events.log'
    result = run_private(cmd, isolated_environment(root), log, timeout=120)
    text = log.read_bytes()
    with program.open('rb') as stream:
        binary = hashlib.file_digest(stream, 'sha256').hexdigest()
    trace = root / 'states.jsonl'
    stages = [json.loads(line)['stage'] for line in trace.read_text('utf8').splitlines()] if trace.is_file() else []
    result.update(stages=stages, binary=binary, script=hashlib.sha256(script.read_bytes()).hexdigest(),
                  passed=(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0 and len(stages) == (3 if args.observe else 23)
                          and b'DUPLICATE_EDIT_OK' in text and b'Traceback' not in text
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
OBSERVE = '--observe' in sys.argv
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


def read(stage, tracked, label='Corners', *, members=None):
    C.view_layer.update()
    owner = C.active_object
    aliases = sorted(o.name for o in C.selected_objects if o.type == 'MESH')
    data = dict(mode=C.mode, objects=aliases, representative=owner.name if owner else '',
                raw={n: getattr(object_named(n), sets.DIRECTORY) for n in aliases})
    if C.mode == 'EDIT_MESH':
        data.update(layers(owner.data))
        bm = bmesh.from_edit_mesh(owner.data)
        data['history'] = [v.index for v in bm.select_history if isinstance(v, bmesh.types.BMVert)]
        data['user_count'] = owner.users
        data['data_count'] = owner.data.users
        try:
            data['members'] = {name: sorted(list(sets.members(C, key).values())[0]['POINT'])
                               for key, name, _ in sets.rows(C)}
        except ValueError as exc:
            data['error'] = str(exc)
    print('CHECK', stage, data['mode'], data.get('size'), data.get('members'), data.get('error'),
          data.get('selected'), flush=True)
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as fp:
        print(json.dumps(dict(stage=stage, **data)), file=fp)
    if OBSERVE:
        return data
    assert data['mode'] == 'EDIT_MESH' and data.get('active') == ART
    assert data['objects'] == ['Linked', 'Original'] and len(data['raw']) == 2
    assert all(object_named(n).data == owner.data for n in data['objects'])
    assert data['data_count'] == 2
    if not label:
        assert not any(data['raw'].values()) and not data['members'] and not data['layers']
        return data
    expected = members if members is not None else [i for i, v in enumerate(data['artist']) if v in (800, 807)]
    assert data['members'] == {label: expected}, (stage, data['members'], expected)
    for n, copy in tracked.items():
        (key, title, _, _, record), = sets._read(object_named(n))
        assert label == title and record.get('copy') == copy
        assert evidence.layers(key, record) == set(data['layers'])
        assert sets._resolve(bmesh.from_edit_mesh(owner.data), key, record, mesh=owner.data) == {'POINT': tuple(expected)}
    return data


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    ob = object_named('Cube')
    ob.name = 'Original'
    select('Original')
    attr = ob.data.attributes.new(ART, 'INT', 'POINT')
    for i, item in enumerate(attr.data):
        item.value = i + 800
    ob.data.attributes.active = attr
    mode('EDIT')
    choose({'Original': (0, 7)})
    operator('CREATE', name='Corners')
    mode('OBJECT')
    assert bpy.ops.object.duplicate('EXEC_DEFAULT', True, linked=True) == {'FINISHED'}
    linked = C.active_object
    assert linked != ob and linked.data == ob.data
    linked.name = 'Linked'
    select('Linked', 'Original')
    mode('EDIT')
    choose({'Linked': (1,)})
    assert bpy.ops.ed.undo_push(message='Before selecting island') == {'FINISHED'}
    choose({'Linked': (4, 5, 6, 7)})
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    for i in (4, 7):
        bm.select_history.add(bm.verts[i])
    assert bpy.ops.ed.undo_push(message='Select island') == {'FINISHED'}
    return {o.name: sets._read(o)[0][4].get('copy') for o in (ob, linked)}


def suite():
    yield from settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(PRESET, 'keyconfig'))
    C.window.workspace['axismeld_maya_layout'] = 1
    yield from settle(10)
    assert layout.is_maya_panel(C)
    win, region = C.window, C.region

    def event(key, value='PRESS', **mods):
        win.event_simulate(type=key, value=value, x=region.x + region.width // 2,
                           y=region.y + region.height // 2, **mods)

    def tap(key, ctrl=False, shift=False):
        print('KEY', key, 'ctrl', ctrl, 'shift', shift, flush=True)
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        event(key, ctrl=ctrl, shift=shift)
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from settle(10)

    tracked = setup()
    yield from settle(4)
    event('MOUSEMOVE', 'NOTHING')
    yield from settle(4)
    before = read('initial', tracked)
    assert before['selected'] == (4, 5, 6, 7)
    original_id, = [item[0] for item in sets.rows(C)]
    assert bpy.ops.wm.axismeld_command('EXEC_DEFAULT', True, command='mesh.duplicate_components') == {'FINISHED'}
    yield from settle(10)
    duplicate = read('mesh.duplicate_components', tracked)
    assert duplicate['size'] == (12, 16, 7)
    if not OBSERVE:
        assert len(duplicate['members']['Corners']) == 3
    yield from tap('Z', ctrl=True)
    undone = read('undo-duplicate', tracked)
    if OBSERVE:
        return
    assert before == undone
    yield from tap('Z', shift=True)
    assert read('redo-duplicate', tracked) == duplicate
    assert sets.rows(C)[0][0] == original_id

    # Each macro includes its own transform and has one native undo step.
    for confirm in (False, True):
        status = bpy.ops.mesh.duplicate_move('INVOKE_DEFAULT', True)
        assert status == {'RUNNING_MODAL'}, status
        yield from settle(5)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING',
                           x=region.x + region.width // 2 + 85, y=region.y + region.height // 2 + 17)
        yield from settle()
        yield from tap('RET' if confirm else 'ESC')
        key = 'place' if confirm else 'cancel-move'
        current = read(key, tracked)
        assert current['size'] == (16, 20, 8)
        assert len(current['members']['Corners']) == 4
        positions = current['vertices']
        assert (positions[8:12] != positions[12:]) == confirm, positions
        yield from tap('Z', ctrl=True)
        assert read(key + '-undo', tracked) == duplicate
        yield from tap('Z', shift=True)
        assert read(key + '-redo', tracked) == current
        if not confirm:
            yield from tap('Z', ctrl=True)
            assert read('back-to-single', tracked) == duplicate
            event('MOUSEMOVE', 'NOTHING')
            yield from settle(4)

    assert sets.rows(C)[0][0] == original_id
    operator('RENAME', original_id, 'Cut')
    yield from settle()
    named = read('rename', tracked, 'Cut')
    assert named['layers'] == current['layers']
    choose({'Linked': (2, 10)})
    assert bpy.ops.ed.undo_push(message='Select two') == {'FINISHED'}
    selected = read('selected', tracked, 'Cut')
    operator('UPDATE', original_id)
    yield from settle()
    edited = read('update', tracked, 'Cut', members=[2, 10])
    new_key = sets.rows(C)[0][0]
    assert new_key != original_id
    yield from tap('Z', ctrl=True)
    assert read('undo-update', tracked, 'Cut') == selected
    yield from tap('Z', shift=True)
    assert read('redo-update', tracked, 'Cut', members=[2, 10]) == edited
    operator('DELETE', new_key)
    yield from settle()
    clean = read('deleted', tracked, '')
    yield from tap('Z', ctrl=True)
    assert read('undo-delete', tracked, 'Cut', members=[2, 10]) == edited
    yield from tap('Z', shift=True)
    assert read('redo-delete', tracked, '') == clean
    mode('OBJECT')
    assert not any(name.startswith('.axm_') for name in C.active_object.data.attributes.keys())

    # A set can belong only to the linked user that is not the edit
    # representative. Editing the shared geometry cannot add a new owner.
    select('Original')
    mode('EDIT')
    choose({'Original': (7,)})
    operator('CREATE', name='OneOwner')
    single, = sets._read(object_named('Original'))
    assert not getattr(object_named('Linked'), sets.DIRECTORY)
    mode('OBJECT')
    select('Linked', 'Original')
    mode('EDIT')
    choose({'Linked': (4, 5, 6, 7)})
    assert bpy.ops.ed.undo_push(message='Different directories') == {'FINISHED'}
    yield from settle(5)

    def single_check(stage, copied=False):
        owner = object_named('Original')
        assert C.active_object.name == 'Linked' and C.mode == 'EDIT_MESH'
        assert owner.data == C.active_object.data
        assert not getattr(C.active_object, sets.DIRECTORY)
        item, = sets._read(owner)
        assert item[:4] == single[:4]
        data = layers(owner.data)
        assert evidence.layers(item[0], item[4]) == set(data['layers'])
        members = sets._resolve(bmesh.from_edit_mesh(owner.data), item[0], item[4], mesh=owner.data)
        assert members == {'POINT': (7, 19) if copied else (7,)}, members
        assert data['size'] == ((20, 24, 9) if copied else (16, 20, 8))
        assert data['active'] == ART
        with (ROOT / 'states.jsonl').open('a', encoding='utf8') as fp:
            print(json.dumps(dict(stage=stage, item=item, members=members, **data)), file=fp)
        print('CHECK', stage, data['size'], members, flush=True)
        return item, data

    base = single_check('one-owner')
    assert bpy.ops.wm.axismeld_command('EXEC_DEFAULT', True, command='mesh.duplicate_components') == {'FINISHED'}
    yield from settle(10)
    more = single_check('one-owner-copy', True)
    yield from tap('Z', ctrl=True)
    assert single_check('one-owner-undo') == base
    yield from tap('Z', shift=True)
    assert single_check('one-owner-redo', True) == more
    mode('OBJECT')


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
        print('DUPLICATE_EDIT_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.6)
