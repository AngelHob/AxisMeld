# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Trace native Repeat Last after a safe Maya Delete and a change of viewport."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--window-helper', type=Path)
    parser.add_argument('--route', choices=('g', 'operator'), default='g')
    parser.add_argument('--baseline', action='store_true', help='Require a repeat that deletes an excluded face')
    parser.add_argument('--safe-next', action='store_true', help='Repeat a confirmed delete on a safe edge')
    args = parser.parse_args()
    if args.safe_next and args.baseline:
        parser.error('Use --safe-next on a candidate only')
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    window = (args.window_helper or SCRIPT.with_name('axismeld_delete_impact_window.py')).resolve(strict=True)
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    mode = 'baseline' if args.baseline else ('safe' if args.safe_next else 'candidate')
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', args.route, str(window), str(helper), mode, 'filtered']
    result = dict(route=args.route, mode=mode, passed=False, candidate_passed=False, baseline_reproduced=False,
                  window=digest(window), binary=digest(exe), script=digest(SCRIPT), helper=digest(helper),
                  grid=digest(fixtures / 'axismeld_isolate_loop_events.py'))
    log = root / 'events.log'
    try:
        result.update(run_private(cmd, env, log, timeout=180))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2500:])
        records = [json.loads(line) for line in (root / 'states.jsonl').read_text('utf8').splitlines()]
        seen = [r for r in records if r['stage'] == 'checked']
        result.update(cases=[r['case'] for r in seen], failures=[r['case'] for r in seen if not r['ok']])
        ok = (result['foreground'] == result['returncode'] == 0 and result['samples'] > 0
              and result['cases'] == [args.route] and not result['failures']
              and all(r['mode'] == mode for r in records)
              and all((root / (r['case']+'.png')).stat().st_size > 0 for r in seen)
              and ('DELETE_REPEAT_OK ' + mode).encode() in data and b'Traceback' not in data
              and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
        result.update(passed=ok, candidate_passed=ok and not args.baseline,
                      baseline_reproduced=ok and args.baseline)
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(stage, **kwargs):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(stage=stage, mode=MODE, **kwargs)), file=f)
    print(stage, kwargs.get('case'), kwargs.get('ok'), flush=True)



def press(win, key, xy):
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type=key, value=value, x=xy[0], y=xy[1])
        yield from panel.settle(3)
    yield from panel.settle(12)


def history():
    rows = [(op.bl_idname, sorted(op.bl_options)) for op in C.window_manager.operators]
    last = next((name for name, flags in reversed(rows)
                 if 'REGISTER' in flags and 'DEPENDS_ON_CURSOR' not in flags), None)
    record('history', recent=rows[-6:], last=last)
    return last


