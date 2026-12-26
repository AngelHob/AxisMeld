# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Private GUI. Drag across separate support meshes with a hidden thin shell."""

import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

from axismeld import quad_guard, quad_tweak

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True
OK = {'FINISHED'}


def wait(count=8):
    for _ in range(count):
        yield


def make(name, points, faces=()):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], list(faces))
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    C.scene.collection.objects.link(obj)
    return obj


def suite():
    win = next(w for w in C.window_manager.windows if not w.parent)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == OK
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def send(key, value, point):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1])

    def coords():
        return [tuple(v.co) for v in bmesh.from_edit_mesh(C.edit_object.data).verts]

    with view():
        for obj in list(C.scene.objects):
            obj.select_set(False)
            obj.hide_set(True)
        targets = []
        for name, left, right, z in [('Rear', -2., 2., -.002), ('Left', -2., 0., 0.), ('Right', 0., 2., 0.)]:
            targets.append(make(name, [(left, -1., z), (right, -1., z), (right, 1., z),
                                       (left, 1., z)], [(0, 1, 2, 3)]))
        low = make('Low', [(-.25, 0., 0.), (.25, 0., 0.), (.25, 0., -.002), (1., 0., 0.)])
        low.select_set(True)
        C.view_layer.objects.active = low
        C.view_layer.update()
        for target in targets:
            assert C.space_data.axismeld_quad_reference_add(target.session_uid, target.data.session_uid)
        assert C.space_data.axismeld_quad_reference_count() == 3
        assert bpy.ops.object.mode_set(mode='EDIT') == OK
        assert bpy.ops.wm.tool_set_by_id(name='builtin.axismeld_quad_draw') == OK
        rv = C.region_data
        rv.view_perspective = 'ORTHO'
        rv.view_location = (0., 0., 0.)
        rv.view_distance = 4.
        rv.view_rotation = (1., 0., 0., 0.)
        rv.update()
        ts = C.tool_settings
        ts.use_proportional_edit = True
        ts.use_proportional_connected = ts.use_proportional_projected = False
        ts.proportional_size = 1.
        ts.proportional_edit_falloff = 'LINEAR'
        C.space_data.axismeld_soft_curve_enabled = False
    yield from wait(15)
    with view():
        # A test-created mesh and a scripted mode switch have no input undo step.
        # Match the real editor's state immediately before the first drag.
        assert bpy.ops.ed.undo_push(message='Before Quad Draw soft tweak') == OK
        initial = coords()
        picker = quad_guard.picker_for(C, C.edit_object)
        assert picker.surface.has_live
        visible = [picker.visible(v) for v in picker.bm.verts]
        assert visible[:3] == [True, True, False], visible
        del picker

        def screen(co):
            x, y = location_3d_to_region_2d(region, C.region_data, Vector(co))
            return region.x + round(x), region.y + round(y)
        start, end = screen(initial[0]), screen((-.25, .35, 0.))

    previews = []
    native = quad_tweak.preview

    def trace(picker, plan):
        visual = native(picker, plan)
        if plan:
            previews.append((plan.moves, plan.weld_index, [tuple(v) for v in visual.get('active', ())]))
        return visual

    quad_tweak.preview = trace
    try:
        send('MOUSEMOVE', 'NOTHING', start)
        yield from wait()
        send('LEFTMOUSE', 'PRESS', start)
        yield from wait()
        assert any(op.bl_idname == 'MESH_OT_axismeld_quad_draw' for op in win.modal_operators)
        with view():
            C.tool_settings.proportional_size = .1
            C.tool_settings.proportional_edit_falloff = 'CONSTANT'
        send('MOUSEMOVE', 'NOTHING', end)
        yield from wait()
        with view():
            assert coords() == initial
            assert bpy.ops.screen.screenshot(filepath=str(ART / 'soft-preview.png')) == OK
        assert previews, 'No soft preview before release'
        preview = previews[-1]
        assert [i for i, _, _ in preview[0]] == [0, 1] and preview[1] is None, preview
        send('LEFTMOUSE', 'RELEASE', end)
        yield from wait(12)
        assert not win.modal_operators
        with view():
            final = coords()
            assert len(final) == 4 and final[2:] == initial[2:], final
            assert final[:2] == preview[2] and previews[-1] == preview, (preview, final)
            assert .3 < final[0][1] < .4 and abs(final[0][1]/2 - final[1][1]) < 1e-5
            assert max(abs(co[2]) for co in final[:2]) < 1e-6
            assert bpy.ops.screen.screenshot(filepath=str(ART / 'soft-release.png')) == OK
            assert bpy.ops.ed.undo() == OK
        yield from wait()
        with view():
            assert C.mode == 'EDIT_MESH' and C.edit_object and C.edit_object.name == 'Low', C.mode
            restored = coords()
            assert restored == initial
    finally:
        quad_tweak.preview = native
    report = dict(initial=initial, visible=visible, preview=preview, final=final, restored=restored)
    (ART / 'soft.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print('AXISMELD_014_SOFT_EVENTS_PASS', flush=True)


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


bpy.app.timers.register(tick, first_interval=1)
