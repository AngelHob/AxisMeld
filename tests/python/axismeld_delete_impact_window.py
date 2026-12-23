# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check Maya delete impact on a shared boundary in a real isolated viewport."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
WEST = (0, 1, 7, 8)
BASE = ('edge', 'point')
CASES = ('cancel', 'stale', *BASE, 'safe', 'exec')


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true', help='Require the original immediate boundary deletion')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    mode = 'baseline' if args.baseline else 'candidate'
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), mode, 'filtered']
    result = dict(mode=mode, passed=False, candidate_passed=False, baseline_reproduced=False,
                  binary=digest(exe), script=digest(SCRIPT), helper=digest(helper),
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
              and result['cases'] == list(BASE if args.baseline else CASES) and not result['failures']
              and all(r['mode'] == mode for r in records)
              and all((root / (r['case']+'.png')).stat().st_size > 0 for r in seen)
              and ('DELETE_IMPACT_OK ' + mode).encode() in data and b'Traceback' not in data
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


def select(target):
    data = C.edit_object.data
    bm = bmesh.from_edit_mesh(data)
    bm.select_history.clear()
    bm.faces.active = None
    for seq in (bm.faces, bm.edges, bm.verts):
        for item in seq:
            if item.select:
                item.select_set(False)
    if len(target) == 1:
        elem = list(bm.verts)[target[0]]
    else:
        ids = {v: i for i, v in enumerate(bm.verts)}
        elem, = (e for e in bm.edges if tuple(sorted(ids[v] for v in e.verts)) == target)
    elem.select_set(True)
    bm.select_history.add(elem)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)


def snapshot():
    state = panel.state()
    view = C.space_data
    assert tuple(view.axismeld_isolate_faces()) == WEST
    assert tuple(view.axismeld_isolate_counts()) == (4, 14, 0, 0, 0)
    return state


def mark():
    data = C.edit_object.data
    bm = bmesh.from_edit_mesh(data)
    list(bm.verts)[23].co.z = .25
    bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    C.preferences.edit.use_global_undo = True
    yield from panel.settle()
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    left, right = areas = panel.views(win)

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        m91.setup()
        C.preferences.view.language = 'en_US'
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    for area in areas:
        with context(area):
            panel.configure(area)
            C.space_data.overlay.show_text = True
    yield from panel.settle(14)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.81 * r.width, 1.6 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    with context():
        initial = panel.state()['stable']
    faces = list(map(tuple, initial['faces']))
    edges = [tuple(sorted(e)) for e in initial['edges']]
    assert faces == m91.FACES and initial['vertices'] == m91.POINTS and len(edges) == 37

    r = panel.region(left)
    xy = dict(x=r.x+r.width//2, y=r.y+r.height//2)
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from panel.settle()
    for case in BASE if MODE == 'baseline' else CASES:
        target = {'point': (10,), 'safe': (1, 9)}.get(case, (2, 10))
        modal = MODE == 'candidate' and case not in ('safe', 'exec')
        unchanged = case in ('cancel', 'stale')
        with context():
            if C.space_data.local_view:
                assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False) == {'FINISHED'}
            C.tool_settings.mesh_select_mode = (False, False, True)
            assert bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action='DESELECT') == {'FINISHED'}
            data = C.edit_object.data
            bm = bmesh.from_edit_mesh(data)
            list(bm.faces)[0].select_set(True)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)
            assert C.space_data.axismeld_restore_faces(WEST)
        yield from panel.settle(10)
        with context(right):
            assert not C.space_data.local_view
            C.tool_settings.mesh_select_mode = (len(target) == 1, len(target) == 2, False)
            select(target)
        yield from panel.settle()
        with context():
            before = snapshot()
            assert before['selection'] == dict(POINT=list(target), FACE=[],
                                               EDGE=[] if case == 'point' else [edges.index(target)])
            assert bpy.ops.ed.undo_push(message='Before '+case) == {'FINISHED'}
            if unchanged:
                mark()
                assert bpy.ops.ed.undo_push(message='Marker '+case) == {'FINISHED'}
            pending = snapshot()
            route = 'EXEC_DEFAULT' if case == 'exec' else 'INVOKE_DEFAULT'
            status = bpy.ops.mesh.axismeld_m3_delete_components(route, True)
            record('invoke', case=case, route=route, status=sorted(status), target=target, state=pending)
        yield from panel.settle(12)
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT/(case+'.png'))) == {'FINISHED'}
        assert status == ({'RUNNING_MODAL'} if modal else {'FINISHED'}), (case, status)
        if modal:
            with context():
                assert snapshot() == pending
            if case == 'stale':
                with context(right):
                    select((10, 18))
                with context():
                    pending = snapshot()
                    assert pending['selection'] == dict(POINT=[10, 18], EDGE=[edges.index((10, 18))], FACE=[])
                    record('changed', case=case, state=pending)
            for value in ('PRESS', 'RELEASE'):
                win.event_simulate(type='ESC' if case == 'cancel' else 'RET', value=value, **xy)
                yield from panel.settle(3)
            yield from panel.settle(10)
        with context():
            after = snapshot() if unchanged else panel.state()
            kept = after['stable']['attrs']['FACE']
            lost = sorted(set(range(100, 114)) - set(kept))
            outside = [i for i in lost if i-100 not in WEST]
            record('result', case=case, state=after, lost=lost, outside=outside)
            expected = [] if unchanged else {'point': [101, 102, 108, 109], 'safe': [100, 101]}.get(case, [101, 102])
            assert lost == expected and len(kept) == 14-len(expected), (case, lost, kept)
            if unchanged:
                assert after == pending
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from panel.settle(14)
        with context():
            restored = panel.state()['stable']
            ok = all(restored[k] == initial[k] for k in ('vertices', 'edges', 'faces', 'attrs', 'hidden'))
            record('checked', case=case, ok=ok, restored=restored)
            assert ok, case


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('DELETE_IMPACT_OK', MODE, flush=True)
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
    import bmesh
    import bpy

    helper, MODE, flag = sys.argv[-3:]
    assert flag == 'filtered' and MODE in ('baseline', 'candidate')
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
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
