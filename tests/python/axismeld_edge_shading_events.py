# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated GUI only. --enable-event-simulate, AXISMELD_TEST_ROOT and AXISMELD_TEST_ARTIFACTS."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False


def wait(count):
    for _ in range(count):
        yield


def suite():
    ctx = bpy.context
    win = ctx.window
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(10)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(16)
    area, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    from axismeld import modeling_adapter, panel_icon_bar as bar
    from math import pi
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_edge_shading import setup, geometry
    sys.path.pop(0)
    header = next(r for r in area.regions if r.type == 'HEADER')
    win.workspace[bar.COLLAPSED] = (1 << len(bar.GROUPS)) - 1
    before = bar.capture(win.workspace)

    def shot(label):
        area.tag_redraw()
        yield from wait(12)
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(ART / (label + '.png'))) == {'FINISHED'}
        print('EDGE', label, flush=True)

    with override():
        for other in ctx.visible_objects:
            other.hide_set(True)
        view = ctx.space_data
        view.overlay.show_overlays = False
        view.show_gizmo = False
        view.shading.type = 'SOLID'
        view.shading.light = 'STUDIO'
        view.shading.show_cavity = view.shading.show_shadows = False
        ctx.region_data.view_perspective = 'ORTHO'
        ctx.region_data.view_rotation = Quaternion((1, 0, 0), pi / 2)
        ctx.region_data.view_location = (0, 0, 0)
        ctx.region_data.view_distance = 5
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    yield from shot('object-box')
    with override():
        obj = setup()
        original = geometry(obj.data)
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        assert bpy.ops.ed.undo_push(message='Flat cylinder') == {'FINISHED'}
    yield from shot('flat')
    with override():
        points = [location_3d_to_region_2d(region, ctx.region_data, Vector((x, -1, 0)))
                  for x in (-1, 0, 1)]
        (ART / 'cylinder.json').write_text(json.dumps([(region.x + p.x, region.y + p.y) for p in points]))
    for soft in (True, False):
        with override():
            key = 'normals.soften_edges' if soft else 'normals.harden_edges'
            assert modeling_adapter.run(ctx, key) == {'FINISHED'}
            assert geometry(ctx.edit_object.data) == original
        yield from shot('smooth' if soft else 'hard')
    with override():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from shot('undo')
    with override():
        bm = bmesh.from_edit_mesh(ctx.edit_object.data)
        assert all(e.smooth for e in bm.edges if e.select)
        assert geometry(ctx.edit_object.data) == original
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from shot('redo')
    with override():
        bm = bmesh.from_edit_mesh(ctx.edit_object.data)
        assert all(not e.smooth for e in bm.edges if e.select)
        assert geometry(ctx.edit_object.data) == original
    for name in ('select_lasso', 'select_circle', 'select_box'):
        with override():
            assert bpy.ops.wm.tool_set_by_id(name='builtin.' + name) == {'FINISHED'}
        yield from shot(name)
    print('HEADER', header.x, header.y, header.height, ctx.preferences.system.ui_scale, flush=True)
    tool = win.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    props = tool.operator_properties('view3d.select_box')
    for i, expected in ((1, 'ADD'), (2, 'SUB'), (3, 'XOR'), (4, 'AND'), (0, 'SET')):
        for kind, action in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
            win.event_simulate(type=kind, value=action, x=header.x + 17 + i * 19, y=header.y + header.height // 2)
            yield from wait(4)
        assert props.mode == expected, (i, props.mode, expected)
    assert before == bar.capture(win.workspace)
    print('AXISMELD_EDGE_SHADING_EVENTS_PASS', flush=True)


steps = suite()


def timer():
    try:
        next(steps)
        return .01
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(timer, first_interval=1)
