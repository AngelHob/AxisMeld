# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Query cross-window operator repeat eligibility without executing undo or repeat."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


SCRIPT = Path(__file__).resolve()
HELPERS = ('axismeld_panel_isolate_window', 'axismeld_knife_duplicate_handoff',
           'axismeld_knife_duplicate_sibling')
SCREEN = ('redo_last', 'repeat_last', 'repeat_history')
ED = ('undo', 'undo_history', 'undo_redo')
ANCHOR = 'Before adjustable subdivision'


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
        assert result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
        assert result['hashes'] == hashes(paths)
        assert b'Traceback' not in data and b'Not freed memory blocks' not in data
        assert b'KNIFE_REPEAT_COMPLETE' in data and data.rstrip().endswith(b'Blender quit')
        rows = [json.loads(line) for line in (root / 'polls.jsonl').read_text('utf8').splitlines()]
        assert [r['stage'] for r in rows] == ['ready', 'preview', 'released']
        result['polls'] = {r['stage']: r['polls'] for r in rows}
        before, during, after = [r['polls'] for r in rows]
        assert all(before[k] and after[k] for k in SCREEN + ED)
        assert not any(during[k] for k in ED)
        allowed = [k for k in SCREEN if during[k]]
        result.update(allowed=allowed, reproduced='redo_last' in allowed,
                      passed=not allowed)
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def keymap():
    rows = []
    for km in C.window_manager.keyconfigs.user.keymaps:
        for item in km.keymap_items:
            if item.active and (item.idname in {'screen.' + k for k in SCREEN}
                                or item.type in ('F9', 'G')):
                rows.append(dict(map=km.name, operator=item.idname, type=item.type,
                                 value=item.value, shift=item.shift, ctrl=item.ctrl,
                                 alt=item.alt, oskey=item.oskey,
                                 command=getattr(item.properties, 'command', None)))
    (panel.ROOT / 'bindings.json').write_text(json.dumps(rows, indent=2), encoding='utf8')


def record(stage, owner, other):
    assert C.window == other and not C.window.modal_operators and not C.window.parent
    assert C.scene == owner.scene and C.view_layer == owner.view_layer and C.mode == 'EDIT_MESH'
    assert len(C.window_manager.windows) == 2 and not owner.parent and C.screen != owner.screen
    op = C.active_operator
    stack = C.window_manager.undo_stack
    steps = [(s.name, s.type, s.is_substep) for s in stack.steps]
    polls = {name: bool(getattr(bpy.ops.screen, name).poll()) for name in SCREEN}
    polls.update({name: bool(getattr(bpy.ops.ed, name).poll()) for name in ED + ('redo',)})
    polls['subdivide'] = bpy.ops.mesh.subdivide.poll()
    row = dict(stage=stage, polls=polls, mode=C.mode,
               windows=[(w.as_pointer(), w.screen.session_uid) for w in (owner, other)],
               scene=C.scene.session_uid, layer=C.view_layer.as_pointer(),
               active=stack.active_index, steps=steps,
               owner=[(o.bl_idname, o.as_pointer()) for o in owner.modal_operators],
               operator=op.bl_idname if op else None, pointer=op.as_pointer() if op else None,
               cuts=getattr(op.properties, 'number_cuts', None) if op else None,
               registered=[(o.bl_idname, o.as_pointer()) for o in C.window_manager.operators])
    with (panel.ROOT / 'polls.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(row), file=stream)
    print('POLL', row, flush=True)
    assert row['operator'] == 'MESH_OT_subdivide' and row['cuts'] == 1 and polls['subdivide']
    assert (row['operator'], row['pointer']) in row['registered']
    visible = [s[0] for s in steps[:row['active'] + 1] if not s[2]]
    assert visible[-2:] == [ANCHOR, 'Subdivide'], visible
    assert [name for name, _ in row['owner']] == ([live.KNIFE] if stage == 'preview' else [])
    state = live.record(stage)
    assert not state['modal'] and state['active'] == C.edit_object.name
    return ({k: row[k] for k in ('active', 'steps', 'windows', 'scene', 'layer', 'operator',
                                 'pointer', 'cuts')}, state['ids'], state['meshes'])


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.preferences.view.language = 'en_US'
    C.preferences.view.use_translate_interface = False
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    a, = C.window_manager.windows
    assert C.window == a and not a.parent and C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    sibling.target = a.as_pointer()
    assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from panel.settle(22)
    b, = (win for win in C.window_manager.windows if win != a)
    assert not b.parent and b.screen != a.screen and a.view_layer == b.view_layer
    area = C.area
    name = live.prepare(area, cut_face=False)
    yield from panel.settle(12)
    sibling.target = b.as_pointer()
    yield from panel.settle(8)
    assert C.window == b and C.mode == 'EDIT_MESH' and C.edit_object.name == name
    keymap()
    assert bpy.ops.ed.undo_push(message=ANCHOR) == {'FINISHED'}
    assert bpy.ops.mesh.subdivide('EXEC_DEFAULT', True, number_cuts=1) == {'FINISHED'}
    yield from panel.settle(12)
    baseline = record('ready', a, b)
    assert len(baseline[2][name]['faces']) == 5  # Untouched quad plus four triangles.
    sibling.target = a.as_pointer()
    yield from panel.settle(6)
    assert C.window == a and C.area == area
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
    yield from tap('X', shift=True)
    for xy in live.HITS:
        yield from move(xy)
        event('LEFTMOUSE')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in a.modal_operators] == [live.KNIFE]
    yield from move((0, -2))
    owner = [(op.bl_idname, op.as_pointer()) for op in a.modal_operators]
    assert len(owner) == 1 and owner[0][0] == live.KNIFE
    sibling.target = b.as_pointer()
    yield from panel.settle(8)
    assert record('preview', a, b) == baseline
    sibling.target = a.as_pointer()
    yield from panel.settle(6)
    assert C.window == a and C.area == area and [(op.bl_idname, op.as_pointer())
                                                 for op in a.modal_operators] == owner
    yield from tap('ESC', ctrl=False)
    assert not a.modal_operators
    sibling.target = b.as_pointer()
    yield from panel.settle(8)
    assert record('released', a, b) == baseline
    print('KNIFE_REPEAT_COMPLETE', flush=True)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import bmesh

    fixtures, mode = sys.argv[-2:]
    sys.path.insert(0, fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live
    import axismeld_knife_duplicate_sibling as sibling
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    assert all(Path(sys.modules[n].__file__).resolve() == Path(fixtures) / (n + '.py') for n in HELPERS)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = False
    sibling.C, sibling.panel, sibling.bpy = C, panel, bpy
    sibling.target = None
    sibling.steps = suite()
    bpy.app.timers.register(sibling.tick, first_interval=1.0)
