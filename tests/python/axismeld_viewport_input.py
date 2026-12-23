# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Real key events in an isolated 3D view. Run via axismeld_monitor_runner --viewport-check."""
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
CASE = os.environ['AXISMELD_VIEWPORT_CHECK']
prefs = bpy.context.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = prefs.view.show_tooltips = False
prefs.view.language = 'en_US'
prefs.view.smooth_view = 0


def wait(n=4):
    for _ in range(n):
        yield


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    ctx = bpy.context
    win = ctx.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(10)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(18)
    area, = [a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region]
    space = area.spaces.active
    layer = win.view_layer
    obj = layer.objects.active
    assert obj and obj.type == 'MESH'
    obj.location = (2, 1, 3)
    for other in layer.objects:
        if other.type in {'CAMERA', 'LIGHT'}:
            other.location = (150, 80, 32)
    other = obj.copy()
    win.scene.collection.objects.link(other)
    other.location = (-6, 1, 3)
    other.select_set(False)
    layer.update()

    def panes():
        return [r for r in area.regions if r.type == 'WINDOW' and r.width > 1 and r.height > 1]

    def viewport(r=None):
        return ctx.temp_override(window=win, area=area, region=r or panes()[-1])

    def state(r=None):
        with viewport(r):
            rv = ctx.region_data
            return (rv.view_perspective, tuple(rv.view_rotation), tuple(rv.view_location), rv.view_distance)

    def invariant():
        with viewport():
            return (ctx.mode, layer.objects.active, tuple(o.name for o in ctx.selected_objects),
                    tuple(o.name for o in ctx.visible_objects), bool(space.local_view),
                    space.axismeld_isolate_session)

    def send(key, value='PRESS', *, r=None, dx=0, dy=0, **mods):
        r = r or panes()[-1]
        win.event_simulate(type=key, value=value, x=r.x + r.width // 2 + dx,
                           y=r.y + r.height // 2 + dy, **mods)

    def key(k, *, r=None):
        send('MOUSEMOVE', 'NOTHING', r=r)
        yield from wait(3)
        send(k, r=r)
        yield
        send(k, 'RELEASE', r=r)
        yield from wait(7)
        assert not win.modal_operators, [op.bl_idname for op in win.modal_operators]

    def isolate(enter):
        send('MOUSEMOVE', 'NOTHING')
        yield from wait(3)
        for k, value, ctrl in (('LEFT_CTRL', 'PRESS', True), ('ONE', 'PRESS', True),
                               ('ONE', 'RELEASE', True), ('LEFT_CTRL', 'RELEASE', False)):
            send(k, value, ctrl=ctrl)
        yield from wait(10)
        assert bool(space.local_view) == enter and bool(space.axismeld_isolate_session) == enter, invariant()
        assert (other.name in invariant()[3]) != enter
        assert not win.modal_operators

    def shot(tag):
        with viewport():
            assert bpy.ops.screen.screenshot(filepath=str(ART / (tag + '.png'))) == {'FINISHED'}

    def displaced(r=None):
        with viewport(r):
            rv = ctx.region_data
            rv.view_location = (1, -2, -1)
            rv.view_distance = 21
            area.tag_redraw()

    def frame(label, expected, *, compare_native=False, r=None):
        displaced(r)
        yield from wait(3)
        before = state(r)
        selection = invariant()
        if compare_native:
            with viewport(r):
                assert bpy.ops.view3d.view_selected(use_all_regions=False) == {'FINISHED'}
            yield from wait(4)
            assert before == state(r), (label, 'native empty selection changed the view')
        yield from key('F', r=r)
        after = state(r)
        assert invariant() == selection, (label, selection, invariant())
        assert after[:2] == before[:2] and (Vector(after[2]) - Vector(expected)).length < .0005, (label, after)
        assert 0 < after[3] < before[3], (label, after)
        print('F', label, after[2:], flush=True)

    def gesture(label, dx, dy, hold=2):
        before = invariant()
        send('MOUSEMOVE', 'NOTHING')
        yield from wait(3)
        send('SPACE')
        yield from wait(hold)
        assert [o.bl_idname for o in win.modal_operators] == ['VIEW3D_OT_axismeld_hotbox'], label
        send('LEFTMOUSE')
        yield from wait(2)
        send('MOUSEMOVE', 'NOTHING', dx=dx, dy=dy)
        yield from wait(3)
        send('LEFTMOUSE', 'RELEASE', dx=dx, dy=dy)
        yield from wait(2)
        send('SPACE', 'RELEASE', dx=dx, dy=dy)
        yield from wait(7)
        assert not win.modal_operators and before == invariant(), (label, invariant())
        print('SPACE', label, state()[:2], flush=True)

    yield from key('W')
    if CASE == 'frame':
        yield from frame('selected', obj.location)
        obj.select_set(False)
        yield from frame('active-only', (-2, 1, 3), compare_native=True)
        layer.objects.active = None
        yield from frame('no-active', (-2, 1, 3))
        layer.objects.active = obj
        obj.select_set(True)
        yield from isolate(True)
        obj.select_set(False)
        yield from frame('local-empty', obj.location, compare_native=True)
        shot('local-empty-framed')
        obj.select_set(True)
        with viewport():
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_mode(type='FACE')
            bpy.ops.mesh.select_all(action='DESELECT')
        yield from wait(4)
        yield from frame('edit-empty', obj.location, compare_native=True)
        with viewport():
            bpy.ops.mesh.select_mode(type='VERT')
            bm = bmesh.from_edit_mesh(obj.data)
            bm.verts.ensure_lookup_table()
            bm.verts[0].select = True
            point = obj.matrix_world @ bm.verts[0].co
            bmesh.update_edit_mesh(obj.data, destructive=False)
            del bm
        yield from wait(4)
        yield from frame('vertex', point)
        assert obj.data.total_vert_sel == 1
        with viewport():
            bpy.ops.object.mode_set(mode='OBJECT')
        yield from wait(4)
        yield from isolate(False)
        obj.select_set(False)
        yield from key('SPACE')
        assert len(panes()) == 4
        others = tuple(state(r) for r in panes()[1:])
        yield from frame('quad-active-only', (-2, 1, 3), r=panes()[0])
        assert tuple(state(r) for r in panes()[1:]) == others
        yield from key('SPACE')
        assert len(panes()) == 1
        camera = win.scene.camera
        with viewport():
            space.camera = camera
            ctx.region_data.view_perspective = 'CAMERA'
            space.lock_camera = True
        yield from wait(5)
        camera_world = camera.matrix_world.copy()
        yield from key('F')
        assert state()[0] == 'CAMERA' and space.lock_camera and camera.matrix_world == camera_world
        print('LOCKED_CAMERA_SAFE', flush=True)

    elif CASE == 'local-views':
        # The compact Views ring puts Front at -55. The old -80 hits Hotbox Style.
        front_dy = -round(55 * prefs.system.ui_scale)
        yield from gesture('front', 0, front_dy)
        front = state()
        assert front[0] == 'ORTHO'
        yield from isolate(True)
        yield from gesture('local-selected', 95, 0)
        side = state()
        assert side[0] == 'ORTHO' and side[1] != front[1]
        obj.select_set(False)
        yield from gesture('local-empty', 0, front_dy, hold=12)
        assert state()[:2] == front[:2]
        full = invariant()
        yield from key('SPACE')
        assert len(panes()) == 4 and invariant() == full
        shot('local-quad')
        yield from key('SPACE', r=panes()[0])
        assert len(panes()) == 1 and invariant() == full
        yield from gesture('local-after-quad', 95, 0)
        assert state()[:2] == side[:2]
        yield from isolate(False)
        yield from gesture('after-exit', 0, front_dy)
        assert state()[:2] == front[:2]
        obj.select_set(True)
        with viewport():
            rv = ctx.region_data
            rv.view_perspective = 'PERSP'
            rv.view_rotation = (0.800103, -0.461940, 0.191342, 0.331414)
            rv.view_location = (1, 2, 1)
            rv.view_distance = 15.0
        yield from wait(5)
        initial = state()
        with viewport():
            assert bpy.ops.view3d.localview(frame_selected=True) == {'FINISHED'}
        yield from wait(6)
        yield from gesture('native-local-side', 95, 0)
        assert state()[:2] == side[:2]
        yield from key('SPACE')
        assert len(panes()) == 4 and space.local_view is not None
        yield from key('SPACE', r=panes()[1])
        assert len(panes()) == 1 and space.local_view is not None
        with viewport():
            assert bpy.ops.view3d.localview(frame_selected=True) == {'FINISHED'}
        yield from wait(7)
        restored = state()
        assert space.local_view is None and restored[0] == initial[0], (initial, restored)
        assert (Vector(initial[2]) - Vector(restored[2])).length < .001 and abs(initial[3] - restored[3]) < .001
        assert abs(sum(x*y for x, y in zip(initial[1], restored[1]))) > .9999, (initial, restored)
        print('NATIVE_LOCAL_RESTORED', restored, flush=True)
    else:
        raise ValueError(CASE)
    print('AXISMELD_VIEWPORT_INPUT_PASS', CASE, flush=True)


steps = suite()


def timer():
    try:
        next(steps)
        return .018
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(timer, first_interval=1)
