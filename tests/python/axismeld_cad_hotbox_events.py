# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Actual RMB on a clean shipped workspace with --enable-event-simulate."""
import json
import os
from pathlib import Path
import runpy
import sys
import traceback

import bmesh
import bpy

from axismeld import cad_hotbox, cad_runtime
from bl_ui import space_axismeld_cad as cad

root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
output = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert output.is_relative_to(root)
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = False
profile = runpy.run_path(str(Path(__file__).with_name('axismeld_nurbs_proto.py')))['_profile']


def suite():
    ctx = bpy.context
    win = ctx.window_manager.windows[0]
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    scale = ctx.preferences.system.ui_scale
    cx, cy = region.x + region.width // 2, region.y + region.height // 2 + round(100 * scale)

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def event(kind, value, delta=(0, 0)):
        win.event_simulate(type=kind, value=value, x=cx + round(delta[0] * scale), y=cy + round(delta[1] * scale))

    def modals():
        return [op.bl_idname for op in win.modal_operators]

    def gesture(name, direction, expected):
        event('MOUSEMOVE', 'NOTHING')
        yield .3
        event('RIGHTMOUSE', 'PRESS')
        yield .35
        with override():
            assert bpy.ops.screen.screenshot(filepath=str(output / (name + '.png'))) == {'FINISHED'}
        assert modals() == ['VIEW3D_OT_axismeld_hotbox'], (name, modals())
        event('MOUSEMOVE', 'NOTHING', direction)
        yield .2
        event('RIGHTMOUSE', 'RELEASE', direction)
        yield .35
        with override():
            print(name, ctx.mode, ctx.active_object.name, cad.active(ctx), modals(), flush=True)
            assert ctx.mode == expected and not modals(), (name, ctx.mode, modals())
            if direction != (0, 0):
                assert cad.active(ctx), name

    with override():
        assert not bpy.app.factory_startup and not cad.active(ctx)
        assert cad_runtime.ensure(), cad_runtime.error()
        bpy.ops.object.select_all(action='DESELECT')
        bpy.ops.curve.primitive_nurbs_curve_add()
        curve = ctx.active_object
        ctx.region_data.view_distance = 14
        for ob in ctx.scene.objects:
            if ob != curve:
                ob.hide_set(True)
    for kind, mode in [('curve', 'EDIT_CURVE'), ('surface', 'EDIT_SURFACE')]:
        if kind == 'surface':
            with override():
                curve.hide_set(True)
                bpy.ops.surface.primitive_nurbs_surface_surface_add()
                surface = ctx.active_object
        yield from gesture(kind, (-104, 0), mode)
        with override():
            assert bpy.ops.curve.select_all(action='DESELECT') == {'FINISHED'}
            obj = ctx.active_object
            p = obj.data.splines[0].points[0]
            p.select = True
            z = p.co.z
            assert bpy.ops.transform.translate(value=(0, 0, .25)) == {'FINISHED'}
        yield from gesture(kind + '-cvs', (65, 65), 'OBJECT')
        assert abs(obj.data.splines[0].points[0].co.z - z - .25) < 1e-4
    with override():
        surface.hide_set(True)
        bpy.ops.object.select_all(action='DESELECT')
        guides = [profile(bpy, 'Guide', y) for y in (0, 2)]
        ctx.view_layer.update()
        for guide in guides:
            guide.select_set(True)
        ctx.view_layer.objects.active = guides[0]
        assert bpy.ops.nproto.loft(inputs=json.dumps([[g.name, 'S0'] for g in guides])) == {'FINISHED'}
        body = ctx.active_object
        assert cad_hotbox.valid_body(body)
        assert bpy.ops.curve.axismeld_cad_mode(enable=False, source=cad._source(ctx)) == {'FINISHED'}
        plain = bpy.data.objects.new('Plain', body.data.copy())
        ctx.collection.objects.link(plain)
        ctx.view_layer.update()
        plain.select_set(True)
        ctx.view_layer.objects.active = plain
    yield from gesture('plain-active', (0, 0), 'OBJECT')
    with override():
        ctx.view_layer.objects.active = body
    yield from gesture('brep-active', (-104, 0), 'EDIT_MESH')
    with override():
        assert cad_hotbox.subject(ctx) == 'CAD_CAGE'
        bm = bmesh.from_edit_mesh(ctx.active_object.data)
        cv = next(iter(bm.verts))
        z = cv.co.z
        cv.select_set(True)
        bmesh.update_edit_mesh(ctx.active_object.data)
        assert bpy.ops.transform.translate(value=(0, 0, .25)) == {'FINISHED'}
    yield from gesture('cage', (65, 65), 'OBJECT')
    with override():
        assert ctx.active_object == body and cad_hotbox.valid_body(body)
        assert plain.select_get(), 'CV return must restore the other selected object'
        plain.hide_set(True)
    yield from gesture('brep', (-104, 0), 'EDIT_MESH')
    with override():
        assert abs(next(iter(bmesh.from_edit_mesh(ctx.active_object.data).verts)).co.z - z - .25) < 1e-4
    yield from gesture('cage-restored', (65, 65), 'OBJECT')
    with override():
        bpy.ops.object.select_all(action='DESELECT')
        plain.hide_set(False)
        plain.select_set(True)
        ctx.view_layer.objects.active = plain
        assert cad.active(ctx)
    yield from gesture('plain-in-cad', (0, 0), 'OBJECT')
    print('AXISMELD_CAD_HOTBOX_EVENTS_PASS', flush=True)


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.5)
