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
from mathutils import Matrix, Vector
import numpy as np


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
PIVOT = 'VIEW3D_OT_axismeld_pivot'
MOVE = 'TRANSFORM_OT_translate'


def wait(frames=4):
    for _ in range(frames):
        yield


def near(found, expected, label, eps=.0001):
    print(label, tuple(found), 'expected', tuple(expected), flush=True)
    assert math.dist(found, expected) < eps, label


def matrix_equal(found, expected, label):
    for a, b in zip(found, expected, strict=True):
        near(a, b, label)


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
    scale = C.preferences.system.ui_scale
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
        for p, y in zip(line.points, (-1.5, 1.5)):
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
        scene.cursor.rotation_mode = 'QUATERNION'
        saved = Matrix.Translation((-1.1, .7, .2)) @ Matrix.Rotation(.63, 4, 'Z')
        scene.cursor.matrix = saved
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
    # Real Move MMB drag, with a nonzero-sized object. Closest and Center differ.
    for key, goal, nudge in (('X', (2., 1., 0.), (.24, .29, 0.)),
                             ('C', (1.75, .42, .7), (.022, 0., 0.)),
                             ('V', vertex, (.022, .015, 0.))):
        print('DRAG', key, flush=True)
        yield from move(xy(a.location))
        yield from event('MIDDLEMOUSE')
        yield from move(xy((.8, .6, 0)))
        modal(MOVE)
        yield from event(key)
        yield from move(xy(Vector(goal) + Vector(nudge)))
        near(a.location, goal, 'held ' + key, .035)
        yield from event(key, 'RELEASE')
        yield from move(xy((.8, 1.31, 0)))
        near(a.location, (.8, 1.31, 0), 'released ' + key, .06)
        unchanged()
        yield from event('ESC')
        yield from event('ESC', 'RELEASE')
        yield from event('MIDDLEMOUSE', 'RELEASE')
        modal()
        assert sample() == initial

    def shot(name):
        path = ROOT / (name + '.png')
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            w, h = image.size
            assert (w, h) == (win.width, win.height)
            pixels = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(pixels)
            return pixels.reshape(h, w, 4)[:, :, :3]
        finally:
            bpy.data.images.remove(image)

    def offset(dx, dy):
        return origin[0] + round(dx * scale), origin[1] + round(dy * scale)

    # Detect the real list's bottom edge, independent of translated diagonal widths.
    yield from move(origin)
    yield from event('D')
    modal(PIVOT)
    before = shot('combined-handles')
    yield from event('RIGHTMOUSE', key_modifier='D')
    modal(PIVOT)
    after = shot('pivot-menu')
    x, y = origin
    left, low = offset(-45, -205)
    right, high = offset(45, -76)
    mask = np.abs(after[low:high, left:right] - before[low:high, left:right]).max(axis=2) > .015
    rows = np.flatnonzero(mask.sum(axis=1) > .65 * mask.shape[1])
    assert len(rows) >= 18 * scale, rows
    bottom = low + int(rows[0])
    to_cursor = (x, bottom + round(29 * scale))
    from_cursor = (x, bottom + round(12 * scale))
    print('PIVOT MENU', origin, to_cursor, from_cursor, flush=True)
    yield from event('RIGHTMOUSE', 'RELEASE', key_modifier='D')
    yield from event('D', 'RELEASE')
    modal()
    with context():
        assert not bpy.ops.view3d.axismeld_reset_component_pivot.poll()
    matrix_equal(scene.cursor.matrix, saved, 'menu cancel')

    def menu(at):
        yield from move(origin)
        yield from event('D')
        modal(PIVOT)
        yield from event('RIGHTMOUSE', key_modifier='D')
        yield from move(at)
        yield from event('RIGHTMOUSE', 'RELEASE', key_modifier='D')
        yield from event('D', 'RELEASE')
        modal()
        assert sample() == initial
        unchanged()

    def select(obj):
        a.select_set(obj == a)
        b.select_set(obj == b)
        win.view_layer.objects.active = obj
        yield from wait(7)

    yield from menu(from_cursor)
    with context():
        assert bpy.ops.view3d.axismeld_reset_component_pivot.poll()
    yield from move(xy(vertex))
    yield from event('D')
    yield from event('LEFTMOUSE', shift=True)
    yield from event('LEFTMOUSE', 'RELEASE', shift=True)
    yield from event('D', 'RELEASE')
    modal()
    matrix_equal(scene.cursor.matrix, saved, 'A independence')
    yield from menu(to_cursor)
    reference = saved.copy()
    reference.translation = vertex
    matrix_equal(scene.cursor.matrix, reference, 'A export')
    yield from select(b)
    with context():
        assert not bpy.ops.view3d.axismeld_reset_component_pivot.poll()
    yield from menu(from_cursor)
    matrix_equal(scene.cursor.matrix, reference, 'B import')
    scene.cursor.matrix = Matrix.Identity(4)
    yield from wait()
    for tool in ('builtin.rotate', 'builtin.scale', 'builtin.move'):
        with context():
            assert bpy.ops.wm.tool_set_by_id(name=tool) == {'FINISHED'}
        yield from wait()
        with context():
            assert bpy.ops.view3d.axismeld_reset_component_pivot.poll(), tool
    yield from menu(to_cursor)
    matrix_equal(scene.cursor.matrix, reference, 'B independent roundtrip')
    yield from move(xy(vertex))
    yield from event('D')
    yield from event('LEFTMOUSE')
    yield from event('C')
    yield from move(xy((1.75, .45, .7)))
    yield from event('LEFTMOUSE', 'RELEASE')
    yield from event('C', 'RELEASE')
    yield from event('D', 'RELEASE')
    modal()
    matrix_equal(scene.cursor.matrix, reference, 'B drag leaves cursor')
    yield from menu(to_cursor)
    near(scene.cursor.location, (1.75, .45, .7), 'D curve drag', .035)
    matrix_equal(scene.cursor.matrix.to_3x3(), reference.to_3x3(), 'B drag orientation')
    yield from menu(offset(0, 155))
    yield from select(a)
    with context():
        assert bpy.ops.view3d.axismeld_unpin_component_pivot.poll()
    yield from menu(offset(0, -62))
    with context():
        assert not bpy.ops.view3d.axismeld_reset_component_pivot.poll()
    assert sample() == initial
    assert scene.cursor.rotation_mode == 'QUATERNION'

    # An edge aligns X to its tangent. Ctrl must keep the original pivot and
    # a later Shift placement must preserve that complete frame.
    def place(co, **modifiers):
        yield from move(xy(co))
        yield from event('D')
        yield from event('LEFTMOUSE', **modifiers)
        yield from event('LEFTMOUSE', 'RELEASE', **modifiers)
        yield from event('D', 'RELEASE')
        modal()
        assert sample() == initial

    yield from place((.40, .27, .27), ctrl=True)
    yield from menu(to_cursor)
    near(scene.cursor.location, a.location, 'Ctrl kept position')
    aligned = scene.cursor.matrix.to_3x3().copy()
    assert abs(aligned.col[0].y) > .999, aligned
    yield from place((.13, .27, .27), shift=True)
    yield from menu(to_cursor)
    near(scene.cursor.location, (.13, .27, .27), 'Shift face placement', .025)
    matrix_equal(scene.cursor.matrix.to_3x3(), aligned, 'Shift kept orientation')
    yield from menu(offset(0, -62))

    # The projected Z ring in top view passes through the 45-degree point.
    # A tangential drag is a rotation only, never a geometry edit.
    cx, cy = xy(a.location)
    yield from move((cx + round(40 * scale), cy + round(40 * scale)))
    yield from event('D')
    yield from event('LEFTMOUSE')
    yield from move((cx + round(14 * scale), cy + round(66 * scale)))
    yield from event('LEFTMOUSE', 'RELEASE')
    yield from event('D', 'RELEASE')
    modal()
    yield from menu(to_cursor)
    near(scene.cursor.location, a.location, 'rotation handle kept position')
    rotated = scene.cursor.matrix.to_3x3()
    assert .25 < rotated.col[0].y < .9 and rotated.col[2].z > .999, rotated
    yield from menu(offset(0, -62))

    # A visible X handle constrains a diagonal gesture to its own axis.
    yield from move((cx + round(72 * scale), cy))
    yield from event('D')
    yield from event('LEFTMOUSE')
    yield from move((cx + round(132 * scale), cy + round(48 * scale)))
    yield from event('LEFTMOUSE', 'RELEASE')
    yield from event('D', 'RELEASE')
    modal()
    yield from menu(to_cursor)
    assert scene.cursor.location.x > a.location.x + .1
    near(scene.cursor.location[1:], a.location[1:], 'X handle preserved YZ')
    assert sample() == initial


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_PIVOT_SNAP_015_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
