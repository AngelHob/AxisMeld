# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay tool keys, gestures and focus loss without waiting between queued events."""
import hashlib
from itertools import permutations
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    import argparse
    import tempfile
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('This replay needs a private Windows desktop')
    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    log = output / 'window.log'
    with tempfile.TemporaryDirectory(dir=output) as temp:
        env = isolated_environment(temp)
        cmd = [str(binary), '--factory-startup', '--disable-autoexec', '--offline-mode', '--enable-event-simulate',
               '--window-geometry', '80', '80', '1440', '896', '--python-exit-code', '1', '--python', str(Path(__file__))]
        result = run_private(cmd, env, log, timeout=150)
    text = log.read_text(encoding='utf8', errors='replace')
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    cases = [line for line in text.splitlines() if line.startswith('CASE_PASS ')]
    result.update(cases=len(cases), passed=(not result['returncode'] and not result['foreground'] and
                  'QUEUED_TOOLS_COMPLETE' in text and 'Traceback' not in text))
    (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        print(text[-1200:])
        raise SystemExit(1)
    print('AXISMELD_QUEUED_TOOLS_PASS', result)


def suite(bpy):
    ctx = bpy.context
    assert not bpy.app.background and os.environ['AXISMELD_TEST_DESKTOP']
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']))
    preset = bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig')
    assert bpy.utils.keyconfig_set(preset)
    win = ctx.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x = region.x + region.width // 2 - 200
    y = region.y + region.height // 2 - 100
    tools = dict(Q='select_box', W='move', E='rotate', R='scale')
    hotbox = 'VIEW3D_OT_axismeld_hotbox'

    def event(key, value='PRESS', dx=0, **kwargs):
        if value == 'PRESS' and key in tools:
            kwargs['unicode'] = key.lower()
        win.event_simulate(type=key, value=value, x=x + dx, y=y, **kwargs)

    def modal():
        return [op.bl_idname for op in win.modal_operators]

    def current():
        return win.workspace.tools.from_space_view3d_mode(ctx.mode).idname

    def check(key, label):
        assert current() == 'builtin.' + tools[key] and not modal(), (label, key, current(), modal())

    def settle():
        for _ in range(4):
            yield .02

    def tap(key):
        event(key)
        event(key, 'RELEASE')
        yield from settle()
        check(key, 'tap')

    yield .3
    event('MOUSEMOVE', 'NOTHING')
    yield .12
    yield from settle()
    assert ctx.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    original = sorted(o.name for o in ctx.selected_objects)
    # A just-committed transform starts the Adjust Last Operation panel animation.
    # A passive animation must not steal the next key's held menu.
    keys = ctx.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    keys.keymap_items.new('transform.translate', 'F13', 'PRESS')
    ctx.window_manager.keyconfigs.update()
    yield from tap('W')
    with ctx.temp_override(window=win, area=area, region=region):
        assert bpy.ops.ed.undo_push(message='Queued transform') == {'FINISHED'}
    before = tuple(ctx.active_object.location)
    event('F13')
    event('F13', 'RELEASE')
    yield from settle()
    event('MOUSEMOVE', 'NOTHING', 80)
    yield from settle()
    preview = tuple(ctx.active_object.location)
    assert before != preview and modal() == ['TRANSFORM_OT_translate']
    event('E', dx=80)
    event('R', dx=80, key_modifier='E')
    yield from settle()
    assert current() == 'builtin.scale' and hotbox in modal(), ('after edit', current(), modal())
    event('E', 'RELEASE', 80)
    yield from settle()
    assert modal() == [hotbox], modal()
    event('LEFTMOUSE', dx=80, key_modifier='R')
    yield from settle()
    assert modal() == [hotbox], modal()
    event('LEFTMOUSE', 'RELEASE', 80, key_modifier='R')
    event('R', 'RELEASE', 80)
    yield from settle()
    check('R', 'after edit')
    assert tuple(ctx.active_object.location) == preview
    event('Z', ctrl=True)
    event('Z', 'RELEASE', ctrl=True)
    yield from settle()
    assert tuple(ctx.active_object.location) == before
    with ctx.temp_override(window=win, area=area, region=region):
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from settle()
    assert tuple(ctx.active_object.location) == preview
    assert sorted(o.name for o in ctx.selected_objects) == original and not modal()
    print('CASE_PASS after edit', flush=True)
    from axismeld import hotbox_runtime
    generation = hotbox_runtime._generation
    yield from tap('W')
    assert hotbox_runtime._generation == generation, 'A plain tool key built a menu'
    for reverse in (False, True):
        for first, second in permutations(tools, 2):
            yield from tap(next(key for key in tools if key not in (first, second)))
            event(first)
            event(second, key_modifier=first)
            yield from settle()
            assert current() == 'builtin.' + tools[second] and hotbox in modal(), (first, second, current(), modal())
            if reverse:
                event(second, 'RELEASE', key_modifier=first)
                event(first, 'RELEASE')
            else:
                event(first, 'RELEASE')
                event(second, 'RELEASE')
            yield from settle()
            check(second, 'rollover')
            assert sorted(o.name for o in ctx.selected_objects) == original
            print('CASE_PASS overlap', first, second, reverse, flush=True)

    assert hotbox_runtime._generation == generation, 'Overlapping keys built unused menus'
    for case in ('queued', 'repeat', 'whole', 'lost', 'shown', 'drag'):
        yield from tap('W')
        if case in {'lost', 'shown', 'drag'}:
            event('SPACE')
            yield .5 if case != 'lost' else .05
            assert modal() == [hotbox]
            if case == 'drag':
                event('LEFTMOUSE')
                yield from settle()
            event('WINDOW_DEACTIVATE', 'NOTHING')
            yield .12
            # If released in another application there is no key-up in this window.
            assert not modal(), (case, modal())
        generation = hotbox_runtime._generation
        event('Q')
        if case == 'repeat':
            event('Q', repeat=True)
        if case not in {'queued', 'whole'}:
            yield from settle()
        event('LEFTMOUSE', key_modifier='Q')
        if case != 'whole':
            yield from settle()
            assert modal() == [hotbox], (case, modal())
        event('MOUSEMOVE', 'NOTHING', 120, key_modifier='Q')
        event('LEFTMOUSE', 'RELEASE', 120, key_modifier='Q')
        event('Q', 'RELEASE', 120)
        yield .14
        assert current() == 'builtin.select_lasso' and not modal(), (case, current(), modal())
        assert sorted(o.name for o in ctx.selected_objects) == original
        assert hotbox_runtime._generation > generation, 'Missing live menu'
        print('CASE_PASS lasso', case, flush=True)
    event('A')
    event('A', repeat=True)
    yield .1
    assert modal() == [hotbox], modal()
    event('ESC')
    event('ESC', 'RELEASE')
    event('A', 'RELEASE')
    yield .1
    assert not modal() and sorted(o.name for o in ctx.selected_objects) == original
    print('CASE_PASS history repeat', flush=True)
    print('QUEUED_TOOLS_COMPLETE', flush=True)


def main():
    import bpy
    bpy.context.preferences.use_preferences_save = False
    bpy.context.preferences.view.show_splash = False
    steps = suite(bpy)

    def tick():
        try:
            return next(steps)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)

    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' in sys.modules:
        main()
    else:
        launch()
