# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise Maya time selection on the native ruler using an isolated Windows desktop."""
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
    output.mkdir(parents=True, exist_ok=True)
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
    result['passed'] = (not result['returncode'] and 'AXISMELD_TIME_SLIDER_PASS' in text and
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
    assert bpy.ops.axismeld.maya_layout() == {'FINISHED'}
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

    def key(kind, *, alt=False, shift=False):
        event(42)
        yield from wait(2)
        if alt:
            event(42, 'LEFT_ALT', 'PRESS', alt=True)
        if shift:
            event(42, 'LEFT_SHIFT', 'PRESS', alt=alt, shift=True)
        event(42, kind, 'PRESS', alt=alt, shift=shift)
        event(42, kind, 'RELEASE', alt=alt, shift=shift)
        if shift:
            event(42, 'LEFT_SHIFT', 'RELEASE', alt=alt)
        if alt:
            event(42, 'LEFT_ALT', 'RELEASE')
        yield from wait()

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
    snapshot('highlight')
    with timeline():
        assert bpy.ops.action.axismeld_use_time_selection() == {'FINISHED'}
        assert scene.use_preview_range and (scene.frame_preview_start, scene.frame_preview_end) == (30, 60)
        for end, frame in ((False, 30), (True, 60)):
            assert bpy.ops.screen.frame_jump(end=end) == {'FINISHED'} and scene.frame_current == frame
        for forward, frame in ((False, 41), (True, 60)):
            assert bpy.ops.screen.keyframe_jump(next=forward) == {'FINISHED'} and scene.frame_current == frame
        for mode in ('STOP_END_FRAME', 'BOUNCE', 'RESTORE', 'STOP_START_FRAME', 'INFINITE'):
            bpy.ops.wm.context_set_enum(data_path='scene.playback_loop_mode', value=mode)
            assert scene.playback_loop_mode == mode
    scene.time_jump_unit, scene.time_jump_delta = 'SECOND', 3
    for kind, alt, shift, expected in (
            ('COMMA', False, False, 41), ('PERIOD', False, False, 60),
            ('COMMA', True, False, 59), ('PERIOD', True, False, 60), ('V', True, True, 30)):
        yield from key(kind, alt=alt, shift=shift)
        assert scene.frame_current == expected, (kind, alt, shift, scene.frame_current, expected)
    yield from key('V', alt=True)
    assert win.screen.is_animation_playing
    yield from key('V', alt=True)
    assert not win.screen.is_animation_playing
    assert scene.time_jump_unit == 'SECOND' and scene.time_jump_delta == 3
    print('TIME_SLIDER_NAVIGATION_PASS', flush=True)

    # A user binding at the end of the effective map must win over a preset alias.
    configs = ctx.window_manager.keyconfigs
    items = configs.user.keymaps['Dopesheet'].keymap_items
    item = items.new('screen.frame_jump', 'COMMA', 'PRESS')
    item.properties.end = True
    configs.update()
    yield from wait()
    scene.frame_set(50)
    yield from key('COMMA')
    assert scene.frame_current == 60, ('user binding', scene.frame_current)
    items = configs.user.keymaps['Dopesheet'].keymap_items
    item, = (i for i in items if i.type == 'COMMA' and i.idname == 'screen.frame_jump' and i.is_user_defined)
    items.remove(item)
    configs.update()
    yield from wait()
    yield from key('COMMA')
    assert scene.frame_current == 41, ('restored preset', scene.frame_current)
    print('TIME_SLIDER_REMAP_PASS', flush=True)
    scene.frame_set(51, subframe=.25)
    yield from drag(80, 41, alt=True)
    assert (scene.frame_current, scene.frame_subframe) == (51, .25)
    assert selected() == [41, 60, 61, 80], selected()
    for cancel in ('ESC', 'RIGHTMOUSE'):
        yield from drag(34, 55, cancel=cancel)
        assert highlight() == (41, 80) and selected() == [41, 60, 61, 80]
        assert (scene.frame_current, scene.frame_subframe) == (51, .25)
    yield from drag(65, 74)
    assert not selected()
    with timeline():
        assert bpy.ops.action.axismeld_use_time_selection() == {'FINISHED'}
        assert (scene.frame_preview_start, scene.frame_preview_end) == (65, 74)
    for lang in ('zh_HANS', 'en_US'):
        prefs.view.language = lang
        yield from wait()
        event(74, 'RIGHTMOUSE', 'PRESS')
        event(74, 'RIGHTMOUSE', 'RELEASE')
        yield from wait(8)
        event(74, menu_y=320 if lang == 'zh_HANS' else 300)
        yield from wait(14)
        snapshot('menu-' + lang)
        event(74, 'ESC', 'PRESS')
        event(74, 'ESC', 'RELEASE')
        yield from wait()
    event(74, 'LEFT_ALT', 'PRESS', alt=True)
    event(74, 'BACK_SLASH', 'PRESS', alt=True)
    event(74, 'BACK_SLASH', 'RELEASE', alt=True)
    event(74, 'LEFT_ALT', 'RELEASE')
    yield from wait()
    assert not scene.use_preview_range and (scene.frame_preview_start, scene.frame_preview_end) == (65, 74)
    primary = win
    with ctx.temp_override(window=primary):
        assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from wait(14)
    win, = (w for w in ctx.window_manager.windows if w != primary and not w.parent)
    assert win.scene == scene and highlight() is None
    with timeline():
        assert bpy.ops.action.axismeld_select_time.poll()
        assert not bpy.ops.action.axismeld_use_time_selection.poll()
    yield from drag(31, 51, alt=True)
    assert highlight() == (31, 51)
    with ctx.temp_override(window=win):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    win = primary
    yield from wait(12)
    assert highlight() == (65, 74)
    print('TIME_SLIDER_WINDOWS_PASS', flush=True)
    event(83)
    yield from wait(3)
    event(83, 'LEFTMOUSE', 'PRESS')
    event(83, 'LEFTMOUSE', 'RELEASE')
    yield from wait()
    assert highlight() is None and scene.frame_current == 83, (highlight(), scene.frame_current)
    assert space_time._range_draw_handle is None and not win.modal_operators
    assert (scene.frame_start, scene.frame_end) == original and [p.co.x for p in keys()] == list(frames)
    maya_name = win.workspace.name
    win.workspace = native
    yield from wait(10)
    with timeline():
        assert not bpy.ops.action.axismeld_select_time.poll()
        assert not bpy.ops.action.axismeld_time_navigation.poll()
        assert not bpy.ops.action.axismeld_use_time_selection.poll()
        scene.use_preview_range = True
        assert not bpy.ops.action.axismeld_reset_playback_range.poll()
        assert not bpy.ops.action.axismeld_before_selection.poll()
        assert not bpy.ops.action.axismeld_loaded_preview.poll()

    # Save two isolated files with matching scene names but distinct previews.
    # Never keep RNA wrappers across opening a file or undoing a scene edit.
    win.workspace = bpy.data.workspaces[maya_name]
    yield from wait(10)
    scene_name, obj_name = scene.name, obj.name
    file_a, file_b = ROOT / 'range-a.blend', ROOT / 'range-b.blend'
    scene.frame_preview_start, scene.frame_preview_end = -8, 32
    scene.use_preview_range = False
    other = bpy.data.scenes.new('Range B')
    other.use_fake_user = True
    other.use_preview_range = True
    other.frame_preview_start, other.frame_preview_end = 7, 9
    other_name = other.name
    assert bpy.ops.wm.save_as_mainfile(filepath=str(file_a)) == {'FINISHED'}
    scene.use_preview_range = True
    scene.frame_preview_start, scene.frame_preview_end = 80, 93
    assert bpy.ops.wm.save_as_mainfile(filepath=str(file_b)) == {'FINISHED'}
    with timeline():
        assert not bpy.ops.action.axismeld_loaded_preview.poll()

    def state():
        active = bpy.context.window.scene
        return active.use_preview_range, active.frame_preview_start, active.frame_preview_end

    def reopen(path):
        nonlocal win, scene, obj
        assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=True, use_scripts=False) == {'FINISHED'}
        yield from wait(14)
        win = bpy.context.window
        scene, obj = win.scene, bpy.data.objects[obj_name]
        assert scene.name == scene_name and win.workspace.name == maya_name
        assert highlight() is None
        with timeline():
            assert not bpy.ops.action.axismeld_before_selection.poll()
            assert not bpy.ops.action.axismeld_loaded_preview.poll()

    yield from reopen(file_a)
    assert state() == (False, -8, 32), state()
    scene.frame_set(51, subframe=.25)
    yield from drag(65, 74, alt=True)
    with timeline():
        assert bpy.ops.action.axismeld_use_time_selection('EXEC_DEFAULT', True) == {'FINISHED'}
        assert state() == (True, 65, 74)
        assert bpy.ops.action.axismeld_before_selection('EXEC_DEFAULT', True) == {'FINISHED'}
        assert state() == (False, -8, 32)
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(8)
    win = bpy.context.window
    assert state() == (True, 65, 74), state()
    with timeline():
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from wait(8)
    win = bpy.context.window
    scene, obj = win.scene, bpy.data.objects[obj_name]
    assert state() == (False, -8, 32), state()
    assert (scene.frame_current, scene.frame_subframe) == (51, .25)
    assert (scene.frame_start, scene.frame_end) == original and [p.co.x for p in keys()] == list(frames)
    win.scene = bpy.data.scenes[other_name]
    yield from wait(8)
    win.scene.frame_preview_end = 29
    with timeline():
        assert not bpy.ops.action.axismeld_before_selection.poll()
        assert bpy.ops.action.axismeld_loaded_preview() == {'FINISHED'}
    assert state() == (True, 7, 9)
    win.scene = scene
    yield from wait(8)
    assert state() == (False, -8, 32)
    yield from drag(30, 60, alt=True)
    with timeline():
        assert bpy.ops.action.axismeld_use_time_selection() == {'FINISHED'}
        assert bpy.ops.action.axismeld_loaded_preview() == {'FINISHED'}
        assert state() == (False, -8, 32)
        assert highlight() == (30, 60) and selected() == [30, 41, 60]
        assert bpy.ops.action.axismeld_use_time_selection() == {'FINISHED'}
        assert bpy.ops.action.axismeld_before_selection.poll()
    yield from reopen(file_b)
    assert state() == (True, 80, 93), state()
    scene.frame_preview_end = 120
    with timeline():
        assert bpy.ops.action.axismeld_loaded_preview() == {'FINISHED'}
        assert state() == (True, 80, 93), state()
        assert not bpy.ops.action.axismeld_before_selection.poll()
    print('TIME_SLIDER_RECALL_PASS', flush=True)
    print('AXISMELD_TIME_SLIDER_PASS', win.width, win.height, flush=True)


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
