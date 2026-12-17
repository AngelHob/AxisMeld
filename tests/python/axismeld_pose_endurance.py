# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Repeated Edit Armature and Pose transform handoff, menu cancellation and undo in one process."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
import traceback


TOOLS = dict(Q='builtin.select_box', W='builtin.move', E='builtin.rotate', R='builtin.scale')
MODES = ('EDIT_ARMATURE', 'POSE')
MARKER = 'AXISMELD_POSE_ENDURANCE_COMPLETE'


def target(number, mode):
    return 'QWER'[(number - 1 + MODES.index(mode) * 2) % 4]


def displacement(number):
    # Rotate the direction for each key after a full four-key cycle.
    return 80 if (number + (number - 1) // 4) % 2 else -80


def summarize(samples):
    from axismeld_tool_endurance import describe
    # Adapt the legacy summary API without presenting timer waits as tool latencies.
    metrics = describe([dict(row, switchMs=row['observationDelayMs']) for row in samples])
    metrics['observationDelayMs'] = metrics.pop('switchMs')
    return metrics


def validate(samples, rounds):
    assert len(samples) == rounds and rounds > 0, (len(samples), rounds)
    assert len({row['pid'] for row in samples}) == 1
    last_time = last_generation = 0
    seen = set()
    for i, row in enumerate(samples, 1):
        assert row['round'] == i and row['elapsed'] > last_time
        last_time = row['elapsed']
        assert [step['mode'] for step in row['steps']] == list(MODES)
        assert row['observationDelayMs'] == max(s['observationDelayMs'] for s in row['steps'])
        for step in row['steps']:
            assert step['dx'] == displacement(i)
            assert math.isfinite(step['observationDelayMs']) and step['observationDelayMs'] > 0
            seen.add((step['mode'], step['key'], step['dx']))
            assert step['key'] == target(i, step['mode']) and step['tool'] == TOOLS[step['key']]
            assert step['generation'] > last_generation
            last_generation = step['generation']
            assert step['distance'] > 0 and math.isfinite(step['distance'])
            assert step['undos'] == 2 and step['redos'] == 1 and step['remaining'] == []
        assert all(row[k] > 0 for k in ('rssMiB', 'privateMiB', 'handles'))
    every_key = {(mode, key) for mode in MODES for key in TOOLS}
    tools = {(mode, key) for mode, key, _ in seen} == every_key
    directions = seen == {(mode, key, dx) for mode, key in every_key for dx in (-80, 80)}
    assert tools == (rounds >= 4) and directions == (rounds >= 8)
    return dict(allToolsCovered=tools, bothDirectionsPerTool=directions)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--rounds', type=int, default=16)
    args = parser.parse_args()
    if os.name != 'nt' or args.rounds < 1:
        parser.error('Requires Windows private desktop and a positive number of rounds')
    binary = args.blender.resolve(strict=True)
    script = Path(__file__).resolve()
    helpers = script.parent if (script.parent / 'axismeld_monitor_runner.py').is_file() else Path.cwd() / 'tests/python'
    sys.path.insert(0, str(helpers))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(out)
    env.update(AXISMELD_POSE_ROUNDS=str(args.rounds), AXISMELD_POSE_HELPERS=str(helpers))
    log = out / 'window.log'
    cmd = [str(binary), '--factory-startup', '--disable-autoexec', '--offline-mode', '--enable-event-simulate',
           '--window-geometry', '80', '80', '1440', '896', '--python-exit-code', '1', '--python', str(script)]
    report = dict(passed=False, requested=args.rounds, binarySha256=digest(binary), scriptSha256=digest(script))
    try:
        report.update(run_private(cmd, env, log, timeout=120 + 16 * args.rounds))
        text = log.read_text('utf8', errors='replace')
        path = out / 'samples.jsonl'
        samples = [json.loads(line) for line in path.read_text('utf8').splitlines()] if path.exists() else []
        lines = text.rstrip().splitlines()
        report['normalExit'] = bool(lines and lines[-1] == 'Blender quit' and MARKER in lines[:-1])
        report.update(completed=len(samples), exitMemoryWarnings=[line for line in lines
                      if 'not freed memory blocks' in line.lower()])
        if samples:
            report.update(metrics=summarize(samples), elapsed=samples[-1]['elapsed'])
        if (report['returncode'] or report['foreground'] or report['samples'] <= 0 or
                not report['normalExit'] or 'Traceback' in text or 'Error: Python' in text or report['exitMemoryWarnings']):
            print(text[-2000:])
            raise SystemExit('Pose replay failed, see window.log')
        coverage = validate(samples, args.rounds)
        assert report['binarySha256'] == digest(binary) and report['scriptSha256'] == digest(script)
        report.update(passed=True, handoffs=2 * args.rounds, undos=4 * args.rounds,
                      redos=2 * args.rounds, **coverage)
    finally:
        (out / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(MARKER, report, flush=True)


def suite(bpy):
    sys.path.insert(0, os.environ['AXISMELD_POSE_HELPERS'])
    from axismeld_tool_endurance import resources
    from axismeld import hotbox_runtime
    ctx = bpy.context
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
    assert not bpy.app.background and os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.data.filepath
    assert Path(bpy.utils.user_resource('CONFIG')).resolve() == root / 'user/config'
    rounds = int(os.environ['AXISMELD_POSE_ROUNDS'])
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    win = ctx.window
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    x, y = region.x + region.width // 2 - 200, region.y + region.height // 2 - 100

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def event(key, value='PRESS', dx=0, **kwargs):
        if key in TOOLS and value == 'PRESS':
            kwargs['unicode'] = key.lower()
        win.event_simulate(type=key, value=value, x=x + dx, y=y, **kwargs)

    def modal():
        return [op.bl_idname for op in win.modal_operators]

    def tool():
        return win.workspace.tools.from_space_view3d_mode(ctx.mode).idname

    def state():
        # Never reuse bone or object references across native undo or mode changes.
        rig = ctx.active_object
        assert ctx.mode == mode and rig.name == 'PoseEndurance' and rig.select_get()
        assert not rig.animation_data or not rig.animation_data.action
        if mode == 'POSE':
            bones = rig.pose.bones
            active = rig.data.bones.active
            items = [(tuple(b.location), tuple(b.rotation_quaternion), tuple(b.scale), b.select) for b in bones]
        else:
            bones = rig.data.edit_bones
            active = bones.active
            items = [(tuple(b.head), tuple(b.tail), b.roll, b.select, b.select_head, b.select_tail) for b in bones]
        assert len(bones) == 2 and active == (bones[0].bone if mode == 'POSE' else bones[0])
        assert bones[0].select and not bones[1].select
        return (*items, tuple(rig.location), tuple(rig.scale), tuple(rig.rotation_euler))

    def undo():
        event('Z', ctrl=True)
        event('Z', 'RELEASE', ctrl=True)
        yield .16

    yield .3
    assert ctx.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    addon = ctx.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    item = addon.keymap_items.new('transform.translate', 'F13', 'PRESS')
    ctx.window_manager.keyconfigs.update()
    event('MOUSEMOVE', 'NOTHING')
    yield .15
    with override():
        assert bpy.ops.object.armature_add(enter_editmode=True) == {'FINISHED'}
        ctx.active_object.name = 'PoseEndurance'
        bones = ctx.active_object.data.edit_bones
        other = bones.new('Untouched')
        other.head, other.tail = (2, 0, 0), (2, 0, 1)
        bones.active = bones[0]
        for index, bone in enumerate(bones):
            bone.select = bone.select_head = bone.select_tail = index == 0
        del bones, bone, other
    ctx.scene.tool_settings.use_keyframe_insert_auto = False
    start = time.monotonic()
    origins = {}
    for number in range(1, rounds + 1):
        began = time.monotonic()
        records = []
        for mode in MODES:
            key = target(number, mode)
            dx = displacement(number)
            print('BEGIN', number, mode, key, flush=True)
            with override():
                if ctx.mode != mode:
                    assert bpy.ops.object.mode_set(mode='EDIT' if mode == 'EDIT_ARMATURE' else 'POSE') == {'FINISHED'}
                if mode == 'POSE':
                    ctx.active_object.data.bones.active = ctx.active_object.data.bones[0]
                    for index, b in enumerate(ctx.active_object.pose.bones):
                        b.select = index == 0
                    del b
                initial_tool = TOOLS['E'] if key == 'W' else TOOLS['W']
                assert bpy.ops.wm.tool_set_by_id(name=initial_tool, cycle=False) == {'FINISHED'}
            yield .2
            before = state()
            assert before == origins.setdefault(mode, before) and not modal()
            assert tool() == initial_tool
            with override():
                assert bpy.ops.ed.undo_push(message='Pose endurance checkpoint') == {'FINISHED'}
            event('MOUSEMOVE', 'NOTHING')
            yield .1
            event('F13')
            event('F13', 'RELEASE')
            yield .1
            event('MOUSEMOVE', 'NOTHING', dx)
            yield .1
            preview = state()
            distance = math.dist(preview[0][0], before[0][0])
            assert distance > 0 and preview[1:] == before[1:] and modal() == ['TRANSFORM_OT_translate'], (
                number, mode, preview, before, modal())
            assert preview[0][2:] == before[0][2:]
            if mode == 'POSE':
                assert preview[0][1] == before[0][1]
            else:
                head = [v - u for u, v in zip(before[0][0], preview[0][0])]
                tail = [v - u for u, v in zip(before[0][1], preview[0][1])]
                assert math.dist(head, tail) <= 1e-5, (number, mode, head, tail)
            queued = time.monotonic()
            event(key, dx=dx)
            yield .12
            observed_ms = round((time.monotonic() - queued) * 1000, 2)
            assert tool() == TOOLS[key] and 'VIEW3D_OT_axismeld_hotbox' in modal() and state() == preview, (
                number, mode, key, tool(), modal(), state(), preview)
            previous = hotbox_runtime._generation
            event('LEFTMOUSE', dx=dx, key_modifier=key)
            yield .15
            generation = hotbox_runtime._generation
            assert generation > previous and 'VIEW3D_OT_axismeld_hotbox' in modal(), (key, modal())
            event('LEFTMOUSE', 'RELEASE', dx, key_modifier=key)
            event(key, 'RELEASE', dx)
            yield .16
            assert tool() == TOOLS[key] and not modal() and state() == preview, (key, modal(), tool())
            yield from undo()
            assert state() == before and not modal(), ('undo', number, mode, state(), before)
            with override():
                assert bpy.ops.ed.redo() == {'FINISHED'}
            yield .18
            assert state() == preview and not modal(), ('redo', number, mode, state(), preview)
            yield from undo()
            assert state() == before and not modal(), ('reset', number, mode, state(), before)
            records.append(dict(mode=mode, key=key, tool=TOOLS[key], distance=distance,
                                generation=generation, dx=dx, observationDelayMs=observed_ms,
                                undos=2, redos=1, remaining=modal()))
        row = dict(round=number, elapsed=round(time.monotonic() - start, 3), pid=os.getpid(),
                   cycleMs=round((time.monotonic() - began) * 1000, 2),
                   observationDelayMs=max(step['observationDelayMs'] for step in records),
                   steps=records, **resources())
        with (root / 'samples.jsonl').open('a', encoding='utf8') as output:
            output.write(json.dumps(row) + '\n')
        print('ROUND', number, row['elapsed'], row['privateMiB'], flush=True)
    addon.keymap_items.remove(item)
    ctx.window_manager.keyconfigs.update()
    with override():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    yield .2
    assert not modal() and ctx.mode == 'OBJECT'
    print(MARKER, flush=True)


def main():
    import bpy
    bpy.context.preferences.use_preferences_save = False
    bpy.context.preferences.view.show_splash = False
    bpy.context.preferences.edit.use_global_undo = True
    steps = suite(bpy)

    def tick():
        try:
            return next(steps)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except Exception:
            traceback.print_exc()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(1)

    bpy.app.timers.register(tick, first_interval=1)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    main() if 'bpy' in sys.modules else launch()
