# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keep a child-window Knife stroke when its parent requests a pinned scene."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
ANCHOR = 'Knife family anchor'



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
    parser.add_argument('--same-scene', action='store_true',
                        help='Use an unpinned single-window destination on the same scene')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    files = [exe, SCRIPT, fixtures / 'axismeld_knife_workspace_pin.py',
             fixtures / 'axismeld_knife_duplicate_sibling.py', fixtures / 'axismeld_knife_duplicate_handoff.py',
             fixtures / 'axismeld_panel_isolate_window.py', fixtures / 'axismeld_knife_workspace.py']
    result = dict(passed=False, sameScene=args.same_scene, hashes=hashes(files))
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), str(int(args.same_scene)), 'filtered']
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
                    'parent-request', 'blocked', 'finish-Q', 'after-Q-return']
        result['preflight'] = b'PIN_FAMILY_PREFLIGHT_OK' in data
        screenshots = [root / (k + '.png') for k in ('duplicate', 'blocked', 'finish-Q', 'destination')]
        result['images'] = hashes(f for f in screenshots if f.is_file() and f.stat().st_size)
        result['passed'] = (len(result['images']) == 4 and result['preflight'] and result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == expected and result['hashes'] == hashes(files)
                            and (b'KNIFE_SINGLE_DESTINATION_OK' in data) == args.same_scene
                            and b'KNIFE_SIBLING_OK' in data and b'KNIFE_PIN_FAMILY_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)



def family():
    return [dict(window=w.as_pointer(), parent=w.parent.as_pointer() if w.parent else None,
                 scene=w.scene.session_uid, layer=w.view_layer.as_pointer(),
                 workspace=w.workspace.session_uid, screen=w.screen.session_uid,
                 modal=[(op.bl_idname, op.as_pointer()) for op in w.modal_operators])
            for w in sorted(C.window_manager.windows, key=lambda item: bool(item.parent))]


def focus(window):
    sibling.target = window.as_pointer()
    yield from panel.settle(5)
    assert C.window == window


def screenshot(label):
    assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / (label + '.png'))) == {'FINISHED'}


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    parent, = C.window_manager.windows
    assert parent == C.window and not parent.parent
    source, origin, first = C.workspace, ws.layout(), C.scene
    assert not source.is_property_readonly('use_pin_scene') and not parent.is_property_readonly('scene')
    source.use_pin_scene = False
    pin.page('source', source, first, origin, False)
    sibling.target = parent.as_pointer()

    def duplicate_page():
        assert bpy.ops.workspace.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from panel.settle(16)
        other, destination = C.workspace, ws.layout()
        assert other.get('axismeld_maya_layout') == 1 and all(a != b for a, b in zip(origin, destination))
        return other, destination

    if SAME:
        other, destination = yield from duplicate_page()
        second = first
        pin.page('single-B', other, first, destination, False)
        pinned = family()
        assert len(pinned) == 1
        yield from ws.switch(source, origin)
        pin.page('single-A', source, first, origin, False)

    assert bpy.ops.wm.axismeld_layout_window('EXEC_DEFAULT', False, x=90, y=90,
                                             width=1250, height=780) == {'FINISHED'}
    yield from panel.settle(14)
    child, = (w for w in C.window_manager.windows if w != parent)
    assert child.parent == parent
    pair = [parent.as_pointer(), child.as_pointer()]

    def clean(label, workspace, scene, layout, pinned):
        rows = family()
        ws.note('FAMILY', stage=label, windows=rows)
        assert C.window == parent and [r['window'] for r in rows] == pair and child.parent == parent
        assert child.view_layer == parent.view_layer and child.screen != parent.screen
        assert len(panel.views(child)) == 1 and not child.screen.is_temporary
        assert child.workspace == workspace and child.scene == scene and not child.modal_operators
        pin.page(label, workspace, scene, layout, pinned)
        return rows

    start = clean('family-A', source, first, origin, False)
    if not SAME:
        other, destination = yield from duplicate_page()
        assert source.object_mode == other.object_mode and parent.scene == child.scene == first
        assert child.workspace == other and not child.modal_operators and not pin.stroke()
        other.use_pin_scene = True
        second = bpy.data.scenes.new('Pinned empty comparison')
        parent.scene = second
        yield from panel.settle(16)
        pinned = clean('pin-set', other, second, destination, True)
        assert second.session_uid != first.session_uid
        yield from ws.switch(source, origin)
        assert clean('automatic-return', source, first, origin, False) == start
    yield from focus(child)
    name = live.prepare(C.area, cut_face=True)
    yield from panel.settle(12)
    ready, baseline = ws.record('ready')
    original = live.validate(ready, name)
    yield from focus(parent)

    def roundtrip(prefix):
        nonlocal child
        assert clean(prefix + '-before', source, first, origin, False) == start
        yield from ws.switch(other, destination)
        if SAME:
            ws.note('FAMILY', stage=prefix + '-away', windows=family())
            assert family() == pinned, 'Target must actually close the floating window'
            pin.page(prefix + '-away', other, first, destination, False)
            assert C.mode == 'EDIT_MESH' and C.edit_object == C.active_object
            assert (C.edit_object.session_uid, C.edit_object.data.session_uid) == ready['ids'][name]
            assert live.snapshot(C.edit_object) == (original if prefix == 'preflight' else final)[name]
        else:
            assert clean(prefix + '-away', other, second, destination, True) == pinned
        if prefix == 'after-Q':
            screenshot('destination')
        yield from ws.switch(source, origin)
        if SAME:
            # The native window was closed. Only its screen belongs to the project.
            child, = (w for w in C.window_manager.windows if w != parent)
            pair[1] = start[1]['window'] = child.as_pointer()
        assert clean(prefix + '-return', source, first, origin, False) == start

    yield from roundtrip('preflight')
    yield from focus(child)
    row, history = ws.record('preflight-return')
    assert live.validate(row, name) == original and row['ids'] == ready['ids']
    stable = ('scene', 'layer') if SAME else ('window', 'scene', 'layer')
    assert all(history[k] == baseline[k] for k in stable)
    assert source.object_mode == other.object_mode and other.use_pin_scene == (not SAME)
    print('PIN_FAMILY_PREFLIGHT_OK', flush=True)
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

    owner = pin.stroke()
    assert len(owner) == 1 and owner[0][0] == live.KNIFE
    assert len({v[0] for v in uid.values()}) == len({v[1] for v in uid.values()}) == 2
    expected = [start[0], dict(start[1], modal=owner)]
    child_layout = ws.layout()
    assert family() == expected and win == child
    screenshot('duplicate')

    def guard(index):
        rows = family()
        if rows != expected or C.scene != first or C.mode != 'EDIT_MESH' or C.view_layer != parent.view_layer:
            ws.note('UNEXPECTED', tick=index, windows=rows, mode=C.mode)
            raise AssertionError('Unsafe window, scene, layer or modal change. No further input.')
        assert ws.layout() == (origin if C.window == parent else child_layout)
        assert C.edit_object == C.active_object and C.edit_object.session_uid == uid[name][0]
        assert C.edit_object.data.session_uid == uid[name][1] and C.edit_object.data.is_editmode
        assert not C.space_data.local_view and other.use_pin_scene == (not SAME)
        assert (second == first if SAME else not second.objects)
        assert not source.use_pin_scene and source.object_mode == other.object_mode

    def locked(hist):
        assert all(hist[k] == history[k] for k in ('scene', 'layer', 'steps', 'active'))
        assert not any(hist[k] for k in ('undo', 'redo', 'history'))

    yield from focus(parent)
    guard('parent')
    request, state = ws.record('parent-request')
    assert not request['modal'] and request['ids'] == uid and request['meshes'] == pending
    locked(state)
    ws.check_old_view(other, destination)
    ws.note('REQUEST_BLOCK', windows=family(), target=destination, scene=second.session_uid)
    choose = bpy.ops.workspace.axismeld_choose_workspace
    assert choose.poll()
    result = choose('EXEC_DEFAULT', False, name=other.name)
    ws.note('DISPATCH', result=sorted(result))
    assert result == {'FINISHED'}, 'Expected actual workspace change dispatch'
    guard('dispatch')
    for index in range(72):
        yield
        guard(index)
    ws.note('HELD', ticks=72, windows=family())
    yield from focus(child)
    guard('child')
    blocked, held = ws.record('blocked')
    locked(held)
    assert blocked['ids'] == uid and live.validate(blocked, name, copies=1, live=True) == pending
    assert panel.project(C.area, (0, -2)) == (point[0] - C.region.x, point[1] - C.region.y)
    screenshot('blocked')
    guard('before-Q')
    yield from tap('Q', ctrl=False)
    assert family() == start and ws.layout() == child_layout and not pin.stroke()
    finished, committed = ws.record('finish-Q')
    assert finished['ids'] == uid
    final = live.validate(finished, name, cut=True, copies=1)
    assert all(final[k] == pending[k] for k in pending if k != name)
    assert committed['visible'][:-1] == anchor['visible'] and committed['undo']
    screenshot('finish-Q')
    yield from focus(parent)
    yield from roundtrip('after-Q')
    yield from focus(child)
    back, restored = ws.record('after-Q-return')
    assert live.validate(back, name, cut=True, copies=1) == final and back['ids'] == uid
    assert all(restored[k] == committed[k] for k in stable + ('steps', 'active'))
    if SAME:
        print('KNIFE_SINGLE_DESTINATION_OK', flush=True)
    print('KNIFE_PIN_FAMILY_OK', flush=True)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import bmesh

    fixtures, same, mode = sys.argv[-3:]
    assert same in ('0', '1')
    SAME = same == '1'
    sys.path.insert(0, fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live
    import axismeld_knife_workspace as ws
    import axismeld_knife_workspace_pin as pin
    import axismeld_knife_duplicate_sibling as sibling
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
    pin.ws, pin.C, pin.panel = ws, C, panel
    sibling.C, sibling.panel, sibling.bpy = C, panel, bpy
    sibling.target = None
    sibling.steps = suite()
    bpy.app.timers.register(sibling.tick, first_interval=1.0)
