# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare queued tool handoffs to Enter and replay the edit history in one Windows session."""
from collections import Counter
import hashlib
from itertools import permutations
import json
import os
from pathlib import Path
import sys
import time
import traceback

TOOLS = {'Q': 'select_box', 'W': 'move', 'E': 'rotate', 'R': 'scale'}
PAIRS = tuple(permutations(TOOLS, 2))
STAGES = ('cut', 'empty', 'extrude', 'inset')
EMPTY = ('idle', 'one-point', 'local-undo', 'escape')
KNIFE = 'MESH_OT_knife_tool'
HOTBOX = 'VIEW3D_OT_axismeld_hotbox'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checkpoints(rounds):
    return {1, max(1, rounds // 2), rounds}


def check_reference(states):
    """Catch regressions shared by native Enter and the handoff path."""
    sizes = ((4, 4, 1), (6, 7, 2), (12, 20, 10), (18, 32, 16))
    elements = ('vertices', 'edges', 'faces')
    for stage, (state, expected) in enumerate(zip(states, sizes, strict=True)):
        assert state['matrix'] == states[0]['matrix'] and state['mode'] == [False, False, True], stage
        assert tuple(len(state[k]) for k in elements) == expected, stage
        assert len({tuple(v[0]) for v in state['vertices']}) == expected[0], stage
        assert not any(row[2] for k in elements for row in state[k]), stage
        selected = [loop for loop, active, _ in state['faces'] if active]
        assert len(selected) == (1 if stage == 0 else 2), stage
        assert all(p[2] == (1 if stage >= 2 else 0) for loop in selected for p in loop), stage


def launch():
    import argparse
    import subprocess
    import tempfile
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    from axismeld_tool_endurance import describe

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--rounds', default=120, type=int)
    args = parser.parse_args()
    if sys.platform != 'win32' or args.rounds < 1:
        parser.error('Use Windows and a positive number of rounds')
    binary = args.blender.resolve(strict=True)
    script = Path(__file__).resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    binary_sha, script_sha = digest(binary), digest(script)
    with tempfile.TemporaryDirectory(dir=out) as temp:
        env = isolated_environment(temp)
        env.update(AXISMELD_RUN_DIR=str(out), AXISMELD_ROUNDS=str(args.rounds))
        flags = ['--offline-mode', '--disable-autoexec', '--python-exit-code', '1']
        cmd = [str(binary), *flags, '--enable-event-simulate', '--window-geometry',
               '80', '80', '1420', '860', '--python', str(script)]
        log = out / 'window.log'
        start = time.monotonic()
        result = run_private(cmd, env, log, timeout=120 + args.rounds * 10)
        result.update(binarySha256=binary_sha, scriptSha256=script_sha, wallSeconds=round(time.monotonic() - start, 3))
        (out / 'window-result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        text = log.read_text(encoding='utf8', errors='replace')
        if (result['returncode'] or result['foreground'] or 'MODELING_COMPLETE' not in text or
                'Traceback' in text or 'BLI_assert failed' in text):
            print(text[-1500:])
            raise SystemExit('Window replay failed')
        samples = [json.loads(s) for s in (out / 'samples.jsonl').read_text(encoding='utf8').splitlines()]
        assert len(samples) == args.rounds and len({s['pid'] for s in samples}) == 1
        assert all(s['round'] == i and s['undos'] == 6 and s['redos'] == 3 for i, s in enumerate(samples, 1))
        coverage = {stage: Counter(s['switches'][stage] for s in samples) for stage in STAGES}
        if args.rounds % 24 == 0:
            assert Counter(s['empty'] for s in samples) == {case: args.rounds // len(EMPTY) for case in EMPTY}
            expected = {a + b + '-' + order: args.rounds // 24 for a, b in PAIRS for order in (a + b, b + a)}
            assert all(counts == expected for counts in coverage.values())
        copies = sorted(out.glob('check-*.blend'))
        assert {p.stem for p in copies} == {'check-' + str(n) for n in checkpoints(args.rounds)}
        for path in copies:
            log = path.with_suffix('.log')
            with log.open('wb') as stream:
                subprocess.run([str(binary), '--background', '--factory-startup', *flags, str(path),
                                '--python', str(script)], env=env, timeout=120, stdout=stream,
                               stderr=subprocess.STDOUT, check=True)
            assert 'REOPEN_PASS ' + path.name in log.read_text(encoding='utf8', errors='replace')
    assert binary_sha == digest(binary) and script_sha == digest(script)
    result.update(status='PASS', seconds=samples[-1]['elapsed'], rounds=len(samples), copies=len(copies),
                  pid=samples[0]['pid'],
                  metrics=describe(samples), combinations=coverage, emptyCases=Counter(s['empty'] for s in samples),
                  handoffs=len(samples) * len(STAGES), undos=sum(s['undos'] for s in samples),
                  redos=sum(s['redos'] for s in samples))
    (out / 'summary.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print('AXISMELD_MODELING_ENDURANCE_PASS', result['rounds'], result['seconds'], result['handoffs'])


def geometry():
    """Compare coordinates instead of transient BMesh indices. Keep the face winding."""
    import bmesh
    import bpy
    ctx = bpy.context
    assert ctx.mode == 'EDIT_MESH' and ctx.active_object.type == 'MESH'
    bm = bmesh.from_edit_mesh(ctx.active_object.data)

    def point(v):
        return [round(c, 5) for c in v.co]

    def loop(face):
        points = [point(v) for v in face.verts]
        return min(points[i:] + points[:i] for i in range(len(points)))

    return dict(mode=list(ctx.tool_settings.mesh_select_mode),
                matrix=[round(x, 5) for row in ctx.active_object.matrix_world for x in row],
                vertices=sorted([point(v), v.select, v.hide] for v in bm.verts),
                edges=sorted([sorted(map(point, e.verts)), e.select, e.hide] for e in bm.edges),
                faces=sorted([loop(f), f.select, f.hide] for f in bm.faces))


def run_session(bpy, out, status):
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    import bmesh
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from mathutils import Quaternion, Vector
    from axismeld_tool_endurance import resources

    # Startup may replace every area. Acquire the viewport only after the workspace is active.
    ctx = bpy.context
    deadline = time.monotonic() + 10
    while not ctx.window or ctx.window.workspace.get('axismeld_maya_layout') != 1:
        if time.monotonic() >= deadline:
            raise RuntimeError('AxisMeld workspace did not become active')
        yield .1
    yield .5
    win = ctx.window
    assert win.workspace.get('axismeld_maya_layout') == 1
    assert ctx.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    pointer = [0, 0]
    total = int(os.environ['AXISMELD_ROUNDS'])

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def modal():
        return [op.bl_idname for op in win.modal_operators]

    def tool():
        return win.workspace.tools.from_space_view3d_mode(ctx.mode).idname

    def event(key, value='PRESS', **mods):
        win.event_simulate(type=key, value=value, x=pointer[0], y=pointer[1], **mods)

    def settle():
        yield .024
        yield .012

    def tap(key, **mods):
        event(key, **mods)
        mods.pop('unicode', None)
        event(key, 'RELEASE', **mods)
        yield from settle()

    def move(x, y):
        pos = location_3d_to_region_2d(region, region.data, Vector((x, y, 0)))
        assert pos is not None and 0 < pos.x < region.width and 0 < pos.y < region.height
        pointer[:] = region.x + round(pos.x), region.y + round(pos.y)
        event('MOUSEMOVE', 'NOTHING')
        yield from settle()

    def same(expected, label):
        actual = geometry()
        if actual != expected:
            data = dict(label=label, expected=expected, actual=actual)
            (out / 'mismatch.json').write_text(json.dumps(data), encoding='utf8')
            raise AssertionError((label, [k for k in actual if expected[k] != actual[k]]))

    def knife():
        yield from move(0, .58)
        if status['round'] % 2 == 0:
            # K belongs to the virtual time slider. Without a drag it must not
            # scrub, switch tools, or consume the following Multi-Cut shortcut.
            previous_tool = tool()
            previous_frame = ctx.scene.frame_current_final
            before = geometry()
            yield from tap('K', unicode='k')
            assert not modal() and tool() == previous_tool, (tool(), previous_tool, modal())
            assert ctx.scene.frame_current_final == previous_frame
            same(before, 'time slider tap')
            status['timeSliderTaps'] = status.get('timeSliderTaps', 0) + 1
        event('LEFT_CTRL', ctrl=True)
        event('LEFT_SHIFT', ctrl=True, shift=True)
        event('X', ctrl=True, shift=True)
        event('X', 'RELEASE', ctrl=True, shift=True)
        event('LEFT_SHIFT', 'RELEASE', ctrl=True)
        event('LEFT_CTRL', 'RELEASE')
        yield from settle()
        assert tool() == 'builtin.knife' and not modal(), (tool(), modal())

    def click(x, y):
        yield from move(x, y)
        event('LEFTMOUSE')
        yield .025
        event('LEFTMOUSE', 'RELEASE')
        yield from settle()
        assert modal() == [KNIFE], modal()

    def stroke(y):
        yield from click(-2, y)
        yield from click(2, y)
        yield from move(.2, 2)  # A third, unconfirmed preview point.

    def finish(stage):
        if number == 0:
            yield from tap('RET')
            assert not modal(), modal()
            return
        # Stagger the four phases, but cover every ordered pair and both release orders.
        slot = (number - 1 + (0, 7, 13, 19)[STAGES.index(stage)]) % 24
        first, second = PAIRS[slot // 2]
        release = second + first if slot % 2 else first + second
        status['switches'][stage] = first + second + '-' + release
        pressed = time.monotonic()
        event(first, unicode=first.lower())
        event(second, unicode=second.lower(), key_modifier=first)
        yield from settle()
        expected = 'builtin.' + TOOLS[second]
        owners = modal()
        assert tool() == expected and owners.count(HOTBOX) == 1 and set(owners) <= {
            HOTBOX, HOTBOX + '_release_guard'}, ('key-down', expected, tool(), owners)
        costs.append((time.monotonic() - pressed) * 1000)
        for key in release:
            event(key, 'RELEASE')
        yield from settle()
        assert tool() == expected and not modal(), ('key-up', expected, tool(), modal())

    keys = ctx.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    keys.keymap_items.new('mesh.extrude_region_move', 'F18', 'PRESS')
    keys.keymap_items.new('mesh.inset', 'F17', 'PRESS')
    ctx.window_manager.keyconfigs.update()
    with override():
        obj = ctx.active_object
        assert obj and obj.type == 'MESH'
        obj.data.clear_geometry()
        obj.data.from_pydata([(-2, -2, 0), (2, -2, 0), (2, 2, 0), (-2, 2, 0)], [], [(0, 1, 2, 3)])
        obj.data.update()
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.wm.tool_set_by_id(name='builtin.select_box')
        area.spaces.active.show_gizmo = False
        region.data.view_rotation = Quaternion((1, 0, 0, 0))
        region.data.view_location = Vector((0, 0, 0))
        region.data.view_distance = 10
        region.data.view_perspective = 'ORTHO'
    yield .32
    original = geometry()
    assert len(original['faces']) == 1 and original['faces'][0][1]
    with override():
        assert bpy.ops.ed.undo_push(message='Original selected quad') == {'FINISHED'}
    reference = [original]
    for number in range(total + 1):
        started = time.monotonic()
        if number == 1:
            began = started
        status.clear()
        status.update(round=number, pid=os.getpid(), switches={}, phase='cut', undos=0, redos=0)
        costs = []
        same(original, 'initial quad')
        yield from knife()
        yield from stroke(0)
        same(original, 'knife preview')
        yield from finish('cut')
        split = geometry()
        assert (len(split['vertices']), len(split['edges']), len(split['faces'])) == (6, 7, 2)
        bm = bmesh.from_edit_mesh(ctx.active_object.data)
        middle, = [e for e in bm.edges if len(e.link_faces) == 2]
        assert all(abs(v.co.y) < .02 and abs(abs(v.co.x) - 2) < .01 for v in middle.verts)
        assert abs(sum(f.calc_area() for f in bm.faces) - 16) < .001 and all(len(f.verts) == 4 for f in bm.faces)
        del bm, middle
        if number:
            same(reference[1], 'cut vs Enter')
            status['phase'] = 'empty'
            # Rotate the empty case between blocks so a key pair is not tied to a single cancellation.
            case = EMPTY[((number - 1) + (number - 1) // 24) % len(EMPTY)]
            status['empty'] = case
            yield from knife()
            if case == 'one-point':
                yield from click(-2, 1)
                yield from move(2, 1)
            elif case in {'local-undo', 'escape'}:
                yield from stroke(1)
                if case == 'local-undo':
                    yield from tap('Z', ctrl=True)
                    assert modal() == [KNIFE], modal()
                else:
                    yield from tap('ESC')
                    assert not modal()
            yield from finish('empty')
            same(split, 'empty preview changed the cut')

        status['phase'] = 'extrude'
        yield from move(.1, .7)
        yield from tap('F18')
        assert len(modal()) == 1 and 'extrude' in modal()[0].lower(), modal()
        yield from tap('Z', unicode='z')
        yield from tap('ONE', unicode='1')
        preview = geometry()['vertices']
        assert len(preview) > 6 and max(v[0][2] for v in preview) > .5
        yield from finish('extrude')
        extrusion = geometry()
        assert len(extrusion['vertices']) > 6 and max(v[0][2] for v in extrusion['vertices']) == 1
        if number:
            same(reference[2], 'extrude vs Enter')

        status['phase'] = 'inset'
        yield from move(1.4, .4)
        yield from tap('F17')
        assert modal() == ['MESH_OT_inset'], modal()
        yield from move(1.15, .4)
        assert len(geometry()['vertices']) > len(extrusion['vertices'])
        yield from finish('inset')
        inset = geometry()
        assert len(inset['faces']) > len(extrusion['faces'])
        if number:
            same(reference[3], 'inset vs Enter')
        else:
            reference.extend((split, extrusion, inset))
            (out / 'reference.json').write_text(json.dumps(reference), encoding='utf8')
            check_reference(reference)
        if number in checkpoints(total):
            status['phase'] = 'save'
            path = out / f'check-{number}.blend'
            with override():
                assert bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, check_existing=False) == {'FINISHED'}
            assert not bpy.data.filepath
            same(inset, 'save copy')
            path.with_suffix('.json').write_text(json.dumps(inset), encoding='utf8')

        # No undo pushes between the three edits. Detect empty extra steps and merged edits.
        backward = list(reversed(reference[:-1]))
        for key, states in (('Z', backward), ('Y', reference[1:]), ('Z', backward)):
            for expected in states:
                action = 'redos' if key == 'Y' else 'undos'
                status['phase'] = action
                yield from tap(key, ctrl=True)
                assert not modal(), modal()
                same(expected, action)
                status[action] += 1
        if number:
            now = time.monotonic()
            assert len(costs) == len(STAGES)
            status.update(phase='complete', elapsed=round(now - began, 3), cycleMs=round(1000 * (now - started), 2),
                          switchMs=round(max(costs), 2), **resources())
            with (out / 'samples.jsonl').open('a', encoding='utf8') as stream:
                stream.write(json.dumps(status) + '\n')
            if number == 1 or number % 30 == 0:
                print('MODELING_ROUND', number, status['elapsed'], flush=True)
    print('MODELING_COMPLETE', total, flush=True)


def window(bpy, out):
    import gpu
    print('ENDURANCE_GRAPHICS', os.getpid(), gpu.platform.backend_type_get(), time.time_ns(), flush=True)
    assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']))
    prefs = bpy.context.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.show_tooltips = False
    prefs.edit.use_global_undo = True
    status = {'phase': 'setup'}
    iterator = run_session(bpy, out, status)

    def tick():
        try:
            return next(iterator)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except Exception:
            traceback.print_exc()
            try:
                (out / 'failure.json').write_text(json.dumps(status, indent=2), encoding='utf8')
                print('MODELING_FAILURE', status, flush=True)
            finally:
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(1)

    bpy.app.timers.register(tick, first_interval=1.5)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    if 'bpy' not in sys.modules:
        launch()
    else:
        import bpy
        output = Path(os.environ['AXISMELD_RUN_DIR'])
        if bpy.app.background:
            saved = Path(bpy.data.filepath).resolve()
            assert saved.parent == output and geometry() == json.loads(saved.with_suffix('.json').read_text('utf8'))
            print('REOPEN_PASS', saved.name)
        else:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            window(bpy, output)
