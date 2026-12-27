# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private offline desktop, --enable-event-simulate. AXISMELD_018_FACE_CASES is comma-separated."""

import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bmesh
import bpy

from axismeld import face_output_options as output, hotbox_runtime, menubar_runtime as menu, modeling_adapter
from bl_ui import space_axismeld_shelf as shelf

C = bpy.context
DUP = 'mesh.duplicate_faces'
EXT = 'mesh.extract_faces'
ACTIONS = {DUP: 'DUPLICATE', EXT: 'EXTRACT'}
NATIVE = {DUP: 'mesh.duplicate', EXT: 'mesh.separate'}
CASES = ('dialog', 'menu', 'shelf', 'shortcut', 'hotbox', 'guard', 'reset')


def log(name, **data):
    print('FACE018', name, data, flush=True)
    with (OUT / 'events.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(name=name, **data)), file=stream)


def select(index):
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    bpy.ops.mesh.select_all(action='DESELECT')
    bm.faces.ensure_lookup_table()
    face = bm.faces[index]
    face.select_set(True)
    bm.faces.active = face
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False)


def seed():
    if C.mode == 'EDIT_MESH':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('Pair')
    me.from_pydata([(x, y, 0) for y in range(2) for x in range(3)], [], [(0, 1, 4, 3), (1, 2, 5, 4)])
    me.update()
    uv = me.uv_layers.new(name='Main')
    for i, item in enumerate(uv.uv):
        item.vector = (i / 8, .375)
    obj = bpy.data.objects.new('FacePair', me)
    C.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    C.tool_settings.mesh_select_mode = (False, False, True)
    select(0)
    assert output._snapshot(C, 'DUPLICATE') and output._snapshot(C, 'EXTRACT')
    assert bpy.ops.ed.undo_push(message='018 face fixture') == {'FINISHED'}


def state():
    obj = C.edit_object
    assert obj and len(C.objects_in_mode) == 1
    bm = bmesh.from_edit_mesh(obj.data)
    uv = bm.loops.layers.uv['Main']
    ids = {v: i for i, v in enumerate(bm.verts)}
    return dict(objects=set(bpy.data.objects.keys()), meshes=set(bpy.data.meshes.keys()),
                subject=obj.name, shape=(len(bm.verts), len(bm.edges), len(bm.faces)),
                verts=tuple((tuple(v.co), v.select) for v in bm.verts),
                edges=tuple((tuple(ids[v] for v in e.verts), e.select) for e in bm.edges),
                faces=tuple((tuple((ids[l.vert], tuple(l[uv].uv)) for l in f.loops), f.select) for f in bm.faces))


def saved(command):
    return output._session[ACTIONS[command]][1]


def resolve(command):
    return modeling_adapter.resolve(C, command).operator


