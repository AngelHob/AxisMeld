# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated GUI only. --enable-event-simulate, AXISMELD_TEST_ROOT and AXISMELD_TEST_ARTIFACTS."""
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import traceback

import bpy

from axismeld import smooth_display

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
    point = dict(x=region.x + region.width // 2, y=region.y + region.height // 2)
    results = []
    gpu_pref = ctx.preferences.system.use_gpu_subdivision
    original = smooth_display._apply_batch
    active = None

    def now():
        return round((perf_counter() - start) * 1000, 3)

    def observed(*args):
        if active is not None:
            active['enter_apply_ms'] = now()
        result = original(*args)
        if active is not None and result == {'FINISHED'}:
            active['leave_apply_ms'] = now()
        return result

    def draw():
        if (active is not None and 'leave_apply_ms' in active and 'draw_ms' not in active and
                ctx.area == area and ctx.region == region):
            active['draw_ms'] = now()

    def key(case, name):
        nonlocal active, start
        yield from wait(10)
        active = dict(case=case, key=name, input_faces=len(obj.data.polygons))
        start = perf_counter()
        win.event_simulate(type=name, value='PRESS', **point)
        win.event_simulate(type=name, value='RELEASE', **point)
        for _ in range(150):
            yield
            if 'draw_ms' in active:
                break
        assert 'draw_ms' in active, (active, list(obj.modifiers))
        mod, = obj.modifiers
        assert mod.show_viewport == (name != 'ONE')
        assert name == 'ONE' or mod.show_on_cage == (name == 'THREE')
        active['levels'] = mod.levels
        active['gpu_preference'] = ctx.preferences.system.use_gpu_subdivision
        active['small_preview_hint'] = getattr(mod, 'axismeld_preview', False)
        assert active['gpu_preference'] == gpu_pref
        if os.environ.get('AXISMELD_CHECK_PREVIEW_LEVEL'):
            assert active['small_preview_hint']
        results.append(active)
        active = None
        (ART / 'preview-latency.json').write_text(json.dumps(results, indent=2), encoding='utf8')

    start = None
    handle = bpy.types.SpaceView3D.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')
    smooth_display._apply_batch = observed
    try:
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
        yield from wait(5)
        for case in ('first', 'fresh'):
            with ctx.temp_override(area=area, region=region, window=win):
                for previous in ctx.visible_objects:
                    previous.hide_set(True)
                bpy.ops.mesh.primitive_grid_add(x_subdivisions=40, y_subdivisions=40, size=4)
                obj = ctx.object
            yield from key(case, 'THREE')
            yield from key('hide', 'ONE')
            yield from key('repeat', 'THREE')
        if os.environ.get('AXISMELD_CHECK_PREVIEW_LEVEL'):
            obj.modifiers[0].levels = 3
            for name in ('ONE', 'TWO', 'THREE'):
                yield from key('manual', name)
                assert obj.modifiers[0].levels == 3
            for operation, expected_cage in ((bpy.ops.ed.undo, False), (bpy.ops.ed.redo, True)):
                with ctx.temp_override(area=area, region=region, window=win):
                    assert operation() == {'FINISHED'}
                yield from wait(10)
                with ctx.temp_override(area=area, region=region, window=win):
                    obj, mod = smooth_display._target(ctx)
                    assert mod.levels == 3 and mod.show_viewport and mod.show_on_cage == expected_cage
    finally:
        bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
        smooth_display._apply_batch = original
    print('AXISMELD_PREVIEW_PASS', results, flush=True)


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
