# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Preserve redo of a keyframe when reusing an unchanged time bookmark."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
A, B = (30, 60, 'Take A'), (80, 93, 'Take B')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows with assertions')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private, isolated_environment
    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    mode = 'baseline' if args.baseline else 'candidate'
    result = dict(mode=mode, passed=False, reproduced=False, binary=digest(exe), script=digest(SCRIPT))
    try:
        cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--window-geometry', '60', '60', '1480', '880', '--python-exit-code', '1',
               '--python', str(SCRIPT), '--', mode]
        result.update(run_private(cmd, isolated_environment(root), log, timeout=100))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2000:])
        rows = [json.loads(line) for line in (root / 'states.jsonl').read_text('utf8').splitlines()]
        assert result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
        assert ('BOOKMARK_HISTORY_OK ' + mode).encode() in data and data.rstrip().endswith(b'Blender quit')
        assert not any(v in data for v in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
        stages = ['animated', 'undo-key', 'revisit']
        if not args.baseline:
            stages += ['redo-key', 'change', 'undo-range', 'redo-range']
        assert [r['stage'] for r in rows] == stages
        result.update(reproduced=args.baseline, passed=not args.baseline)
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')


def wait(n=6):
    for _ in range(n):
        yield


def timeline():
    area, = [a for a in C.window.screen.areas if a.ui_type == 'TIMELINE']
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(area=area, region=region)


def snapshot(stage, expected_range, expected_keys):
    with timeline():
        scene = C.scene
        stack = C.window_manager.undo_stack
        data = C.active_object.animation_data
        bag = anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot)
        keys = [(f.data_path, f.array_index, *p.co) for f in bag.fcurves for p in f.keyframe_points]
        preview = scene.use_preview_range, scene.frame_preview_start, scene.frame_preview_end
        markers = [(m.name, m.frame) for m in scene.timeline_markers]
        state = dict(index=stack.active_index, redo=bpy.ops.ed.redo.poll(),
                     steps=[(s.name, s.type, s.is_substep) for s in stack.steps])
        row = dict(stage=stage, history=state, preview=preview, markers=markers, keys=keys,
                   frame=scene.frame_current, subframe=scene.frame_subframe)
        with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(row), file=stream)
        print(stage, row, flush=True)
        assert preview == (True, *expected_range[:2])
        assert markers == [('[AM+31f] Take A', 30), ('[AM+14f] Take B', 80)]
        assert keys == [('location', 0, 33., 1.), ('location', 0, 52., 3.)][:expected_keys]
        return state


def apply(entry):
    start, end, name = entry
    with timeline():
        return bpy.ops.action.axismeld_frame_bookmark(
            'EXEC_REGION_WIN', True, start=start, end=end, name=name, owner=str(C.scene.session_uid))


def history(op):
    with timeline():
        assert op() == {'FINISHED'}
    yield from wait()


def suite():
    yield from wait()
    C.preferences.edit.use_global_undo = True
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(8)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(18)
    scene = C.scene
    scene.lock_frame_selection_to_range = False
    scene.use_preview_range = True
    scene.frame_preview_start, scene.frame_preview_end = A[:2]
    for first, last, name in (A, B):
        scene.timeline_markers.new(f'[AM+{last-first+1}f] {name}', frame=first)
    with timeline():
        for frame, value in ((33, 1.), (52, 3.)):
            C.active_object.location.x = value
            assert C.active_object.keyframe_insert(data_path='location', index=0, frame=frame)
            assert bpy.ops.ed.undo_push(message=f'Key at {frame}') == {'FINISHED'}
    yield from wait()
    animated = snapshot('animated', A, 2)
    yield from history(bpy.ops.ed.undo)
    C.scene.frame_set(84, subframe=.5)
    prior = snapshot('undo-key', A, 1)
    assert prior['redo'] and prior['steps'] == animated['steps'] and C.scene.frame_subframe == .5
    assert apply(A) == {'FINISHED'}
    yield from wait()
    jumped = snapshot('revisit', A, 1)
    assert C.scene.frame_current == 30 and C.scene.frame_subframe == 0.
    if MODE == 'baseline':
        assert not jumped['redo'] and jumped['index'] == prior['index'] + 1
        assert jumped['steps'] != animated['steps']
        return
    assert jumped == prior
    assert apply(A) == {'CANCELLED'}
    yield from history(bpy.ops.ed.redo)
    assert snapshot('redo-key', A, 2) == animated
    C.scene.frame_set(84, subframe=.5)
    assert apply(B) == {'FINISHED'}
    yield from wait()
    changed = snapshot('change', B, 2)
    assert C.scene.frame_current == 84 and C.scene.frame_subframe == .5
    assert changed['index'] == animated['index'] + 1 and not changed['redo']
    yield from history(bpy.ops.ed.undo)
    back = snapshot('undo-range', A, 2)
    assert back['index'] == animated['index'] and back['redo']
    yield from history(bpy.ops.ed.redo)
    assert snapshot('redo-range', B, 2) == changed


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('BOOKMARK_HISTORY_OK', MODE, flush=True)
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    from bpy_extras import anim_utils
    C, MODE = bpy.context, sys.argv[-1]
    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert os.environ.get('AXISMELD_TEST_DESKTOP') and MODE in ('baseline', 'candidate')
    assert not bpy.app.background and not bpy.data.filepath and not C.preferences.filepaths.use_scripts_auto_execute
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
