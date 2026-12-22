# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare the same geometry with and without viewport surface lines on a private desktop."""
import json
import os
from pathlib import Path
import runpy
import sys
import traceback

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

from axismeld import cad_hotbox, cad_runtime, surface_isoparms

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menu_palette_events import shot, wait

assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.online_access and __debug__
profile = runpy.run_path(str(Path(__file__).with_name('axismeld_nurbs_proto.py')))['_profile']


def suite():
    ctx = bpy.context
    win = ctx.window
    assert win.workspace.get('axismeld_maya_layout') and not bpy.data.filepath
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    view = area.spaces.active
    rv, overlay = view.region_3d, view.overlay
    assert overlay.show_surface_isoparms
    with ctx.temp_override(window=win, area=area, region=region):
        assert cad_runtime.ensure(), cad_runtime.error()
        for obj in ctx.scene.objects:
            obj.hide_set(True)
        view.show_gizmo = False
        view.show_region_ui = False
        view.shading.type = 'SOLID'
        overlay.show_overlays = True
        overlay.show_cursor = overlay.show_floor = overlay.show_ortho_grid = False
        overlay.show_axis_x = overlay.show_axis_y = False
        assert bpy.ops.surface.primitive_nurbs_surface_surface_add(location=(-3, 0, 0)) == {'FINISHED'}
        surface = ctx.active_object
        surface.scale = (0.75,) * 3
        ctx.view_layer.update()
        mesh = bpy.data.meshes.new_from_object(surface.evaluated_get(ctx.evaluated_depsgraph_get()))
        plain = bpy.data.objects.new('Plain Mesh', mesh)
        ctx.collection.objects.link(plain)
        plain.scale = surface.scale
        bpy.ops.object.select_all(action='DESELECT')
        guides = [profile(bpy, 'Profile', y) for y in (-1, 1)]
        for ob in guides:
            for pt in ob.data.splines[0].points:
                pt.co.x = 3.0 + (pt.co.x - 1.5) * .72
        ctx.view_layer.update()
        for ob in guides:
            ob.select_set(True)
        ctx.view_layer.objects.active = guides[0]
        assert bpy.ops.nproto.loft(inputs=json.dumps([[g.name, 'S0'] for g in guides])) == {'FINISHED'}
        body = ctx.active_object
        ctx.view_layer.update()
        assert cad_hotbox.valid_body(body)
        for ob in guides:
            ob.hide_set(True)
        bpy.ops.object.select_all(action='DESELECT')
        rv.view_rotation = (1, 0, 0, 0)
        rv.view_perspective = 'ORTHO'
        rv.view_location = (0, 0, 0)
        rv.view_distance = 8.0
        view.lens = 50.0
        area.tag_redraw()
    yield from wait(18)
    print('SURFACE_CANDIDATES', [(uid, bool(rec[2])) for uid, rec in surface_isoparms._bodies.items()], flush=True)

    def inspect(label):
        overlay.show_surface_isoparms = True
        yield from wait(9)
        on = shot(win, label + '-on')
        overlay.show_surface_isoparms = False
        yield from wait(9)
        off = shot(win, label + '-off')
        delta = abs(on - off) > .04

        def point(x, y):
            xy = location_3d_to_region_2d(region, rv, Vector((x, y, 0)))
            return region.x + int(xy.x), region.y + int(xy.y)

        changes = []
        for x in (-3, 0, 3):
            left, bottom = point(x - 1.32, -1.32)
            right, top = point(x + 1.32, 1.32)
            assert region.x <= left < right <= region.x + region.width
            changes.append(int(delta[bottom:top, left:right].sum()))
        print('SURFACE_PIXEL_DELTA', label, changes, flush=True)
        return changes

    normal = yield from inspect('normal')
    surface.select_set(True)
    body.select_set(True)
    area.tag_redraw()
    selected = yield from inspect('selected')
    surface.hide_set(True)
    body.hide_set(True)
    hidden = yield from inspect('hidden')
    surface.hide_set(False)
    body.hide_set(False)
    overlay.show_overlays = False
    disabled = yield from inspect('disabled')
    overlay.show_overlays = True
    rv.view_perspective = 'PERSP'
    rv.view_distance = 9.0
    with ctx.temp_override(window=win, area=area, region=region):
        assert bpy.ops.mesh.primitive_cube_add(size=2.8, location=(-2.5, 0, 2.0)) == {'FINISHED'}
    yield from wait()
    covered = yield from inspect('covered')
    for native, converted, cad in (normal, selected):
        assert native > 100 and converted < 20 and cad > 100, (native, converted, cad)
    assert max(hidden + disabled) < 20
    assert max(covered[:2]) < 20 and covered[2] > 100
    assert cad_hotbox.valid_body(body) and plain.data == mesh and surface.type == 'SURFACE'
    print('AXISMELD_SURFACE_LINES_PASS', flush=True)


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
