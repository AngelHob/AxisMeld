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
    original = hotbox_runtime.snapshot
    snapshots, draws, timings = [], [], {}
    start = None

    def observe(*args, **kwargs):
        before = perf_counter()
        result = original(*args, **kwargs)
        if start is not None:
            snapshots.append({'ms': round((perf_counter() - before) * 1000, 3), 'chars': len(result)})
        return result

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    def draw():
        if start is not None and bpy.context.area == area and bpy.context.region == region:
            draws.append(round((perf_counter() - start) * 1000, 3))

    def send(key, value='PRESS', x=0, y=0):
        win.event_simulate(type=key, value=value, x=cx + round(x*scale), y=cy + round(y*scale))

    def measure(stage, kind, value, x, y, after=0):
        nonlocal start
        draws.clear()
        start = perf_counter()
        send(kind, value, x, y)
        while not draws or draws[-1] < after:
            assert perf_counter() - start < 3, (stage, draws, owners())
            yield
        start = None
        timings.setdefault(stage, []).append(next(v for v in draws if v >= after))

    def capture(key, name):
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.screen.screenshot(filepath=str(ART / f'{key}-{name}.png'))

    hotbox_runtime.snapshot = observe
    handle = bpy.types.SpaceView3D.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')
    delay = int(os.environ.get('AXISMELD_DWELL_MS', '80' if modern else '140'))
    try:
        for key in 'QWER':
            for i in range(4):
                send('MOUSEMOVE', 'NOTHING')
                yield from wait(5)
                send(key)
                yield from wait(7)
                before = bpy.context.tool_settings.use_proportional_edit_objects
                yield from measure(key + '.open', 'LEFTMOUSE', 'PRESS', 0, 0)
                yield from wait(4)
                assert HOTBOX in owners(), owners()
                if not i:
                    capture(key, 'root')
                for layer, y in (('select', -50), ('soft', -100)):
                    yield from measure(key + '.' + layer, 'MOUSEMOVE', 'NOTHING', 0, y, delay)
                    yield from wait(8)
                    if not i:
                        capture(key, layer)
                yield from measure(key + '.highlight', 'MOUSEMOVE', 'NOTHING', 0, -150)
                if not i:
                    yield from wait(4)
                    capture(key, 'leaf')
                yield from measure(key + '.release', 'LEFTMOUSE', 'RELEASE', 0, -150)
                yield from wait(6)
                assert before != bpy.context.tool_settings.use_proportional_edit_objects, (key, i, owners())
                send(key, 'RELEASE')
                yield from wait(7)
                assert not owners(), owners()
    finally:
        bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
        hotbox_runtime.snapshot = original
    report = {'dwell_ms': delay, 'snapshots': snapshots,
              'enqueue_to_draw_ms': {k: {'samples': v, 'first': v[0], 'median_repeat': median(v[1:]),
                                         'max_repeat': max(v[1:])} for k, v in timings.items()}}
    (ART / 'turns016.json').write_text(json.dumps(report, indent=2), 'utf8')
    print('AXISMELD_TURNS016_PASS', json.dumps(report), flush=True)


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
