# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run only on a private factory scene via axismeld_hotbox_ui_runner --suite pick-timers."""
import os
from pathlib import Path
import sys
import traceback

import bpy
import bmesh
from axismeld import face_corners, parameter_pick

C = bpy.context
assert __debug__ and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve())
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def suite():
    win = C.window
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield .6
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    r = next(r for r in area.regions if r.type == 'WINDOW')
    xy = (r.width // 2, r.height // 2)

    def panel():
        return C.temp_override(window=win, area=area, region=r)

    def send(key, val='PRESS', point=xy):
        win.event_simulate(type=key, value=val, x=r.x + round(point[0]), y=r.y + round(point[1]))

    def tap(key, point=xy):
        send('MOUSEMOVE', 'NOTHING', point)
        send(key, point=point)
        send(key, 'RELEASE', point)
        yield .15

    with panel():
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()
        bpy.ops.mesh.primitive_plane_add()
        plane = C.active_object
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_all(action='DESELECT')
        C.space_data.overlay.show_overlays = True
        rv = C.region_data
        rv.view_distance, rv.view_location = 6, (0, 0, 0)
        rv.view_rotation, rv.view_perspective = (1, 0, 0, 0), 'ORTHO'
        area.tag_redraw()
    send('MOUSEMOVE', 'NOTHING')
    yield .55
    extra = C.window_manager.event_timer_add(.035, window=win)
    with panel():
        assert bpy.ops.mesh.axismeld_face_corners('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
    yield .48
    session = face_corners._session
    assert session and session.timer_elapsed > 0 and len(session.visible) == 4
    key, marker = next(iter(session.visible.items()))
    yield from tap('LEFTMOUSE', marker)
    assert session.selected == {key}
    yield from tap('ONE', marker)
    with panel():
        assert face_corners._session is None
        bm = bmesh.from_edit_mesh(plane.data)
        assert [v.index for v in bm.verts if v.select] == [key[1]]
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        plane.hide_set(True)
        print('PICK_OK face corner after idle', flush=True)
        assert bpy.ops.surface.primitive_nurbs_surface_surface_add() == {'FINISHED'}
        obj = C.active_object
        patch = obj.data.splines[0]
        patch.order_u = patch.order_v = 4
        patch.use_endpoint_u = patch.use_endpoint_v = True
        for i, point in enumerate(patch.points):
            point.co[:3] = (i % 4 - 1.5, i // 4 - 1.5, 0)
            point.weight = .8 if i in (5, 10) else 1.25
        C.view_layer.update()
        area.tag_redraw()
    send('MOUSEMOVE', 'NOTHING')
    yield .4
    with panel():
        shape = parameter_pick._geometry(obj)
        assert bpy.ops.view3d.axismeld_parameter_pick('INVOKE_DEFAULT', mode='SURFACE') == {'RUNNING_MODAL'}
    yield .83
    session = parameter_pick._live
    assert session and session.timer_elapsed > 0
    yield from tap('LEFTMOUSE')
    rows = session.rows()
    assert len(rows) == 1 and all(.48 < x < .52 for x in rows[0][1:]), rows
    yield from tap('RET')
    with panel():
        assert not parameter_pick._live and parameter_pick._geometry(obj) == shape
        assert parameter_pick._read(C, 'SURFACE', session.source) == rows
        patch.points[1].weight = .625
        assert not parameter_pick._read(C, 'SURFACE', session.source)
    C.window_manager.event_timer_remove(extra)
    print('PICK_OK parameter after idle, weight invalidation', flush=True)


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        print('AXISMELD_PICK_TIMERS_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        sys.stdout.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
