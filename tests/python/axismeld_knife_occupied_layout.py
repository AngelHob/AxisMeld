# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A rejected switch to a workspace fully occupied by another main window must not add a layout."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


SCRIPT = Path(__file__).resolve()
HELPERS = ('axismeld_panel_isolate_window', 'axismeld_knife_duplicate_handoff',
           'axismeld_knife_workspace', 'axismeld_knife_duplicate_sibling')
WARNING = b'Finish or cancel the active cut before switching to this workspace'


def hashes(paths):
    result = {}
    for path in paths:
        with path.open('rb') as f:
            result[path.name] = hashlib.file_digest(f, 'sha256').hexdigest()
    return result


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    paths = [SCRIPT, exe, *(fixtures / (n + '.py') for n in HELPERS)]
    result = dict(passed=False, reproduced=False, hashes=hashes(paths))
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), 'filtered']
    log = root / 'events.log'
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=100))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1700:])
        result['warning'] = data.count(WARNING) == 1
        assert result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
        assert result['hashes'] == hashes(paths) and result['warning']
        assert b'Traceback' not in data and b'Not freed memory blocks' not in data
        assert b'KNIFE_OCCUPIED_COMPLETE' in data and data.rstrip().endswith(b'Blender quit')
        rows = [json.loads(line) for line in (root / 'layouts.jsonl').read_text('utf8').splitlines()]
        assert [r.pop('stage') for r in rows] == ['occupied', 'before', 'blocked', 'committed']
        occupied, before, after, final = rows
        assert occupied == before and final == after
        target = str(before['windows'][1]['workspace'])
        assert len(before['layouts'][target]) == 1
        added = sorted(set(after['screens']) - set(before['screens']))
        expected = json.loads(json.dumps(before))
        expected['screens'] = sorted(expected['screens'] + added)
        expected['layouts'][target] = sorted(expected['layouts'][target] + added)
        result.update(added=added, target=target, reproduced=bool(added) and after == expected,
                      passed=after == before)
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def snapshot(stage, a, b):
    assert len(C.window_manager.windows) == 2 and not a.parent and not b.parent
    assert a.workspace != b.workspace and a.screen != b.screen
    assert a.scene == b.scene and a.view_layer == b.view_layer and not b.modal_operators
    row = dict(stage=stage, screens=sorted(s.session_uid for s in bpy.data.screens),
               layouts={w.session_uid: sorted(s.session_uid for s in w.screens) for w in bpy.data.workspaces},
               windows=[dict(window=w.as_pointer(), workspace=w.workspace.session_uid,
                             screen=w.screen.session_uid, scene=w.scene.session_uid,
                             layer=w.view_layer.as_pointer()) for w in (a, b)])
    with (panel.ROOT / 'layouts.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(row), file=out)
    print('LAYOUTS', stage, row['layouts'][b.workspace.session_uid], flush=True)


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.preferences.view.language = 'en_US'
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    a, = C.window_manager.windows
    assert C.window == a and not a.parent and C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    sibling.target = a.as_pointer()
    # Duplicate BEFORE creating the other window. Otherwise both pages can have spare layouts.
    target, occupied = C.workspace, C.screen
    assert list(target.screens) == [occupied] and not occupied.is_temporary and not occupied.show_fullscreen
    assert bpy.ops.workspace.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from panel.settle(18)
    source, origin = C.workspace, ws.layout()
    assert source != target and source.get('axismeld_maya_layout') == 1
    assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from panel.settle(22)
    b, = (win for win in C.window_manager.windows if win != a)
    assert not b.parent and b.workspace == source and b.screen != a.screen
    sibling.target = b.as_pointer()
    yield from panel.settle(4)
    assert C.window == b
    assert bpy.ops.workspace.axismeld_choose_workspace('EXEC_DEFAULT', False, name=target.name) == {'FINISHED'}
    yield from panel.settle(72)
    assert C.window == b and b.workspace == target and b.screen == occupied
    assert list(target.screens) == [b.screen] and len(panel.views(b)) == 1
    sibling.target = a.as_pointer()
    yield from panel.settle(6)
    assert C.window == a and ws.layout() == origin and len(panel.views(a)) == 1
    snapshot('occupied', a, b)

    area = C.area
    name = live.prepare(area, cut_face=True)
    yield from panel.settle(12)
    assert bpy.ops.ed.undo_push(message='Occupied layout anchor') == {'FINISHED'}
    point = [0, 0]

    def event(key, value='PRESS', **mods):
        a.event_simulate(type=key, value=value, x=point[0], y=point[1], **mods)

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
        event(key, ctrl=ctrl, shift=shift)
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    yield from move(live.HITS[0])
    yield from tap('ONE')
    session = C.space_data.axismeld_isolate_session
    assert session and C.space_data.local_view and list(C.space_data.axismeld_isolate_faces()) == [0]
    ready, anchor = ws.record('isolated')
    original = live.validate(ready, name)
    yield from tap('X', shift=True)
    for xy in live.HITS:
        yield from move(xy)
        event('LEFTMOUSE')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in a.modal_operators] == [live.KNIFE]
    yield from move((0, -2))
    yield from tap('D')
    row, before = ws.record('duplicate')
    pending = live.validate(row, name, copies=1, live=True)
    assert pending[name] == original[name] and before['steps'] == anchor['steps']
    owner, = [op.as_pointer() for op in a.modal_operators]
    assert list(target.screens) == [b.screen] and b.screen == occupied
    snapshot('before', a, b)
    assert bpy.ops.workspace.axismeld_choose_workspace('EXEC_DEFAULT', False, name=target.name) == {'FINISHED'}
    for _ in range(72):
        yield
        assert ws.layout() == origin and C.window == a and b.screen == occupied
        assert [op.as_pointer() for op in a.modal_operators] == [owner]
    snapshot('blocked', a, b)
    current, held = ws.record('blocked')
    assert C.space_data.axismeld_isolate_session == session and list(C.space_data.axismeld_isolate_faces()) == [0]
    assert current['ids'] == row['ids'] and live.validate(current, name, copies=1, live=True) == pending
    assert all(held[k] == before[k] for k in ('window', 'scene', 'layer', 'steps', 'active', 'visible'))
    assert not any(held[k] for k in ('undo', 'redo', 'history'))
    yield from tap('Q', ctrl=False)
    finished, committed = ws.record('finish-Q')
    final = live.validate(finished, name, cut=True, copies=1)
    assert finished['ids'] == row['ids'] and all(final[k] == pending[k] for k in pending if k != name)
    assert committed['visible'][:-1] == before['visible'] and committed['undo']
    snapshot('committed', a, b)
    print('KNIFE_OCCUPIED_COMPLETE', flush=True)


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
    import axismeld_knife_duplicate_sibling as sibling
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    assert all(Path(sys.modules[n].__file__).resolve() == Path(fixtures) / (n + '.py') for n in HELPERS)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = False
    live.CLEAR_AFTER = live.CUT_FACE = True
    ws.C, ws.panel, ws.live, ws.bpy = C, panel, live, bpy
    sibling.C, sibling.panel, sibling.bpy = C, panel, bpy
    sibling.target = None
    sibling.steps = suite()
    bpy.app.timers.register(sibling.tick, first_interval=1.0)
