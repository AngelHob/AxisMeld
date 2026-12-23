# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Switch project workspaces during a live Knife stroke in one disposable private window."""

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
    parser.add_argument('--case', required=True, choices=('preview', 'duplicate', 'tool-page'))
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
    result = dict(passed=False, case=args.case, hashes=hashes(files))
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), args.case, 'filtered']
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
        expected = ['ready', 'preflight-away', 'preflight-return', 'anchor', 'preview']
        if args.case == 'duplicate':
            expected.append('duplicate')
        expected.extend(['away', 'returned'])
        if 'finish-Q' in result['stages']:
            expected.append('finish-Q')
        if 'undo' in result['stages']:
            expected.extend(['undo', 'redo'])
        elif args.case == 'duplicate':
            expected.append('missing-history')
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == expected and result['hashes'] == hashes(files)
                            and b'KNIFE_WORKSPACE_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def note(kind, **payload):
    with (panel.ROOT / 'progress.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(dict(kind=kind, **payload)), file=out)
    print(kind, payload, flush=True)


def layout():
    return (C.workspace.session_uid, C.screen.session_uid, C.area.as_pointer(),
            C.region.as_pointer(), C.space_data.as_pointer(), C.region.data.as_pointer())


def record(stage):
    stack = C.window_manager.undo_stack
    steps = [(item.name, item.type, item.is_substep) for item in stack.steps]
    visible = [s[0] for s in steps[:stack.active_index+1] if not s[2]]
    info = dict(stage=stage, layout=layout(), workspace=C.workspace.name, mode=C.mode,
                window=C.window.as_pointer(), scene=C.scene.session_uid, layer=C.view_layer.as_pointer(),
                modal=[op.bl_idname for op in C.window.modal_operators], active=stack.active_index,
                steps=steps, visible=visible, undo=bpy.ops.ed.undo.poll(), redo=bpy.ops.ed.redo.poll(),
                history=bpy.ops.ed.undo_history.poll(), dirty=bpy.data.is_dirty)
    with (panel.ROOT / 'history.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(info), file=out)
    print('WORKSPACE', info, flush=True)
    assert info['mode'] == 'EDIT_MESH' and C.edit_object == C.active_object
    assert info['modal'] in ([], [live.KNIFE])
    return live.record(stage), info


def switch(workspace, identity):
    note('REQUEST', target=workspace.name, uid=identity[0], current=C.workspace.name)
    assert workspace.session_uid == identity[0] and C.workspace != workspace
    assert bpy.ops.workspace.axismeld_choose_workspace('EXEC_DEFAULT', False, name=workspace.name) == {'FINISHED'}
    yield from panel.settle(16)
    note('ARRIVED', current=C.workspace.name, layout=layout())
    assert layout() == identity, 'Did not reach the original workspace, screen, and view'


def check_old_view(workspace, identity):
    screen, = [s for s in workspace.screens if s.session_uid == identity[1]]
    area, = [a for a in screen.areas if a.as_pointer() == identity[2] and a.type == 'VIEW_3D']
    assert panel.region(area).as_pointer() == identity[3]
    assert area.spaces.active.as_pointer() == identity[4]
    assert area.spaces.active.region_3d.as_pointer() == identity[5]


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    if CASE == 'tool-page' and not C.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from panel.settle(24)
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    source, origin = C.workspace, layout()
    assert not C.screen.is_temporary and not C.screen.show_fullscreen
    if CASE == 'tool-page':
        from bl_ui import space_axismeld_workspaces as ws
        saved = ws._capture(C, C.window)
        target = ws._restore(C, saved, 'Tool page QA')
        yield from panel.settle(35)
        assert C.workspace == target
    else:
        assert bpy.ops.workspace.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from panel.settle(16)
    other, destination = C.workspace, layout()
    if CASE == 'tool-page':
        outline, = (a for a in C.screen.areas if a.type == 'OUTLINER')
        with C.temp_override(area=outline, region=panel.region(outline)):
            assert bpy.ops.screen.axismeld_dock(action='SELECT', index=2) == {'FINISHED'}
        yield from panel.settle(12)
        note('TOOL_PAGE', editor=outline.type, width=panel.region(outline).width,
             height=panel.region(outline).height, active=bool(outline.axismeld_active_view_region))
        assert outline.type == 'VIEW_3D' and not outline.axismeld_active_view_region
        assert len(panel.views(C.window)) == 2 and layout() == destination
    assert other.get('axismeld_maya_layout') == 1 and all(a != b for a,b in zip(origin,destination))
    yield from switch(source, origin)
    name = live.prepare(C.area, cut_face=True)
    yield from panel.settle(12)
    ready, baseline = record('ready')
    original = live.validate(ready, name)
    for page, identity, stage in ((other, destination, 'preflight-away'), (source, origin, 'preflight-return')):
        yield from switch(page, identity)
        row, history = record(stage)
        assert live.validate(row, name) == original and row['ids'] == ready['ids']
        assert all(history[k] == baseline[k] for k in ('window','scene','layer'))
    panel.configure(C.area)
    yield from panel.settle(10)
    assert bpy.ops.ed.undo_push(message=ANCHOR) == {'FINISHED'}
    row, anchor = record('anchor')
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
    row, history = record('preview')
    assert live.validate(row, name, live=True) == original
    copies = int(CASE == 'duplicate')
    if copies:
        yield from tap('D')
        row, history = record('duplicate')
    pending = live.validate(row, name, live=True, copies=copies)
    assert pending[name] == original[name] and history['steps'] == anchor['steps']
    assert not any(history[k] for k in ('undo','redo','history'))
    uid = row['ids']
    assert uid[name] == ready['ids'][name]
    assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / 'before.png')) == {'FINISHED'}

    def check_boundary(state, hist):
        assert all(hist[k] == anchor[k] for k in ('window','scene','layer'))
        assert state['ids'] == uid
        if hist['modal']:
            # The old screen can still own the modal while the new page is visible.
            assert not any(hist[k] for k in ('undo','redo','history'))
            assert hist['steps'] == anchor['steps'] and hist['active'] == anchor['active']
            assert state['meshes'] == pending
            return 'pending'
        cut = len(state['meshes'][name]['faces']) == 3
        current = live.validate(state, name, cut=cut, copies=copies)
        assert all(current[k] == pending[k] for k in pending if k != name)
        if not cut:
            assert current == pending
        changed = cut or copies
        assert (hist['visible'][:-1] if changed else hist['visible']) == anchor['visible']
        assert hist['undo'] and hist['history']
        return 'cut' if cut else 'cancel'

    yield from switch(other, destination)
    away, detached = record('away')
    status = check_boundary(away, detached)
    if CASE == 'tool-page':
        assert status == 'pending' and outline.type == 'VIEW_3D'
    check_old_view(source, origin)
    note('AWAY', status=status)
    yield from switch(source, origin)
    back, restored = record('returned')
    outcome = check_boundary(back, restored)
    if CASE == 'tool-page':
        assert outcome == 'pending'
    assert status == 'pending' or status == outcome
    if outcome == 'pending':
        assert live.validate(back, name, live=True, copies=copies) == pending
        assert layout() == origin and C.window == win and C.area == area
        assert panel.project(area, (0, -2)) == (point[0]-C.region.x, point[1]-C.region.y)
        note('CONTINUE', key='Q')
        yield from tap('Q', ctrl=False)
        back, restored = record('finish-Q')
        outcome = check_boundary(back, restored)
        assert outcome == 'cut', 'Q could not commit the restored pending preview; no further input'
    note('RESOLVED', outcome=outcome)
    assert not restored['modal']
    assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / 'returned.png')) == {'FINISHED'}
    if outcome == 'cut' or copies:
        assert bpy.ops.ed.undo.poll() and bpy.ops.ed.undo('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from panel.settle(12)
        row, hist = record('undo')
        assert live.validate(row, name) == original and hist['visible'] == anchor['visible']
        assert hist['redo'] and bpy.ops.ed.redo.poll()
        assert bpy.ops.ed.redo('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from panel.settle(12)
        row, hist = record('redo')
        assert live.validate(row, name, cut=outcome=='cut', copies=copies) == back['meshes']
        assert hist['visible'] == restored['visible']


def tick():
    try:
        win, = C.window_manager.windows
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('KNIFE_WORKSPACE_OK', flush=True)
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

    fixtures, CASE, mode = sys.argv[-3:]
    sys.path.insert(0, fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live
    assert Path(live.__file__).resolve() == Path(fixtures) / 'axismeld_knife_duplicate_handoff.py'
    assert Path(panel.__file__).resolve() == Path(fixtures) / 'axismeld_panel_isolate_window.py'
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = live.CLEAR_AFTER = False
    live.CUT_FACE = True
    live.CLEAR_AFTER = CASE == "duplicate"
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
