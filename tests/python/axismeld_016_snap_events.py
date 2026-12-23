# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private factory desktop, --offline-mode --enable-event-simulate, Maya layout."""
import os
from pathlib import Path
import sys
import traceback

import bpy
from bl_ui import space_axismeld_status_snap as snap
from axismeld import menubar_runtime

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)


def wait(frames=5):
    for _ in range(frames):
        yield


def suite():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(12)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width*a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    space = area.spaces.active
    settings = win.scene.tool_settings
    space.axismeld_snap_target = 'CURVE'
    x, y = region.x + region.width//2, region.y + region.height//2

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', **kw):
        win.event_simulate(type=key, value=value, x=x, y=y, **kw)

    def snapshot():
        return space.axismeld_snap_target, settings.use_snap, frozenset(settings.snap_elements), settings.snap_target

    baseline = snapshot()

    def verify(expected, shot=None):
        held = win.axismeld_held_snap_target(area)
        assert held == expected, (held, expected)
        assert snapshot() == baseline
        with view():
            source = menubar_runtime.resolve_source(C)
            assert snap.highlighted(C, source, snap.current(C, source)) == (
                expected if expected != 'OFF' else 'CURVE')
            if shot:
                image = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)) / (shot + '.png')
                assert bpy.ops.screen.screenshot(filepath=str(image)) == {'FINISHED'}
        for other in win.screen.areas:
            if other != area:
                assert win.axismeld_held_snap_target(other) == 'OFF'

    event('MOUSEMOVE', 'NOTHING')
    yield from wait()
    verify('OFF', 'pinned')
    for key, target in (('X', 'GRID'), ('C', 'CURVE'), ('V', 'VERTEX')):
        event(key)
        yield from wait()
        verify(target, 'held-' + key)
        event(key, 'RELEASE')
        yield from wait()
        verify('OFF')
    with view():
        bpy.ops.object.select_all(action='DESELECT')
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        assert bpy.ops.transform.translate('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
    yield from wait()
    for key, value, expected in (('V', 'PRESS', 'VERTEX'), ('X', 'PRESS', 'GRID'),
                                 ('C', 'PRESS', 'CURVE'), ('C', 'RELEASE', 'GRID'),
                                 ('X', 'RELEASE', 'VERTEX'), ('V', 'RELEASE', 'OFF')):
        event(key, value)
        x += 11
        event('MOUSEMOVE', 'NOTHING')
        yield from wait()
        verify(expected, 'move-' + key + '-' + value)
    event('X')
    yield from wait()
    verify('GRID')
    event('ESC')
    event('ESC', 'RELEASE')
    yield from wait()
    verify('OFF', 'cancelled')
    event('X', 'RELEASE')
    yield from wait()
    verify('OFF')
    # A modal remap must still take effect on press, without the X indicator.
    modal = C.window_manager.keyconfigs.active.keymaps['Transform Modal Map']
    axes = {k.propvalue: k for k in modal.keymap_items if k.propvalue in {'AXIS_X', 'AXIS_Y'}}
    original = axes['AXIS_X'].type, axes['AXIS_Y'].type
    try:
        axes['AXIS_X'].type, axes['AXIS_Y'].type = 'F18', 'X'
        yield from wait()
        with view():
            assert bpy.ops.transform.translate('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
        yield from wait()
        event('X')
        yield from wait()
        verify('OFF')
        event('X', 'RELEASE')
        event('ESC')
        event('ESC', 'RELEASE')
        yield from wait()
    finally:
        axes['AXIS_X'].type, axes['AXIS_Y'].type = original
    yield from wait()
    with view():
        cube = C.active_object
        origin = cube.location.copy()
        assert bpy.ops.transform.translate('INVOKE_DEFAULT') == {'RUNNING_MODAL'}

    def numeric_preview(stage):
        owners = [op.bl_idname for op in win.modal_operators]
        delta = cube.location - origin
        print('SNAP_NUMERIC', stage, owners, tuple(delta), win.axismeld_held_snap_target(area), flush=True)
        assert owners.count('TRANSFORM_OT_translate') == 1, (stage, owners)
        return delta

    # Direct INVOKE_DEFAULT has no launch-key release. Deliver real motion to
    # evaluate the pending transform redraw before the first numeric key.
    x += 17
    event('MOUSEMOVE', 'NOTHING')
    yield from wait()
    numeric_preview('motion')
    event('ONE', unicode='1')
    event('ONE', 'RELEASE')
    yield from wait()
    delta = numeric_preview('typed')
    assert abs(delta.x - 1) < 1e-4 and abs(delta.y) + abs(delta.z) < 1e-4, tuple(delta)
    event('X')
    yield from wait()
    numeric_preview('axis')
    verify('OFF')
    event('X', 'RELEASE')
    event('ESC')
    event('ESC', 'RELEASE')
    yield from wait()
    assert (cube.location - origin).length < 1e-5
    verify('OFF')
    for key, value, expected in (('V', 'PRESS', 'VERTEX'), ('J', 'PRESS', 'INCREMENT'),
                                 ('J', 'RELEASE', 'VERTEX'), ('WINDOW_DEACTIVATE', 'NOTHING', 'OFF'),
                                 ('V', 'RELEASE', 'OFF')):
        event(key, value)
        yield from wait()
        verify(expected)
    print('AXISMELD_016_SNAP_EVENTS_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1)
