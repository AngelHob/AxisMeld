# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local consent and lifecycle on a private desktop. Do not modify the host clipboard."""
import os
from pathlib import Path
import sys
import traceback
import bpy
from axismeld import mcp_ui

C = bpy.context
OUT = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve(strict=True)
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_') and not bpy.data.filepath
assert OUT.is_relative_to(ROOT) and Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
OK = {'FINISHED'}


def wait(frames=7):
    for _ in range(frames):
        yield


def run():
    main = C.window
    prefs = C.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.show_tooltips = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    assert mcp_ui._current is None
    assert bpy.ops.screen.userpref_show('INVOKE_DEFAULT', section='SYSTEM') == OK
    yield from wait(15)
    win, = (w for w in C.window_manager.windows if w != main)
    area = next(a for a in win.screen.areas if a.type == 'PREFERENCES')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    assert prefs.active_section == 'SYSTEM'

    def event(key, state='PRESS'):
        win.event_simulate(type=key, value=state, x=region.x + region.width // 2, y=region.y + region.height // 2)

    def screenshot(label):
        with C.temp_override(window=win, area=area, region=region):
            assert bpy.ops.screen.screenshot(filepath=str(OUT / (label + '.png'))) == OK

    event('MOUSEMOVE', 'NOTHING')
    yield from wait()
    screenshot('preferences')
    for choice in ('ESC', 'RET'):
        with C.temp_override(window=win, area=area, region=region):
            assert bpy.ops.wm.axismeld_mcp_start('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
        yield from wait()
        assert mcp_ui._current is None
        if choice == 'ESC':
            screenshot('consent')
        event(choice)
        event(choice, 'RELEASE')
        yield from wait(10)
        if choice == 'ESC':
            assert mcp_ui._current is None
    host = mcp_ui._current
    assert host and host.access == 'READ' and host.window() == main
    path = host.bridge.ticket
    assert path.is_file()
    screenshot('active')
    assert mcp_ui._stop in bpy.app.handlers.load_pre
    mcp_ui._stop(None)
    assert not path.exists() and not bpy.app.timers.is_registered(mcp_ui._timer)
    assert mcp_ui._current is None
    print('AXISMELD_MCP_UI_PASS', flush=True)


steps = run()


def tick():
    try:
        next(steps)
        return .045
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        mcp_ui._stop()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.0)
