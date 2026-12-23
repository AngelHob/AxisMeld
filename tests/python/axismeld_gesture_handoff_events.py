# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare live box, lasso and straight-line handoffs with native button release."""

import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert not bpy.data.filepath and not bpy.app.background
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.edit.use_global_undo = True

PLANE = ((-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0))
START = {'box': ('F13', 'view3d.select_box'), 'lasso': ('F14', 'view3d.select_lasso'),
         'bisect': ('F15', 'mesh.bisect')}
TARGET = {'F16': 'builtin.spin', 'W': 'builtin.move', 'E': 'builtin.rotate', 'R': 'builtin.scale'}


def wait(frames=5):
    for _ in range(frames):
        yield


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    wm = bpy.context.window_manager
    win = bpy.context.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    xy = [region.x + region.width // 2, region.y + region.height // 2]
    shift = False

    def override():
        return bpy.context.temp_override(window=win, area=area, region=region)

    def current():
        return win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    def event(key, value, **mods):
        win.event_simulate(type=key, value=value, x=xy[0], y=xy[1], shift=shift, **mods)

    def set_shift(active):
        nonlocal shift
        if shift != active:
            shift = active
            event('LEFT_SHIFT', 'PRESS' if shift else 'RELEASE')
            yield from wait(2)

    def tap(key, **mods):
        event(key, 'PRESS', **mods)
        event(key, 'RELEASE', **mods)
        yield from wait()

    def move(x, y):
        pixel = location_3d_to_region_2d(region, region.data, Vector((x, y, 0)))
        assert pixel and 0 < pixel.x < region.width and 0 < pixel.y < region.height
        xy[:] = region.x + round(pixel.x), region.y + round(pixel.y)
        event('MOUSEMOVE', 'NOTHING')
        yield from wait(3)

    def state():
        bm = bmesh.from_edit_mesh(bpy.context.active_object.data)

        def co(vertex):
            return tuple(round(c, 5) for c in vertex.co)

        return (sorted((co(v), v.select) for v in bm.verts),
                sorted((sorted(map(co, e.verts)), e.select) for e in bm.edges),
                sorted((sorted(map(co, f.verts)), f.select) for f in bm.faces))

    def begin(kind):
        assert not owners() and not shift
        with override():
            assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        yield from move(0 if kind == 'bisect' else -2.6, -2.6)
        key, operator = START[kind]
        yield from tap(key)
        group, name = operator.split('.')
        assert owners() == [group.upper() + '_OT_' + name], (kind, owners())

    def drag(kind, button, initial_shift):
        yield from begin(kind)
        yield from set_shift(initial_shift)
        event(button, 'PRESS')
        yield from wait(2)
        if kind == 'box':
            yield from move(-1.4, -1.4)
        elif kind == 'lasso':
            for x, y in [(-1.4, -2.6), (-1.4, -1.4), (-2.6, -1.4), (-2.6, -2.5)]:
                yield from move(x, y)
        else:
            yield from move(0, 2.6)
        assert len(win.modal_operators) == 1, (kind, owners())

    def release(button):
        event(button, 'RELEASE')
        yield from wait()
        yield from set_shift(False)
        assert not owners(), owners()

    def switch(key):
        yield from tap(key)
        assert not owners() and current() == TARGET[key], (key, current(), owners())

    def undo(before):
        yield from tap('Z', ctrl=True)
        assert not owners() and state() == before, ('single undo', state())

    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    with override():
        mesh = bpy.context.active_object.data
        mesh.clear_geometry()
        mesh.from_pydata(PLANE, [], [(0, 1, 2, 3)])
        mesh.update()
        del mesh
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        area.spaces.active.show_gizmo = False
        region.data.view_rotation = Quaternion((1, 0, 0, 0))
        region.data.view_perspective = 'ORTHO'
        region.data.view_location = (0, 0, 0)
        region.data.view_distance = 10
    km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    for kind, (key, operation) in START.items():
        item = km.keymap_items.new(operation, key, 'PRESS')
        if kind == 'box':
            item.properties.wait_for_input = True
        if kind == 'lasso':
            item.properties.mode = 'ADD'
    for modified in [False, True]:
        km.keymap_items.new('wm.tool_set_by_id', 'F16', 'PRESS', shift=modified).properties.name = TARGET['F16']
    wm.keyconfigs.update()
    yield from wait(12)

    def prepare(label, select):
        with override():
            bpy.ops.mesh.select_all(action='SELECT' if select else 'DESELECT')
            assert bpy.ops.ed.undo_push(message=label) == {'FINISHED'}
        return state()

    # Start by collecting a release oracle without any handoff. For the
    # two Shift inversions, the expected result depends on the mouse-down.
    cases = {'box-add': ('box', 'LEFTMOUSE', False), 'box-sub': ('box', 'LEFTMOUSE', True),
             'box-middle': ('box', 'MIDDLEMOUSE', False), 'lasso': ('lasso', 'LEFTMOUSE', False),
             'bisect': ('bisect', 'LEFTMOUSE', False)}
    references = {}
    for label, (kind, button, initial_shift) in cases.items():
        subtract = initial_shift or button == 'MIDDLEMOUSE'
        before = prepare(label, subtract or kind == 'bisect')
        yield from drag(kind, button, initial_shift)
        yield from release(button)
        result = state()
        if kind == 'bisect':
            assert tuple(map(len, result)) == (6, 7, 2), result
        else:
            picked = {point for point, selected in result[0] if selected}
            expected = set(PLANE) - {PLANE[0]} if subtract else {PLANE[0]}
            assert picked == expected, (label, picked)
        references[label] = result
        yield from undo(before)
        print('PASS release reference', label, flush=True)

    handoffs = [('box-add', 'W', False), ('box-sub', 'F16', True), ('box-middle', 'E', False),
                ('box-add', 'F16', True), ('box-sub', 'R', False), ('lasso', 'F16', False),
                ('bisect', 'W', False)]
    for label, key, final_shift in handoffs:
        kind, button, initial_shift = cases[label]
        before = prepare(label, initial_shift or button == 'MIDDLEMOUSE' or kind == 'bisect')
        yield from drag(kind, button, initial_shift)
        yield from set_shift(final_shift)
        if kind == 'bisect':
            assert state() == references[label], 'invalid bisect preview'
        yield from switch(key)
        assert state() == references[label], (label, key, state())
        yield from release(button)
        assert current() == TARGET[key] and state() == references[label], (label, key, 'release')
        yield from undo(before)
        print('PASS handoff', label, key, 'Shift', initial_shift, '->', final_shift, 'and one undo', flush=True)

    # A real undo step below the empty gestures catches spurious undo pushes.
    before = prepare('Unselected', False)
    sentinel = prepare('Selected sentinel', True)
    for kind in ('box', 'lasso', 'bisect'):
        for pressed in (False, True):
            yield from begin(kind)
            if pressed:
                event('LEFTMOUSE', 'PRESS')
                yield from wait(2)
                if kind == 'lasso':
                    yield from move(-1.5, -1.5)
            elif kind != 'lasso':
                yield from move(1, -1)
            yield from switch('F16')
            if pressed:
                yield from release('LEFTMOUSE')
            assert state() == sentinel, (kind, pressed, 'empty gesture changed data')
    yield from undo(before)
    print('PASS six empty gestures leave selection and undo history intact', flush=True)
    print('AXISMELD_GESTURE_HANDOFF_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
