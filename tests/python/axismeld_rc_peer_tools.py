# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two main windows share an edit tool, but only A owns the unfinished Knife."""

import argparse
import json
from pathlib import Path
import sys


SCRIPT = Path(__file__).resolve()
WELD = 'tool.mesh_target_weld'
QUAD = 'tool.mesh_poly_build'
STAGES = ['anchor', 'preview', 'blocked', 'switched', 'owner', 'commit', 'undo', 'redo']


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    from axismeld_knife_repeat_guard import hashes, HELPERS

    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    files = [exe, SCRIPT, *(SCRIPT.with_name(n + '.py') for n in HELPERS)]
    result = dict(passed=False, hashes=hashes(files))
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', 'filtered']
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=120))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2000:])
        assert result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
        assert b'Traceback' not in data and b'Not freed memory blocks' not in data
        assert b'RC_PEER_TOOLS_PASS' in data and data.rstrip().endswith(b'Blender quit')
        rows = (root / 'windows.jsonl').read_text('utf8').splitlines()
        result['stages'] = [json.loads(line)['stage'] for line in rows]
        assert result['stages'] == STAGES and result['hashes'] == hashes(files)
        result['passed'] = True
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')


def focus(win):
    sibling.target = win.as_pointer()
    yield from panel.settle()
    assert C.window == win


def send(key, value='PRESS', **mods):
    C.window.event_simulate(type=key, value=value, x=point[0], y=point[1], **mods)


def move(xy):
    x, y = panel.project(C.area, xy)
    assert 20 < x < C.region.width - 20 and 20 < y < C.region.height - 20
    point[:] = x + C.region.x, y + C.region.y
    send('MOUSEMOVE', 'NOTHING')
    yield from panel.settle(4)


