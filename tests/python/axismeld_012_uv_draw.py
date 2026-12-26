# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check #19 with actual GPU-backed image editor callbacks on an isolated desktop."""
import json
import os
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

import bpy
from axismeld.uv_editor import display, selection

ctx = bpy.context
out = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and not bpy.app.background
assert Path(bpy.app.tempdir).resolve().is_relative_to(out) and not bpy.data.filepath
ctx.preferences.view.show_splash = ctx.preferences.use_preferences_save = False


def run():
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from range(10)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from range(12)
    view = max((a for a in ctx.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width)
    window = ctx.window
    with ctx.temp_override(window=window, area=view, region=next(r for r in view.regions if r.type == 'WINDOW')):
        assert bpy.ops.mesh.primitive_grid_add(x_subdivisions=40, y_subdivisions=40, calc_uvs=True) == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_all(action='SELECT')
    view.ui_type = 'UV'
    yield
    region = next(r for r in view.regions if r.type == 'WINDOW')
    with ctx.temp_override(window=window, area=view, region=region):
        assert selection.select_mask(ctx, 'edge', 0) == {'FINISHED'}
    yield
    original = display._geometry
    borders = display._borders_current
    calls, scans, rows = [], [], []

    def observed(context, settings, *, checked=None):
        count = len(scans)
        paired = checked is not None and checked is settings.get('cache')
        result = original(context, settings, checked=checked)
        if not calls:
            print('UV_DRAW_CONTEXT', settings['cache'][0], flush=True)
        calls.append((paired, len(scans) - count, bool(settings['cache'][1])))
        return result

    def scan(*args):
        scans.append(None)
        return borders(*args)

    with patch.object(display, '_geometry', observed), patch.object(display, '_borders_current', scan):
        for enabled in (True, False, True):
            with ctx.temp_override(window=window, area=view, region=region):
                assert display.in_editor(ctx) and display.can_edit(ctx), (ctx.mode, view.ui_type)
                for key, expected in (('border', True), ('stats', enabled)):
                    if bool(display.state(ctx).get(key)) != expected:
                        display.toggle(ctx, key, 0)
            calls.clear()
            for _ in range(12):
                view.tag_redraw()
                yield
                if len(calls) >= (8 if enabled else 4):
                    break
            assert calls and all(probed for _, _, probed in calls), calls
            if enabled:
                assert len(calls) >= 6 and len(calls) % 2 == 0, calls
                assert all(not paired for paired, _, _ in calls[::2]), calls
                assert all(paired and count == 0 for paired, count, _ in calls[1::2]), calls
            else:
                assert len(calls) >= 3 and not any(paired for paired, _, _ in calls), calls
            assert any(count == 1 for _, count, _ in calls), calls
            rows.append({'stats': enabled, 'calls': list(calls)})
            print('UV_DRAW_SAMPLE', enabled, calls, flush=True)
    (out / 'frames.json').write_text(json.dumps(rows, indent=2), encoding='utf8')
    print('AXISMELD_UV_DRAW_012_PASS', len(scans), flush=True)


steps = run()


def tick():
    try:
        next(steps)
        return .055
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.8)
