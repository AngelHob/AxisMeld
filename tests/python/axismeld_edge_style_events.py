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

from axismeld import polygon_display as guides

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

    def capture(label):
        yield from wait(14)
        with override():
            coords = {}
            for name, y in [('hard', 1), ('soft', 0), ('selected', -1)]:
                pts = [location_3d_to_region_2d(region, ctx.region_data, Vector((x, y, 0))) for x in (-1.8, 1.8)]
                coords[name] = [(region.x + p.x, region.y + p.y) for p in pts]
            samples[label] = coords
            assert bpy.ops.screen.screenshot(filepath=str(ART / (label + '.png'))) == {'FINISHED'}
        yield from wait(5)

    def toggle():
        assert bpy.ops.view3d.axismeld_polygon_guides(command='display.soft_hard_edges') == {'FINISHED'}

    samples = {}
    with override():
        view = ctx.space_data
        assert hasattr(view, 'axismeld_edge_style')
        for ob in ctx.visible_objects:
            ob.hide_set(True)
        mesh = bpy.data.meshes.new('Wire sample')
        mesh.from_pydata([(x, y, 0) for y in (-2, -1, 0, 1, 2) for x in (-2, 2)],
                         [], [(i, i + 1, i + 3, i + 2) for i in range(0, 8, 2)])
        mesh.update()
        obj = bpy.data.objects.new('Wire sample', mesh)
        ctx.collection.objects.link(obj)
        ctx.view_layer.objects.active = obj
        obj.select_set(True)
        sharp = next(e for e in mesh.edges if set(e.vertices) == {6, 7})
        sharp.use_edge_sharp = True
        view.overlay.show_overlays = True
        view.overlay.show_floor = view.overlay.show_axis_x = view.overlay.show_axis_y = False
        view.overlay.show_cursor = False
        view.overlay.show_edge_sharp = True
        view.overlay.show_wireframes = True
        view.shading.type = 'SOLID'
        view.shading.light = 'FLAT'
        ctx.region_data.view_perspective = 'ORTHO'
        ctx.region_data.view_rotation = Quaternion((1, 0, 0, 0))
        ctx.region_data.view_location = (0, 0, 0)
        ctx.region_data.view_distance = 7
    yield from capture('object-off')
    with override():
        toggle()
    yield from capture('object-on')
    with override():
        view.shading.type = 'WIREFRAME'
    yield from capture('object-wire-selected')
    with override():
        obj.select_set(False)
    yield from capture('object-wire')
    with override():
        view.shading.type = 'SOLID'
        obj.select_set(True)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='EDGE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(mesh)
        selected = next(e for e in bm.edges if {v.index for v in e.verts} == {2, 3})
        selected.select_set(True)
        bmesh.update_edit_mesh(mesh, destructive=False)
        before = [(e.smooth, e.select, e.hide) for e in bm.edges]
    yield from capture('edit-on')
    with override():
        ctx.region_data.view_distance = 9
    yield from capture('edit-zoom')
    with override():
        view.shading.type = 'WIREFRAME'
    yield from capture('edit-wire')
    with override():
        view.shading.type = 'SOLID'
        ctx.region_data.view_distance = 7
        assert guides.state(ctx, 'display.sharp_edges') == ('checkbox', True)
        assert bpy.ops.view3d.axismeld_polygon_guides(command='display.sharp_edges') == {'FINISHED'}
    yield from capture('edit-off')
    with override():
        assert before == [(e.smooth, e.select, e.hide) for e in bm.edges]
        assert view.overlay.show_edge_sharp and view.overlay.show_wireframes
        assert not guides.state(ctx, 'display.soft_hard_edges')[1]
        assert not guides.state(ctx, 'display.sharp_edges')[1]
        # Legacy saved menus use the overlay operator directly.
        assert bpy.ops.view3d.axismeld_m3_mesh_overlay(attribute='show_edge_sharp') == {'FINISHED'}
        assert guides.state(ctx, 'display.soft_hard_edges') == ('checkbox', True)
        toggle()
        assert view.overlay.show_edge_sharp
        ctx.workspace['axismeld_maya_layout'] = 0
        area.tag_redraw()
    yield from capture('edit-native')
    with override():
        assert not guides.in_maya(ctx)
        assert before == [(e.smooth, e.select, e.hide) for e in bm.edges]
    (ART / 'edge-samples.json').write_text(json.dumps(samples, indent=2), 'utf8')
    print('AXISMELD_EDGE_STYLE_PASS', flush=True)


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
