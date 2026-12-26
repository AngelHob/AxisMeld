# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the installed Smart Bevel in an isolated graphical test desktop."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.edit.use_global_undo = True


def wait(n=5):
    for _ in range(n):
        yield


def snapshot():
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    return len(bm.faces), sorted((tuple(v.co), v.select) for v in bm.verts), [e.select for e in bm.edges]


def suite():
    win = C.window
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

    def send(key, value='PRESS', dx=0):
        win.event_simulate(type=key, value=value, x=x + dx, y=y)
        yield from wait()

    def press(key):
        yield from send(key)
        yield from send(key, 'RELEASE')

    def invoke():
        with view():
            assert bpy.ops.mesh.axismeld_smart_bevel('INVOKE_DEFAULT', width=.02) == {'RUNNING_MODAL'}

    def modal():
        return any(op.bl_idname == 'MESH_OT_axismeld_smart_bevel' for op in win.modal_operators)

    with view():
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_mode(type='EDGE') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
        assert bpy.ops.ed.undo_push(message='Smart Bevel fixture') == {'FINISHED'}
        before = snapshot()
    yield from send('MOUSEMOVE', 'NOTHING')
    invoke()
    yield from send('MIDDLEMOUSE')
    yield from send('MOUSEMOVE', 'NOTHING', 20)
    yield from send('MIDDLEMOUSE', 'RELEASE', 20)
    yield from send('MOUSEMOVE', 'NOTHING', -45)
    yield from send('WHEELUPMOUSE')
    assert modal() and snapshot() == before
    with view():
        assert bpy.ops.screen.screenshot(filepath=str(ART / 'bevel-preview.png')) == {'FINISHED'}
    yield from press('ESC')
    assert not modal() and snapshot() == before

    invoke()
    yield from press('TAB')  # No sharp edges. Never retain the old overlay as a commit target.
    yield from press('RET')
    assert not modal() and snapshot() == before
    invoke()
    yield from press('TAB')
    yield from press('TAB')
    yield from send('MIDDLEMOUSE')
    yield from send('MOUSEMOVE', 'NOTHING', 20)
    yield from send('MIDDLEMOUSE', 'RELEASE', 20)
    yield from send('MOUSEMOVE', 'NOTHING', -45)
    yield from press('RET')
    after = snapshot()
    assert not modal() and after[0] == 54
    assert any(abs(abs(p[0]) - .89) < 1e-5 for p, _ in after[1])
    with view():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(8)
    assert snapshot() == before
    with view():
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from wait(8)
    assert snapshot() == after
    with view():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(8)
    assert snapshot() == before
    invoke()
    yield from press('W')
    yield from wait(8)
    assert not modal() and snapshot()[0] == 54
    tool = win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname
    assert tool == 'builtin.move', tool
    (ART / 'smart-bevel.json').write_text(json.dumps(dict(faces=after[0], width=.11, handoff=tool)), 'utf8')
    print('AXISMELD_013_BEVEL_EVENTS_PASS', flush=True)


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