def same_mesh(a, b):
    return all(a['stable'][k] == b['stable'][k] for k in ('vertices', 'edges', 'faces', 'attrs', 'hidden'))


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    C.preferences.edit.use_global_undo = True
    yield from panel.settle()
    yield from panel.split(win)
    left, right = panel.views(win)

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        m91.setup()
        C.tool_settings.mesh_select_mode = (False, True, False)
    for area in (left, right):
        with context(area):
            panel.configure(area)
            C.space_data.overlay.show_text = True
    yield from panel.settle(12)
    configs = C.window_manager.keyconfigs
    keys = [(item.idname, item.value, item.repeat) for item in configs.active.keymaps['Screen'].keymap_items
            if item.active and item.type == 'G' and not (item.ctrl or item.shift or item.alt or item.oskey)]
    record('bindings', preset=configs.active.name, keys=keys, route=ROUTE)
    assert configs.active.name == 'AxisMeld_Maya_2026' and ('screen.repeat_last', 'PRESS', True) in keys

    def hover(area):
        r = panel.region(area)
        xy = (r.x+r.width//2, r.y+r.height//2)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=xy[0], y=xy[1])
        return xy

    with context(right):
        base.select((6, 7))
        assert bpy.ops.ed.undo_push(message='Before safe Delete') == {'FINISHED'}
        initial = panel.state()
    if MODE == 'safe':
        with context():
            assert C.space_data.axismeld_restore_faces((0, 1, 7, 8, 13))
        yield from panel.settle(12)
        with context(right):
            base.select((6, 7))
    xy = hover(left if MODE == 'safe' else right)
    yield from panel.settle()
    yield from press(win, 'DEL', xy)
    if MODE == 'safe':
        with context():
            assert same_mesh(panel.state(), initial)
        yield from press(win, 'RET', xy)
    with context(right):
        safe = panel.state()
        last = history()
        record('safe', state=safe)
        attrs = safe['stable']['attrs']
        assert sorted(attrs['FACE']) == [i for i in range(100, 114) if i != 106]
        assert last in {'MESH_OT_axismeld_m3_delete_components', 'mesh.axismeld_m3_delete_components'}, last
    scope = tuple(i for i, tag in enumerate(attrs['FACE']) if tag in (100, 101, 107, 108))
    with context():
        assert C.space_data.axismeld_restore_faces(scope)
    yield from panel.settle(12)
    with context(right):
        endpoints = (101, 109) if MODE == 'safe' else (102, 110)
        base.select(tuple(sorted(attrs['POINT'].index(i) for i in endpoints)))
    xy = hover(left)
    yield from panel.settle(10)
    with context():
        before = panel.state()
        counts = tuple(C.space_data.axismeld_isolate_counts())
        assert tuple(C.space_data.axismeld_isolate_faces()) == scope and counts == (4, 13, 0, 0, 0)
        assert len(before['selection']['EDGE']) == 1 and history() == last
        assert bpy.ops.screen.repeat_last.poll()
        record('target', state=before, scope=scope, counts=counts)
        assert bpy.ops.screen.screenshot(filepath=str(ROOT/'target.png')) == {'FINISHED'}

    calls = []
    code = MESH_OT_axismeld_m3_delete_components.execute.__code__

    def trace(frame, event, value):
        if frame.f_code is code and event in ('call', 'return'):
            op = frame.f_locals['self']
            ctx = frame.f_locals['context']
            calls.append(dict(event=event, x=getattr(ctx.area, 'x', None), repeat=op.options.is_repeat,
                              repeat_last=op.options.is_repeat_last, confirmation=bool(op.confirmation),
                              result=sorted(value) if isinstance(value, set) else None))

    assert sys.getprofile() is None
    outer = None
    sys.setprofile(trace)
    try:
        if ROUTE == 'g':
            yield from press(win, 'G', xy)
        else:
            with context():
                outer = sorted(bpy.ops.screen.repeat_last('EXEC_DEFAULT', True))
            yield from panel.settle(14)
    finally:
        sys.setprofile(None)
    with context():
        after = panel.state()
        kept = after['stable']['attrs']['FACE']
        missing = sorted(set(attrs['FACE']) - set(kept))
        mask = tuple(C.space_data.axismeld_isolate_faces() or ())
        record('repeat', route=ROUTE, outer=outer, calls=calls, missing=missing, state=after, mask=mask)
        assert bpy.ops.screen.screenshot(filepath=str(ROOT/(ROUTE+'.png'))) == {'FINISHED'}
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from panel.settle(14)
    with context():
        restored = panel.state()
        executed = ([c['event'] for c in calls] == ['call', 'return']
                    and all(c['repeat_last'] and not c['repeat'] and c['x'] == left.x for c in calls))
        leak = (missing == [101, 102] and len(kept) == 11 and same_mesh(restored, safe))
        blocked = (after == before and mask == scope and same_mesh(restored, initial))
        if MODE == 'safe':
            ok = (executed and calls[0]['confirmation'] and calls[-1]['result'] == ['FINISHED']
                  and missing == [100, 101] and len(kept) == 11 and same_mesh(restored, safe))
        else:
            expected = ['FINISHED'] if MODE == 'baseline' else ['CANCELLED']
            ok = executed and calls[-1]['result'] == expected and (leak if MODE == 'baseline' else blocked)
        record('checked', case=ROUTE, ok=ok, executed=executed, leak=leak, blocked=blocked, restored=restored)
        assert ok, (calls, missing, leak, blocked)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('DELETE_REPEAT_OK', MODE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import importlib.util
    import bmesh
    import bpy

    ROUTE, window, helper, MODE, flag = sys.argv[-5:]
    from axismeld.modeling_common_ops import MESH_OT_axismeld_m3_delete_components
    assert flag == 'filtered' and MODE in ('baseline', 'candidate', 'safe')
    directory = str(Path(helper).parent)
    sys.path.insert(0, directory)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as m91

    assert all(Path(m.__file__).resolve().parent == Path(directory) for m in (panel, m91))
    assert not bpy.app.timers.is_registered(panel.tick)
    ROOT, C = panel.ROOT, bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    # M91 normally populates these globals only when launched as the main script.
    m91.C, m91.bpy = C, bpy
    spec = importlib.util.spec_from_file_location('window_fixture', window)
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    base.C, base.bmesh, base.panel = C, bmesh, panel
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
