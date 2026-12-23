# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise native marker-backed playback bookmarks using an isolated Windows desktop."""
import os
from pathlib import Path
import sys
import traceback


def run():
    import argparse
    import hashlib
    import json
    import tempfile
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    log = output / 'events.log'
    width, height = os.environ.get('AXISMELD_TEST_WINDOW_SIZE', '1480x880').split('x')
    with tempfile.TemporaryDirectory(prefix='time-slider-', dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_TEST_ARTIFACTS'] = str(output)
        command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--window-border', '--window-geometry', '60', '60', width, height,
                   '--enable-event-simulate', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
        result = run_private(command, env, log)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    text = log.read_text(encoding='utf-8', errors='replace')
    print(text, flush=True)
    result['cases'] = text.count('BOOKMARK_CASE ')
    result['passed'] = (not result['returncode'] and not result['foreground'] and
                        'AXISMELD_TIME_BOOKMARKS_PASS' in text and
                        'Traceback' not in text and 'Error: Python' not in text)
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    if not result['passed']:
        raise SystemExit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    run()
    raise SystemExit(0)


import bpy
from bpy_extras import anim_utils
from bl_ui import space_time

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
assert os.environ.get('AXISMELD_TEST_DESKTOP')
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath


def wait(count=5):
    for _ in range(count):
        yield


def suite():
    ctx = bpy.context
    prefs = ctx.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.show_tooltips = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    win, scene, obj = ctx.window, ctx.scene, ctx.active_object
    native = win.workspace
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(8)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(18)

    def timeline():
        area, = (a for a in win.screen.areas if a.ui_type == 'TIMELINE')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        return ctx.temp_override(window=win, area=area, region=region)

    def keys():
        data = obj.animation_data
        bag = anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot)
        return [p for curve in bag.fcurves for p in curve.keyframe_points]

    def selected():
        return [p.co.x for p in keys() if p.select_control_point]

    def highlight():
        with timeline():
            return space_time._time_ranges.get(space_time._time_owner(ctx))

    def event(frame, kind='MOUSEMOVE', value='NOTHING', *, shift=False, alt=False, menu_y=None):
        with timeline():
            region = ctx.region
            view = region.view2d
            pixel = view.view_to_region(frame, 0, clip=False)[0]
            x = min((pixel, pixel + 1), key=lambda p: abs(view.region_to_view(p, 0)[0] - frame))
            assert 0 < x < region.width and space_time._frame_at(scene, view, x) == frame, (frame, x)
            y = region.height - round(8 * prefs.system.ui_scale)
            assert y > 0, region.height
            window_y = region.y + y if menu_y is None else round(menu_y * prefs.system.ui_scale)
            win.event_simulate(type=kind, value=value, x=region.x + x, y=window_y, shift=shift, alt=alt)

    def drag(first, last, *, alt=False, cancel=None):
        event(first)
        yield from wait(3)
        if alt:
            event(first, 'LEFT_ALT', 'PRESS', alt=True)
        event(first, 'LEFT_SHIFT', 'PRESS', shift=True, alt=alt)
        event(first, 'LEFTMOUSE', 'PRESS', shift=True, alt=alt)
        yield from wait(2)
        assert any(op.bl_idname == 'ACTION_OT_axismeld_select_time' for op in win.modal_operators), [
            op.bl_idname for op in win.modal_operators]
        event(last, shift=True, alt=alt)
        yield from wait()
        assert highlight() == tuple(sorted((first, last))), (highlight(), first, last)
        if not alt:
            assert scene.frame_current == last, scene.frame_current
        if cancel:
            event(last, cancel, 'PRESS', shift=True, alt=alt)
            event(last, cancel, 'RELEASE', shift=True, alt=alt)
        event(last, 'LEFTMOUSE', 'RELEASE', shift=True, alt=alt)
        event(last, 'LEFT_SHIFT', 'RELEASE', alt=alt)
        if alt:
            event(last, 'LEFT_ALT', 'RELEASE')
        yield from wait()
        assert not win.modal_operators

    def snapshot(name):
        assert bpy.ops.screen.screenshot(filepath=str(ART / (name + '.png'))) == {'FINISHED'}

    frames = (15, 29, 30, 41, 60, 61, 80, 100)
    for frame in frames:
        obj.location.x = .01 * frame
        assert obj.keyframe_insert(data_path='location', index=0, frame=frame)
    scene.frame_set(21)
    with timeline():
        assert bpy.ops.action.axismeld_select_time.poll()
        assert not bpy.ops.action.axismeld_use_time_selection.poll()
        assert bpy.ops.action.select_all(action='DESELECT') == {'FINISHED'}
    yield from wait(8)
    original = scene.frame_start, scene.frame_end
    assert not scene.use_preview_range
    yield from drag(30, 60)
    assert selected() == [30, 41, 60], selected()
    assert scene.frame_current == 60 and not scene.use_preview_range
    from axismeld import time_bookmarks
    marks = scene.timeline_markers
    mark = marks.new('Plain', frame=12)
    mark.select = True
    camera = marks.new('Camera', frame=15)
    camera.camera = bpy.data.objects['Camera']
    camera.select = False
    with timeline():
        scene.tool_settings.lock_markers = True
        assert not bpy.ops.action.axismeld_add_bookmark.poll()
        scene.tool_settings.lock_markers = False
        assert bpy.ops.ed.undo_push(message='Bookmark fixture') == {'FINISHED'}
        assert bpy.ops.action.axismeld_add_bookmark('EXEC_DEFAULT', True, name='起跳') == {'FINISHED'}
        assert time_bookmarks.intervals(scene) == [(30, 60, '起跳')]
        assert selected() == [30, 41, 60] and highlight() == (30, 60)
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    assert not time_bookmarks.intervals(ctx.scene)
    with timeline():
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from wait()
    scene, obj = ctx.scene, ctx.active_object
    assert time_bookmarks.intervals(scene) == [(30, 60, '起跳')]
    print('BOOKMARK_CASE create-undo-redo', flush=True)
    yield from drag(93, 80, alt=True)
    with timeline():
        assert bpy.ops.action.axismeld_add_bookmark(name='落地') == {'FINISHED'}
    yield from wait()
    assert time_bookmarks.intervals(scene) == [(30, 60, '起跳'), (80, 93, '落地')]
    assert scene.frame_current == 60 and not scene.use_preview_range
    event(74, 'RIGHTMOUSE', 'PRESS')
    event(74, 'RIGHTMOUSE', 'RELEASE')
    yield from wait(8)
    event(74, menu_y=340)
    yield from wait(14)
    snapshot('bookmarks')
    event(74, 'ESC', 'PRESS')
    event(74, 'ESC', 'RELEASE')
    yield from wait()
    assert not win.modal_operators
    print('BOOKMARK_CASE second-range', flush=True)
    with timeline():
        for direction, target in (('NEXT', 80), ('NEXT', 30), ('PREVIOUS', 80)):
            assert bpy.ops.action.axismeld_jump_bookmark(direction=direction) == {'FINISHED'}
            assert scene.frame_current == target and not scene.use_preview_range
        print('BOOKMARK_CASE jump-wrap', flush=True)
        scene.frame_set(84, subframe=.5)
        frame = bpy.ops.action.axismeld_frame_bookmark
        uid = str(scene.session_uid)
        assert frame(start=80, end=93, name='落地', owner=uid) == {'FINISHED'}
        assert scene.frame_current == 84 and scene.frame_subframe == .5
        assert scene.use_preview_range and (scene.frame_preview_start, scene.frame_preview_end) == (80, 93)
        assert bpy.ops.action.axismeld_before_selection() == {'FINISHED'} and not scene.use_preview_range
        assert frame(start=30, end=60, name='起跳', owner=uid) == {'FINISHED'}
        assert scene.frame_current == 30 and scene.frame_subframe == 0
        assert (scene.frame_preview_start, scene.frame_preview_end) == (30, 60)
        assert highlight() == (80, 93)
        print('BOOKMARK_CASE playback-restore', flush=True)
        marker = scene.timeline_markers['[AM+14f] 落地']
        marker.frame = 81
        marker.name = '落地'
        assert time_bookmarks.intervals(scene) == [(30, 60, '起跳')]
        marker.name = '[AM+14f] 收尾'
        assert time_bookmarks.intervals(scene)[-1] == (81, 94, '收尾')
        print('BOOKMARK_CASE marker-prefix', flush=True)
        assert frame(start=80, end=93, name='落地', owner=uid) == {'CANCELLED'}
        assert (scene.frame_start, scene.frame_end) == original
    path = ART / 'bookmarks.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}
    yield from wait(14)
    scene = ctx.scene
    assert time_bookmarks.intervals(scene) == [(30, 60, '起跳'), (81, 94, '收尾')]
    assert scene.timeline_markers['Plain'].select and scene.timeline_markers['Plain'].frame == 12
    camera = scene.timeline_markers['Camera']
    assert not camera.select and camera.frame == 15 and camera.camera == bpy.data.objects['Camera']
    assert scene.timeline_markers['[AM+31f] 起跳'].select is False
    print('BOOKMARK_CASE reopen-camera-marker', flush=True)
    print('AXISMELD_TIME_BOOKMARKS_PASS', flush=True)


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
