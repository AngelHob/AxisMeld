# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Lock only the marked workspace's area layout, with real boundary drags."""
import os
from pathlib import Path
import sys
import traceback

import bpy


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
BLEND = ROOT / 'layout-lock.blend'
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath and not BLEND.exists()
LOCK = 'axismeld_layout_locked'
MAYA = 'AxisMeld_Maya_2026'


def settle(count=5):
    for _ in range(count):
        yield


def preset(name):
    path = next(Path(p) / (name + '.py') for p in bpy.utils.preset_paths('keyconfig')
                if (Path(p) / (name + '.py')).exists())
    assert bpy.utils.keyconfig_set(str(path))
    yield from settle(10)
    assert bpy.context.window_manager.keyconfigs.active.name == name


def suite():
    prefs = bpy.context.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.show_tooltips = False
    win = bpy.context.window

    def geometry():
        return sorted((a.type, a.x, a.y, a.width, a.height) for a in win.screen.areas)

    def view():
        return next(a for a in win.screen.areas if a.type == 'VIEW_3D')

    def in_view():
        area = view()
        region = next(r for r in area.regions if r.type == 'WINDOW')
        return bpy.context.temp_override(window=win, area=area, region=region)

    def check_operators(locked):
        with in_view():
            screen = bpy.ops.screen
            checked = {name: getattr(screen, name).poll() for name in (
                'area_split', 'area_join', 'area_swap', 'area_close', 'edge_merge')}
            assert all(enabled != locked for enabled in checked.values()), (locked, checked)
            assert screen.screen_full_area.poll() and screen.area_dupli.poll()
            assert bpy.ops.wm.quit_blender.poll()

    def toggle(locked):
        with in_view():
            assert bpy.ops.workspace.axismeld_layout_lock.poll()
        # The lock is the last control on the top workspace row.
        inset = round(14 * prefs.system.ui_scale)
        for key, value in (('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')):
            win.event_simulate(type=key, value=value, x=win.width - inset, y=win.height - inset)
            yield from settle(2)
        yield from settle()
        value = win.workspace.get(LOCK, 0)
        assert type(value) is int and value == int(locked), value
        check_operators(locked)

    def corner(locked):
        area = view()
        x, y = area.x + 4, area.y + 4
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from settle()
        win.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
        yield from settle()
        for dx in (25, 70, 120, 160):
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x + dx, y=y + dx // 3)
            yield from settle(2)
        editing = {'SCREEN_OT_area_join', 'SCREEN_OT_area_split'}
        assert any(op.bl_idname in editing for op in win.modal_operators) != locked
        win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x + 160, y=y + 53)
        yield from settle()
        print('LAYOUT_CORNER', locked, geometry(), flush=True)
        assert len(win.screen.areas) == (3 if locked else 4)

    def drag(locked):
        outline = next(a for a in win.screen.areas if a.type == 'OUTLINER')
        x = (outline.x + outline.width + view().x) // 2
        y = outline.y + outline.height // 2
        before = geometry()
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from settle()
        assert bpy.ops.screen.area_move.poll() != locked, (locked, x, y, before)
        win.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
        yield from settle(3)
        for offset in (12, 32, 64):
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x + offset, y=y)
            yield from settle(2)
        win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x + 64, y=y)
        yield from settle()
        after = geometry()
        print('LAYOUT_DRAG', locked, before, after, flush=True)
        assert (before == after) == locked
        assert len(win.screen.areas) == 3 and len(bpy.context.window_manager.windows) == 1

    yield from preset(MAYA)
    native = win.workspace
    native[LOCK] = 1
    assert not native.get('axismeld_maya_layout')
    with in_view():
        assert bpy.ops.screen.area_split.poll()
    del native[LOCK]
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(14)
    maya = win.workspace
    assert maya != native and maya.get('axismeld_maya_layout') == 1
    check_operators(False)
    yield from toggle(True)
    initial = geometry()
    yield from drag(True)
    yield from corner(True)
    with in_view():
        obj = bpy.context.active_object
        x = obj.location.x
        assert bpy.ops.transform.translate(value=(1.0, 0.0, 0.0)) == {'FINISHED'}
        assert abs(obj.location.x - x - 1.0) < 1e-5
        assert bpy.ops.screen.screen_full_area() == {'FINISHED'}
    yield from settle(10)
    assert win.screen.show_fullscreen
    with in_view():
        assert bpy.ops.screen.screen_full_area() == {'FINISHED'}
    yield from settle(10)
    assert geometry() == initial and win.workspace == maya
    check_operators(True)
    win.workspace = native
    yield from settle(10)
    assert win.workspace == native and native.get(LOCK) is None
    with in_view():
        assert bpy.ops.screen.area_split.poll()
    win.workspace = maya
    yield from settle(10)
    check_operators(True)
    yield from preset('Blender')
    check_operators(False)
    assert maya[LOCK] == 1
    yield from preset(MAYA)
    check_operators(True)
    assert bpy.ops.wm.save_as_mainfile(filepath=str(BLEND)) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(BLEND), load_ui=True, use_scripts=False) == {'FINISHED'}
    yield from settle(12)
    win = bpy.context.window
    assert win.workspace.get(LOCK) == 1
    check_operators(True)
    yield from toggle(False)
    yield from drag(False)
    yield from corner(False)
    print('AXISMELD_LAYOUT_LOCK_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.7, persistent=True)
