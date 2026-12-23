# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay Object shortcuts in a private factory desktop with --enable-event-simulate."""

import os
from pathlib import Path
import sys
import traceback

import bpy

from axismeld import camera_cuts, hotbox_runtime, menubar_runtime, subdiv_copy, viewport_actions


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
OK = {'FINISHED'}


def wait(frames=6):
    for _ in range(frames):
        yield


def views(win):
    return [a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region]


def single(win):
    area, = views(win)
    return area


def window_region(area):
    if area.type == 'VIEW_3D':
        return area.axismeld_active_view_region
    return next(r for r in area.regions if r.type == 'WINDOW')


def source(win, area):
    return C.temp_override(window=win, area=area, region=window_region(area))


def chord(win, area, key, *mods, focus=True):
    region = window_region(area)
    assert region.width > 1 and region.height > 1
    x, y = region.x + region.width // 2, region.y + region.height // 2
    print('INPUT', area.type, x, y, *mods, key, flush=True)
    held = {}

    def send(button, state):
        win.event_simulate(type=button, value=state, x=x, y=y, **held)
        yield from wait(2)

    if focus:
        yield from send('MOUSEMOVE', 'NOTHING')
    for mod in mods:
        held[mod] = True
        yield from send('LEFT_' + mod.upper(), 'PRESS')
    yield from send(key, 'PRESS')
    yield from send(key, 'RELEASE')
    for mod in reversed(mods):
        del held[mod]
        yield from send('LEFT_' + mod.upper(), 'RELEASE')
    yield from wait(8)


def panel(win, area, command):
    with source(win, area):
        enabled, reason = viewport_actions.available(C, command)
        assert enabled, (command, reason)
        assert hotbox_runtime.dispatch(C, command) == OK, command
    yield from wait(10)


def restore(win, before, name):
    with source(win, single(win)):
        assert bpy.ops.ed.undo() == OK
    yield from wait()
    with source(win, single(win)):
        assert set(win.scene.objects.keys()) == before
        assert C.object.name == name and C.selected_objects == [C.object]


def duplicate(win):
    with source(win, single(win)):
        assert bpy.ops.mesh.primitive_cube_add(location=(3, 2, 1)) == OK
        name = C.object.name
        before = set(win.scene.objects.keys())
        assert bpy.ops.ed.undo_push(message='Object keys source') == OK
    yield from wait()

    def verify(xs, linked=False):
        objects = win.scene.objects
        src = objects[name]
        added = [objects[n] for n in set(objects.keys()) - before]
        print('COPIES', [(o.name, o.data.name, tuple(o.location)) for o in added], flush=True)
        assert before <= set(objects.keys()) and tuple(src.location) == (3, 2, 1)
        assert sorted(tuple(o.location) for o in added) == [(x, 2, 1) for x in xs]
        assert len({o.data.as_pointer() for o in [src, *added]}) == (1 if linked else len(xs) + 1)
        assert win.view_layer.objects.active in added

    yield from chord(win, single(win), 'D', 'ctrl', 'shift')
    verify([3])
    yield from restore(win, before, name)
    with source(win, single(win)):
        assert bpy.ops.object.axismeld_m3_duplicate_special(
            'EXEC_DEFAULT', True, geometry='COPY', count=2, offset=(2, 0, 0)) == OK
    verify([5, 7])
    yield from restore(win, before, name)
    yield from chord(win, single(win), 'D', 'ctrl', 'shift')
    verify([5, 7])
    yield from restore(win, before, name)
    with source(win, single(win)):
        token = menubar_runtime.source_token(C)
        assert menubar_runtime.run(C, 'command', 'edit.duplicate_linked', token) == OK
    verify([3], linked=True)
    yield from restore(win, before, name)


