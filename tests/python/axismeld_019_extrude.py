# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop, --enable-event-simulate. AXISMELD_019_EXTRUDE_CASES accepts comma-separated names."""

import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bmesh
import bpy

from axismeld import extrude_options as extrude, hotbox_runtime, menubar_runtime as menu, modeling_adapter


C = bpy.context
COMMAND = 'mesh.extrude_region'
CASES = ('face', 'edge', 'protected', 'guard', 'stale', 'reset', 'normals')
COMBINED = dict(method='COMBINED', thickness=.5, divisions=2, offset=.125, keep_faces_together=True)
AXIS = dict(method='AXIS', distance=.25, axis='Z')
EDGE = dict(distance=-.375, axis='Y')


def log(name, **fields):
    print('EXTRUDE019', name, fields, flush=True)
    with (OUT / 'events.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(name=name, **fields)), file=stream)


def seed(*, faces=True, keys=False, rotate=False):
    if C.mode == 'EDIT_MESH':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('Extrusion')
    if faces:
        me.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
        uv = me.uv_layers.new(name='Main')
        for i, item in enumerate(uv.uv):
            item.vector = (i / 4, .125)
    else:
        me.from_pydata([(0, 0, 0), (0, 1, 0) if rotate else (1, 0, 0)], [(0, 1)], [])
    me.update()
    obj = bpy.data.objects.new('Extrusion', me)
    C.collection.objects.link(obj)
    C.view_layer.objects.active = obj
    obj.select_set(True)
    if keys:
        obj.shape_key_add(name='Basis')
        obj.shape_key_add(name='Relative').data[0].co.z = .125
        obj.active_shape_key_index = 0
    bpy.ops.object.mode_set(mode='EDIT')
    C.tool_settings.mesh_select_mode = (False, not faces, faces)
    bpy.ops.mesh.select_all(action='SELECT')
    assert extrude._snapshot(C)
    assert bpy.ops.ed.undo_push(message='019 extrusion fixture') == {'FINISHED'}


def state():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    ids = {v: i for i, v in enumerate(bm.verts)}
    uv = bm.loops.layers.uv.get('Main')
    return dict(shape=(len(bm.verts), len(bm.edges), len(bm.faces)),
                verts=tuple((tuple(v.co), v.select) for v in bm.verts),
                edges=tuple((tuple(ids[v] for v in e.verts), e.select) for e in bm.edges),
                faces=tuple((tuple((ids[l.vert], tuple(l[uv].uv) if uv else ()) for l in f.loops), f.select)
                            for f in bm.faces))


def saved():
    return {key: settings.values for key, settings in extrude._SETTINGS.items()}


def choose(values, action='SAVE', *, cancel=False, stale='', rejected=False, expected=None):
    with view():
        before, previous = state(), saved()
        faces = C.tool_settings.mesh_select_mode[2]
        log('open', values=values, action=action, stale=stale, cancel=cancel)
        xy = dict(x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from wait(3)
    with view():
        result = bpy.ops.mesh.axismeld_extrude_options('INVOKE_DEFAULT', True, operation=action, **values)
        assert result == {'RUNNING_MODAL'}, result
    yield from wait()
    with view():
        assert state() == before and saved() == previous
        if stale == 'geometry':
            bpy.ops.mesh.select_all(action='DESELECT')
            before = state()
        if stale == 'session':
            extrude._SETTINGS[faces].remember(**AXIS)
            previous = saved()
        for value in ('PRESS', 'RELEASE'):
            C.window.event_simulate(type='ESC' if cancel else 'RET', value=value, **xy)
    yield from wait(10)
    with view():
        if stale or rejected or cancel:
            assert previous == saved(), saved()
        else:
            previous[faces] = None if action == 'RESET' else (expected or values)
            assert previous == saved(), saved()
        if stale or rejected or cancel or action != 'APPLY':
            assert state() == before


def verify(before, axis, distance, sides=None):
    after = state()
    assert after['shape'][2] > before['shape'][2], after
    if sides is not None:
        assert after['shape'][2] == sides + before['shape'][2], after
    selected = [co[axis] for co, sel in after['verts'] if sel]
    assert selected and all(abs(v - distance) < 1e-6 for v in selected), selected
    return after


def roundtrip(before, after):
    with view():
        session = saved()
        log('undo', shape=after['shape'])
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(8)
    with view():
        actual = state()
        assert actual == before, [k for k in actual if actual[k] != before[k]]
        assert saved() == session
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from wait(8)
    with view():
        actual = state()
        assert actual == after, [k for k in actual if actual[k] != after[k]]
        assert saved() == session


def walk(rows):
    for row in rows:
        yield row
        yield from walk(row.get('children', ()))


def hotbox():
    faces = C.tool_settings.mesh_select_mode[2]
    root = 'context.modeling_face' if faces else 'context.modeling_edge'
    command = COMMAND if faces else 'mesh.extrude_edges'
    assert modeling_adapter.resolve(C, command) == extrude.saved_call(C)
    tree = json.loads(hotbox_runtime.snapshot(C, include_workflows=False, direct_root=root))
    nodes = {row['id']: row for row in walk(tree['menus'])}
    for suffix, target in (('', command), ('.options', COMMAND + '.options')):
        row = nodes[root + '.extrude' + suffix]
        assert row['command'] == target and row['enabled'], row
    return hotbox_runtime.dispatch(C, command)


def repeat(route, axis, distance, sides=None):
    with view():
        before, session = state(), saved()
        call = modeling_adapter.resolve(C, COMMAND)
        assert call.operator == 'mesh.axismeld_extrude_saved' and call.undo and not call.invoke, call
        log('repeat', route=route)
        if route == 'menu':
            result = menu.run(C, 'command', COMMAND, menu.source_token(C))
        elif route == 'hotbox':
            result = hotbox()
        else:
            result = bpy.ops.wm.axismeld_command('EXEC_DEFAULT', True, command=COMMAND)
        assert result == {'FINISHED'}, result
    yield from wait()
    with view():
        assert session == saved()
        after = verify(before, axis, distance, sides)
    yield from roundtrip(before, after)


def native():
    call = modeling_adapter.resolve(C, COMMAND)
    assert call.operator == 'mesh.extrude_region_move' and call.invoke, call


def case(name):
    with view():
        for settings in extrude._SETTINGS.values():
            settings.reset()
        seed()
        native()
        before = state()

    if name == 'face':
        yield from choose(COMBINED, 'APPLY')
        with view():
            after = verify(before, 2, .5, 8)
            assert C.window_manager.operators[-1].bl_idname == 'MESH_OT_axismeld_extrude_faces'
        yield from roundtrip(before, after)
        yield from repeat('menu', 2, 1., 8)
    elif name == 'edge':
        yield from choose(AXIS)
        with view():
            seed(faces=False)
            native()
            assert modeling_adapter.resolve(C, 'mesh.extrude_edges').operator == 'mesh.extrude_edges_move'
        yield from choose(EDGE)
        yield from repeat('shortcut', 1, -.375, 1)
        with view():
            seed(faces=False)
        yield from repeat('hotbox', 1, -.375, 1)
        with view():
            seed()
            assert modeling_adapter.resolve(C, 'mesh.extrude_edges').operator == 'mesh.extrude_edges_move'
        yield from repeat('hotbox', 2, .25)
    elif name == 'protected':
        yield from choose(AXIS)
        with view():
            seed(keys=True)
            before = state()
            assert menu.run(C, 'command', COMMAND, menu.source_token(C)) == {'CANCELLED'}
            assert state() == before and saved()[True] == AXIS
        yield from choose(COMBINED)
        yield from repeat('menu', 2, .5, 8)
    elif name == 'guard':
        yield from choose(COMBINED)
        yield from choose(dict(AXIS, distance=1e-9), rejected=True)
        yield from choose(dict(AXIS, axis='Y'), 'APPLY', rejected=True)
        yield from choose(dict(COMBINED, thickness=0., offset=0.), rejected=True)
        with view():
            seed(faces=False)
        yield from choose(EDGE)
        with view():
            seed(faces=False, rotate=True)
            before = state()
            assert menu.run(C, 'command', COMMAND, menu.source_token(C)) == {'CANCELLED'}
            assert state() == before and saved()[False] == EDGE
    elif name == 'stale':
        yield from choose(COMBINED, 'APPLY', cancel=True)
        yield from choose(COMBINED, 'APPLY', stale='session')
        yield from choose(COMBINED, stale='geometry')
    elif name == 'reset':
        yield from choose(COMBINED)
        with view():
            seed(faces=False)
        yield from choose(EDGE)
        yield from choose(dict(EDGE, distance=0.), 'RESET')
        with view():
            native()
            seed()
        yield from choose({}, 'SAVE', expected=COMBINED)
        yield from choose(dict(AXIS, distance=0.), 'RESET')
        with view():
            native()
    else:
        for method in ('REGION', 'INDIVIDUAL'):
            with view():
                seed()
            yield from choose(dict(method=method, distance=.375))
            yield from repeat('menu', 2, .375)


def suite():
    print('EXTRUDE019_OUTPUT', OUT, flush=True)
    selected = os.environ.get('AXISMELD_019_EXTRUDE_CASES', ','.join(CASES)).split(',')
    assert selected and set(selected) <= set(CASES)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not C.window_manager.windows[0].workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    assert saved() == {True: None, False: None}
    passed = []
    for name in selected:
        log('start', group=name)
        yield from case(name)
        log('pass', group=name)
        passed.append(name)
    (OUT / 'result.json').write_text(json.dumps(dict(selected=selected, passed=passed)), 'utf8')
    print('AXISMELD_019_EXTRUDE_PASS', flush=True)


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
    OUT = Path(tempfile.mkdtemp(prefix='extrude019-', dir=ART))
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
