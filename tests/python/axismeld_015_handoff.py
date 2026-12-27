# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the new in-drag numeric display, precision switch and handoff in one window."""

import json
import os
from pathlib import Path
import sys
import time
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import region_2d_to_location_3d
from mathutils import Matrix, Vector

from axismeld import smart_extrude_geometry as geometry
from axismeld import smart_extrude_gizmo as gizmo
from axismeld import parameter_draw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_015_keys import ART, C, view, wait


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def check_rim():
    params = (0., 0., 0., 1., 0., 0., 0.)
    cases = 0
    for width, height, scale in ((960, 720, 1.), (900, 620, 2.), (160, 310, 1.)):
        for sx in (-1, 1):
            for sy in (-1, 1):
                matrix = Matrix.Identity(4)
                matrix[0][3], matrix[1][3] = sx * .98, sy * .98
                frame = gizmo.Frame(matrix, width, height, scale, params)
                assert (frame.center - frame.anchor).length > 40
                for key, point in frame.knobs.items():
                    assert min(point.x, width - point.x, point.y, height - point.y) >= 11 * frame.scale
                    assert frame.pick(point) == key
                # Projection scale must not change when the display center moves.
                dx = frame.basis['offset_x']
                assert abs(dx.x - width / 2) < .001 and dx.y == 0
                cases += 1
    matrix[0][3] = 3.
    try:
        gizmo.Frame(matrix, width, height, scale, params)
    except ValueError as exc:
        assert 'outside viewport' in str(exc)
    else:
        raise AssertionError('An entirely offscreen cap must not capture clicks')
    return cases


def suite():
    rim_cases = check_rim()
    win, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(9)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(20)

    with view():
        region = C.region
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = mesh()
        cap = next(f for f in bm.faces if f.normal.z > .99)
        cap.select_set(True)
        bm.faces.active = cap
        bmesh.update_edit_mesh(C.edit_object.data)
        old = geometry._stamp(bm)
        del cap, bm
        rv = C.region_data
        rv.view_perspective = 'ORTHO'
        rv.view_distance = 6.
        rv.view_rotation = (1., 0., 0., 0.)
        rv.view_location = (0., 0., 1.)
        rv.update()
        target = Vector((0., 0., 1.))
        desired = Vector((36., 28.))
        under_cursor = region_2d_to_location_3d(region, rv, desired, target)
        rv.view_location += target - under_cursor
        rv.update()
        assert bpy.ops.wm.tool_set_by_id(name="builtin.select_box") == {'FINISHED'}
        assert bpy.ops.ed.undo_push(message="Before handle handoff") == {'FINISHED'}
    yield from wait(9)
    observed, costs, labels = {}, [], []
    solve, draw, text = geometry._boolean, gizmo.draw, parameter_draw._text

    def measured(*args):
        start = time.perf_counter_ns()
        answer = solve(*args)
        costs.append(round((time.perf_counter_ns() - start) / 1e6, 3))
        return answer

    def trace_label(x, y, label, color):
        labels.append((label, x, y))
        return text(x, y, label, color)

    def trace(op):
        labels.clear()
        parameter_draw._text = trace_label
        try:
            draw(op)
        finally:
            parameter_draw._text = text
        if C.region == region:
            observed.update(frame=gizmo.project(C, op._session), distance=op.distance,
                            grab=op._grab.key if op._grab else None, caption=op._caption,
                            labels=tuple(labels), error=op._error)

    def event(point, key='MOUSEMOVE', value='NOTHING', **kw):
        win.event_simulate(type=key, value=value, x=region.x + round(point.x),
                           y=region.y + round(point.y), **kw)
        yield from wait(4)

    geometry._boolean = measured
    gizmo.draw = trace
    try:
        with view():
            assert bpy.ops.mesh.axismeld_smart_extrude('INVOKE_DEFAULT', True,
                                                       distance=.25) == {'RUNNING_MODAL'}
        yield from wait(9)
        frame = observed['frame']
        assert 'distance' in frame.fallback and len(costs) == 1
        assert (frame.anchor - desired).length < 1., tuple(frame.anchor)
        assert (frame.center - frame.anchor).length > 40, tuple(frame.center)
        p = frame.knobs['distance']
        direction = frame.directions['distance']
        yield from event(p)
        yield from event(p, 'LEFTMOUSE', 'PRESS')
        assert observed['grab'] == 'distance' and len(costs) == 1
        q, r = p + 16 * direction, p + 36 * direction
        yield from event(q)
        first = observed['distance']
        yield from event(r, shift=True)
        last = observed['distance']
        caption_y, = [y for label, x, y in observed['labels'] if label == observed['caption']]
        assert not observed['error'] and caption_y > frame.knobs['rotation'].y, observed
        assert len(costs) == 3 and geometry._stamp(mesh()) == old
        coarse = (first - .25) * frame.ppu
        fine = (last - first) * frame.ppu
        # Projected input is rounded once at each end of a segment.
        assert abs(coarse - 16) < 1.42 and abs(fine - 2) < .142, (coarse, fine)
        with view():
            assert bpy.ops.screen.screenshot(filepath=str(ART / 'depth015.png')) == {'FINISHED'}
        yield from event(r, 'W', 'PRESS')
        yield from event(r, 'W', 'RELEASE')
        yield from event(r, 'LEFTMOUSE', 'RELEASE')
        yield from event(p)
        tool = win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname
        assert not win.modal_operators and tool == 'builtin.move', tool
        assert abs(mesh().calc_volume() - (8 + 4 * last)) < 1e-5
        assert len(costs) == 3, costs
    finally:
        geometry._boolean = solve
        gizmo.draw = draw
        parameter_draw._text = text

    result = dict(tool=tool, depth=last, coarse=coarse, fine=fine, rim_cases=rim_cases,
                  anchor=tuple(frame.anchor), center=tuple(frame.center), caption_y=caption_y,
                  boolean_ms=costs, caption=observed['caption'])
    (ART / 'handoff015.json').write_text(json.dumps(result, indent=2), 'utf8')
    print('AXISMELD_015_HANDOFF_PASS', result, flush=True)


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


bpy.app.timers.register(tick, first_interval=1.)
