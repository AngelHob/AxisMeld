# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check modal handoffs, undo fidelity and resource drift in one Windows GUI process."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback


_ERRORS = ('# backtrace', 'EXCEPTION_ACCESS_VIOLATION', 'EXCEPTION_STACK_OVERFLOW',
           'Fatal Python error', 'Traceback', 'BLI_assert failed')


def _checked_log(path, success, profile):
    if any(Path(profile).rglob('*.crash.txt')):
        raise RuntimeError('Unexpected local crash report')
    text = path.read_text(encoding='utf8', errors='replace')
    if any(marker in text for marker in _ERRORS) or text.splitlines().count(success) != 1:
        raise RuntimeError(f'Invalid or incomplete replay log: {path.name}')


def _failure(out, profile, state, error):
    """Keep the runner failure local even when no child exit code was returned."""
    import shutil

    record = dict(state, status='FAIL', timeNs=time.time_ns(), error=type(error).__name__,
                  message=str(error), reports=[], lastCompletedRound=0)
    # --console-crash-handler writes the report to stderr, already retained by the
    # launcher in window.log or the checkpoint log. Also keep legacy file reports.
    for path in Path(profile).rglob('*.crash.txt'):
        if path.is_file() and path.resolve().is_relative_to(Path(profile).resolve()):
            target = out / 'diagnostics' / path.relative_to(profile)
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
            except OSError as exc:
                record.setdefault('copyErrors', []).append(str(exc))
            else:
                record['reports'].append(target.relative_to(out).as_posix())
    log = out / 'window.log'
    if log.exists():
        with log.open(encoding='utf8', errors='replace') as stream:
            for line in stream:
                fields = line.split()
                if len(fields) >= 2 and fields[1].isascii() and fields[1].isdigit():
                    if fields[0] == 'ENDURANCE_GRAPHICS':
                        record['pid'] = int(fields[1])
                    elif fields[0] == 'ENDURANCE_ROUND':
                        record['lastStartedRound'] = int(fields[1])
    samples = out / 'samples.jsonl'
    if samples.exists():
        with samples.open(encoding='utf8', errors='replace') as stream:
            for line in stream:
                try:
                    sample = json.loads(line)
                    record.update(pid=sample['pid'], lastCompletedRound=sample['round'],
                                  elapsed=sample['elapsed'])
                except (ValueError, TypeError, KeyError):
                    record['incompleteSample'] = True
                    break
    (out / 'failure.json').write_text(json.dumps(record, indent=2), encoding='utf8')


@contextmanager
def _diagnostics(out, profile, state):
    try:
        yield
    except BaseException as error:
        try:
            _failure(out, profile, state, error)
        except Exception as diagnostic_error:
            print('Unable to preserve all diagnostics:', diagnostic_error, file=sys.stderr)
        raise


