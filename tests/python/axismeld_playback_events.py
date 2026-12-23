# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Click the time ruler's looping menu and verify evaluated frames on a private Windows desktop."""
import json
import os
from pathlib import Path
import sys
import time
import traceback


FIRST, LAST = 21, 25
MODES = ('STOP_END_FRAME', 'BOUNCE', 'INFINITE')


def pose(frame):
    return (frame - FIRST) * .25


def validate(mode, events, paused_frame):
    assert events and events[0]['kind'] == 'start' and events[-1]['kind'] == 'stop', events
    assert events[0]['frame'] == FIRST
    assert all(e['kind'] == 'frame' for e in events[1:-1]), events
    visited = [FIRST]
    for entry in events[1:-1]:
        frame = entry['frame']
        assert FIRST <= frame <= LAST and entry['subframe'] == 0, entry
        assert abs(entry['x'] - pose(frame)) < .0001, entry
        # Blender can evaluate the last frame again when stopping after an overshoot.
        # Keep every callback in frames.json but check the order of distinct times.
        if frame != visited[-1]:
            visited.append(frame)
    forward = list(range(FIRST, LAST + 1))
    if mode == 'STOP_END_FRAME':
        assert visited == forward and paused_frame == LAST, visited
    else:
        cycle = forward + (list(range(LAST - 1, FIRST, -1)) if mode == 'BOUNCE' else [])
        assert len(visited) >= len(cycle) + 2, visited
        assert all(frame == cycle[i % len(cycle)] for i, frame in enumerate(visited)), visited
        assert paused_frame != FIRST, ('pause restored the start frame', visited)
    assert visited[-1] == events[-1]['frame'] == paused_frame, (visited, events[-1], paused_frame)
    return visited


def run():
    import argparse
    import hashlib
    import tempfile
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    binary, output = args.blender.resolve(strict=True), args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    log = output / 'events.log'
    with tempfile.TemporaryDirectory(prefix='playback-', dir=output) as temp:
        env = isolated_environment(temp)
        env['AXISMELD_TEST_ARTIFACTS'] = str(output)
        command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--window-border', '--window-geometry', '60', '60', '1480', '880',
                   '--enable-event-simulate', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
        result = run_private(command, env, log)
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    text = log.read_text(encoding='utf-8', errors='replace')
    print(text, flush=True)
    result['passed'] = (not result['returncode'] and 'AXISMELD_PLAYBACK_PASS' in text and
                        'Traceback' not in text and 'Error: Python' not in text)
    if result['passed']:
        records = json.loads((output / 'frames.json').read_text(encoding='utf-8'))
        result['paths'] = {mode: validate(mode, records[mode]['events'], records[mode]['paused_frame'])
                           for mode in MODES}
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    if not result['passed']:
        raise SystemExit(1)


