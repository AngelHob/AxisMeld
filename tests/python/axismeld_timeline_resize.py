# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resize the actual full-width Maya timeline across its lower bound (GitHub #1)."""
import os
from pathlib import Path
import sys
import traceback

import bpy


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath


def settle(count=4):
    for _ in range(count):
        yield


def suite():
    ctx = bpy.context
    win = ctx.window
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    ctx.preferences.view.language = 'en_US'

    yield from settle()
    path = next(Path(d) / 'AxisMeld_Maya_2026.py' for d in bpy.utils.preset_paths('keyconfig')
                if (Path(d) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(path))
    yield from settle()
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from settle(12)
    timeline, = [a for a in win.screen.areas if a.ui_type == 'TIMELINE']
    original = (ctx.scene.frame_start, ctx.scene.frame_end, ctx.scene.frame_current)

    def drag(delta, *, cancel=False):
        x = timeline.x + timeline.width // 2
        y = timeline.y + timeline.height + 1
        start = timeline.height
        target = max(4, y + delta)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from settle(2)
        win.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
        yield from settle(2)
        modal = [op.bl_idname for op in win.modal_operators]
        assert 'SCREEN_OT_area_move' in modal, (modal, x, y, start)
        for at in ((target + y) // 2, target):
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=at)
            yield from settle(3)
        during = timeline.height
        if cancel:
            win.event_simulate(type='ESC', value='PRESS', x=x, y=target)
            win.event_simulate(type='ESC', value='RELEASE', x=x, y=target)
            yield from settle(2)
        win.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x, y=target)
        yield from settle(6)
        print('RESIZE', delta, start, during, timeline.height, win.screen.get('axismeld_timeline_fraction'),
              flush=True)
        assert not win.modal_operators
        if cancel:
            assert abs(timeline.height - start) <= 2
        assert original == (ctx.scene.frame_start, ctx.scene.frame_end, ctx.scene.frame_current)

    for cycle in range(2):
        yield from drag(-timeline.height)
        low = timeline.height
        ruler = next(r for r in timeline.regions if r.type == 'WINDOW')
        assert ruler.height >= 14 * ctx.preferences.system.ui_scale
        yield from drag(88)
        assert timeline.height >= low + 74, (cycle, low, timeline.height)
        yield from drag(-timeline.height, cancel=True)
    ctx.preferences.view.ui_scale = 2.0
    yield from settle(10)
    yield from drag(-timeline.height)
    low = timeline.height
    yield from drag(112)
    assert timeline.height >= low + 88
    ctx.preferences.view.ui_scale = 1.0
    yield from settle(10)
    assert timeline.height > 64
    print('AXISMELD_TIMELINE_RESIZE_PASS', win.width, win.height, flush=True)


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
