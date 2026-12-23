# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with --factory-startup --enable-event-simulate in an isolated GUI process."""
import os
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace

import bpy
from bl_ui import space_time


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT))
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
SCENE = ['frame_start', 'frame_end']
PREVIEW = ['frame_preview_start', 'frame_preview_end']
PANEL = 'TIME_PT_axismeld_framerate'


class Controls:
    """Record header requests without modifying the live timeline."""
    def __init__(self):
        self.items = []

    def row(self, **_):
        return self

    def prop(self, _, name, **kwargs):
        self.items.append(name)

    def operator(self, name, **kwargs):
        self.items.append(name)
        return SimpleNamespace()

    def popover(self, *, panel, **kwargs):
        self.items.append(panel)

    def menu(self, name, **kwargs):
        self.items.append(name)

    def separator(self):
        pass

    def separator_spacer(self):
        pass

    def label(self, **kwargs):
        pass


def wait(count=6):
    for _ in range(count):
        yield


def suite():
    ctx = bpy.context
    win, scene = ctx.window, ctx.scene
    ctx.preferences.use_preferences_save = False
    ctx.preferences.view.show_splash = False
    ctx.preferences.view.language = 'zh_HANS'
    ctx.preferences.view.use_translate_interface = True

    def timeline():
        area, = [a for a in win.screen.areas if a.ui_type == 'TIMELINE']
        region = next(r for r in area.regions if r.type == 'WINDOW')
        return ctx.temp_override(window=win, area=area, region=region)

    def controls(maya, playing=False):
        with timeline():
            layout = Controls()
            space_time.playback_controls(layout, ctx)
            panel = space_time.TIME_PT_axismeld_framerate
            assert panel.poll(ctx) == maya
            if maya:
                options = Controls()
                panel.draw(SimpleNamespace(layout=options), ctx)
                assert options.items == ['RENDER_MT_framerate_presets', 'fps', 'fps_base']
        names = layout.items
        for key in ['use_preview_range', 'use_keyframe_insert_auto', 'use_snap_playhead',
                    'TIME_PT_keyframing', 'TIME_PT_playback', 'TIME_PT_playback_options',
                    'TIME_PT_playhead_snapping', 'frame_float' if scene.show_subframe else 'frame_current']:
            assert names.count(key) == 1, (key, names)
        assert names.count('screen.keyframe_jump') == 2
        assert names.count('screen.frame_offset') == (2 if maya else 0)
        assert names.count('screen.time_jump') == (0 if maya else 2)
        with timeline():
            jumps = Controls()
            space_time.TIME_PT_playback_options.draw(SimpleNamespace(layout=jumps), ctx)
            assert jumps.items.count('screen.time_jump') == (2 if maya else 0)
            assert jumps.items.count('time_jump_unit') == jumps.items.count('time_jump_delta') == 1
        assert names.count('screen.animation_pause') == int(playing)
        for field in SCENE + PREVIEW + [PANEL, 'anim.keyframe_insert']:
            visible = maya or field in (PREVIEW if scene.use_preview_range else SCENE)
            assert names.count(field) == int(visible), (field, names)

    def snapshot(name):
        assert bpy.ops.screen.screenshot(filepath=str(ART / (name + '.png'))) == {'FINISHED'}

    def header_event(x, key='LEFTMOUSE', *, drag=0, above=0):
        area = next(a for a in win.screen.areas if a.ui_type == 'TIMELINE')
        head = next(r for r in area.regions if r.type == 'HEADER')
        anchor = head.x if x >= 0 else head.x + head.width
        xy = dict(x=anchor + round(x * ctx.preferences.system.ui_scale), y=head.y + head.height // 2)
        xy['y'] += round(above * ctx.preferences.system.ui_scale)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
        yield from wait(3)
        win.event_simulate(type=key, value='PRESS', **xy)
        if drag:
            for offset in (drag // 2, drag - drag // 2):
                yield from wait(2)
                xy['x'] += offset
                win.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
        win.event_simulate(type=key, value='RELEASE', **xy)
        yield from wait()

    yield from wait()
    native = win.workspace
    original_keyconfig = ctx.window_manager.keyconfigs.active
    controls(False)
    path = next(Path(d) / 'AxisMeld_Maya_2026.py' for d in bpy.utils.preset_paths('keyconfig')
                if (Path(d) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(path))
    yield from wait()
    controls(False)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(15)
    controls(True)
    for editor in ('SEQUENCE_EDITOR', 'DOPESHEET_EDITOR'):
        other = SimpleNamespace(space_data=SimpleNamespace(type=editor, mode='DOPESHEET'))
        assert not space_time._maya_timeline(other)
    snapshot('scene')
    for unit, delta in (('SECOND', 1), ('FRAME', 7)):
        scene.time_jump_unit, scene.time_jump_delta = unit, delta
        scene.frame_set(50)
        yield from header_event(-261)
        assert scene.frame_current == 49, (unit, scene.frame_current)
        yield from header_event(-161)
        assert scene.frame_current == 50, (unit, scene.frame_current)
        assert (scene.time_jump_unit, scene.time_jump_delta) == (unit, delta)
        yield from header_event(-121)
        snapshot('step-' + unit.lower())
        yield from header_event(-230, above=39)
        assert scene.frame_current == (26 if unit == 'SECOND' else 43), scene.frame_current
        yield from header_event(-91, above=39)
        assert scene.frame_current == 50, scene.frame_current
        yield from header_event(-121, 'ESC')
    print('PASS single-frame controls with seconds and custom frames', flush=True)
    compact = win.width < 1120 * ctx.preferences.system.ui_scale
    scene.frame_start, scene.frame_end = 10, 200
    yield from header_event(354)
    assert scene.use_preview_range
    scene.frame_preview_start, scene.frame_preview_end = 25, 80
    yield from header_event(394 if compact else 434, drag=20)
    assert 25 < scene.frame_preview_start < 80
    assert (scene.frame_start, scene.frame_end) == (10, 200)
    scene.frame_preview_start = 25
    yield from header_event(230, drag=20)
    assert 10 < scene.frame_start < 200
    assert (scene.frame_preview_start, scene.frame_preview_end) == (25, 80)
    print('PASS independent scene and preview drags', flush=True)
    scene.frame_start, scene.frame_end = 5, 245
    yield from header_event(354)
    assert not scene.use_preview_range
    controls(True)
    yield from header_event(354)
    assert (scene.frame_preview_start, scene.frame_preview_end) == (25, 80)
    scene.show_subframe = True
    controls(True)
    scene.show_subframe = False
    scene.render.fps, scene.render.fps_base = 24, 1.001
    yield from wait()
    assert round(scene.render.fps / scene.render.fps_base, 3) == 23.976
    snapshot('preview')
    rate_x = 510 if compact else 574
    yield from header_event(rate_x)
    snapshot('rate')
    yield from header_event(rate_x, 'ESC')
    with timeline():
        for end, frame in ((False, 25), (True, 80)):
            assert bpy.ops.screen.frame_jump(end=end) == {'FINISHED'} and scene.frame_current == frame
    for frame in (30, 55):
        scene.frame_set(frame)
        yield from header_event(-357)
    with timeline():
        assert bpy.ops.screen.keyframe_jump(next=False) == {'FINISHED'} and scene.frame_current == 30
        assert bpy.ops.screen.keyframe_jump(next=True) == {'FINISHED'} and scene.frame_current == 55
    yield from header_event(-201)
    assert win.screen.is_animation_playing
    controls(True, playing=True)
    yield from header_event(-201)
    assert not win.screen.is_animation_playing
    scene.use_preview_range = False
    with timeline():
        assert bpy.ops.screen.frame_jump(end=False) == {'FINISHED'} and scene.frame_current == 5
        assert bpy.ops.screen.frame_jump(end=True) == {'FINISHED'} and scene.frame_current == 245
    win.workspace = native
    yield from wait(10)
    controls(False)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(10)
    ctx.window_manager.keyconfigs.active = original_keyconfig
    yield from wait()
    controls(False)
    print('AXISMELD_TIMELINE_PASS', win.width, win.height, flush=True)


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


bpy.app.timers.register(tick, first_interval=.7)
