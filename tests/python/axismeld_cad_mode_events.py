# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated GUI only. --enable-event-simulate, AXISMELD_TEST_ROOT and AXISMELD_TEST_ARTIFACTS."""
import os
from pathlib import Path
import sys
import traceback

import bpy

from bl_ui import space_axismeld_cad as cad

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
    assert bpy.ops.axismeld.maya_layout() == {'FINISHED'}
    yield from wait(16)
    area, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    region = next(r for r in area.regions if r.type == 'WINDOW')
    point = dict(x=region.x + region.width // 2, y=region.y + region.height // 2)

    def override(target):
        target_region = next(r for r in target.regions if r.type == 'WINDOW')
        return ctx.temp_override(window=win, area=target, region=target_region)

    def show(name, filename):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
        yield from wait(6)
        with override(area):
            assert bpy.ops.wm.call_menu(name=name) in ({'INTERFACE'}, {'FINISHED'})
        yield from wait(14)
        assert bpy.ops.screen.screenshot(filepath=str(ART / filename)) == {'FINISHED'}
        win.event_simulate(type='ESC', value='PRESS', **point)
        win.event_simulate(type='ESC', value='RELEASE', **point)
        yield from wait(8)

    ok = {'FINISHED'}
    switch = bpy.ops.axismeld.cad_mode
    with override(area):
        addons = tuple(a.module for a in ctx.preferences.addons)
        ctx.view_layer.objects.active = None
        assert switch.poll() and not cad.active(ctx)
    yield from show('VIEW3D_MT_axismeld_modes', 'empty-modes.png')
    with override(area):
        assert switch(enable=True, source=cad._source(ctx)) == ok
        assert cad.active(ctx) and ctx.active_object is None
    yield from show('VIEW3D_MT_axismeld_cad', 'cad-tools.png')
    with override(area):
        assert bpy.ops.curve.primitive_nurbs_curve_add() == ok
        assert ctx.active_object.type == 'CURVE' and cad.active(ctx)
        assert bpy.ops.object.mode_set(mode='EDIT') == ok
        assert not cad.active(ctx)
        obj = ctx.edit_object
        spline = obj.data.splines[0]
        spline.points[0].co.x += .125
        before = [tuple(p.co) for p in spline.points]
        for _ in range(2):
            assert switch(enable=True, source=cad._source(ctx)) == ok
            assert switch(enable=False, source=cad._source(ctx)) == ok
            assert ctx.edit_object == obj and before == [tuple(p.co) for p in spline.points]
    yield from show('VIEW3D_MT_axismeld_modes', 'edit-modes.png')
    with override(area):
        assert switch(enable=True, source=cad._source(ctx)) == ok
    yield from show('VIEW3D_MT_axismeld_modes', 'cad-exit.png')
    with override(area):
        assert switch(enable=False, source=cad._source(ctx)) == ok
        assert bpy.ops.object.mode_set(mode='OBJECT') == ok
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == ok
    yield from wait(18)
    first, second = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    with override(first):
        source = cad._source(ctx)
        assert switch(enable=True, source=source) == ok
    with override(second):
        assert not cad.active(ctx) and switch(enable=True, source=source) == {'CANCELLED'}
    yield from wait(10)
    assert bpy.ops.screen.screenshot(filepath=str(ART / 'split.png')) == ok
    with override(first):
        assert cad.active(ctx) and switch(enable=False, source=source) == ok
        assert tuple(a.module for a in ctx.preferences.addons) == addons
        del ctx.workspace['axismeld_maya_layout']
        assert not switch.poll() and not cad.active(ctx)
    print('AXISMELD_CAD_MODE_EVENTS_PASS', flush=True)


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
