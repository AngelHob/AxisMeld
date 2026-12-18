# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A custom tool on TWO must not truncate an already active numeric translation."""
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
           '--python', str(SCRIPT), '--', mode]
    log = root / 'events.log'
    binary, source = digest(exe), digest(SCRIPT)
    env = isolated_environment(root)
    status = run_private(cmd, env, log, timeout=120)
    path = root / 'states.jsonl'
    rows = [json.loads(s) for s in path.read_text('utf8').splitlines()] if path.is_file() else []
    data = log.read_bytes()
    stages = ['plain-1', 'plain-12', 'cancelled', 'idle-2', 'bound-1', 'bound-12',
              'premature' if args.baseline else 'confirmed', 'undo']
    if not args.baseline:
        stages += ['idle-NUMPAD_PERIOD', 'idle-NUMPAD_2', 'pad-1', 'decimal', 'pad-1.2', 'pad-cancel']
        stages += [prefix + tail for prefix in ('no-text', 'ctrl') for tail in ('-1', '-handoff', '-undo')]
    ok = (status['foreground'] == status['returncode'] == 0 and status['samples'] > 0
          and data.rstrip().endswith(b'Blender quit') and ('DIGIT_HANDOFF_OK '+mode).encode() in data
          and not any(x in data for x in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
          and [r['stage'] for r in rows] == stages
          and binary == digest(exe) and source == digest(SCRIPT))
    status.update(passed=ok, mode=mode, candidate_passed=ok and not args.baseline,
                  baseline_reproduced=ok and args.baseline, binary=binary, script=source)
    (root / 'result.json').write_text(json.dumps(status, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data[-1600:])
    raise SystemExit(0 if ok else 1)


def wait(n=6):
    for _ in range(n):
        yield


def suite(root, mode):
    import bpy
    from mathutils import Quaternion
    ctx = bpy.context
    win, = ctx.window_manager.windows
    wm = ctx.window_manager
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    xy = [region.x + region.width // 2, region.y + region.height // 2]
    view = region.data
    view.view_rotation = Quaternion((1, 0, 0, 0))
    view.view_location = (0, 0, 0)
    view.view_perspective = 'ORTHO'
    view.view_distance = 12
    area.spaces.active.show_gizmo = False
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(10)
    assert wm.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    starts = wm.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    starts.keymap_items.new('transform.translate', 'F13', 'PRESS')
    wm.keyconfigs.update()
    yield from wait()
    assert ctx.mode == 'OBJECT' and ctx.active_object.type == 'MESH' and len(ctx.selected_objects) == 1
    initial = ctx.active_object.location.copy()
    cube = ctx.active_object.name
    translating = ['TRANSFORM_OT_translate']

    def point():
        assert ctx.active_object.name == cube and ctx.mode == 'OBJECT'
        return ctx.active_object.location.copy()

    def record(label):
        tool = win.workspace.tools.from_space_view3d_mode('OBJECT').idname
        owners = [op.bl_idname for op in win.modal_operators]
        row = dict(stage=label, tool=tool, owners=owners, location=list(point()),
                   distance=(point() - initial).length)
        with (root / 'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(row), file=stream)
        print(row, flush=True)
        return owners, tool

    def tap(key, text='', **mods):
        print('PRESS', key, text, mods, flush=True)
        win.event_simulate(type=key, value='PRESS', x=xy[0], y=xy[1],
                           **mods, **({'unicode': text} if text else {}))
        win.event_simulate(type=key, value='RELEASE', x=xy[0], y=xy[1], **mods)
        yield from wait()

    def move(offset):
        xy[0] = region.x + region.width // 2 + offset
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=xy[0], y=xy[1])
        yield from wait()

    def begin(label):
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.wm.tool_set_by_id(name='builtin.move') == {'FINISHED'}
            assert bpy.ops.ed.undo_push(message='Before numeric ' + label) == {'FINISHED'}
        yield from move(30)
        yield from tap('F13')
        yield from move(150)
        yield from tap('ONE', '1')
        assert record(label + '-1') == (translating, 'builtin.move')
        first = point()
        assert abs((first - initial).length - 1) < 1e-4
        return first

    def type_distance(label):
        first = yield from begin(label)
        yield from tap('TWO', '2')
        return first, point(), record(label + '-12')

    one, twelve, state = yield from type_distance('plain')
    assert state == (translating, 'builtin.move')
    assert abs((twelve - initial).length - 12) < 1e-4
    yield from tap('ESC')
    assert record('cancelled') == ([], 'builtin.move') and point() == initial

    # Do not infer that the override won from the mere presence of a keymap item.
    km = wm.keyconfigs.user.keymaps['Object Mode']
    item = km.keymap_items.new('wm.tool_set_by_id', 'TWO', 'PRESS', head=True)
    item.properties.name = 'builtin.rotate'
    wm.keyconfigs.update()
    yield from wait(10)
    yield from tap('TWO', '2')
    assert record('idle-2') == ([], 'builtin.rotate') and point() == initial

    first, second, state = yield from type_distance('bound')
    assert (first - one).length < 1e-4
    if mode == 'baseline':
        assert state == ([], 'builtin.rotate') and (second - one).length < 1e-4
        assert record('premature') == state
    else:
        assert state == (translating, 'builtin.move') and (second - twelve).length < 1e-4
        yield from tap('Q', 'q')
        assert record('confirmed') == ([], 'builtin.select_box') and (point() - twelve).length < 1e-4
    yield from tap('Z', ctrl=True)
    assert not record('undo')[0] and point() == initial
    if mode == 'baseline':
        return

    # Prove both pad keys are live tools outside numeric input. Simulate a
    # locale where the decimal key produces a comma, as handled by numinput.
    km = wm.keyconfigs.user.keymaps['Object Mode']
    for key, target in [('NUMPAD_PERIOD', 'builtin.rotate'), ('NUMPAD_2', 'builtin.scale')]:
        item = km.keymap_items.new('wm.tool_set_by_id', key, 'PRESS', head=True)
        item.properties.name = target
    item = km.keymap_items.new('wm.tool_set_by_id', 'TWO', 'PRESS', ctrl=True, head=True)
    item.properties.name = 'builtin.scale'
    wm.keyconfigs.update()
    yield from wait(10)
    for key, text, target in [('NUMPAD_PERIOD', ',', 'builtin.rotate'), ('NUMPAD_2', '2', 'builtin.scale')]:
        with ctx.temp_override(window=win, area=area, region=region):
            assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        yield from tap(key, text)
        assert record('idle-' + key) == ([], target) and point() == initial
    yield from begin('pad')
    yield from tap('NUMPAD_PERIOD', ',')
    assert record('decimal') == (translating, 'builtin.move')
    yield from tap('NUMPAD_2', '2')
    assert record('pad-1.2') == (translating, 'builtin.move')
    assert (point() - initial - (one - initial) * 1.2).length < 1e-4
    yield from tap('ESC')
    assert record('pad-cancel') == ([], 'builtin.move') and point() == initial

    # Same physical TWO without text, and an explicit Ctrl+2 with a text payload.
    for label, text, ctrl, target in [('no-text', '', False, 'builtin.rotate'),
                                      ('ctrl', '2', True, 'builtin.scale')]:
        yield from begin(label)
        yield from tap('TWO', text, ctrl=ctrl)
        assert record(label + '-handoff') == ([], target) and (point() - one).length < 1e-4
        yield from tap('Z', ctrl=True)
        assert not record(label + '-undo')[0] and point() == initial


def start():
    import bpy
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    assert not bpy.data.filepath and not bpy.app.background
    prefs = bpy.context.preferences
    prefs.use_preferences_save = prefs.view.show_splash = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    prefs.edit.use_global_undo = True
    mode = sys.argv[-1]
    assert mode in ('baseline', 'candidate')
    steps = suite(root, mode)

    def tick():
        try:
            next(steps)
            return .025
        except StopIteration:
            print('DIGIT_HANDOFF_OK ' + mode, flush=True)
            bpy.ops.wm.quit_blender()
        except BaseException:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(1)
    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    start() if 'bpy' in sys.modules else launch()
