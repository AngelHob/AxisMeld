# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Short Maya playback regression for the isolated, non-factory Windows runner."""
import os
from pathlib import Path
import sys
import traceback

import bpy


C = bpy.context
root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
calls = []


def start(*_):
    calls.append('start')


def stop(*_):
    calls.append('stop')


def suite():
    win = C.window
    assert win.workspace.get('axismeld_maya_layout')
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    frames = C.window_manager.keyconfigs.user.keymaps['Frames']
    item, = [k for k in frames.keymap_items if k.idname == 'screen.animation_play' and
             k.type == 'SPACE' and k.value == 'PRESS' and not (k.any or k.ctrl or k.alt or k.shift or k.oskey)]
    assert not item.active
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    timeline = next(a for a in win.screen.areas if a.type == 'DOPESHEET_EDITOR' and a.ui_type == 'TIMELINE')
    point = {}

    def panes():
        return [r for r in area.regions if r.type == 'WINDOW']

    def view():
        return C.temp_override(window=win, area=area, region=panes()[0])

    def locate(owner):
        region = next(r for r in owner.regions if r.type == 'WINDOW')
        assert region.width > 20 and region.height > 10
        point.update(x=region.x + region.width // 2, y=region.y + region.height // 2)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **point)
        yield from range(3)

    def key(kind, *, alt=False, text=None):
        win.event_simulate(type=kind, value='PRESS', alt=alt, **point,
                           **({'unicode': text} if text is not None else {}))
        win.event_simulate(type=kind, value='RELEASE', alt=alt, **point)
        yield from range(5)

    def hotbox():
        return any(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in win.modal_operators)

    def observe(owner, mode, *, quad=False):
        with view():
            assert C.mode == mode, (mode, C.mode)
        assert len(panes()) == 1 and not win.screen.is_animation_playing
        marker = len(calls)
        for playing in (False, True):
            count = len(calls)
            for expected in ((4, 1) if quad else (1,)):
                yield from locate(owner)
                yield from key('SPACE')
                assert not hotbox() and len(panes()) == expected, (mode, playing, expected, len(panes()))
                assert len(calls) == count and win.screen.is_animation_playing == playing, (mode, calls)
            yield from locate(owner)
            win.event_simulate(type='SPACE', value='PRESS', **point)
            yield from range(20)
            assert hotbox() == (owner == area), (owner.type, mode, playing, list(win.modal_operators))
            assert len(calls) == count and win.screen.is_animation_playing == playing
            win.event_simulate(type='SPACE', value='RELEASE', **point)
            yield from range(5)
            assert not hotbox() and len(panes()) == 1 and len(calls) == count
            assert win.screen.is_animation_playing == playing
            yield from key('V', alt=True)
            assert calls[count:] == (['stop'] if playing else ['start']), (owner.type, mode, calls)
            assert win.screen.is_animation_playing != playing
        assert calls[marker:] == ['start', 'stop']
        print('PLAYBACK_CASE', owner.type, mode, calls[marker:], flush=True)

    handlers = bpy.app.handlers
    handlers.animation_playback_pre.append(start)
    handlers.animation_playback_post.append(stop)
    try:
        yield from observe(timeline, 'OBJECT')
        yield from observe(area, 'OBJECT', quad=True)
        yield from locate(area)
        with view():
            cube = C.active_object
            bpy.ops.wm.call_panel(name='TOPBAR_PT_name', keep_open=False)
        yield from range(6)
        for kind, text in (('A', 'a'), ('SPACE', ' '), ('B', 'b')):
            yield from key(kind, text=text)
        yield from key('RET')
        assert 'a b' in cube.name and not hotbox() and calls == ['start', 'stop'] * 2, (cube.name, calls)
        print('PLAYBACK_CASE Space in text field', flush=True)
        for mode, native in (('EDIT_MESH', 'EDIT'), ('SCULPT', 'SCULPT'), ('POSE', 'POSE'),
                             ('PAINT_GREASE_PENCIL', 'PAINT_GREASE_PENCIL'), ('EDIT_GREASE_PENCIL', 'EDIT')):
            with view():
                if C.mode != 'OBJECT':
                    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
                if mode == 'POSE':
                    assert bpy.ops.object.armature_add() == {'FINISHED'}
                elif mode == 'PAINT_GREASE_PENCIL':
                    assert bpy.ops.object.grease_pencil_add(type='EMPTY') == {'FINISHED'}
                assert bpy.ops.object.mode_set(mode=native) == {'FINISHED'}
            yield from range(10)
            yield from observe(area, mode, quad=mode == 'EDIT_MESH')
    finally:
        handlers.animation_playback_pre.remove(start)
        handlers.animation_playback_post.remove(stop)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        print('AXISMELD_PLAYBACK_SPACE_PASS', flush=True)
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