def wait(seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        yield


def suite(bpy, output, records):
    ctx = bpy.context
    prefs = ctx.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.show_tooltips = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    win, scene = ctx.window, ctx.scene
    # The AxisMeld startup scene may have no active object. Animate an isolated fixture.
    obj = bpy.data.objects.new('Playback sample', None)
    scene.collection.objects.link(obj)
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(.3)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(.7)
    area, = (a for a in win.screen.areas if a.ui_type == 'TIMELINE')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    scale = prefs.system.ui_scale
    x = region.x + region.width // 3
    y = region.y + region.height - round(8 * scale)
    assert region.y < y < region.y + region.height

    def send(kind, value, *, at_x=x, at_y=y, **mods):
        win.event_simulate(type=kind, value=value, x=at_x, y=at_y, **mods)

    def shortcut(shift=False):
        send('LEFT_ALT', 'PRESS', alt=True)
        if shift:
            send('LEFT_SHIFT', 'PRESS', alt=True, shift=True)
        send('V', 'PRESS', alt=True, shift=shift)
        send('V', 'RELEASE', alt=True, shift=shift)
        if shift:
            send('LEFT_SHIFT', 'RELEASE', alt=True)
        send('LEFT_ALT', 'RELEASE')

    def choose_mode(mode, index):
        assert scene.playback_loop_mode != mode
        send('MOUSEMOVE', 'NOTHING')
        yield from wait(.12)
        send('RIGHTMOUSE', 'PRESS')
        send('RIGHTMOUSE', 'RELEASE')
        yield from wait(.35)
        # The ruler is at the bottom of the fixed test window. Blender clamps
        # the popup to its lower edge. Follow the row into the submenu first.
        # The time bookmark, speed and loop submenus are now separate rows.
        row = round(380 * scale)
        submenu = x + round(105 * scale)
        send('MOUSEMOVE', 'NOTHING', at_y=row)
        yield from wait(.62)
        send('MOUSEMOVE', 'NOTHING', at_x=submenu, at_y=row)
        yield from wait(.12)
        target = row - round(20 * index * scale)
        send('MOUSEMOVE', 'NOTHING', at_x=submenu, at_y=target)
        yield from wait(.15)
        assert bpy.ops.screen.screenshot(filepath=str(output / (mode + '.png'))) == {'FINISHED'}
        send('LEFTMOUSE', 'PRESS', at_x=submenu, at_y=target)
        send('LEFTMOUSE', 'RELEASE', at_x=submenu, at_y=target)
        yield from wait(.24)
        assert scene.playback_loop_mode == mode, (mode, scene.playback_loop_mode, scale, win.width, win.height)
        send('MOUSEMOVE', 'NOTHING')
        yield from wait(.15)

    scene.frame_start, scene.frame_end = 1, 100
    scene.use_preview_range = True
    scene.frame_preview_start, scene.frame_preview_end = FIRST, LAST
    scene.sync_mode = 'NONE'
    scene.render.fps, scene.render.fps_base = 6, 1.0
    scene.playback_loop_mode = 'RESTORE'
    for frame in range(FIRST, LAST + 1):
        obj.location.x = pose(frame)
        assert obj.keyframe_insert(data_path='location', index=0, frame=frame)

    for index, mode in enumerate(MODES):
        assert not win.screen.is_animation_playing
        scene.frame_set(LAST - 1)
        yield from choose_mode(mode, index)
        assert scene.frame_current == LAST - 1
        shortcut(shift=True)
        yield from wait(.3)
        assert scene.frame_current == FIRST and not win.screen.is_animation_playing
        events = []
        record = records[mode] = {'events': events, 'jump': [LAST - 1, scene.frame_current]}
        start = time.monotonic()

        def observe(kind, current, graph):
            entry = dict(kind=kind, frame=current.frame_current, subframe=current.frame_subframe,
                         seconds=round(time.monotonic() - start, 5))
            if kind == 'frame':
                entry['x'] = obj.evaluated_get(graph).location.x
            events.append(entry)

        handlers = bpy.app.handlers
        hooks = (
            (handlers.animation_playback_pre, lambda s, g: observe('start', s, g)),
            (handlers.frame_change_post, lambda s, g: observe('frame', s, g)),
            (handlers.animation_playback_post, lambda s, g: observe('stop', s, g)),
        )
        for callbacks, hook in hooks:
            callbacks.append(hook)
        try:
            shortcut()
            while not win.screen.is_animation_playing:
                assert time.monotonic() - start < 3, (mode, 'play did not start', events)
                yield
            pause_sent = False
            crossed_end = None
            while win.screen.is_animation_playing:
                assert time.monotonic() - start < 10, (mode, 'playback timeout', events)
                # Wait until playback has crossed the upper endpoint, revisited
                # the start, and advanced beyond it, then pause via the shortcut.
                if crossed_end is None:
                    crossed_end = next((i for i, e in enumerate(events)
                                        if e['kind'] == 'frame' and e['frame'] == LAST), None)
                if (mode != 'STOP_END_FRAME' and not pause_sent and scene.frame_current == FIRST + 1 and
                        crossed_end is not None and
                        any(e['kind'] == 'frame' and e['frame'] == FIRST for e in events[crossed_end:])):
                    pause_sent = True
                    record['pause_requested'] = scene.frame_current
                    shortcut()
                yield
            paused = record['paused_frame'] = scene.frame_current
            yield from wait(.45)
            assert paused == scene.frame_current and not win.screen.is_animation_playing
            assert pause_sent == (mode != 'STOP_END_FRAME')
            assert scene.use_preview_range and (scene.frame_preview_start, scene.frame_preview_end) == (FIRST, LAST)
            assert (scene.frame_start, scene.frame_end) == (1, 100) and scene.playback_loop_mode == mode
            path = validate(mode, events, paused)
            print('PLAYBACK_PATH', mode, path, 'paused', paused, flush=True)
        finally:
            for callbacks, hook in hooks:
                callbacks.remove(hook)
            (output / 'frames.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
    print('AXISMELD_PLAYBACK_PASS', win.width, win.height, flush=True)


def launch():
    import bpy
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
    output = Path(os.environ['AXISMELD_TEST_ARTIFACTS']).resolve()
    assert os.environ.get('AXISMELD_TEST_DESKTOP')
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
    assert not bpy.app.background and not bpy.data.filepath
    steps = suite(bpy, output, {})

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
        return None

    bpy.app.timers.register(tick, first_interval=.7)


if __name__ == '__main__':
    launch() if 'bpy' in sys.modules else run()
