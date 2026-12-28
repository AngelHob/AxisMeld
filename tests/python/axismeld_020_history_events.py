# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop, offline factory UI with --enable-event-simulate."""

import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from axismeld import construction_history as ui, construction_history_mesh as mesh, parameter_draw


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False


def wait(n=6):
    for _ in range(n):
        yield


def suite():
    win, = C.window_manager.windows
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2
    calls = []
    draws = []
    original = ui._draw_preview
    line = parameter_draw._line

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def key(name):
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=name, value=value, x=x, y=y)
        yield from wait()

    def observe(op):
        def record(points, color, width, primitive):
            line(points, color, width, primitive)
            calls.append(len(points))

        parameter_draw._line = record
        try:
            original(op)
            draws.append(op._summary)
        finally:
            parameter_draw._line = line

    def open_dialog():
        calls.clear()
        draws.clear()
        with view():
            assert bpy.ops.mesh.axismeld_history_extrude('INVOKE_DEFAULT', True, height=.5) == {'RUNNING_MODAL'}
        area.tag_redraw()
        yield from wait(10)
        assert calls[:2] == [8, 8] and draws and '8 → 12' in draws[-1][1], (calls, draws)

    def check_removed():
        draws.clear()
        area.tag_redraw()
        yield from wait()
        assert not draws, 'Preview handler still attached'

    with view():
        bpy.ops.mesh.primitive_cube_add()
        obj = C.object
        obj.data.uv_layers.new(name='Lightmap')
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.active = next(f for f in bm.faces if f.normal.z > .99)
        bm.faces.active.select_set(True)
        bmesh.update_edit_mesh(obj.data)
        assert bpy.ops.ed.undo_push(message='Before History Preview') == {'FINISHED'}
        baseline = mesh.origin(C)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from wait()
    ui._draw_preview = observe
    try:
        yield from open_dialog()
        summary = draws[-1]
        yield from key('ESC')
        yield from check_removed()
        with view():
            assert mesh.origin(C) == baseline

        yield from open_dialog()
        with view():
            obj.location.x += 1.
            C.view_layer.update()
            moved = mesh.origin(C)
            assert moved.world != baseline.world
        draws.clear()
        calls.clear()
        area.tag_redraw()
        yield from wait()
        assert draws and not calls, 'Old world-space preview still drawn'
        yield from key('RET')
        yield from check_removed()
        with view():
            assert mesh.origin(C) == moved

        yield from open_dialog()
        yield from key('RET')
        yield from check_removed()
        with view():
            bm = bmesh.from_edit_mesh(C.edit_object.data)
            assert len(bm.verts) == 12 and len(bm.faces) == 10
            assert max(v.co.z for v in bm.verts) == 1.5
            assert len(bm.loops.layers.uv) == 2
    finally:
        ui._draw_preview = original
    (ART / 'history020.json').write_text(json.dumps(dict(
        summary=summary, cancelled=True, transform_rejected=True, confirmed=True, handler_removed=True),
        ensure_ascii=False), encoding='utf8')
    print('AXISMELD_020_HISTORY_EVENTS_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
