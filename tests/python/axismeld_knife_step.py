# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise a non-default Knife step on both sides of a live Ctrl+D."""
import argparse
import hashlib
import json
from pathlib import Path
import sys


SCRIPT = Path(__file__).resolve()
STAGES = ['initial', 'preview', 'duplicate', 'continued', 'finish-Q', 'undo', 'redo']


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--fixtures', default=SCRIPT.parent, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--case', choices=('step', 'switch'), default='step')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    tests = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(tests))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    env = isolated_environment(root)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1']
    if args.case == 'switch':
        env['AXISMELD_TEST_SUITE'] = 'tool-switch'
        helpers = [tests / 'axismeld_tool_switch_events.py']
        cmd += ['--factory-startup', '--python', str(helpers[0])]
        marker = b'AXISMELD_TOOL_SWITCH_PASS'
    else:
        helpers = [tests / 'axismeld_knife_duplicate_handoff.py', tests / 'axismeld_panel_isolate_window.py']
        cmd += ['--python', str(SCRIPT), '--', str(tests), 'filtered']
        marker = b'KNIFE_STEP_OK'
    result = dict(case=args.case, hashes={}, passed=False)
    try:
        for path in [exe, SCRIPT, *helpers]:
            with path.open('rb') as stream:
                result['hashes'][path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        result.update(run_private(cmd, env, log, timeout=150))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1600:])
        if args.case == 'step':
            result['stages'] = [json.loads(s)['stage'] for s in (root / 'states.jsonl').read_text('utf8').splitlines()]
            assert result['stages'] == STAGES
            result['hover'] = json.loads((root / 'hover.json').read_text('utf8'))
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and marker in data and b'Traceback' not in data and b'ERROR runtime property' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def shot(name):
    path = panel.ROOT / (name + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    return path


def hover(pointer):
    import numpy as np
    image = bpy.data.images.load(str(shot('hover')), check_existing=False)
    try:
        width, height = image.size
        pixels = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        pixels = pixels.reshape(height, width, 4)
        x, y = panel.project(C.area, live.HITS[0])
        x, y = x + C.region.x, y + C.region.y
        w = round(6 * C.preferences.system.ui_scale)

        def count(i, j):
            r, g, b = pixels[j-w:j+w, i-w:i+w, :3].transpose(2, 0, 1)
            return int(((r < .15) & (g > .65) & (b > .65)).sum())

        row = dict(step='QUARTER', pointer=list(pointer), target=[x, y],
                   marker=count(x, y), unsnapped=count(x, pointer[1]))
        (panel.ROOT / 'hover.json').write_text(json.dumps(row), encoding='utf8')
        assert abs(y - pointer[1]) > 2*w and row['marker'] >= 4 and row['unsnapped'] == 0, row
    finally:
        bpy.data.images.remove(image)


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    assert not C.preferences.view.use_axismeld_blender_ui
    name = live.prepare(C.area, cut_face=True)
    C.space_data.show_gizmo = True
    C.preferences.themes[0].user_interface.gizmo_secondary = (0, 1, 1)
    yield from panel.settle(12)
    pos = [0, 0]

    def send(key, value='PRESS', **mods):
        C.window.event_simulate(type=key, value=value, x=pos[0], y=pos[1], **mods)

    def move(xy, dx=0, ctrl=False):
        x, y = panel.project(C.area, xy)
        r = C.region
        assert 20 < x + dx < r.width - 20 and 20 < y < r.height - 20
        pos[:] = r.x + x + dx, r.y + y
        send('MOUSEMOVE', 'NOTHING', ctrl=ctrl)
        yield from panel.settle(6)

    def tap(key, ctrl=True, shift=False):
        if ctrl:
            send('LEFT_CTRL', ctrl=True)
        if shift:
            send('LEFT_SHIFT', ctrl=True, shift=True)
        send(key, ctrl=ctrl, shift=shift, **({} if ctrl else dict(unicode=key.lower())))
        send(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            send('LEFT_SHIFT', 'RELEASE', ctrl=True)
        if ctrl:
            send('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    def click(ctrl=False):
        send('LEFTMOUSE', ctrl=ctrl)
        yield from panel.settle(2)
        send('LEFTMOUSE', 'RELEASE', ctrl=ctrl)
        yield from panel.settle(5)
        assert [op.bl_idname for op in C.window.modal_operators] == [live.KNIFE]

    first = live.record('initial')
    initial = live.validate(first, name)
    assert bpy.ops.ed.undo_push(message='Before stepped Knife') == {'FINISHED'}
    yield from move((0, 0))
    yield from tap('X', shift=True)
    tool = C.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    assert tool.idname == 'builtin.knife'
    props = tool.operator_properties('mesh.knife_tool')
    assert props.axismeld_snap_step == 'HALF' and not props.axismeld_snap_first
    props.axismeld_snap_step = 'QUARTER'
    props.axismeld_snap_first = True
    yield from move((-2, -.72), -5)
    hover(pos)
    yield from click()
    yield from move(live.HITS[1])
    yield from click()
    assert live.validate(live.record('preview'), name, live=True) == initial
    yield from tap('D')
    row = live.record('duplicate')
    copies = live.validate(row, name, copies=1, live=True)
    assert copies[name] == initial[name] and first['ids'][name] == row['ids'][name]
    shot('duplicate')
    send('LEFT_CTRL', ctrl=True)
    yield from move((2, .72), -5, ctrl=True)
    yield from click(ctrl=True)
    send('LEFT_CTRL', 'RELEASE')
    yield from move((0, -2))
    continued = live.record('continued')
    assert continued['ids'] == row['ids']
    assert live.validate(continued, name, copies=1, live=True) == copies
    yield from tap('Q', ctrl=False)
    committed = live.record('finish-Q')
    shot('finish-Q')
    assert committed['ids'] == row['ids']
    final = live.validate(committed, name, cut=True, copies=1)
    assert all(final[k] == copies[k] for k in copies if k != name)
    yield from tap('Z')
    assert live.validate(live.record('undo'), name) == initial
    yield from tap('Y')
    assert live.validate(live.record('redo'), name, cut=True, copies=1) == final
    print('KNIFE_STEP_OK', flush=True)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import bmesh
    sys.path.insert(0, sys.argv[-2])
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live

    C = bpy.context
    assert sys.argv[-1] == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.bpy, live.bmesh, live.panel, live.C, live.ROOT = bpy, bmesh, panel, C, panel.ROOT
    live.CONTROL = live.CONTINUE_CUT = live.ESCAPE = False
    live.CLEAR_AFTER = live.CUT_FACE = True
    live.HITS = ((-2, -1), (0, .55), (2, 1))
    live.steps = suite()
    bpy.app.timers.register(live.tick, first_interval=1.0)
