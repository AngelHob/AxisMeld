# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private factory desktop, --offline-mode --enable-event-simulate. Use real tool/key dispatch."""

import math
import os
from pathlib import Path
import sys
import traceback

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
MOVE = 'TRANSFORM_OT_translate'


def wait(frames=4):
    for _ in range(frames):
        yield


def near(found, expected, label, eps=.0001):
    print(label, tuple(found), 'expected', tuple(expected), flush=True)
    assert math.dist(found, expected) < eps, label


def suite():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(12)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    assert win.workspace.get('axismeld_maya_layout')
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    region = area.axismeld_active_view_region
    space = area.spaces.active
    view = region.data
    scene = win.scene
    settings = scene.tool_settings

    def context():
        return C.temp_override(window=win, area=area, region=region)

    with context():
        for obj in list(scene.objects):
            obj.select_set(False)
            obj.hide_set(True)
        assert bpy.ops.mesh.primitive_cube_add(size=.54, location=(.13, .27, 0)) == {'FINISHED'}
        a = C.active_object
        b = a.copy()
        b.location = (-2.1, -.8, 0)
        scene.collection.objects.link(b)
        b.select_set(False)
        mesh = bpy.data.meshes.new('Vertex')
        vertex = (-1.48, 1.06, .54)
        mesh.from_pydata([vertex], [], [])
        point = bpy.data.objects.new('Point', mesh)
        scene.collection.objects.link(point)
        curve = bpy.data.curves.new('Curve', 'CURVE')
        curve.dimensions = '3D'
        line = curve.splines.new('POLY')
        line.points.add(1)
        for p, y in zip(line.points, (-1.5, 1.5), strict=True):
            p.co = (1.75, y, .7, 1.)
        target = bpy.data.objects.new('Curve', curve)
        scene.collection.objects.link(target)
        assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == {'FINISHED'}
        view.view_perspective = 'ORTHO'
        view.view_rotation = (1, 0, 0, 0)
        view.view_location = (0, 0, 0)
        view.view_distance = 10
        space.overlay.grid_scale = 1
        space.show_gizmo = True
        settings.use_snap = False
        settings.snap_elements = {'EDGE'}
        settings.snap_target = 'CLOSEST'
        settings.use_snap_translate = settings.use_snap_nonedit = True
        space.axismeld_snap_target = 'OFF'
        area.tag_redraw()
    yield from wait(12)

    def xy(co):
        px = location_3d_to_region_2d(region, view, Vector(co))
        return (region.x + round(px.x), region.y + round(px.y))

    origin = xy((0, 0, 0))
    position = list(origin)

    def event(key, value='PRESS', at=None, **modifiers):
        if at is not None:
            position[:] = at
        win.event_simulate(type=key, value=value, x=position[0], y=position[1], **modifiers)
        yield from wait(3)

    def move(at):
        yield from event('MOUSEMOVE', 'NOTHING', at)

    def modal(*owners):
        actual = [op.bl_idname for op in win.modal_operators]
        assert actual == list(owners), (actual, owners)

    def unchanged():
        assert not settings.use_snap and settings.snap_elements == {'EDGE'}
        assert settings.snap_target == 'CLOSEST' and settings.use_snap_translate
        assert a.data == b.data and not point.select_get() and not target.select_get()

    def sample():
        return (tuple(a.location), tuple(b.location), tuple(tuple(v.co) for v in a.data.vertices))

    initial = sample()
    def held(expected):
        actual = win.axismeld_held_snap_target(area)
        assert actual == expected, (actual, expected)
        assert space.axismeld_snap_target == pinned
        unchanged()

    def motion(goal, shift=False):
        yield from event('MOUSEMOVE', 'NOTHING', xy(goal), shift=shift)

    def start():
        yield from move(xy(a.location))
        yield from event('MIDDLEMOUSE')
        yield from motion((.53, .81, 0))
        modal(MOVE)
        held('OFF')

    def cancel():
        yield from event('ESC')
        yield from event('ESC', 'RELEASE')
        yield from event('MIDDLEMOUSE', 'RELEASE')
        modal()
        held('OFF')
        assert sample() == initial

    def free():
        # Native Shift precision accumulates a virtual pointer offset. Check
        # the full unconstrained delta once both keys are up.
        yield from motion((.55, .47, 0))
        p = a.location.copy()
        yield from motion((1.01, .16, 0))
        near(a.location - p, (.46, -.31, 0), 'restored motion', .03)
        modal(MOVE)

    pinned = 'OFF'
    for key, target_name, goal in (('X', 'GRID', (2., 1., 0.)),
                                   ('C', 'CURVE', (1.75, .42, .7)),
                                   ('V', 'VERTEX', vertex)):
        print('SHIFT DRAG', key, flush=True)
        yield from start()
        yield from event('LEFT_SHIFT', shift=True)
        yield from event(key, shift=True)
        held(target_name)
        yield from motion(Vector(goal) + Vector((.021, .011, 0)), shift=True)
        near(a.location, goal, 'Shift+' + key, .035)
        held(target_name)
        yield from event(key, 'RELEASE', shift=True)
        held('OFF')
        yield from event('LEFT_SHIFT', 'RELEASE')
        yield from free()
        yield from cancel()

    # Nested targets must resume the previous held key, then the pinned curve.
    pinned = space.axismeld_snap_target = 'CURVE'
    yield from wait()
    yield from start()
    # Pinned mode uses the configured Closest source. Here the nearest corner
    # is (+X, -Y, +Z) of the .54 cube. Held keys instead use the pivot.
    corner = Vector((.27, -.27, .27))
    yield from motion((1.77, -.42, 0))
    pinned_location = a.location.copy()
    near(pinned_location + corner, (1.75, -.42, .7), 'pinned curve corner', .035)
    yield from event('RIGHT_SHIFT', shift=True)
    for key, expected, point_at, goal in (
            ('X', 'GRID', (2.02, .99, 0), (2., 1., 0)),
            ('C', 'CURVE', (1.77, .36, 0), (1.75, .36, .7)),
            ('V', 'VERTEX', vertex, vertex)):
        yield from event(key, shift=True)
        yield from motion(point_at, shift=True)
        held(expected)
        near(a.location, goal, 'stack ' + key, .035)
    yield from event('RIGHT_SHIFT', 'RELEASE')
    held('VERTEX')
    for key, expected, point_at, goal in (
            ('V', 'CURVE', (1.77, .51, 0), (1.75, .51, .7)),
            ('C', 'GRID', (2.21, 1.19, 0), (2., 1., 0)),
            ('X', 'OFF', (1.77, -.42, 0), (1.75, -.42, .7))):
        yield from event(key, 'RELEASE')
        yield from motion(point_at)
        held(expected)
        if key == 'X':
            near(a.location, pinned_location, 'restored Closest source')
            near(a.location + corner, goal, 'release X corner', .035)
        else:
            near(a.location, goal, 'release ' + key, .035)
    yield from cancel()

    pinned = space.axismeld_snap_target = 'OFF'
    yield from wait()
    for first in ('X', 'LEFT_SHIFT'):
        yield from start()
        yield from event('LEFT_SHIFT', shift=True)
        yield from event('X', shift=True)
        held('GRID')
        yield from event(first, 'RELEASE', shift=first == 'X')
        held('OFF' if first == 'X' else 'GRID')
        yield from event('LEFT_SHIFT' if first == 'X' else 'X', 'RELEASE')
        held('OFF')
        yield from motion((2.17, .93, 0))
        near(a.location, (.13, .93, 0), 'plane tap, first released ' + first, .04)
        yield from cancel()

    # A custom Shift+C plane binding owns the press. Restore it even on failure.
    km = C.window_manager.keyconfigs.active.keymaps['Transform Modal Map']
    plane = next(k for k in km.keymap_items if k.propvalue == 'PLANE_Y' and k.shift and k.type == 'Y')
    try:
        plane.type = 'C'
        yield from wait()
        yield from start()
        yield from event('LEFT_SHIFT', shift=True)
        yield from event('C', shift=True)
        held('OFF')
        yield from event('C', 'RELEASE', shift=True)
        yield from event('LEFT_SHIFT', 'RELEASE')
        yield from motion((1.76, .67, 0))
        near(a.location, (1.76, .27, 0), 'remapped Shift+C', .04)
        yield from cancel()
    finally:
        plane.type = 'Y'


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_017_TRANSFORM_SNAP_EVENTS_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
