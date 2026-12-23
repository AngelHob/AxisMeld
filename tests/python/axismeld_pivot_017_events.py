# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private factory desktop, --offline-mode --enable-event-simulate. Use real tool/key dispatch."""

import math
import os
from pathlib import Path
import sys
import traceback

import bmesh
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
COMPONENT = 'VIEW3D_OT_axismeld_component_pivot'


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
        assert bpy.ops.mesh.primitive_cylinder_add(
            vertices=8, radius=1.65, depth=2.8, rotation=(math.pi / 2, 0, .23)) == {'FINISHED'}
        obj = C.active_object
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


    world = obj.matrix_world.copy()
    normal_matrix = world.to_3x3().inverted().transposed()
    faces = sorted((f for f in obj.data.polygons if f.normal.y > .8), key=lambda f: f.center.x)
    assert len(faces) == 2
    sides = [(world @ f.center, (normal_matrix @ f.normal).normalized()) for f in faces]
    ends = sorted((v for v in obj.data.vertices if v.co.y > 1.6), key=lambda v: v.co.z)
    assert len(ends) == 2
    vertex = world @ ends[1].co
    vertex_normal = (normal_matrix @ ends[1].normal).normalized()
    edge = world @ ends[0].co.lerp(ends[1].co, .5)
    tangent = (vertex - edge).normalized()
    adjacent = (sides[0][1] + sides[1][1]).normalized()
    blank = xy((2.65, 0, 0))

    def geometry():
        vertices = bmesh.from_edit_mesh(obj.data).verts if obj.mode == 'EDIT' else obj.data.vertices
        return tuple((tuple(v.co), v.select) for v in vertices)

    def tool():
        with context():
            return win.workspace.tools.from_space_view3d_mode(C.mode).idname

    def unchanged():
        assert geometry() == original and obj.matrix_world == world
        assert tool() == 'builtin.move' and scene.cursor.matrix == cursor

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
    before = shot('pivot017-handles')
    yield from event('RIGHTMOUSE', key_modifier='D')
    modal(PIVOT)
    after = shot('pivot017-menu')
    x, y = origin
    left, low = offset(-45, -205)
    right, high = offset(45, -76)
    mask = np.abs(after[low:high, left:right] - before[low:high, left:right]).max(axis=2) > .015
    rows = np.flatnonzero(mask.sum(axis=1) > .65 * mask.shape[1])
    assert len(rows) >= 18 * scale, rows
    bottom = low + int(rows[0])
    to_cursor = (x, bottom + round(29 * scale))
    yield from event('D', 'RELEASE')
    modal(PIVOT)
    yield from move(to_cursor)
    yield from move(origin)
    yield from event('RIGHTMOUSE', 'RELEASE')
    modal()
    matrix_equal(scene.cursor.matrix, saved, 'center cancel after D release')

    def read_frame(key_first):
        # This explicit export follows independent checks that editing left the cursor untouched.
        yield from move(origin)
        yield from event('D')
        modal(owner)
        yield from event('RIGHTMOUSE', key_modifier='D')
        if key_first:
            yield from event('D', 'RELEASE')
            modal(owner)
        yield from move(to_cursor)
        yield from event('RIGHTMOUSE', 'RELEASE', **({} if key_first else {'key_modifier': 'D'}))
        if not key_first:
            modal(owner)
            yield from event('D', 'RELEASE')
        modal()
        frame = scene.cursor.matrix.copy()
        scene.cursor.matrix = saved
        yield from wait()
        return frame

    for owner in (PIVOT, COMPONENT):
        print('PIVOT MODE', owner, flush=True)
        if owner == COMPONENT:
            with context():
                assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
                assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
                assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == {'FINISHED'}
            yield from wait(9)
        original = geometry()
        cursor = scene.cursor.matrix.copy()
        yield from move(blank)
        yield from event('D')
        modal(owner)
        yield from move(origin)
        yield from move(blank)
        modal(owner)
        baseline = shot(owner + '-blank')
        radius = round(45 * scale)
        for label, co in (('vertex', vertex), ('edge', edge), ('face', sides[0][0])):
            px, py = xy(co)
            yield from move((px, py))
            modal(owner)
            # Compare the same region with empty-space hover. Neither a modal
            # operator alone nor a later successful click proves a preview drew.
            crop = (slice(max(0, py - radius), py + radius), slice(max(0, px - radius), px + radius))
            delta = np.abs(shot(owner + '-' + label)[crop] - baseline[crop])
            changed = np.count_nonzero(delta.max(axis=2) > .08)
            print('PIVOT PREVIEW', label, changed, flush=True)
            assert changed > 24 * scale, (owner, label, changed)
        yield from move(blank)
        modal(owner)
        with context():
            assert not bpy.ops.view3d.axismeld_reset_component_pivot.poll()
        yield from event('D', 'RELEASE')
        modal()
        unchanged()

        for i, (label, target, expected, normal, mods) in enumerate((
                ('side A', sides[0][0], *sides[0], {}),
                ('side B', sides[1][0], *sides[1], {}),
                ('vertex', vertex, vertex, vertex_normal, {}),
                ('edge', edge, edge, adjacent, {}),
                ('same edge', edge + tangent * .25, edge + tangent * .25, adjacent, {}),
                ('position only', sides[0][0], sides[0][0], adjacent, {'shift': True}),
                ('orientation only', sides[1][0], sides[0][0], sides[1][1], {'ctrl': True}),
        )):
            print('PIVOT CLICK', label, flush=True)
            cursor = scene.cursor.matrix.copy()
            yield from move(blank)
            toggle = i % 2 == 0
            if toggle:
                for val in ('PRESS', 'RELEASE'):
                    win.event_simulate(type='D', value=val, x=blank[0], y=blank[1])
                yield from wait()
            else:
                yield from event('D')
            modal(owner)
            yield from move(origin)
            yield from move(blank)
            yield from move(xy(target))
            modal(owner)
            unchanged()
            yield from event('LEFTMOUSE', **mods)
            yield from event('LEFTMOUSE', 'RELEASE', **mods)
            modal(owner)
            if toggle:
                yield from event('RET')
                yield from event('RET', 'RELEASE')
            else:
                yield from event('D', 'RELEASE')
            modal()
            unchanged()
            if label == 'side B':
                for name in ('builtin.rotate', 'builtin.scale', 'builtin.move'):
                    with context():
                        assert bpy.ops.wm.tool_set_by_id(name=name) == {'FINISHED'}
                    yield from wait()
                    with context():
                        assert bpy.ops.view3d.axismeld_reset_component_axes.poll(), name
            frame = yield from read_frame(toggle)
            near(frame.translation, expected, label, .035)
            axes = frame.to_3x3()
            near(axes.col[2], normal, label + ' normal', .001)
            assert abs(axes.determinant() - 1) < .0001
            if label == 'edge':
                assert abs(axes.col[0].dot(tangent)) > .9999
                edge_axes = axes.copy()
            if label in {'same edge', 'position only'}:
                matrix_equal(axes, edge_axes, label)
        with context():
            assert bpy.ops.view3d.axismeld_reset_component_pivot() == {'FINISHED'}
            if owner == PIVOT:
                obj.select_set(False)
            else:
                assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        yield from wait()
        yield from move(origin)
        yield from event('D')
        yield from event('D', 'RELEASE')
        modal()
        assert tool() == 'builtin.move'
        if owner == PIVOT:
            obj.select_set(True)
            yield from wait()


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_PIVOT_017_EVENTS_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