def choose(command, separate, operation='SAVE', *, key='RET', stale=False, default=False):
    with view():
        before = state()
        previous = dict(output._session)
        log('open', command=command, separate=separate, operation=operation, key=key, stale=stale)
        xy = dict(x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from wait(3)
    with view():
        if default:
            result = menu.run(C, 'command', command + '.options', menu.source_token(C))
        else:
            result = bpy.ops.mesh.axismeld_face_output_options(
                'INVOKE_DEFAULT', True, action=ACTIONS[command], separate=separate, operation=operation)
        assert result == {'RUNNING_MODAL'}, result
    yield from wait()
    with view():
        assert state() == before and dict(output._session) == previous
        if stale:
            select(1)
            before = state()
        for value in ('PRESS', 'RELEASE'):
            C.window.event_simulate(type=key, value=value, **xy)
    yield from wait(10)
    with view():
        if stale or key == 'ESC':
            assert previous == output._session and before == state()
        else:
            assert saved(command) == (None if operation == 'RESET' else separate), output._session
            other = EXT if command == DUP else DUP
            assert previous[ACTIONS[other]] == output._session[ACTIONS[other]]
            if operation != 'APPLY':
                assert state() == before


def verify(command, before, separate):
    after = state()
    new = after['objects'] - before['objects']
    assert len(new) == int(separate), (new, after['shape'])
    assert len(after['meshes'] - before['meshes']) == int(separate)
    if separate:
        obj = bpy.data.objects[next(iter(new))]
        me = obj.data
        assert len(me.polygons) == 1 and len(me.vertices) == 4
        assert sorted(tuple(uv.vector) for uv in me.uv_layers['Main'].uv) == [(i / 8, .375) for i in range(4)]
        if command == DUP:
            assert obj.hide_render and all(before[k] == after[k] for k in ('verts', 'edges', 'faces'))
        else:
            assert after['shape'] == (4, 4, 1)
    else:
        assert after['shape'] == ((10, 11, 3) if command == DUP else (8, 8, 2)), after['shape']
    return after


def undo(before):
    with view():
        current = dict(output._session)
        log('undo.start')
        assert bpy.ops.ed.undo() == {'FINISHED'}
        log('undo.returned')
    yield from wait(8)
    with view():
        after = state()
        assert after == before, [k for k in after if before[k] != after[k]]
        assert output._session == current


def walk(rows):
    for row in rows:
        yield row
        yield from walk(row.get('children', ()))


def run(source, command):
    token = menu.source_token(C)
    if source == 'menu':
        return menu.run(C, 'command', command, token)
    if source == 'shortcut':
        return bpy.ops.wm.axismeld_command('EXEC_DEFAULT', True, command=command)
    if source == 'shelf':
        key = '#maya.modeling.edit_mesh.' + ('duplicate' if command == DUP else 'extract')
        node = shelf._COMMANDS[key]
        assert node['command'] == command and node['options']['command'] == command + '.options'
        assert shelf._option_key(key[1:], command + '.options')
        # Blender's Python wrapper defaults to suppressing undo for the entire
        # nested call. Match a UI button and the 016 polygon shelf harness.
        tab = shelf.active(C)
        pages = shelf.pages()
        original = pages[tab]
        try:
            pages[tab] = [*original, key]
            log('shelf.submit')
            return bpy.ops.wm.axismeld_menubar_execute(
                'EXEC_DEFAULT', True, kind=node['kind'], key=node['command'], token=token,
                reason=node.get('reason', ''), axismeld_shelf_key=key, axismeld_shelf_index=len(original),
                axismeld_shelf_revision=shelf._drag_token(tab))
        finally:
            pages[tab] = original
    assert source == 'hotbox'
    tree = json.loads(hotbox_runtime.snapshot(C, include_workflows=False, direct_root='context.modeling_face'))
    body = 'context.modeling_face_menu.' + ('duplicate' if command == DUP else 'extract')
    nodes = {r['id']: r for r in walk(tree['menus'])}
    for suffix in ('', '.options'):
        row = nodes[body + suffix]
        assert row['command'] == command + suffix and row['enabled'], row
    return hotbox_runtime.dispatch(C, command)


def case(group):
    with view():
        seed()
    yield from wait()
    if group == 'dialog':
        yield from choose(DUP, True, 'APPLY', key='ESC', default=True)
        with view():
            before = state()
        yield from choose(DUP, True, 'APPLY', default=True)
        with view():
            verify(DUP, before, True)
        yield from undo(before)
        yield from choose(EXT, False)
        with view():
            before = state()
        yield from choose(EXT, False, 'APPLY', default=True)
        with view():
            verify(EXT, before, False)
        yield from undo(before)
    elif group == 'guard':
        yield from choose(DUP, True)
        yield from choose(DUP, False, stale=True)
        with view():
            select(0)
            assert saved(DUP) is True
            me = C.edit_object.data
            bm = bmesh.from_edit_mesh(me)
            bm.verts.layers.int.new('.axm_unowned_test')
            bmesh.update_edit_mesh(me)
            before = state()
            assert run('menu', DUP) == {'CANCELLED'}
            assert state() == before and saved(DUP) is True
            bm = bmesh.from_edit_mesh(me)
            bm.verts.layers.int.remove(bm.verts.layers.int['.axm_unowned_test'])
            bmesh.update_edit_mesh(me)
        yield from choose(EXT, False)
        with view():
            bpy.ops.mesh.select_all(action='SELECT')
            before = state()
            assert run('shortcut', EXT) == {'CANCELLED'}
            assert state() == before and saved(EXT) is False
    elif group == 'reset':
        yield from choose(DUP, True)
        yield from choose(EXT, False)
        for command in (DUP, EXT):
            yield from choose(command, False, 'RESET')
            with view():
                assert resolve(command) == NATIVE[command]
                before = state()
                assert run('menu', command) == {'FINISHED'}
            yield from wait()
            with view():
                verify(command, before, command == EXT)
            yield from undo(before)
    else:
        for command in (DUP, EXT):
            separate = command == DUP
            if saved(command) != separate:
                yield from choose(command, separate)
            with view():
                assert resolve(command) == 'mesh.axismeld_face_output'
                assert resolve('mesh.duplicate_components') == 'mesh.duplicate'
                assert resolve('edit.duplicate') == 'object.axismeld_duplicate_from_edit'
                before = state()
                log('run', command=command, source=group)
                assert run(group, command) == {'FINISHED'}
                log('returned', command=command, source=group)
            yield from wait()
            with view():
                verify(command, before, separate)
                log('verified', command=command, source=group)
            yield from undo(before)


def suite():
    print('FACE018_OUTPUT', OUT, flush=True)
    selected = os.environ.get('AXISMELD_018_FACE_CASES', ','.join(CASES)).split(',')
    assert selected and set(selected) <= set(CASES)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not C.window_manager.windows[0].workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    with view():
        seed()
        assert all(saved(k) is None and resolve(k) == NATIVE[k] for k in ACTIONS)
    passed = []
    for group in selected:
        log('start', group=group)
        yield from case(group)
        log('pass', group=group)
        passed.append(group)
    (OUT / 'result.json').write_text(json.dumps(dict(selected=selected, passed=passed)), 'utf8')
    print('AXISMELD_018_FACE_OUTPUT_PASS', flush=True)


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        log('fail', traceback=traceback.format_exc())
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_015_keys import ART, view, wait
    OUT = Path(tempfile.mkdtemp(prefix='face018-', dir=ART))
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