def launch():
    import argparse
    import subprocess
    import tempfile
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--seconds', type=int, default=3600)
    parser.add_argument('--min-rounds', type=int, default=3)
    args = parser.parse_args()
    if sys.platform != 'win32' or args.seconds < 1 or args.min_rounds < 1:
        parser.error('Use Windows and positive limits for rounds and duration')
    binary = args.blender.resolve(strict=True)
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).resolve()
    digest = hashlib.sha256(script.read_bytes()).hexdigest()
    with binary.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    state = dict(stage='window', log='window.log', binarySha256=sha, scriptSha256=digest)
    with (tempfile.TemporaryDirectory(prefix='profile-', dir=out) as profile,
          _diagnostics(out, profile, state)):
        env = isolated_environment(profile)
        env.update(AXISMELD_RUN_DIR=str(out), AXISMELD_RUN_SECONDS=str(args.seconds),
                   AXISMELD_MIN_ROUNDS=str(args.min_rounds))
        flags = ['--console-crash-handler', '--offline-mode', '--disable-autoexec', '--python-exit-code', '1']
        command = [str(binary), *flags, '--enable-event-simulate', '--window-geometry', '80', '80', '1420', '850',
                   '--python', str(script)]
        log = out / 'window.log'
        result = run_private(command, env, log, timeout=args.seconds + 180 + 10 * args.min_rounds)
        state['window'] = result
        if result['returncode'] or result['foreground'] or not result['samples']:
            raise SystemExit('Window replay failed; see window.log')
        samples = [json.loads(line) for line in (out / 'samples.jsonl').read_text().splitlines()]
        _checked_log(log, f'ENDURANCE_COMPLETE {len(samples)}', profile)
        assert len(samples) >= args.min_rounds and samples[-1]['elapsed'] >= args.seconds
        assert len({s['pid'] for s in samples}) == 1
        assert all(s['round'] == i for i, s in enumerate(samples, 1))
        copies = sorted(out.glob('check-*.blend'))
        assert len(copies) >= 2
        for path in copies:
            log = path.with_suffix('.log')
            state.update(stage='reopen', log=log.name)
            with log.open('wb') as stream:
                subprocess.run([str(binary), '--background', '--factory-startup', *flags, str(path),
                                '--python', str(script)], env=env, timeout=120, stdout=stream,
                               stderr=subprocess.STDOUT, check=True)
            _checked_log(log, 'REOPEN_PASS ' + path.name, profile)
    with binary.open('rb') as stream:
        assert sha == hashlib.file_digest(stream, 'sha256').hexdigest()
    metrics = describe(samples)
    assert hashlib.sha256(script.read_bytes()).hexdigest() == digest
    result.update(status='PASS', binarySha256=sha, scriptSha256=digest,
                  rounds=len(samples), seconds=samples[-1]['elapsed'], copies=len(copies), metrics=metrics,
                  **{k: sum(s[k] for s in samples) for k in ('handoffs', 'undos', 'redos', 'cancels', 'overlaps')})
    (out / 'summary.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print('AXISMELD_ENDURANCE_PASS', result)


def describe(samples):
    from statistics import median
    # Discard the first fifth only for comparisons. Keep the full run's peaks.
    size = max(1, len(samples) // 5)
    fields = ('privateMiB', 'rssMiB', 'handles', 'gdi', 'user', 'cycleMs', 'switchMs')
    metrics = {}
    for field in fields:
        values = [s[field] for s in samples]
        metrics[field] = dict(first=values[0], peak=max(values), last=values[-1],
                              earlyMedian=median(values[size:size * 2] or values),
                              lateMedian=median(values[-size:]), p95=sorted(values)[int(len(values) * .95)])
    return metrics


def resources():
    import ctypes as c
    from ctypes import wintypes as w

    class Memory(c.Structure):
        _fields_ = [('cb', w.DWORD), ('faults', w.DWORD)] + [
            (name, c.c_size_t) for name in ('peak', 'rss', 'p1', 'p2', 'p3', 'p4', 'page', 'pagePeak', 'private')]

    kernel, user = c.windll.kernel32, c.windll.user32
    kernel.GetCurrentProcess.restype = w.HANDLE
    process = w.HANDLE(kernel.GetCurrentProcess())
    counts = Memory()
    counts.cb = c.sizeof(counts)
    handles = w.DWORD()
    assert c.windll.psapi.GetProcessMemoryInfo(process, c.byref(counts), counts.cb)
    assert kernel.GetProcessHandleCount(process, c.byref(handles))
    return dict(privateMiB=round(counts.private / 1048576, 2), rssMiB=round(counts.rss / 1048576, 2),
                handles=handles.value, gdi=user.GetGuiResources(process, 0), user=user.GetGuiResources(process, 1))


def signature():
    import bpy
    import bmesh
    ob = bpy.context.active_object
    matrix = [round(x, 5) for row in ob.matrix_world for x in row]
    if ob.mode == 'EDIT':
        mesh = bmesh.from_edit_mesh(ob.data)
        points = [[round(x, 5) for x in v.co] for v in mesh.verts]
        edges = [sorted(e.verts[i].index for i in (0, 1)) for e in mesh.edges]
        faces = [[v.index for v in f.verts] for f in mesh.faces]
        selection = [[i for i, elem in enumerate(group) if elem.select]
                     for group in (mesh.verts, mesh.edges, mesh.faces)]
    else:
        mesh = ob.data
        points = [[round(x, 5) for x in v.co] for v in mesh.vertices]
        edges = [sorted(e.vertices) for e in mesh.edges]
        faces = [list(f.vertices) for f in mesh.polygons]
        selection = sorted(o.name for o in bpy.context.selected_objects)
    return dict(matrix=matrix, points=points, edges=sorted(edges), faces=sorted(faces), selection=selection)


def run_session(bpy, out):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    from mathutils import Quaternion
    context = bpy.context
    win = context.window
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    center = (region.x + region.width // 2, region.y + region.height // 2)
    pos = list(center)
    space = area.spaces.active
    space.show_gizmo = False
    view = region.data
    view.view_rotation = Quaternion((1, 0, 0, 0))
    view.view_perspective = 'ORTHO'
    view.view_location = (0, 0, 0)
    view.view_distance = 12
    assert win.workspace.get('axismeld_maya_layout') == 1
    assert context.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    keys = context.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    for key, op in (('F13', 'transform.translate'), ('F14', 'transform.rotate'),
                    ('F15', 'transform.resize'), ('F16', 'mesh.bevel')):
        keys.keymap_items.new(op, key, 'PRESS')
    context.window_manager.keyconfigs.update()
    names = {'Q': 'select_box', 'W': 'move', 'E': 'rotate', 'R': 'scale'}

    def override():
        return context.temp_override(window=win, area=area, region=region)

    def modal():
        return [op.bl_idname for op in win.modal_operators]

    def tool():
        return win.workspace.tools.from_space_view3d_mode(context.mode).idname

    def tap(key, **mods):
        win.event_simulate(type=key, value='PRESS', x=pos[0], y=pos[1], **mods)
        mods.pop('unicode', None)
        win.event_simulate(type=key, value='RELEASE', x=pos[0], y=pos[1], **mods)
        yield .025
        yield .015

    def move(x, y):
        pos[:] = center[0] + x, center[1] + y
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=pos[0], y=pos[1])
        yield .025
        yield .015

    def save(label):
        path = out / f'check-{label}.blend'
        state = signature()
        with override():
            assert not path.exists()
            assert bpy.ops.wm.save_as_mainfile(filepath=str(path), check_existing=False, copy=True) == {'FINISHED'}
        assert signature() == state and not bpy.data.filepath
        path.with_suffix('.json').write_text(json.dumps(state), encoding='utf8')

    yield .4
    with override():
        assert context.active_object and context.active_object.type == 'MESH'
        assert bpy.ops.ed.undo_push(message='Start tool endurance') == {'FINISHED'}
    began = time.monotonic()
    duration = int(os.environ['AXISMELD_RUN_SECONDS'])
    min_rounds = int(os.environ['AXISMELD_MIN_ROUNDS'])
    number = 0
    next_save = 0
    enter_bevel = None
    while True:
        number += 1
        print('ENDURANCE_ROUND', number, flush=True)
        is_mesh = number % 2 == 0
        start = time.monotonic()
        with override():
            assert bpy.ops.object.mode_set(mode='EDIT' if is_mesh else 'OBJECT') == {'FINISHED'}
            if is_mesh:
                bpy.ops.mesh.select_mode(type='EDGE')
                bpy.ops.mesh.select_all(action='SELECT')
        yield .06
        yield from move(80, 10)
        yield from tap('W', unicode='w')
        assert tool() == 'builtin.move' and not modal(), (number, tool(), modal())
        with override():
            assert bpy.ops.ed.undo_push(message='Tool endurance cycle') == {'FINISHED'}
        states = [signature()]
        costs = []
        overlap = number % 5 == 0
        chain = [('F13', 'E'), ('F14', 'R'), ('F15', 'Q')]
        if is_mesh:
            chain.append(('F16', 'W'))
        for key, target in chain:
            yield from move(80, 10)
            yield from tap(key)
            assert len(modal()) == 1, (number, key, tool(), modal())
            yield from move(113, 45)
            preview = signature()
            assert preview != states[-1], (number, key, 'empty edit')
            if key == 'F16' and enter_bevel is None:
                # Native confirmation flushes face selection from the selected edges.
                # Record Enter once on the same input, then replay using the tool key.
                yield from tap('RET')
                assert not modal()
                enter_bevel = signature()
                assert all(enter_bevel[k] == preview[k] for k in preview if k != 'selection')
                yield from tap('Z', ctrl=True)
                assert signature() == states[-1]
                yield from move(80, 10)
                yield from tap(key)
                yield from move(113, 45)
                assert modal() and signature() == preview
            pressed = time.monotonic()
            if key == 'F15' and overlap:
                # While scaling, press W then Q without a frame or release in between.
                for letter, modifier in (('W', 'NONE'), ('Q', 'W')):
                    win.event_simulate(type=letter, value='PRESS', x=pos[0], y=pos[1],
                                       unicode=letter.lower(), key_modifier=modifier)
                yield .03
                yield .015
                assert tool() == 'builtin.select_box' and 'VIEW3D_OT_axismeld_hotbox' in modal(), (number, modal())
                for letter in (('W', 'Q') if is_mesh else ('Q', 'W')):
                    win.event_simulate(type=letter, value='RELEASE', x=pos[0], y=pos[1])
                yield .03
                yield .015
            else:
                yield from tap(target, unicode=target.lower())
                costs.append((time.monotonic() - pressed) * 1000)
            assert tool() == 'builtin.' + names[target] and not modal(), (number, key, target, tool(), modal())
            actual = signature()
            expected = enter_bevel if key == 'F16' else preview
            if actual != expected:
                (out / 'mismatch.json').write_text(json.dumps([expected, actual]), encoding='utf8')
                raise AssertionError((number, key, 'handoff altered preview', [k for k in actual if actual[k] != expected[k]]))
            states.append(actual)

        # An uncommitted operation must not consume the preceding valid edit.
        yield from tap('F13')
        yield from move(-30, 13)
        assert modal() and signature() != states[-1]
        yield from tap('ESC')
        assert not modal() and signature() == states[-1], (number, 'cancel')
        final = start - began >= duration and number >= min_rounds
        if start - began >= next_save or final or number == 2:
            save(number)
            next_save = start - began + 300
        for before in reversed(states[:-1]):
            yield from tap('Z', ctrl=True)
            assert not modal() and signature() == before, (number, 'undo', len(before['points']))
        for after in states[1:]:
            yield from tap('Y', ctrl=True)
            assert not modal() and signature() == after, (number, 'redo')
        for before in reversed(states[:-1]):
            yield from tap('Z', ctrl=True)
            assert not modal() and signature() == before, (number, 'reset undo')
        assert len(context.window_manager.windows) == 1 and context.active_object.mode == ('EDIT' if is_mesh else 'OBJECT')
        now = time.monotonic()
        # Only use wall time to correlate external file timestamps. Durations use the monotonic clock.
        sample = dict(pid=os.getpid(), round=number, wallTimeNs=time.time_ns(),
                      elapsed=round(now - began, 3), cycleMs=round(1000 * (now - start), 2),
                      switchMs=round(max(costs), 2), handoffs=len(chain), undos=len(chain) * 2, redos=len(chain),
                      cancels=1, overlaps=int(overlap), **resources())
        with (out / 'samples.jsonl').open('a', encoding='utf8') as stream:
            stream.write(json.dumps(sample) + '\n')
        if number % 30 == 1:
            print('PROGRESS', sample, flush=True)
        if final:
            print('ENDURANCE_COMPLETE', number, flush=True)
            break


def window(bpy, out):
    import gpu
    print('ENDURANCE_GRAPHICS', os.getpid(), gpu.platform.backend_type_get(), time.time_ns(), flush=True)
    assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.online_access
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']))
    prefs = bpy.context.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.edit.use_global_undo = True
    iterator = run_session(bpy, out)

    def tick():
        try:
            return next(iterator)
        except StopIteration:
            bpy.ops.wm.quit_blender('EXEC_DEFAULT')
        except Exception:
            traceback.print_exc()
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
            assert saved.parent == output and signature() == json.loads(saved.with_suffix('.json').read_text())
            print('REOPEN_PASS', saved.name)
        else:
            window(bpy, output)