def walk(win):
    area = single(win)
    rv = window_region(area).data

    def modal():
        return tuple(op.bl_idname for op in win.modal_operators)

    for mode in ('PERSP', 'ORTHO'):
        rv.view_perspective = mode
        area.tag_redraw()
        yield from wait()
        with source(win, area):
            enabled, reason = viewport_actions.available(C, 'view.walk')
            assert enabled == (mode == 'PERSP'), (mode, reason)
        pose = tuple(rv.view_location), tuple(rv.view_rotation), rv.view_distance
        yield from chord(win, area, 'X', 'alt')
        print(mode, modal(), flush=True)
        if enabled:
            assert 'VIEW3D_OT_walk' in modal()
            yield from chord(win, area, 'ESC', focus=False)
        assert not modal() and rv.view_perspective == mode, (modal(), rv.view_perspective)
        if not enabled:
            assert pose == (tuple(rv.view_location), tuple(rv.view_rotation), rv.view_distance)
    rv.view_perspective = 'PERSP'


def split(win, area):
    # The native release table maps this exact menu row to this operator.
    with source(win, area):
        assert viewport_actions.PANE_ACTIONS['panel.two_panes_side_by_side'][0] == 'axismeld_side_by_side'
        assert bpy.ops.view3d.axismeld_side_by_side() == OK
    yield from wait(10)
    layout = [(a.type, a.x, a.width, sum(r.type == 'WINDOW' for r in a.regions))
              for a in win.screen.areas if a.type == 'VIEW_3D']
    print('SPLIT', layout, flush=True)
    assert len(layout) == 2 and all(row[-1] == 1 for row in layout)
    assert len(views(win)) == 2


def panes(win):
    area = single(win)
    owner = area.as_pointer()
    original = area.width, area.height
    win.workspace['axismeld_layout_locked'] = 0
    yield from split(win, area)
    peer, = (a for a in views(win) if a != area)
    assert peer.x < area.x
    window_region(area).data.view_location = (2, 6, 4)
    window_region(peer).data.view_location = (1, 3, 5)
    for side in ('LEFT', 'RIGHT', 'LEFT'):
        back = side == 'LEFT'
        cmd = 'panel.' + ('previous' if back else 'next') + '_arrangement'
        with source(win, area):
            enabled, reason = viewport_actions.available(C, cmd)
            assert enabled, (cmd, reason)
        yield from chord(win, area, side + '_BRACKET', 'shift')
        assert area.as_pointer() == owner and tuple(window_region(area).data.view_location) == (2, 6, 4)
        if back:
            assert single(win) == area and (area.width, area.height) == original
        else:
            peer, = (a for a in views(win) if a != area)
            assert peer.x < area.x and tuple(window_region(peer).data.view_location) == (1, 3, 5)


def cuts(win):
    area = single(win)
    scene = win.scene
    assert not scene.timeline_markers and not scene.use_preview_range
    cameras = {}
    for frame in (11, 37, 68):
        name = f'Shot {frame}'
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        scene.collection.objects.link(cam)
        scene.timeline_markers.new(name, frame=frame).camera = cam
        cameras[frame] = cam
    scene.camera = cameras[37]
    scene.frame_set(42)
    yield from wait()
    with source(win, area):
        timeline = camera_cuts._timeline(C)
        assert timeline
        if not camera_cuts.checked(C):
            assert bpy.ops.anim.axismeld_cut_slider() == OK
    yield from panel(win, area, 'view.sequence_time')
    for target in (area, timeline):
        with source(win, target):
            assert bpy.ops.anim.axismeld_previous_camera_cut.poll()
            assert bpy.ops.anim.axismeld_next_camera_cut.poll()
        for side, frame in (('LEFT', 11), ('RIGHT', 37), ('RIGHT', 68), ('LEFT', 37)):
            yield from chord(win, target, side + '_ARROW', 'ctrl')
            print('CUT', target.type, scene.frame_current, scene.camera.name, flush=True)
            assert scene.frame_current == frame and scene.camera == cameras[frame]
            assert area.spaces.active.camera == cameras[frame] and window_region(area).data.view_perspective == 'CAMERA'
    yield from panel(win, area, 'view.sequence_time')


