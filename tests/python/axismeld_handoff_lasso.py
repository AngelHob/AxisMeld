# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check Shift-free SET lasso handoff, mouse release and one native Undo."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows and assertions required')
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    root.mkdir(parents=True, exist_ok=False)
    mode = 'baseline' if args.baseline else 'candidate'
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1420', '900', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), mode, 'filtered']
    log = root / 'events.log'
    binary = digest(exe)
    env = isolated_environment(root)
    status = run_private(cmd, env, log, timeout=120)
    path = root / 'states.jsonl'
    rows = [json.loads(s) for s in path.read_text('utf8').splitlines()] if path.is_file() else []
    data = log.read_bytes()
    ok = (status['foreground'] == status['returncode'] == 0 and status['samples'] > 0
          and data.rstrip().endswith(b'Blender quit') and ('LASSO_HANDOFF_OK '+mode).encode() in data
          and not any(x in data for x in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
          and [r['stage'] for r in rows] == [case+'-'+s for case in ('line', 'triangle')
                                             for s in ('drag', 'key', 'release', 'undo')]
          and binary == digest(exe))
    status.update(passed=ok, mode=mode, candidate_passed=ok and not args.baseline,
                  baseline_reproduced=ok and args.baseline, binary=binary, script=digest(SCRIPT),
                  helpers={k: digest(fixtures / ('axismeld_'+k+'.py')) for k in
                           ('panel_isolate_window', 'isolate_loop_events')})
    (root / 'result.json').write_text(json.dumps(status, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data[-1800:])
    raise SystemExit(0 if ok else 1)


def suite():
    yield from panel.settle(12)
    win, = C.window_manager.windows
    area, = panel.views(win)
    region = panel.region(area)
    wm = C.window_manager
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    C.preferences.edit.use_global_undo = True

    def context():
        return C.temp_override(window=win, area=area, region=region)

    with context():
        grid.setup()
        C.tool_settings.mesh_select_mode = (True, False, False)
        panel.configure(area)
        C.space_data.shading.show_xray = True
    km = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    key = km.keymap_items.new('view3d.select_lasso', 'F14', 'PRESS')
    key.properties.mode = 'SET'
    key.properties.use_smooth_stroke = False
    wm.keyconfigs.update()
    yield from panel.settle(12)

    def event(key, value, **mods):
        win.event_simulate(type=key, value=value, x=px, y=py, **mods)

    def tap(key, **mods):
        event(key, 'PRESS', **mods)
        event(key, 'RELEASE', **mods)
        yield from panel.settle(6)

    def read():
        with context():
            state = panel.state()
        assert state['stable']['vertices'] == grid.POINTS
        assert list(map(tuple, state['stable']['faces'])) == grid.FACES
        return state['selection']

    def checkpoint(label, selection, tool, owners):
        now = read()
        active = win.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname
        modals = [op.bl_idname for op in win.modal_operators]
        row = dict(stage=case+'-'+label, points=pixels, actual=now, expected=selection,
                   tool=active, modal=modals, mode=MODE)
        with (panel.ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(row), file=stream)
        assert now == selection and active == tool and modals == owners, row

    for case in ('line', 'triangle'):
        with context():
            assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box', cycle=False) == {'FINISHED'}
            assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
            assert bpy.ops.ed.undo_push(message='Lasso empty control') == {'FINISHED'}
            empty = read()
            assert empty == dict(POINT=[], EDGE=[], FACE=[])
            if case == 'line':
                assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
                assert bpy.ops.ed.undo_push(message='Lasso full sentinel') == {'FINISHED'}
        yield from panel.settle(6)
        initial = read()
        if case == 'line':
            assert initial['POINT'] == list(range(24))
            pixels = [panel.project(area, (x, 1.6)) for x in (-2, -1, 0, 1, 2)]
            assert len(set(y for _, y in pixels)) == 1
            target, switch = 'builtin.move', 'W'
            result, undo = (empty, initial) if MODE == 'baseline' else (initial, empty)
        else:
            x, y = panel.project(area, (-.5, 0.))
            step = (panel.project(area, (.5, 0.))[0]-x)*2//5
            assert step >= 12
            pixels = [(x-step, y-step), (x, y-step), (x+step, y-step),
                      (x, y+step), (x-step, y-step)]
            target, switch = 'builtin.rotate', 'E'
            result, undo = dict(POINT=[11], EDGE=[], FACE=[]), empty
        assert all(30 < u < region.width-30 and 30 < v < region.height-30 for u, v in pixels)
        px, py = region.x+pixels[0][0], region.y+pixels[0][1]
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)
        yield from tap('F14')
        event('LEFTMOUSE', 'PRESS')
        yield from panel.settle(2)
        for u, v in pixels[1:]:
            px, py = region.x+u, region.y+v
            event('MOUSEMOVE', 'NOTHING')
            yield from panel.settle(3)
        checkpoint('drag', initial, 'builtin.select_box', ['VIEW3D_OT_select_lasso'])
        yield from tap(switch)
        checkpoint('key', result, target, [])
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(6)
        checkpoint('release', result, target, [])
        yield from tap('Z', ctrl=True)
        checkpoint('undo', undo, target, [])


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('LASSO_HANDOFF_OK', MODE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
    import bmesh
    import bpy

    fixtures, MODE, flag = sys.argv[-3:]
    assert MODE in ('baseline', 'candidate') and flag == 'filtered'
    sys.path.insert(0, fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as grid
    C = bpy.context
    assert not bpy.app.timers.is_registered(panel.tick) and not C.preferences.filepaths.use_scripts_auto_execute
    grid.C, grid.bpy, grid.bmesh = C, bpy, bmesh
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1)
