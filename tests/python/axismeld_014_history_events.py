# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated UI: history dialog cancellation, one-step undo and redo for every state."""

import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from axismeld import construction_history_data as data, construction_history_mesh as history


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True


def wait(n=6):
    for _ in range(n):
        yield


def state():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    name = data.header(bm)
    if name:
        data.load(C.edit_object.data, bm, name)
    return name, data.digest(history.snapshot(bm)), tuple(f.select for f in bm.faces)


def suite():
    win, = C.window_manager.windows
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def key(button):
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=button, value=value, x=x, y=y)
        yield from wait()

    with view():
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(C.edit_object.data)
        top = next(f for f in bm.faces if f.normal.z > .9)
        top.select_set(True)
        bm.faces.active = top
        bmesh.update_edit_mesh(C.edit_object.data)
        assert bpy.ops.ed.undo_push(message='Before Construction History') == {'FINISHED'}
    yield from wait()
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from wait()
    baseline = state()
    with view():
        assert bpy.ops.mesh.axismeld_history_extrude('INVOKE_DEFAULT', True) == {'RUNNING_MODAL'}
    yield from wait()
    assert state() == baseline
    yield from key('ESC')
    assert state() == baseline
    tested = []
    for action, options in [('enable', {}), ('extrude', dict(height=.45)),
                            ('bevel', dict(width=.04, segments=2)),
                            ('edit', dict(height=.8, segments=4)),
                            ('store', dict(save_in_file=True)), ('clear', {})]:
        before = state()
        with view():
            op = getattr(bpy.ops.mesh, 'axismeld_history_' + action)
            if action == 'extrude':
                assert op('INVOKE_DEFAULT', True, **options) == {'RUNNING_MODAL'}
            else:
                assert op('EXEC_DEFAULT', True, **options) == {'FINISHED'}, action
        yield from wait()
        if action == 'extrude':
            yield from key('RET')
        after = state()
        assert before != after, action
        with view():
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait()
        assert state() == before, ('undo', action)
        with view():
            assert bpy.ops.ed.redo() == {'FINISHED'}
        yield from wait()
        assert state() == after, ('redo', action)
        tested.append(action)
        print('HISTORY_UNDO_REDO', action, flush=True)
    assert not data.header(bmesh.from_edit_mesh(C.edit_object.data))
    (ART / 'history014.json').write_text(json.dumps(dict(cancel=True, undo_redo=tested)), 'utf8')
    print('AXISMELD_014_HISTORY_EVENTS_PASS', flush=True)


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
