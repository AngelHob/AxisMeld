# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private GUI: exercise the Modify dispatcher, popup buttons and Quad Draw object entry."""

import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
import numpy as np

from axismeld import menubar_runtime, quad_reference_ui as ui

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.edit.use_global_undo = True
OK, CANCEL = {'FINISHED'}, {'CANCELLED'}
ACTION = 'view3d.axismeld_quad_reference_action'
TOOL = 'tool.object_mesh_poly_build'


def wait(count=8):
    for _ in range(count):
        yield


def note(stage, **data):
    with (ART / 'references-ui.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **data), ensure_ascii=False), file=stream)
    print('REFERENCES_UI', stage, data, flush=True)


def key(obj):
    return obj.session_uid, obj.data.session_uid


def refs():
    return [(r.object_uid, r.mesh_uid) for r in ui.entries(C.space_data.axismeld_quad_references(validate=False))]


def make(name, x):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location.x = x
    C.scene.collection.objects.link(obj)
    return obj


def select(*objects):
    for obj in tuple(C.selected_objects):
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    C.view_layer.objects.active = objects[0]
    C.view_layer.update()
    assert set(C.selected_objects) == set(objects)


def mesh_state(obj):
    return (key(obj), obj.mode, tuple(map(tuple, obj.matrix_world)), tuple(tuple(v.co) for v in obj.data.vertices),
            tuple(tuple(e.vertices) for e in obj.data.edges), tuple(tuple(f.vertices) for f in obj.data.polygons))


class Observe:
    """Forward layout calls unchanged. Keep only the actual operator arguments after draw."""

    def __init__(self, layout, buttons):
        object.__setattr__(self, 'layout', layout)
        object.__setattr__(self, 'buttons', buttons)

    def __setattr__(self, name, value):
        setattr(self.layout, name, value)

    def __getattr__(self, name):
        value = getattr(self.layout, name)
        if name in {'row', 'column'}:
            return lambda *a, **kw: Observe(value(*a, **kw), self.buttons)
        return value

    def operator(self, idname, **kw):
        assert idname == ACTION
        result = self.layout.operator(idname, **kw)
        self.buttons.append(result)
        return result


def add_button(before, after):
    # Only two adjacent buttons exist in the first popup. Identify the wide
    # operator strip from the isolated theme and the changed screen pixels.
    r, g, b = after.transpose(2, 0, 1)
    mask = (r > .48) & (g < .27) & (b > .32) & (np.max(np.abs(before-after), axis=2) > .15)
    scale = C.preferences.system.ui_scale
    ys, = np.nonzero(mask.sum(axis=1) > 125*scale)
    assert len(ys), 'Missing Add Selected / Find Mesh strip'
    line = max(np.split(ys, np.flatnonzero(np.diff(ys) > 2)+1), key=len)
    xs, = np.nonzero(mask[line].sum(axis=0) > .25*len(line))
    left, right = int(xs[0]), int(xs[-1])
    assert 210*scale < right-left < 385*scale, (left, right, line, scale)
    return left + (right-left)//4, int(np.median(line))


def suite():
    win = next(w for w in C.window_manager.windows if not w.parent)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(24)

    def view(area):
        region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
        return C.temp_override(window=win, area=area, region=region)

    first = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
    others = {a.as_pointer() for a in win.screen.areas if a != first}
    with view(first):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == OK
    yield from wait(12)
    main, peer = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D' and a.as_pointer() not in others),
                        key=lambda a: a.x)
    with view(main):
        a, b, spare = make('Surface A', -2.), make('Surface B', 0.), make('Find Me', 2.)
        select(a, b)
        frozen = [mesh_state(obj) for obj in (a, b, spare)]
        token = menubar_runtime.source_token(C)
        assert token and not refs()
        center = C.region.x + C.region.width//2, C.region.y + C.region.height//2

    def send(key, value, point=center):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1])

    def press(key, point=center):
        send(key, 'PRESS', point)
        yield from wait(3)
        send(key, 'RELEASE', point)
        yield from wait()

    def capture(name, pixels=False):
        path = ART / ('references-' + name + '.png')
        with view(main):
            assert bpy.ops.screen.screenshot(filepath=str(path)) == OK
        if pixels:
            image = bpy.data.images.load(str(path), check_existing=False)
            try:
                w, h = image.size
                data = np.empty(w*h*4, dtype=np.float32)
                image.pixels.foreach_get(data)
                return data.reshape(h, w, 4)[:, :, :3].copy()
            finally:
                bpy.data.images.remove(image)

    theme = C.preferences.themes[0].user_interface
    for colors in (theme.wcol_tool, theme.wcol_menu_item):
        colors.inner = colors.inner_sel = (.9, .02, .75, 1)
    send('MOUSEMOVE', 'NOTHING')
    yield from wait()
    background = capture('baseline', True)
    native = ui.draw_list
    drawn = []

    def trace(layout, context, source):
        buttons = []
        native(Observe(layout, buttons), context, source)
        if source == token:
            drawn[:] = [{k: getattr(button, k) for k in ('token', 'action', 'snapshot', 'slot',
                                                         'object_uid', 'mesh_uid')} for button in buttons]

    def popup(name, *, click=False):
        send('MOUSEMOVE', 'NOTHING')
        yield from wait(4)
        drawn.clear()
        with view(main):
            result = bpy.ops.wm.axismeld_menubar_execute(
                'EXEC_DEFAULT', kind='command', key='snap.quad_references', token=token)
            assert result in (OK, {'INTERFACE'}), result
        yield from wait(12)
        image = capture(name, click)
        buttons = list(drawn)
        assert buttons and buttons[0]['action'] == 'ADD', buttons
        note('modify-dispatch', screenshot=name, actions=[op['action'] for op in buttons])
        if click:
            assert [op['action'] for op in buttons] == ['ADD', 'PICK']
            point = add_button(background, image)
            note('mouse-add', point=point)
            send('MOUSEMOVE', 'NOTHING', point)
            yield from wait(4)
            yield from press('LEFTMOUSE', point)
        yield from press('ESC')
        return buttons

    def button(buttons, action, obj=None):
        return next(op for op in buttons if op['action'] == action and
                    (not obj or (op['object_uid'], op['mesh_uid']) == key(obj)))

    def replay(props):
        return bpy.ops.view3d.axismeld_quad_reference_action('EXEC_DEFAULT', **props)

    ui.draw_list = trace
    try:
        yield from popup('empty', click=True)
        with view(main):
            pair = refs()
            assert len(pair) == 2 and set(pair) == {key(a), key(b)}, pair
            assert set(C.selected_objects) == {a, b} and C.active_object == a
        buttons = yield from popup('pair')
        clear = button(buttons, 'CLEAR')
        assert clear['snapshot'] == ','.join(f'{x}:{y}' for x, y in pair)
        with view(main):
            # Invoke the actual search dialog with a prefilled candidate.
            assert bpy.ops.view3d.axismeld_quad_reference_action(
                'INVOKE_DEFAULT', **button(buttons, 'PICK'), target=spare.name) == {'RUNNING_MODAL'}
        yield from wait(10)
        capture('search')
        yield from press('RET')
        with view(main):
            assert refs() == [*pair, key(spare)], refs()
            assert replay(clear) == CANCEL and refs() == [*pair, key(spare)]
            note('search-confirm-and-stale-clear', count=len(refs()))
        expanded = yield from popup('expanded')
        with view(main):
            stale = button(expanded, 'REMOVE', a if pair[0] == key(a) else b)
            assert replay(stale) == OK and refs() == [pair[1], key(spare)]
            assert replay(stale) == CANCEL and refs() == [pair[1], key(spare)]
            assert replay(button(expanded, 'CLEAR')) == CANCEL and refs() == [pair[1], key(spare)]
        current = yield from popup('changed')
        with view(main):
            assert replay(button(current, 'CLEAR')) == OK and not refs()
        recent = yield from popup('recent')
        with view(main):
            # Restoring one item may change every history slot. Redraw before the next restore.
            restored = button(recent, 'RESTORE', a)
            assert replay(restored) == OK and refs() == [key(a)]
            assert replay(restored) == CANCEL and refs() == [key(a)]
        recent = yield from popup('partial')
        with view(main):
            assert replay(button(recent, 'RESTORE', b)) == OK and refs() == [key(a), key(b)]
            note('direct-button-replay', stale_remove='cancelled', stale_restore='cancelled', clear='ok', restored=refs())
    finally:
        ui.draw_list = native

    # A stale button from an editor which no longer represents a viewport must
    # never be redirected to the surviving view, even with identical references.
    with view(peer):
        peer_token = menubar_runtime.source_token(C)
        assert peer_token and peer_token != token
        select(a, b)
        assert bpy.ops.view3d.axismeld_quad_reference_action(action='ADD', token=peer_token) == OK
        peer_list = refs()
        assert set(peer_list) == {key(a), key(b)}
        peer_clear = dict(action='CLEAR', token=peer_token, snapshot=','.join(f'{x}:{y}' for x, y in peer_list))
    peer.type = 'TEXT_EDITOR'
    yield from wait()
    with view(main):
        assert replay(peer_clear) == CANCEL and refs() == [key(a), key(b)]
        note('stale-view', rejected=True)
        select(a, spare)
        old_ids = {o.session_uid for o in bpy.data.objects}, {m.session_uid for m in bpy.data.meshes}
        assert bpy.ops.wm.axismeld_command('EXEC_DEFAULT', command=TOOL) == CANCEL
        assert C.mode == 'OBJECT' and C.active_object == a and set(C.selected_objects) == {a, spare}
        assert old_ids == ({o.session_uid for o in bpy.data.objects}, {m.session_uid for m in bpy.data.meshes})
        assert [mesh_state(obj) for obj in (a, b, spare)] == frozen
        note('mixed-command', rejected=True)
        select(a, b)
        C.scene.cursor.location = (.125, .25, .5)
        assert bpy.ops.wm.axismeld_command('EXEC_DEFAULT', command=TOOL) == OK
    yield from wait(12)
    with view(main):
        obj = C.edit_object
        assert C.mode == 'EDIT_MESH' and obj and tuple(C.objects_in_mode) == (obj,)
        assert {o.session_uid for o in bpy.data.objects} == old_ids[0] | {obj.session_uid}
        assert {m.session_uid for m in bpy.data.meshes} == old_ids[1] | {obj.data.session_uid}
        assert obj.session_uid not in old_ids[0] and obj.data.session_uid not in old_ids[1]
        assert obj.location == C.scene.cursor.location and obj.data.users == 1
        bm = bmesh.from_edit_mesh(obj.data)
        assert (len(bm.verts), len(bm.edges), len(bm.faces)) == (0, 0, 0)
        assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.axismeld_quad_draw'
        assert refs() == [key(a), key(b)] and not a.select_get() and not b.select_get()
        assert [mesh_state(ob) for ob in (a, b, spare)] == frozen
        note('object-command-to-empty-quad-draw', refs=refs(), new=key(obj))
    capture('new-mesh')
    print('AXISMELD_014_REFERENCES_UI_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
