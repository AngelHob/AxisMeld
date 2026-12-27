# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Drag the eight Smart Extrude controls in one isolated Maya viewport."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from mathutils import Vector

from axismeld import smart_extrude_gizmo as gizmo
from axismeld.smart_extrude_geometry import PARAMS, _stamp


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True


def wait(n=6):
    for _ in range(n):
        yield


def suite():
    win, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def start():
        with view():
            assert bpy.ops.mesh.axismeld_smart_extrude('INVOKE_DEFAULT', True,
                                                       distance=.25) == {'RUNNING_MODAL'}
        yield from wait()

    def keys(*events):
        for key in events:
            for value in ('PRESS', 'RELEASE'):
                win.event_simulate(type=key, value=value, x=x, y=y)
            yield from wait(4)

    def mesh():
        return bmesh.from_edit_mesh(C.edit_object.data)

    def state():
        return (_stamp(mesh()), C.tool_settings.transform_pivot_point,
                *(len(getattr(bpy.data, k)) for k in ('meshes', 'objects', 'collections', 'scenes')))

    with view():
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = mesh()
        top = next(f for f in bm.faces if f.normal.z > .9)
        top.select_set(True)
        bm.faces.active = top
        bmesh.update_edit_mesh(C.edit_object.data)
        rv = C.region_data
        rv.view_perspective = 'ORTHO'
        rv.view_distance = 6.
        rv.view_rotation = (1., 0., 0., 0.)
        rv.view_location = (0., 0., 1.)
        rv.update()
        assert bpy.ops.ed.undo_push(message='Before Smart Extrude') == {'FINISHED'}
    yield from wait(12)
    before = state()
    observed = {}
    native = gizmo.draw

    def trace(op):
        native(op)
        if C.region == region:
            frame = gizmo.project(C, op._session)
            observed.update(frame=frame, hover=op._hover, grab=op._grab.key if op._grab else None,
                            last=op._session.last, error=op._error)

    def mouse(point, button='MOUSEMOVE', value='NOTHING', **mods):
        nonlocal x, y
        x, y = region.x + round(point.x), region.y + round(point.y)
        win.event_simulate(type=button, value=value, x=x, y=y, **mods)
        yield from wait()

    def shot(name):
        with view():
            assert bpy.ops.screen.screenshot(filepath=str(ART / ('gizmo015-' + name + '.png'))) == {'FINISHED'}

    records = []

    def drag(key, delta, *, fine=False):
        frame = observed['frame']
        p = frame.knobs[key]
        old = observed['last']
        if key in gizmo.ANGLES:
            from math import cos, sin
            a = delta * frame.angle_sign[key]
            r = p - frame.center
            q = frame.center + Vector((r.x * cos(a) - r.y * sin(a), r.x * sin(a) + r.y * cos(a)))
        elif key == gizmo.PLANE:
            q = p + Vector((delta, delta))
        else:
            q = p + frame.directions[key] * delta
        yield from mouse(p)
        assert observed['hover'] == key, (key, observed)
        yield from mouse(p, 'LEFTMOUSE', 'PRESS')
        assert observed['grab'] == key and observed['last'] == old, (key, observed)
        yield from mouse(q, shift=fine)
        if key == 'distance':
            shot('drag')
        yield from mouse(q, 'LEFTMOUSE', 'RELEASE', shift=fine)
        assert win.modal_operators and observed['grab'] is None and not observed['error'], (key, observed)
        assert state() == before
        updated = observed['last']
        changed = {name for name, a, b in zip(PARAMS, old, updated) if a != b}
        assert changed == ({'offset_x', 'offset_y'} if key == gizmo.PLANE else {key}), (key, changed)
        if key != gizmo.PLANE:
            index = PARAMS.index(key)
            assert updated[index] > old[index], (key, updated, old)
        records.append((key, updated))
        print('GIZMO_DRAG', key, updated, flush=True)

    gizmo.draw = trace
    try:
        yield from mouse(Vector((region.width * .5, region.height * .5)))
        yield from start()
        assert observed.get('frame') and not observed['error'], observed
        shot('initial')
        yield from drag('distance', 15)
        yield from drag('offset_x', 8)
        yield from drag('offset_y', 7)
        yield from drag(gizmo.PLANE, 6)
        yield from drag('scale', 5)
        yield from drag('rotation', .085)
        yield from drag('tilt_x', .22, fine=True)
        yield from drag('tilt_y', .025)
        shot('combined')
        yield from keys('ESC')
        assert not win.modal_operators and state() == before
        yield from start()
        yield from drag('distance', 9)
        height = observed['last'][0]
        blank = observed['frame'].center + Vector((132., 0.)) * observed['frame'].scale
        yield from mouse(blank, 'LEFTMOUSE', 'PRESS')
        yield from mouse(blank, 'LEFTMOUSE', 'RELEASE')
        after = state()
        assert not win.modal_operators and abs(mesh().calc_volume() - 8 - 4 * height) < 1e-5
        assert after[1:] == before[1:]
        with view():
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait()
        assert state() == before
        with view():
            assert bpy.ops.ed.redo() == {'FINISHED'}
        yield from wait()
        assert state() == after
        yield from start()
        yield from mouse(observed['frame'].knobs['scale'], 'LEFTMOUSE', 'PRESS')
        yield from keys('ESC')
        yield from mouse(observed['frame'].knobs['scale'], 'LEFTMOUSE', 'RELEASE')
        assert not win.modal_operators and state() == after
    finally:
        gizmo.draw = native
    (ART / 'gizmo015.json').write_text(json.dumps(records, indent=2), 'utf8')
    print('AXISMELD_015_GIZMO_EVENTS_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .02
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
