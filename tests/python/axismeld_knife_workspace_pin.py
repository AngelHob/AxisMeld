# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reject live Knife workspace handoff when the target pins a different scene."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
ANCHOR = 'Knife workspace anchor'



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
             fixtures / 'axismeld_panel_isolate_window.py', fixtures / 'axismeld_knife_workspace.py']
    result = dict(passed=False, hashes=hashes(files))
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), 'filtered']
    try:
        try:
            result.update(run_private(cmd, isolated_environment(root), log, timeout=90))
        except Exception:
            result['launchError'] = traceback.format_exc()
            raise
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2200:])
        trace = root / 'history.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['visible'] = {r['stage']: r['visible'] for r in rows}
        result['stages'] = [r['stage'] for r in rows]
        expected = ['ready', 'preflight-return', 'anchor', 'preview', 'duplicate',
                    'blocked', 'finish-Q', 'after-Q-return']
        result['preflight'] = b'PIN_PREFLIGHT_OK' in data
        result['passed'] = (result['preflight'] and result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == expected and result['hashes'] == hashes(files)
                            and b'KNIFE_PIN_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def page(stage, workspace, scene, identity, pinned):
    ws.note('PAGE', stage=stage, layout=ws.layout(), workspace=C.workspace.name,
            pinned=C.workspace.use_pin_scene, scene=C.scene.session_uid, sceneName=C.scene.name,
            windowScene=C.window.scene.session_uid, layer=C.view_layer.as_pointer(),
            objects=sorted(o.name for o in C.scene.objects), mode=C.mode, modal=stroke())
    assert C.workspace == workspace and ws.layout() == identity and len(panel.views(C.window)) == 1
    assert C.workspace.use_pin_scene == pinned and C.scene == C.window.scene == scene
    assert not stroke() and not C.space_data.local_view
    if pinned:
        assert len(C.scene.objects) == 0 and not C.edit_object and C.mode == 'OBJECT'


def stroke():
    return [(op.bl_idname, op.as_pointer()) for op in C.window.modal_operators]


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    source, origin, first = C.workspace, ws.layout(), C.scene
    assert len(panel.views(C.window)) == 1 and not C.screen.is_temporary and not C.screen.show_fullscreen
    assert not source.is_property_readonly('use_pin_scene') and not C.window.is_property_readonly('scene')
    source.use_pin_scene = False
    page('source', source, first, origin, False)
    assert bpy.ops.workspace.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from panel.settle(16)
    other, destination = C.workspace, ws.layout()
    assert other.get('axismeld_maya_layout') == 1 and all(a != b for a, b in zip(origin, destination))
    assert source.object_mode == other.object_mode and first == C.scene
    other.use_pin_scene = True
    second = bpy.data.scenes.new('Pinned empty comparison')
    C.window.scene = second
    yield from panel.settle(16)
    page('pin-set', other, second, destination, True)
    assert second.session_uid != first.session_uid
    yield from ws.switch(source, origin)
    page('automatic-return', source, first, origin, False)
    name = live.prepare(C.area, cut_face=True)
    yield from panel.settle(12)
    ready, baseline = ws.record('ready')
    original = live.validate(ready, name)
    yield from ws.switch(other, destination)
    page('preflight-away', other, second, destination, True)
    yield from ws.switch(source, origin)
    page('preflight-return', source, first, origin, False)
    row, history = ws.record('preflight-return')
    assert live.validate(row, name) == original and row['ids'] == ready['ids']
    assert all(history[k] == baseline[k] for k in ('window', 'scene', 'layer'))
    assert source.object_mode == other.object_mode and other.use_pin_scene
    print('PIN_PREFLIGHT_OK', flush=True)
    panel.configure(C.area)
    yield from panel.settle(10)
    assert bpy.ops.ed.undo_push(message=ANCHOR) == {'FINISHED'}
    row, anchor = ws.record('anchor')
    assert live.validate(row, name) == original and anchor['visible'][-1] == ANCHOR
    win, area = C.window, C.area
    point = [0, 0]

    def event(key, value='PRESS', **kw):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1], **kw)

    def move(xy):
        region = panel.region(area)
        x, y = panel.project(area, xy)
        assert 20 < x < region.width - 20 and 20 < y < region.height - 20
        point[:] = x + region.x, y + region.y
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)

    def tap(key, ctrl=True, shift=False):
        print('INPUT', key, ctrl, shift, point, flush=True)
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        event(key, ctrl=ctrl, shift=shift, **({} if ctrl else dict(unicode=key.lower())))
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    yield from move(live.HITS[0])
    yield from tap('X', shift=True)
    assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.knife'
    def click(xy):
        yield from move(xy)
        event('LEFTMOUSE')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in win.modal_operators] == [live.KNIFE]
    for xy in live.HITS:
        yield from click(xy)
    yield from move((0, -2))
    row, history = ws.record('preview')
    assert live.validate(row, name, live=True) == original
    yield from tap('D')
    row, history = ws.record('duplicate')
    pending = live.validate(row, name, live=True, copies=1)
    assert pending[name] == original[name] and history['steps'] == anchor['steps']
    assert not any(history[k] for k in ('undo','redo','history'))
    uid = row['ids']
    assert uid[name] == ready['ids'][name]
    assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / 'before.png')) == {'FINISHED'}

    owner = stroke()
    assert owner and ws.layout() == origin and C.scene == first and not C.space_data.local_view
    ws.note('REQUEST_BLOCK', source=origin, target=destination, owner=owner)
    choose = bpy.ops.workspace.axismeld_choose_workspace
    result = choose('EXEC_DEFAULT', False, name=other.name) if choose.poll() else {'POLL_BLOCKED'}
    ws.note('DISPATCH', result=sorted(result))
    assert result in ({'FINISHED'}, {'CANCELLED'}, {'POLL_BLOCKED'})
    # Sample the asynchronous change, including the normal 40 x .05s workspace retry interval.
    for index in range(72):
        yield
        if (ws.layout() != origin or stroke() != owner or C.window != win or C.scene != first
                or win.scene != first or C.view_layer.as_pointer() != anchor['layer'] or C.mode != 'EDIT_MESH'):
            ws.note('UNEXPECTED_SWITCH', tick=index, layout=ws.layout(), owner=stroke(),
                    scene=C.scene.session_uid, windowScene=win.scene.session_uid, mode=C.mode)
            raise AssertionError('Scene or Knife context changed. No more input.')
    blocked, held = ws.record('blocked')
    assert blocked['ids'] == uid and other.use_pin_scene and not source.use_pin_scene
    assert live.validate(blocked, name, copies=1, live=True) == pending
    assert all(held[k] == history[k] for k in ('window', 'scene', 'layer', 'steps', 'active'))
    assert not any(held[k] for k in ('undo', 'redo', 'history'))
    ws.check_old_view(other, destination)
    assert not len(second.objects) and source.object_mode == other.object_mode
    assert panel.project(area, (0, -2)) == (point[0] - C.region.x, point[1] - C.region.y)
    assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / 'blocked.png')) == {'FINISHED'}
    yield from tap('Q', ctrl=False)
    finished, committed = ws.record('finish-Q')
    assert ws.layout() == origin and finished['ids'] == uid
    final = live.validate(finished, name, cut=True, copies=1)
    assert all(final[k] == pending[k] for k in pending if k != name)
    assert committed['visible'][:-1] == anchor['visible'] and committed['undo']
    yield from ws.switch(other, destination)
    page('after-Q-away', other, second, destination, True)
    assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / 'destination.png')) == {'FINISHED'}
    yield from ws.switch(source, origin)
    page('after-Q-return', source, first, origin, False)
    back, restored = ws.record('after-Q-return')
    assert live.validate(back, name, cut=True, copies=1) == final and back['ids'] == uid
    assert all(restored[k] == committed[k] for k in ('window', 'scene', 'layer', 'steps', 'active'))


def tick():
    try:
        win, = C.window_manager.windows
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('KNIFE_PIN_OK', flush=True)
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
    import axismeld_knife_workspace as ws
    assert Path(ws.__file__).resolve() == Path(fixtures) / 'axismeld_knife_workspace.py'
    assert Path(live.__file__).resolve() == Path(fixtures) / 'axismeld_knife_duplicate_handoff.py'
    assert Path(panel.__file__).resolve() == Path(fixtures) / 'axismeld_panel_isolate_window.py'
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = False
    live.CUT_FACE = live.CLEAR_AFTER = True
    ws.C, ws.panel, ws.live, ws.bpy = C, panel, live, bpy
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