def tap(key, *, ctrl=False, shift=False):
    if ctrl:
        send('LEFT_CTRL', ctrl=True)
    if shift:
        send('LEFT_SHIFT', ctrl=ctrl, shift=True)
    send(key, ctrl=ctrl, shift=shift)
    send(key, 'RELEASE', ctrl=ctrl, shift=shift)
    if shift:
        send('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
    if ctrl:
        send('LEFT_CTRL', 'RELEASE')
    yield from panel.settle(10)


def peer_command(win, command, key, expected, **mods):
    # Observe the real shortcut's Python return, including a failed dispatch.
    # An unbound key leaving the scene unchanged must never count as rejection.
    from bl_operators.axismeld import WM_OT_axismeld_command
    code = WM_OT_axismeld_command.invoke.__code__
    calls = []

    def observe(frame, event, result):
        if event == 'return' and frame.f_code is code:
            op = frame.f_locals['self']
            calls.append((C.window.as_pointer(), op.command, result))

    assert C.window == win and sys.getprofile() is None
    sys.setprofile(observe)
    try:
        yield from tap(key, **mods)
    finally:
        sys.setprofile(None)
    print('PEER_COMMAND', key, calls, flush=True)
    assert calls == [(win.as_pointer(), command, {expected})], calls


def suite():
    from axismeld import adapter
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    wm = C.window_manager
    assert wm.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    a, = wm.windows
    sibling.target = a.as_pointer()
    assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from panel.settle(22)
    b, = (w for w in wm.windows if w != a)
    assert C.window == a and not a.parent and not b.parent and a.screen != b.screen
    assert a.workspace == b.workspace and a.view_layer == b.view_layer
    name = live.prepare(C.area, cut_face=False)
    yield from focus(b)
    panel.configure(C.area)
    # Only the negative control needs a fixture key. Quad Draw uses the preset.
    item = wm.keyconfigs.user.keymaps['Mesh'].keymap_items.new('wm.axismeld_command', 'F20', 'PRESS')
    item.properties.command = WELD
    yield from panel.settle()
    assert adapter.available(C, WELD)[0]
    C.space_data.shading.show_xray = True
    yield from panel.settle()
    assert not adapter.available(C, WELD)[0]
    assert bpy.ops.ed.undo_push(message='Peer tools before Knife') == {'FINISHED'}

    def record(stage, *, cut=False):
        assert len(wm.windows) == 2 and a.workspace == b.workspace and a.scene == b.scene
        assert a.view_layer == b.view_layer and a.view_layer.objects.active == C.edit_object
        row = live.record(stage)
        stack = wm.undo_stack
        history = [(s.name, s.type, s.is_substep) for s in stack.steps]
        owners = [[(op.bl_idname, op.as_pointer()) for op in w.modal_operators] for w in (a, b)]
        state = dict(stage=stage, windows=[(w.as_pointer(), w.screen.session_uid) for w in (a, b)],
                     current=C.window.as_pointer(), workspace=C.workspace.session_uid,
                     mode=C.mode, active=row['active'], tool=row['tool'], owners=owners,
                     index=stack.active_index, steps=history, undo=bpy.ops.ed.undo.poll())
        with (panel.ROOT / 'windows.jsonl').open('a', encoding='utf8') as out:
            print(json.dumps(state), file=out)
        print('PEER_STATE', state, flush=True)
        assert C.mode == 'EDIT_MESH' and row['active'] == name and row['mask'] == [False, False, True]
        assert list(row['meshes']) == [name] and not owners[1]
        live.proof(row['meshes'][name], cut)
        return state, (row['ids'], row['meshes'])

    base, original = record('anchor')
    assert base['owners'] == [[], []]
    yield from focus(a)
    assert not C.space_data.shading.show_xray
    yield from move(live.HITS[0])
    yield from tap('X', ctrl=True, shift=True)
    for xy in live.HITS:
        yield from move(xy)
        send('LEFTMOUSE')
        yield from panel.settle(2)
        send('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in a.modal_operators] == [live.KNIFE]
    yield from move((0, -2))
    yield from focus(b)
    yield from move((0, 0))
    preview, data = record('preview')
    assert data == original and preview['tool'] == 'builtin.knife' and not preview['undo']
    assert [op for op, _ in preview['owners'][0]] == [live.KNIFE]
    assert all(preview[k] == base[k] for k in ('windows', 'workspace', 'index', 'steps'))
    assert C.space_data.shading.show_xray and not adapter.available(C, WELD)[0]
    yield from peer_command(b, WELD, 'F20', 'CANCELLED')
    assert record('blocked') == (dict(preview, stage='blocked'), original) and C.space_data.shading.show_xray
    C.space_data.shading.show_xray = False
    yield from panel.settle()
    assert adapter.available(C, QUAD)[0]
    yield from peer_command(b, QUAD, 'Q', 'FINISHED', ctrl=True, shift=True)
    switched = dict(preview, stage='switched', tool='builtin.axismeld_quad_draw')
    assert record('switched') == (switched, original)
    yield from focus(a)
    assert record('owner') == (dict(switched, stage='owner', current=a.as_pointer()), original)
    yield from tap('RET')
    commit, final = record('commit', cut=True)
    assert commit['owners'] == [[], []] and commit['undo'] and final[0] == original[0]
    assert commit['index'] == base['index'] + 1
    assert commit['steps'][:commit['index']] == base['steps'][:base['index'] + 1]
    yield from focus(b)
    yield from move((0, 0))
    yield from tap('Z', ctrl=True)
    undone, restored = record('undo')
    assert restored == original and undone['index'] == base['index'] and undone['owners'] == [[], []]
    assert bpy.ops.ed.redo.poll()
    yield from tap('Y', ctrl=True)
    redone, restored = record('redo', cut=True)
    assert restored == final and redone['owners'] == [[], []]
    assert redone['index'] == commit['index'] and redone['steps'] == commit['steps']
    print('RC_PEER_TOOLS_PASS', flush=True)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import bmesh
    sys.path.insert(0, str(SCRIPT.parent))
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live
    import axismeld_knife_duplicate_sibling as sibling
    assert not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    point = [0, 0]
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    sibling.C, sibling.panel, sibling.bpy = C, panel, bpy
    sibling.target = None
    sibling.steps = suite()
    bpy.app.timers.register(sibling.tick, first_interval=1.0)
