# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure Space after F8 with real window input and the original native guards."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
from time import perf_counter
import traceback

DELAYS = (0, 50, 100, 150, 200, 700)
REPEATS = 2


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec',
           '--enable-event-simulate', '--window-geometry', '20', '20', '1620', '960',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    result = run_private(cmd, isolated_environment(root), log, timeout=240)
    path = root / 'cases.jsonl'
    rows = [json.loads(line) for line in path.read_text('utf8').splitlines()] if path.exists() else []
    data = log.read_bytes()
    result['counts'] = Counter(row['status'] for row in rows)
    result['playback_count'] = sum(row['started_playback'] for row in rows)
    result['passed'] = (result['returncode'] == 0 and result['samples'] > 0 and result['foreground'] == 0 and
                        b'SWITCH_COMPLETE' in data and b'Traceback' not in data and b'Not freed memory blocks' not in data
                        and result['counts']['OK'] == len(rows) == len(DELAYS) * REPEATS * 2)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print(result)
    if not result['passed']:
        sys.stdout.buffer.write(data[-1600:])
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import blf
import bpy
from axismeld import adapter, hotbox_runtime as runtime
sys.path.insert(0, str(Path(__file__).parent))
from axismeld_hotbox_geometry_fixture import native_fixture_surface, native_page, primary_titles

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def targets(payload, center, window, region):
    menus = json.loads(payload)['menus']
    common = next(m for m in menus if m['id'] == 'common')
    parent = next(m for m in common['children'] if m['id'] == 'common.create')
    scale = C.preferences.system.ui_scale
    blf.size(0, C.preferences.ui_styles[0].widget.points * scale)
    rect = primary_titles(menus, center, scale, lambda text: blf.dimensions(0, text)[0] / scale + 20)[parent['label']]
    native_fixture_surface(None)
    native_fixture_surface((0, 0, window.width, window.height))
    yield rect
    for target in ('maya.common.create.sets', 'maya.common.create.sets.quick_select_set'):
        children = parent['children']
        widths = {}
        state = any(item.get('indicator') for item in children)
        for item in children:
            extra = 0 if item['kind'] == 'separator' else 20 + 20 * state
            if item['kind'] != 'menu' and item['children']:
                extra += 24
            text = item['label']
            widths[text] = max(widths.get(text, 0), blf.dimensions(0, text)[0] / scale + extra)
        page = native_page(rect, [item['label'] for item in children], widths.__getitem__,
                           (region.x, region.y, region.width, region.height), scale,
                           submenu_indices=[i for i, item in enumerate(children) if item['kind'] == 'menu'])
        index = next(i for i, item in enumerate(children) if item['id'] == target)
        parent, rect = children[index], page['items'][index]
        assert parent['enabled'], parent
        yield rect
    assert parent['command'] == 'sets.quick_create'


