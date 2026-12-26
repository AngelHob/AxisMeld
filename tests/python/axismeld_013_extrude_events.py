# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Smart Extrude in an isolated Maya-layout window, including one-step edit undo."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from axismeld.smart_extrude_geometry import _stamp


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


def suite():
    win, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2, region.y + region.height // 2

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def start():
        with view():
            assert bpy.ops.mesh.axismeld_smart_extrude('INVOKE_DEFAULT', True,
                                                       distance=.25) == {'RUNNING_MODAL'}
        yield from wait()

    def keys(*events):
        for key in events:
            for value in ('PRESS', 'RELEASE'):
                win.event_simulate(type=key, value=value, x=x, y=y)
            yield from wait(4)

    def mesh():
        return bmesh.from_edit_mesh(C.edit_object.data)

    def state():
        return (_stamp(mesh()), C.tool_settings.transform_pivot_point,
                *(len(getattr(bpy.data, k)) for k in ('meshes', 'objects', 'collections', 'scenes')))

    with view():
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = mesh()
        top = next(f for f in bm.faces if f.normal.z > .9)
        top.select_set(True)
        bm.faces.active = top
        bmesh.update_edit_mesh(C.edit_object.data)
        bpy.ops.view3d.view_selected()
        assert bpy.ops.ed.undo_push(message='Before Smart Extrude') == {'FINISHED'}
    yield from wait(12)
    before = state()
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from wait()
    yield from start()
    win.event_simulate(type='MIDDLEMOUSE', value='PRESS', x=x, y=y)
    x += 50
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from wait()
    win.event_simulate(type='MIDDLEMOUSE', value='RELEASE', x=x, y=y)
    yield from keys('S', 'PERIOD', 'EIGHT', 'T', 'ONE', 'ZERO')
    with view():
        assert bpy.ops.screen.screenshot(filepath=str(ART / 'extrude013.png')) == {'FINISHED'}
    assert state() == before
    yield from keys('ESC')
    assert not win.modal_operators and state() == before

    yield from start()
    yield from keys('ZERO', 'RET')
    assert win.modal_operators and state() == before
    yield from keys('PERIOD', 'FIVE', 'RET')
    after = state()
    assert not win.modal_operators and abs(mesh().calc_volume() - 10) < 1e-5 and after[1:] == before[1:]
    with view():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    assert state() == before, 'one-step undo'
    with view():
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from wait()
    assert state() == after, 'redo'
    yield from start()
    yield from keys('MINUS', 'PERIOD', 'FIVE', 'W')
    yield from wait()
    tool = win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname
    assert not win.modal_operators and tool == 'builtin.move', tool
    assert abs(mesh().calc_volume() - 8) < 1e-5
    (ART / 'extrude013.json').write_text(json.dumps(dict(cancel=True, invalid=True, undo=True,
                                                          redo=True, handoff=tool)), 'utf8')
    print('AXISMELD_013_EXTRUDE_EVENTS_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .02
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
