# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify stale Knife isolation does not redispatch the consumed duplicate key."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
STAGES = ['initial', 'preview', 'duplicate', 'after-key']
WARNING = b'Isolated geometry changed, restart the cut'


def hashes(files):
    values = {}
    for path in files:
        with path.open('rb') as stream:
            values[path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return values


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    files = [exe, SCRIPT, fixtures / 'axismeld_knife_duplicate_handoff.py',
             fixtures / 'axismeld_panel_isolate_window.py']
    result = dict(passed=False, ordered=False, warning=False, outcome='incomplete', hashes=hashes(files))
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), 'filtered']
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=120))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2200:])
        trace = root / 'states.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['stages'] = [r['stage'] for r in rows]
        result['warning'] = WARNING in data
        result['ordered'] = b'REPLAY_ORDER_VERIFIED' in data
        if result['ordered'] and result['warning'] and result['stages'] == STAGES:
            result['outcome'] = 'extra-object' if len(rows[-1]['meshes']) > 2 else 'observed'
        result['passed'] = (result['ordered'] and result['warning']
                            and result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == STAGES and result['hashes'] == hashes(files)
                            and b'KNIFE_REPLAY_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def raw(event):
    return dict(key=event.type, value=event.value, ctrl=event.ctrl, shift=event.shift, alt=event.alt,
                oskey=event.oskey, repeat=event.is_repeat, xy=[event.mouse_x, event.mouse_y])


def log_input(stage, event):
    with (panel.ROOT / 'inputs.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, event=event)), file=stream)


def check_binding():
    def match(item):
        return (item.active and item.type == 'D' and item.value in {'PRESS', 'ANY'}
                and item.key_modifier == 'NONE' and (item.any or (item.ctrl and not (
                    item.shift or item.alt or item.oskey or getattr(item, 'hyper', False)))))

    maps = C.window_manager.keyconfigs.user.keymaps
    candidates = [i for i in maps['Mesh'].keymap_items if match(i) and i.idname == 'wm.axismeld_command']
    item, = candidates
    assert item.properties.command == 'edit.duplicate' and item.properties.axismeld_tool_target
    assert not any(match(i) for i in maps['Knife Tool Modal Map'].keymap_items)
    print('BINDING', item.idname, item.properties.command, flush=True)


def scope(stage):
    view = C.space_data
    stack = C.window_manager.undo_stack
    state = dict(stage=stage, session=view.axismeld_isolate_session, local=bool(view.local_view),
                 faces=list(view.axismeld_isolate_faces() or ()), active=stack.active_index,
                 steps=[(s.name, s.type, s.is_substep) for s in stack.steps],
                 modal=[op.bl_idname for op in C.window.modal_operators])
    with (panel.ROOT / 'scope.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(state), file=stream)
    return state


def visible(state):
    return [name for name, _, skip in state['steps'][:state['active'] + 1] if not skip]


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    win, area = C.window, C.area
    class TEST_OT_prepare(bpy.types.Operator):
        bl_idname = 'axismeld.test_knife_prepare'
        bl_label = 'Prepare Knife replay fixture'
        bl_options = {'UNDO', 'INTERNAL'}

        def execute(self, context):
            live.prepare(context.area, cut_face=True)
            return {'FINISHED'}

    bpy.utils.register_class(TEST_OT_prepare)
    try:
        assert bpy.ops.axismeld.test_knife_prepare('EXEC_DEFAULT', True) == {'FINISHED'}
    finally:
        bpy.utils.unregister_class(TEST_OT_prepare)
    name = C.active_object.name
    check_binding()
    yield from panel.settle(12)
    point = [0, 0]

    def event(key, value='PRESS', **kw):
        queued = win.event_simulate(type=key, value=value, x=point[0], y=point[1], **kw)
        log_input('sent', raw(queued))

    def move(xy):
        region = panel.region(area)
        x, y = panel.project(area, xy)
        assert 20 < x < region.width - 20 and 20 < y < region.height - 20
        point[:] = x + region.x, y + region.y
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)

    def tap(key, ctrl=True, shift=False, char=''):
        print('INPUT', key, ctrl, shift, point, flush=True)
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        event(key, ctrl=ctrl, shift=shift, **(dict(unicode=char) if char else {}))
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    yield from move(live.HITS[0])
    yield from tap('ONE')
    initial = live.record('initial')
    anchor = scope('initial')
    assert anchor['local'] and anchor['session'] and anchor['faces'] == [0]
    start = live.validate(initial, name)
    yield from tap('X', shift=True)
    for xy in live.HITS:
        yield from move(xy)
        event('LEFTMOUSE')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in win.modal_operators] == [live.KNIFE]
    yield from move((0, -2))
    assert live.validate(live.record('preview'), name, live=True) == start
    yield from tap('D')
    first = live.record('duplicate')
    copied = live.validate(first, name, copies=1, live=True)
    assert copied[name] == start[name] and first['ids'][name] == initial['ids'][name]
    assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / 'duplicate.png')) == {'FINISHED'}
    check_binding()
    before = scope('duplicate')
    assert before['session'] == anchor['session'] and before['faces'] == [0]
    assert before['modal'] == [live.KNIFE] and visible(before) == visible(anchor)
    observed = []

    class TEST_OT_first_event(bpy.types.Operator):
        bl_idname = 'axismeld.test_first_event'
        bl_label = 'Observe first event after scope replacement'
        bl_options = {'INTERNAL', 'MODAL_PRIORITY'}

        def invoke(self, context, event):
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}

        def modal(self, context, event):
            sample = dict(raw=raw(event), sameEvent=event.as_pointer() == event_id,
                          sameRegion=context.region == panel.region(area),
                          modal=[op.bl_idname for op in context.window.modal_operators],
                          session=context.space_data.axismeld_isolate_session)
            observed.append(sample)
            log_input('received-first', sample)
            return {'CANCELLED', 'PASS_THROUGH'}

    bpy.utils.register_class(TEST_OT_first_event)
    assert bpy.ops.axismeld.test_first_event('INVOKE_DEFAULT', False) == {'RUNNING_MODAL'}
    assert live.KNIFE in [op.bl_idname for op in win.modal_operators]
    # No event or yield between replacing the session and queuing this one key press.
    assert C.space_data.axismeld_restore_faces((0,))
    queued = win.event_simulate(type='D', value='PRESS', ctrl=True, x=point[0], y=point[1])
    event_id = queued.as_pointer()
    sent = raw(queued)
    log_input('stale-key', sent)
    armed = scope('queued')
    yield from panel.settle(12)
    after = live.record('after-key')
    end = scope('after-key')
    print('AFTER_KEY', observed, end, flush=True)
    assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / 'after-key.png')) == {'FINISHED'}
    sample, = observed
    bpy.utils.unregister_class(TEST_OT_first_event)
    assert sent == dict(key='D', value='PRESS', ctrl=True, shift=False, alt=False, oskey=False,
                        repeat=False, xy=point)
    assert sample['raw'] == sent and sample['sameEvent'] and sample['sameRegion']
    assert live.KNIFE in sample['modal'] and live.KNIFE in armed['modal']
    assert armed['local'] and armed['faces'] == [0] and armed['session'] != before['session']
    assert armed['session'] and sample['session'] == armed['session']
    print('REPLAY_ORDER_VERIFIED', flush=True)
    assert not end['modal'] and end['local'] and end['session'] == armed['session'] and end['faces'] == [0]
    assert live.validate(after, name, copies=1) == copied and first['ids'] == after['ids']
    assert visible(end)[:-1] == visible(anchor), (anchor, end)


def tick():
    try:
        win, = C.window_manager.windows
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('KNIFE_REPLAY_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import bmesh

    fixtures, mode = sys.argv[-2:]
    sys.path.insert(0, fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live
    assert Path(live.__file__).resolve() == Path(fixtures) / 'axismeld_knife_duplicate_handoff.py'
    assert Path(panel.__file__).resolve() == Path(fixtures) / 'axismeld_panel_isolate_window.py'
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    C.preferences.view.language = 'en_US'
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = False
    live.CLEAR_AFTER = True
    live.CUT_FACE = True
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
