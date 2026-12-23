# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private GUI regression for Shift+RMB. Timings are descriptive, not hardware limits."""
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
import traceback

import bmesh
import bpy
from mathutils import Quaternion

from axismeld import hotbox_runtime

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = bpy.context.preferences.view.show_tooltips = False

HOTBOX = 'VIEW3D_OT_axismeld_hotbox'
OBJECT = 'context.modeling_object'
FACE = 'context.modeling_face'


def wait(count=4):
    for _ in range(count):
        yield


def suite():
    win = bpy.context.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(10)
    # Keep the same probe usable in the 0.1.5 comparison build.
    modern = 'axismeld_maya_layout' in dir(bpy.ops.workspace)
    layout = bpy.ops.workspace.axismeld_maya_layout if modern else getattr(bpy.ops, 'axismeld').maya_layout
    assert layout() == {'FINISHED'}
    yield from wait(16)
    area, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def override():
        return bpy.context.temp_override(window=win, area=area, region=region)

    with override():
        rv = bpy.context.region_data
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_perspective = 'ORTHO'
        rv.view_distance = 6
        rv.view_location = (0, 0, 0)
        for obj in bpy.context.visible_objects:
            obj.hide_set(True)
        assert bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 0, 0)) == {'FINISHED'}
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    yield from wait(10)
    center = region.x + region.width // 2, region.y + region.height // 2
    blank = center[0] + round(region.width * .34), center[1] + 60
    original = hotbox_runtime.snapshot
    timings = {}
    snapshots = []
    start = elapsed = None

    def observe(*args, **kwargs):
        result = original(*args, **kwargs)
        if start is not None:
            snapshots.append((kwargs.get('direct_root'), result))
        return result

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    def draw():
        nonlocal elapsed
        if (start is not None and elapsed is None and bpy.context.area == area and
                bpy.context.region == region and HOTBOX in owners()):
            elapsed = round((perf_counter() - start) * 1000, 3)

    def event(key, point, value='PRESS', **modifiers):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1], **modifiers)

    def press(case, point, expected, *, poke=False):
        nonlocal start, elapsed
        event('MOUSEMOVE', point, 'NOTHING')
        yield from wait(3)
        event('LEFT_SHIFT', point, shift=True)
        yield from wait(2)
        assert not owners(), owners()
        snapshots.clear()
        elapsed = None
        start = perf_counter()
        event('RIGHTMOUSE', point, shift=True)
        for _ in range(60):
            yield
            if elapsed is not None:
                break
        start = None
        assert elapsed is not None and owners() == [HOTBOX], (case, owners(), elapsed)
        assert [s[0] for s in snapshots] == [expected], (case, [s[0] for s in snapshots])
        # Don't parse the measured snapshot or touch the file system until after first draw.
        stack = list(json.loads(snapshots[0][1])['menus'])
        roots = {}
        while stack:
            node = stack.pop()
            stack.extend(node['children'])
            if node['children'] and node['id'].startswith('context.') and node['id'].count('.') == 1:
                roots[node['id']] = node
        assert expected in roots, (case, roots.keys())
        if expected in {FACE, OBJECT, 'context.create'}:
            assert expected + '_menu' in roots
        if poke:
            assert any(n.get('direction') == 'NE' and n['command'] == 'mesh.poke_faces' and
                       n['enabled'] for n in roots[FACE]['children'])
            point = point[0] + 87, point[1] + 58
            event('MOUSEMOVE', point, 'NOTHING', shift=True)
            yield from wait(3)
        event('RIGHTMOUSE', point, 'RELEASE', shift=True)
        yield from wait(3)
        event('LEFT_SHIFT', point, 'RELEASE')
        yield from wait(5)
        assert not owners(), (case, owners())
        timings.setdefault(case, []).append(elapsed)
        print('SHIFT_MENU', case, expected, elapsed, len(snapshots[0][1]), flush=True)

    def mesh():
        with override():
            bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
            return len(bm.verts), len(bm.faces), sum(face.select for face in bm.faces)

    hotbox_runtime.snapshot = observe
    handle = bpy.types.SpaceView3D.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')
    try:
        plane = win.view_layer.objects.active
        for _ in range(6):
            yield from press('object', center, OBJECT)
            assert plane.select_get()
        with override():
            bpy.ops.object.select_all(action='DESELECT')
        yield from press('blank', blank, 'context.create')
        yield from press('hover-object', center, OBJECT)
        assert not plane.select_get()

        with override():
            plane.select_set(True)
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_mode(type='FACE')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
        yield from press('face', center, FACE)
        assert mesh() == (4, 1, 1)
        with override():
            bpy.ops.mesh.select_all(action='DESELECT')
        yield from press('hover-face', center, FACE)
        assert mesh() == (4, 1, 0)
        with override():
            bpy.ops.ed.undo_push(message='Unselected quad')
        yield from press('command', center, FACE, poke=True)
        assert mesh()[:2] == (5, 4), mesh()
        with override():
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait(6)
        assert mesh() == (4, 1, 0), mesh()

        with override():
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.context.active_object.hide_set(True)
            bpy.ops.curve.primitive_bezier_curve_add(location=(0, 0, 0))
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.curve.select_all(action='SELECT')
            bpy.context.space_data.overlay.display_handle = 'ALL'
        yield from wait(5)
        yield from press('anchor', center, 'context.bezier_anchor')
        with override():
            bpy.ops.curve.select_all(action='DESELECT')
            points = bpy.context.edit_object.data.splines[0].bezier_points
            points[0].select_right_handle = True
            bpy.context.edit_object.data.update_tag()
        yield from wait(4)
        yield from press('handle', center, 'context.bezier_handle')
        assert points[0].select_right_handle and not points[0].select_control_point

        with override():
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.context.active_object.hide_set(True)
            bpy.ops.mesh.primitive_grid_add(x_subdivisions=251, y_subdivisions=251, size=2)
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_mode(type='FACE')
            bpy.ops.mesh.select_all(action='DESELECT')
            bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
            bm.faces.ensure_lookup_table()
            bm.faces[-1].select_set(True)
            bmesh.update_edit_mesh(bpy.context.edit_object.data, destructive=False)
            del bm
        yield from wait(8)
        for _ in range(3):
            yield from press('last-face', center, FACE)
        assert mesh()[1:] == (63001, 1), mesh()
        with override():
            bpy.ops.mesh.select_all(action='SELECT')
        yield from wait(5)
        for _ in range(3):
            yield from press('all-faces', center, FACE)
        assert mesh()[1:] == (63001, 63001), mesh()
    finally:
        bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
        hotbox_runtime.snapshot = original
    data = {k: {'milliseconds': v, 'median': median(v)} for k, v in timings.items()}
    (ART / 'event-to-first-draw.json').write_text(json.dumps(data, indent=2), 'utf8')
    print('AXISMELD_SHIFT_MENU_PASS', len(timings), flush=True)


steps = suite()


def timer():
    try:
        next(steps)
        return .009
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(timer, first_interval=1)
