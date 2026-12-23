# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private factory window with --enable-event-simulate and --offline-mode.

Use the same isolated runner as axismeld_editor_containers.py. Never invoke
the pivot directly. The Mesh keymap must dispatch each physical press.
"""

import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
PIVOT = 'VIEW3D_OT_axismeld_component_pivot'
PRESET = 'AxisMeld_Maya_2026'


def wait(n=6):
    for _ in range(n):
        yield


def suite():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(PRESET, 'keyconfig'))
    yield from wait(12)
    assert C.window_manager.keyconfigs.active.name == PRESET
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    assert win.workspace.get('axismeld_maya_layout')
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.axismeld_active_view_region)
    region = area.axismeld_active_view_region
    x, y = region.x + region.width // 2, region.y + region.height // 2

    def override():
        return C.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', dx=0, dy=0):
        win.event_simulate(type=key, value=value, x=x + dx, y=y + dy)
        yield from wait()

    with override():
        if C.active_object is None:
            assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        ob = C.active_object
        assert ob.type == 'MESH' and C.mode == 'OBJECT' and C.selected_objects == [ob]
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    yield from wait(12)
    yield from event('MOUSEMOVE', 'NOTHING')

    def tool():
        return win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname

    def state():
        bm = bmesh.from_edit_mesh(ob.data)
        bm.verts.index_update()
        return (ob.session_uid, ob.data.session_uid, ob.matrix_world.copy(), win.scene.cursor.matrix.copy(),
                tuple((tuple(v.co), v.select) for v in bm.verts),
                tuple((tuple(v.index for v in e.verts), e.select) for e in bm.edges),
                tuple((tuple(v.index for v in f.verts), f.select) for f in bm.faces))

    def check(stage, expected, active=False, *, annotate=False):
        with override():
            operators = [op.bl_idname for op in win.modal_operators]
            saved = bpy.ops.view3d.axismeld_reset_component_pivot.poll()
            print('PIVOT', stage, operators, tool(), 'stored', saved, flush=True)
            assert C.mode == 'EDIT_MESH' and C.edit_object == ob and state() == expected, stage
            assert operators == ([PIVOT] if active else []), stage
            assert not saved, stage
            assert tool() == ('builtin.annotate' if annotate else initial), stage

    initial = tool()
    assert not initial.startswith('builtin.annotate')
    original = state()
    assert original[4] and all(selected for _, selected in original[4])
    check('ready', original)
    yield from event('INSERT')
    yield from event('INSERT', 'RELEASE')
    check('insert-held', original, True)
    yield from event('INSERT')
    yield from event('INSERT', 'RELEASE')
    check('insert-off', original)

    yield from event('D')
    check('d-down', original, True)
    yield from wait(12)
    yield from event('D', 'RELEASE')
    check('d-up', original)

    win.event_simulate(type='D', value='PRESS', x=x, y=y)
    win.event_simulate(type='D', value='RELEASE', x=x, y=y)
    yield from wait()
    check('tap-on', original, True)
    yield from event('INSERT')
    yield from event('INSERT', 'RELEASE')
    check('tap-off', original)

    yield from event('D')
    yield from event('LEFTMOUSE')
    yield from event('MOUSEMOVE', 'NOTHING', 61, 37)
    check('drag-preview', original, True)
    yield from event('ESC', dx=61, dy=37)
    yield from event('ESC', 'RELEASE', 61, 37)
    yield from event('LEFTMOUSE', 'RELEASE', 61, 37)
    yield from event('D', 'RELEASE', 61, 37)
    check('escape', original)

    yield from event('MOUSEMOVE', 'NOTHING')
    yield from event('D')
    check('before-focus-loss', original, True)
    yield from event('WINDOW_DEACTIVATE', 'NOTHING')
    check('focus-loss', original)
    yield from event('D', 'RELEASE')
    with override():
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    yield from wait()
    empty = state()
    assert not any(selected for _, selected in empty[4])
    yield from event('D')
    yield from event('D', 'RELEASE')
    check('empty-fallback', empty, annotate=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('AXISMELD_COMPONENT_PIVOT_EVENTS_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