def suite():
    win = C.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    C.preferences.view.language = 'en_US'
    C.preferences.view.use_translate_interface = False
    bpy.utils.keyconfig_set(str(next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                                     if (Path(p) / 'AxisMeld_Maya_2026.py').exists())))
    run, snapshot, dispatch = adapter.run, runtime.snapshot, runtime.dispatch
    times, row, payloads = {}, {}, []

    def observe_run(context, command, *args, **kwargs):
        if command == 'hotbox.open':
            times['entry'] = perf_counter()
        result = run(context, command, *args, **kwargs)
        if command == 'selection.toggle_component':
            times['switch'] = perf_counter()
            row['switch_result'] = sorted(result)
        elif command == 'hotbox.open':
            row['open_result'] = sorted(result)
        return result

    def observe_snapshot(*args, **kwargs):
        payload = snapshot(*args, **kwargs)
        if 'entry' in times:
            payloads.append(payload)
        return payload

    def observe_dispatch(context, command, **kwargs):
        result = dispatch(context, command, **kwargs)
        row['dispatch'].append([command, sorted(result)])
        return result

    def event(kind, value='PRESS'):
        win.event_simulate(type=kind, value=value, x=x, y=y)

    def active():
        return any(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in win.modal_operators)

    def mode():
        with C.temp_override(window=win, area=area, region=region):
            return C.mode

    def shot(tag):
        with C.temp_override(window=win, area=area, region=region):
            path = ROOT / f"{row['index']:02d}-{tag}.png"
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}

    adapter.run, runtime.snapshot, runtime.dispatch = observe_run, observe_snapshot, observe_dispatch
    yield .8
    assert mode() == 'OBJECT'
    for index, delay in enumerate([ms for ms in DELAYS for _ in range(2)] * REPEATS):
        x, y = center = (region.x + region.width // 2, region.y + region.height // 2)
        event('MOUSEMOVE', 'NOTHING')
        yield .3
        assert not win.modal_operators and not C.screen.is_animation_playing
        expected = 'EDIT_MESH' if index % 2 == 0 else 'OBJECT'
        row = dict(index=index, target_ms=delay, target_mode=expected, dispatch=[])
        times.clear()
        payloads.clear()
        event('F8')
        event('F8', 'RELEASE')
        deadline = perf_counter() + 1
        while 'switch' not in times and perf_counter() < deadline:
            yield .001
        if 'switch' not in times or mode() != expected:
            row['status'] = 'SWITCH_FAILED'
        else:
            due = times['switch'] + delay / 1000
            while perf_counter() < due:
                yield max(.001, due - perf_counter())
            row['before_space_playing'] = win.screen.is_animation_playing
            assert not row['before_space_playing']
            row['queued_ms'] = round((perf_counter() - times['switch']) * 1000, 2)
            event('SPACE')
            yield .45
            if 'entry' in times:
                row['entry_ms'] = round((times['entry'] - times['switch']) * 1000, 2)
            if not active():
                row['status'] = 'NOT_OPENED'
                shot('not-opened')
            else:
                row['status'] = 'LOST_MODAL'
                for step, rect in enumerate(targets(payloads[0], center, win, region)):
                    if not active():
                        break
                    x, y = int(rect[0] + rect[2] / 2), int(rect[1] + rect[3] / 2)
                    event('MOUSEMOVE', 'NOTHING')
                    yield .15 if not step else .47
                    if step == 0 and active():
                        event('LEFTMOUSE')
                        yield .15
                if active():
                    row['status'] = 'NO_HIT'
                event('LEFTMOUSE', 'RELEASE')
                yield .15
            event('SPACE', 'RELEASE')
            yield .2
            if row['dispatch']:
                expected_call = [['sets.quick_create', ['RUNNING_MODAL']]]
                row['status'] = 'OK' if row['dispatch'] == expected_call else 'DISPATCH_FAILED'
            if row['status'] not in ('OK', 'NOT_OPENED'):
                shot('after-release')
            if row['dispatch'] == [['sets.quick_create', ['RUNNING_MODAL']]] or active():
                event('ESC')
                event('ESC', 'RELEASE')
                yield .3
        # A passed-through Space may start the stock animation player. Playback
        # was off before this sample in the isolated fixture. Retain the failure,
        # then stop only this new playback before trying the next independent pair.
        row['started_playback'] = win.screen.is_animation_playing
        if row['started_playback'] and row.get('before_space_playing') is False:
            if row['status'] == 'OK':
                row['status'] = 'STATE_CHANGED'
            with C.temp_override(window=win, area=area, region=region):
                row['cancel_playback'] = sorted(bpy.ops.screen.animation_cancel(restore_frame=True))
            yield .3
        row['playing_after_cleanup'] = win.screen.is_animation_playing
        row['actual_mode'] = mode()
        row['remaining'] = [op.bl_idname for op in win.modal_operators]
        if row['status'] == 'OK' and (row['remaining'] or row['actual_mode'] != expected):
            row['status'] = 'STATE_CHANGED'
        with (ROOT / 'cases.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(row), file=stream)
        print('SWITCH_CASE', row, flush=True)
        if (row['remaining'] or row['actual_mode'] != expected or row['playing_after_cleanup'] or
                row['status'] == 'SWITCH_FAILED'):
            break
    adapter.run, runtime.snapshot, runtime.dispatch = run, snapshot, dispatch
    print('SWITCH_COMPLETE', flush=True)


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1)
