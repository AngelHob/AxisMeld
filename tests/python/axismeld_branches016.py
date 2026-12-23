# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated GUI probe for #75. Draw callbacks measure a proxy, not screen presentation."""
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
import traceback

import bpy
from axismeld import hotbox_runtime

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
bpy.context.preferences.use_preferences_save = False
bpy.context.preferences.view.show_splash = bpy.context.preferences.view.show_tooltips = False
HOTBOX = 'VIEW3D_OT_axismeld_hotbox'


def wait(count=5):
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
    sys.path.insert(0, str(Path(__file__).parent))
    theme = bpy.context.preferences.themes[0].user_interface
    for colors in (theme.wcol_menu, theme.wcol_menu_back, theme.wcol_menu_item):
        colors.inner = colors.inner_sel = (.8, .04, .65, 1)
    with bpy.context.temp_override(window=win, area=area, region=region):
        hotbox_runtime.reload_settings(bpy.context, session={'schema_version': 1, 'settings': {
            'transparency': 0, 'appearance': {'theme_background': True, 'brightness': 0}}})
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        if bpy.context.active_object is None:
            assert bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0)) == {'FINISHED'}
        assert bpy.context.active_object.type == 'MESH'
    yield from wait(10)
    cx, cy = region.x + region.width // 2, region.y + region.height // 2
    scale = bpy.context.preferences.system.ui_scale
    timings, draws = {}, []
    start = None

    def context():
        return bpy.context.temp_override(window=win, area=area, region=region)

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    def draw():
        if start is not None and bpy.context.area == area and bpy.context.region == region:
            draws.append((perf_counter() - start)*1000)

    def event(key, value='PRESS', dx=0, **kwargs):
        win.event_simulate(type=key, value=value, x=cx + round(dx*scale), y=cy, **kwargs)

    def measure(stage, key, owner, first, **kwargs):
        nonlocal start
        draws.clear()
        start = perf_counter()
        event(key, **kwargs)
        while not draws:
            assert perf_counter()-start < 5, (stage, owners())
            yield
        start = None
        timings.setdefault(stage, []).append(draws[0])
        yield from wait(6)
        assert owners() == [owner], (stage, owners())
        if first:
            with context():
                assert bpy.ops.screen.screenshot(filepath=str(ART / (stage+'.png'))) == {'FINISHED'}

    def save():
        report = {k: dict(ms=v, first=v[0], median_repeat=median(v[1:]), max_repeat=max(v[1:]))
                  for k, v in timings.items()}
        (ART/'branches016.json').write_text(json.dumps(report, indent=2), 'utf8')
        print(report, flush=True)

    handle = bpy.types.SpaceView3D.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')
    try:
        for mode, pivot in (('OBJECT', 'VIEW3D_OT_axismeld_pivot'),
                            ('EDIT', 'VIEW3D_OT_axismeld_component_pivot')):
            with context():
                assert bpy.ops.object.mode_set(mode=mode) == {'FINISHED'}
                assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == {'FINISHED'}
            yield from wait(10)
            for i in range(6):
                event('MOUSEMOVE', 'NOTHING')
                yield from wait()
                yield from measure(mode+'-D', 'D', pivot, not i)
                yield from measure(mode+'-D-menu', 'RIGHTMOUSE', pivot, not i, key_modifier='D')
                event('RIGHTMOUSE', 'RELEASE', key_modifier='D')
                yield from wait()
                event('D', 'RELEASE')
                yield from wait()
                assert not owners(), owners()
            save()

        with context():
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
            for obj in bpy.context.scene.objects:
                obj.hide_set(True)
            bpy.context.region_data.view_distance = 14
        cy += round(100*scale)
        for kind, expected in [('curve', 'EDIT_CURVE'), ('surface', 'EDIT_SURFACE')]:
            with context():
                if kind == 'curve':
                    bpy.ops.curve.primitive_nurbs_curve_add()
                else:
                    bpy.ops.surface.primitive_nurbs_surface_surface_add()
            yield from wait(10)
            for i in range(6):
                event('MOUSEMOVE', 'NOTHING')
                yield from wait()
                yield from measure(kind, 'RIGHTMOUSE', HOTBOX, not i)
                dx = -104 if i == 5 else 0
                event('MOUSEMOVE', 'NOTHING', dx)
                yield from wait()
                event('RIGHTMOUSE', 'RELEASE', dx)
                yield from wait(20)
                with context():
                    assert not owners(), owners()
                    assert bpy.context.mode == (expected if dx else 'OBJECT'), (kind, bpy.context.mode)
            save()
            with context():
                bpy.ops.object.mode_set(mode='OBJECT')
                bpy.context.active_object.hide_set(True)
    finally:
        bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
    print('AXISMELD_BRANCHES016_PASS', flush=True)


steps = suite()


def timer():
    try:
        next(steps)
        return .005
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(timer, first_interval=1)
