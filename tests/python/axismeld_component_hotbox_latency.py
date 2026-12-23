# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated GUI probe for #59. Draw callbacks measure a proxy, not screen presentation."""
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
import traceback

import bpy
import numpy as np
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
    from axismeld_hotbox_image_fixture import observed_radial_rectangles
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
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_mode(type='EDGE') == {'FINISHED'}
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
        if start is not None and bpy.context.area == area and bpy.context.region == region and HOTBOX in owners():
            draws.append(round((perf_counter() - start) * 1000, 3))

    def event(value, x=0, y=0):
        win.event_simulate(type='MOUSEMOVE' if value == 'NOTHING' else 'RIGHTMOUSE', value=value,
                           x=cx + round(x * scale), y=cy + round(y * scale))

    def measure(case, value, x=0, y=0, after=0):
        nonlocal start
        draws.clear()
        start = perf_counter()
        event(value, x, y)
        while not draws or draws[-1] < after:
            assert perf_counter() - start < 4, (case, draws, owners())
            yield
        start = None
        assert owners() == [HOTBOX], (case, owners())
        timings.setdefault(case, []).append(next(t for t in draws if t >= after))

    delay = int(os.environ.get('AXISMELD_DWELL_MS', '80' if modern else '140'))
    hotbox_runtime.snapshot = observe
    handle = bpy.types.SpaceView3D.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')
    try:
        for i in range(6):
            event('NOTHING')
            yield from wait()
            assert not owners(), owners()
            yield from measure('first' if not i else 'repeat', 'PRESS')
            if i == 5:
                # Older builds can raise the entire ring to fit one long column.
                # Locate it independently, outside the timing and with no motion.
                yield from wait()
                path = ART / 'component-latency-root.png'
                with bpy.context.temp_override(window=win, area=area, region=region):
                    bpy.ops.screen.screenshot(filepath=str(path))
                image = bpy.data.images.load(str(path), check_existing=False)
                try:
                    w, h = image.size
                    pixels = np.asarray(image.pixels[:], dtype=np.float32).reshape(h, w, 4)
                    ring = observed_radial_rectangles(pixels, scale, ('N','NE','E','SE','S','SW','W'))
                    dx, dy = (ring['center'][0] - cx) / scale, (ring['center'][1] - cy) / scale
                    left, bottom, right, top = ring['rects']['E']
                    ex, ey = ((left + right) / 2 - cx) / scale, ((bottom + top) / 2 - cy) / scale
                finally:
                    bpy.data.images.remove(image)
                yield from wait()
                for _ in range(3):
                    for x, y in ((0, 56), (36, 36), (50, 50), (80, 80), (0, 56), (-90, 0)):
                        yield from measure('motion', 'NOTHING', x + dx, y + dy)
                # A redraw after the nominal dwell is a proxy. Independently check the
                # posted branch with a southward release and the UV island selection.
                yield from measure('post_dwell_draw', 'NOTHING', ex, ey, after=delay)
                yield from wait(20)
                yield from measure('child_motion', 'NOTHING', ex, ey - 56)
                event('RELEASE', ex, ey - 56)
            else:
                event('RELEASE')
            yield from wait(10)
            assert not owners(), owners()
        ts = bpy.context.tool_settings
        assert ts.use_uv_select_sync and ts.use_uv_select_island and tuple(ts.mesh_select_mode) == (False, False, True)
    finally:
        bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
        hotbox_runtime.snapshot = original
    report = {'build': bpy.app.build_hash.decode(), 'ui_scale': scale, 'region': [region.width, region.height],
              'snapshot': snapshots, 'nominal_dwell_ms': delay, 'uv_shell': True, 'offset': [dx, dy],
              'enqueue_to_draw_ms': {k: {'samples': v, 'median': median(v), 'max': max(v)}
                                     for k, v in timings.items()}}
    (ART / 'component-latency.json').write_text(json.dumps(report, indent=2), 'utf8')
    print('AXISMELD_COMPONENT_LATENCY_PASS', json.dumps(report), flush=True)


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