def slots(win):
    # Ask the native viewer for an empty result. No rendering or external files.
    if not bpy.data.images.get('Render Result'):
        with source(win, single(win)):
            C.preferences.view.render_display_type = 'SCREEN'
            assert bpy.ops.render.view_show('INVOKE_DEFAULT') == OK
        yield from wait(10)
        render, = (a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
        with C.temp_override(window=win, area=render):
            assert bpy.ops.render.view_cancel() == OK
        yield from wait(10)
    area = single(win)
    win.workspace['axismeld_layout_locked'] = 0
    yield from split(win, area)
    yield from panel(win, area, 'panel.render_view')
    result = bpy.data.images['Render Result']
    assert area.type == 'IMAGE_EDITOR' and area.spaces.active.image == result
    assert len(result.render_slots) >= 2 and result.render_slots.active_index == 0
    with source(win, area):
        assert bpy.ops.render.axismeld_previous_render_slot.poll()
        assert bpy.ops.render.axismeld_next_render_slot.poll()
    frame, camera = win.scene.frame_current, win.scene.camera
    for side, slot in (('RIGHT', 1), ('LEFT', 0)):
        yield from chord(win, area, side + '_ARROW', 'ctrl')
        print('SLOT', result.render_slots.active_index, win.scene.frame_current, flush=True)
        assert result.render_slots.active_index == slot
        assert (win.scene.frame_current, win.scene.camera) == (frame, camera)


def subdiv(win):
    with source(win, single(win)):
        assert bpy.ops.surface.primitive_nurbs_surface_surface_add() == OK
        name = C.object.name
        before = set(win.scene.objects.keys())
        assert bpy.ops.ed.undo_push(message='Open patch') == OK
    yield from wait()

    def controls():
        obj = win.scene.objects[name]
        assert obj.type == 'SURFACE' and not obj.modifiers
        return tuple(tuple(p.co) for p in obj.data.splines[0].points)

    original = controls()

    def verify(segments):
        objects = win.scene.objects
        added, = set(objects.keys()) - before
        result = objects[added]
        assert result == win.view_layer.objects.active and result.type == 'MESH'
        assert controls() == original and result.hide_render and result.data.users == 1
        assert result.location.x > objects[name].location.x
        mod, = result.modifiers
        mesh = result.data
        print('CAGE', len(mesh.vertices), len(mesh.polygons), mod.type, mod.levels, flush=True)
        assert len(mesh.vertices) == (segments + 1) ** 2 and len(mesh.polygons) == segments ** 2
        assert all(len(p.vertices) == 4 for p in mesh.polygons)
        assert mod.type == 'SUBSURF' and mod.levels == 2 and mod.show_viewport and not mod.show_render

    yield from chord(win, single(win), 'ACCENT_GRAVE', 'alt')
    verify(16)
    yield from restore(win, before, name)
    cls = subdiv_copy.MESH_OT_axismeld_subdiv_copy
    invoke = cls.invoke
    opened = []

    def capture(op, context, event):
        status = invoke(op, context, event)
        opened.append((op, status))
        return status

    cls.invoke = capture
    try:
        for accept in (False, True):
            area = single(win)
            yield from chord(win, area, 'ACCENT_GRAVE', 'alt', 'shift')
            (dialog, status), = opened
            opened.clear()
            assert status in ({'RUNNING_MODAL'}, {'INTERFACE'}) and not dialog.use_last
            assert dialog.steps == 16 and set(win.scene.objects.keys()) == before
            dialog.steps = 8
            yield from wait()
            yield from chord(win, area, 'RET' if accept else 'ESC', focus=False)
            if accept:
                verify(8)
                yield from restore(win, before, name)
            assert set(win.scene.objects.keys()) == before and controls() == original
    finally:
        cls.invoke = invoke


def suite():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
    C.preferences.view.smooth_view = 0
    C.preferences.edit.use_global_undo = True
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(12)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(24)
    assert win.workspace.get('axismeld_maya_layout')
    cases = (duplicate, walk, panes, subdiv, cuts, slots)
    which = os.environ.get('AM_OBJECT_KEYS', 'all')
    assert which == 'all' or which in {case.__name__ for case in cases}, which
    for case in cases:
        if which in ('all', case.__name__):
            print('BEGIN', case.__name__, flush=True)
            yield from case(win)
            print('OK', case.__name__, flush=True)
            yield from wait()


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_OBJECT_KEYS_017_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
