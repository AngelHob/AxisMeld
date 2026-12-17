# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private-window loop cut on a strip and closed rings with zero, one or two missing faces."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
CASES = ('strip', 'gap1', 'gap2', 'full', 'gap1_multi', 'ordinary')
ROUTES = ('exec', 'mouse')
WARNING = b'Loop cut would cross an excluded face'
SECTION = ((0, 2), (1.75, 1.5), (2.5, 0), (1.4, -1.75), (-.3, -2),
           (-1.6, -1.4), (-2.5, .2), (-1.55, 1.65))


def runs(case, route):
    return [(c, r) for c in CASES if case in ('all', c) for r in ROUTES if route in ('both', r)]


def fixture(case, mode):
    baseline = mode == 'baseline'
    if case == 'strip':
        return (m91.POINTS, m91.FACES, m91.MASK, m91.seed('ring', 'west'),
                tuple(range(7 if baseline else 3)))
    points = [(x, y, z) for y in (-1.4, 1.4) for x, z in SECTION]
    faces = [(i, (i+1) % 8, (i+1) % 8 + 8, i+8) for i in range(8)]
    gap = {'gap1': {4}, 'gap1_multi': {4}, 'gap2': {3, 4}, 'full': set(), 'ordinary': set()}[case]
    scope = tuple(i for i in range(8) if i not in gap)
    targets = tuple(range(8)) if baseline else scope
    if mode == 'protected' and gap == {4}:
        targets = ()
    return points, faces, scope if case != 'ordinary' else (), (0, 8), targets


def coord(p):
    return tuple(round(v, 5) for v in p)


def edge(a, b):
    return tuple(sorted((a, b)))


def ring(vs):
    return min(tuple(vs[i:] + vs[:i]) for i in range(len(vs)))


def pairs(values):
    return zip(values, values[1:] + values[:1])


def shape(points, faces, edges, selected):
    return dict(vertices=sorted(points), faces=sorted(faces), edges=sorted(edges),
                selected=sorted(selected))


def expected(points, faces, targets, cuts=1):
    verts = list(map(coord, points))
    output, selected, splits = [], [], {}
    for i in targets:
        a, b, c, d = faces[i]
        for u, v in ((a, d), (b, c)):
            start, end = edge(u, v)
            splits[start, end] = [coord([x+(y-x)*j/(cuts+1) for x, y in zip(verts[start], verts[end])])
                                  for j in range(1, cuts+1)]

    def inserted(u, v):
        values = splits.get(edge(u, v), [])
        return values if u < v else values[::-1]

    for i, ids in enumerate(faces):
        a, b, c, d = ids
        if i in targets:
            lo = [verts[a], *inserted(a, d), verts[d]]
            hi = [verts[b], *inserted(b, c), verts[c]]
            selected.extend(edge(lo[j], hi[j]) for j in range(1, cuts+1))
            polygons = [[lo[j], hi[j], hi[j+1], lo[j+1]] for j in range(cuts+1)]
        else:
            unchanged = []
            for u, v in pairs(ids):
                unchanged.append(verts[u])
                unchanged.extend(inserted(u, v))
            polygons = [unchanged]
        output.extend((100+i, ring(f)) for f in polygons)
    lines = {edge(a, b) for _, f in output for a, b in pairs(f)}
    return shape(verts + [p for group in splits.values() for p in group], output, lines, selected)


def actual(state):
    stable = state['stable']
    verts = list(map(coord, stable['vertices']))
    edges = [edge(verts[a], verts[b]) for a, b in stable['edges']]
    faces = [(tag, ring([verts[v] for v in face]))
             for tag, face in zip(stable['attrs']['FACE'], stable['faces'], strict=True)]
    return shape(verts, faces, edges, [edges[i] for i in state['selection']['EDGE']])


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=('all', *CASES), default='all')
    parser.add_argument('--route', choices=('both', *ROUTES), default='both')
    versions = parser.add_mutually_exclusive_group()
    versions.add_argument('--baseline', action='store_true', help='Expect unrestricted original cuts')
    versions.add_argument('--protected', action='store_true', help='Expect the M92 single-gap cancellation')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    helpers = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(helpers))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(binary.parent)
    files = ('axismeld_isolate_loop_events', 'axismeld_panel_isolate_window',
             'axismeld_monitor_runner', 'axismeld_test_environment')
    mode = 'baseline' if args.baseline else 'protected' if args.protected else 'candidate'
    result = dict(mode=mode, passed=False, candidate_passed=False, baseline_reproduced=False,
                  binary=digest(binary), script=digest(SCRIPT),
                  helpers={name: digest(helpers / (name+'.py')) for name in files})
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    try:
        env = isolated_environment(root)
        env.pop('AXISMELD_TEST_ISOLATE_COMPONENTS', None)
        cmd = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-geometry', '40', '40', '1680', '960',
               '--python-exit-code', '1', '--python', str(SCRIPT), '--', str(helpers),
               mode, args.case, args.route, 'filtered']
        result.update(run_private(cmd, env, log, timeout=210))
        raw = log.read_bytes()
        sys.stdout.buffer.write(raw[-2500:])
        states = root / 'states.jsonl'
        rows = [json.loads(line) for line in states.read_text('utf8').splitlines()] if states.is_file() else []
        completed = [r for r in rows if r['stage'] == 'after']
        want = [c+'-'+r for c, r in runs(args.case, args.route)]
        result.update(outcomes={r['name']: r['outcome'] for r in completed},
                      errors={r['name']: r['errors'] for r in completed if r['errors']},
                      warnings=raw.count(WARNING))
        # WM_global_report prints once for the direct cancellation and twice for mouse
        # cancellation (preview, then commit). Check each route in its own output interval.
        for name in want:
            begin, end = ('M96_BEGIN '+name).encode(), ('M96_END '+name).encode()
            if begin not in raw or end not in raw:
                result['errors'].setdefault(name, []).append('missing-markers')
                continue
            interval = raw.split(begin, 1)[1].split(end, 1)[0]
            blocked = name.startswith(('gap1-', 'gap1_multi-')) and args.protected
            preview, sep, commit = interval.partition(('M96_CONFIRM '+name).encode())
            if not sep:
                result['errors'].setdefault(name, []).append('no-confirmation')
            if (WARNING in preview) != (blocked and name.endswith('mouse')):
                result['errors'].setdefault(name, []).append('preview-warning')
            if (WARNING in commit) != blocked:
                result['errors'].setdefault(name, []).append('commit-warning')
                if result['outcomes'].get(name) == 'cancelled' and name.endswith('mouse'):
                    result['outcomes'][name] = 'no-confirmed-cut-or-cancellation'
        ok = bool(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                  and [r['name'] for r in completed] == want and not result['errors']
                  and all((root / (name+'-'+stage+'.png')).stat().st_size > 0
                          for name in want for stage in (('before', 'preview', 'after')
                                                        if name.endswith('mouse') else ('before', 'after')))
                  and b'M96_COMPLETE' in raw and raw.rstrip().endswith(b'Blender quit')
                  and not any(s in raw for s in (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed:')))
        result.update(passed=ok, candidate_passed=ok and mode == 'candidate',
                      baseline_reproduced=ok and args.baseline and args.case not in ('full', 'ordinary'),
                      protected_reproduced=ok and args.protected and args.case in ('all', 'gap1', 'gap1_multi'))
    except Exception:
        result['exception'] = traceback.format_exc()
        raise
    finally:
        (root/'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(stage, name, **data):
    with (ROOT/'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(stage=stage, name=name, **data)), file=f)


def setup(points, faces):
    if C.space_data.local_view:
        assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False,
                                        allow_empty=False) == {'FINISHED'}
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    for ob in list(C.scene.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    data = bpy.data.meshes.new('Panel')
    data.from_pydata(points, [], faces)
    data.update()
    for domain in ('POINT', 'EDGE', 'FACE'):
        attr = data.attributes.new('Artist'+domain, 'INT', domain)
        for i, item in enumerate(attr.data):
            item.value = 100+i
    data.attributes.active = attr
    obj = bpy.data.objects.new('Panel', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, True, False)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    C.preferences.view.use_translate_interface = False
    C.preferences.view.use_translate_reports = False
    yield from panel.split(win)
    left, right = areas = panel.views(win)

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    def scopes():
        values = []
        for area in areas:
            with context(area):
                v = C.space_data
                values.append((bool(v.local_view), v.axismeld_isolate_session,
                               tuple(v.axismeld_isolate_faces() or ())))
        return values

    def modals():
        return [op.bl_idname for op in win.modal_operators]

    def screenshot(stage):
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (name+'-'+stage+'.png'))) == {'FINISHED'}

    for case, route in runs(CASE, ROUTE):
        name = case+'-'+route
        print('M96_BEGIN', name, flush=True)
        points, faces, mask, seed, targets = fixture(case, MODE)
        cuts = 2 if case == 'gap1_multi' else 1
        with context():
            setup(points, faces)
        for area in areas:
            with context(area):
                panel.configure(area)
        yield from panel.settle(12)
        if mask:
            with context():
                assert C.space_data.axismeld_restore_faces(mask)
        yield from panel.settle(12)
        for area in areas:
            region = panel.region(area)
            span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
            area.spaces.active.region_3d.view_distance *= span / min(.81 * region.width, 1.6 * region.height)
            area.tag_redraw()
        yield from panel.settle(10)
        layout = panel.layout(areas)
        scope = scopes()
        with context():
            before = panel.state()
        assert bool(scope[0][1]) == bool(mask)
        assert scope == [(bool(mask), scope[0][1], mask), (False, 0, ())]
        assert not modals() and not before['stable']['hidden'] and not any(before['selection'].values())
        assert actual(before) == expected(points, faces, ())
        index = [tuple(sorted(e)) for e in before['stable']['edges']].index(seed)
        xy = tuple(sum(points[v][d] for v in seed)/2 for d in (0, 1))
        r = panel.region(left)
        u, v = panel.project(left, xy)
        assert 25 < u < r.width-25 and 25 < v < r.height-25
        x, y = r.x+u, r.y+v
        goal = expected(points, faces, targets, cuts)
        record('before', name, scope=scope, seed=seed, index=index, state=before, expected=goal,
               targets=targets, cuts=cuts, layout=layout, xy=xy, pixel=(x, y))
        screenshot('before')
        errors = []

        def event(key, value, dy=0):
            win.event_simulate(type=key, value=value, x=x, y=y+dy)

        if route == 'mouse':
            event('MOUSEMOVE', 'NOTHING', 4)
            yield from panel.settle(5)
            with context():
                status = bpy.ops.mesh.loopcut('INVOKE_DEFAULT', True, number_cuts=1, smoothness=0)
            yield from panel.settle(4)
            event('MOUSEMOVE', 'NOTHING')
            if cuts == 2:
                yield from panel.settle(4)
                event('WHEELUPMOUSE', 'PRESS')
            yield from panel.settle(10)
            modal = modals()
            with context():
                preview = panel.state()
            record('preview', name, status=sorted(status), modal=modal, state=preview, scopes=scopes())
            screenshot('preview')
            if status != {'RUNNING_MODAL'} or modal != ['MESH_OT_loopcut']:
                errors.append('not-started')
            else:
                if preview != before or scopes() != scope:
                    errors.append('preview-changed-mesh-or-scope')
                print('M96_CONFIRM', name, flush=True)
                event('LEFTMOUSE', 'PRESS')
                yield from panel.settle(2)
                event('LEFTMOUSE', 'RELEASE')
        else:
            with context():
                print('M96_CONFIRM', name, flush=True)
                status = bpy.ops.mesh.loopcut('EXEC_DEFAULT', True, object_index=0, edge_index=index,
                                              number_cuts=cuts, smoothness=0)
        yield from panel.settle(12)
        with context():
            after = panel.state()
        current = scopes()
        screenshot('after')
        now = actual(after)
        changed = now != actual(before)
        last = C.window_manager.operators[-1] if C.window_manager.operators else None
        registered = dict(id=last.bl_idname if last else None,
                          edge=getattr(last.properties, 'edge_index', -1) if last else -1,
                          object=getattr(last.properties, 'object_index', -1) if last else -1)
        if 'not-started' in errors:
            outcome = 'not-started'
        elif modals():
            outcome = 'modal-still-running'
            errors.append(outcome)
        elif changed:
            outcome = 'executed'
        elif status == {'CANCELLED'} or route == 'mouse':
            outcome = 'cancelled'
        else:
            outcome = 'no-effect'
        if route == 'exec' and status != ({'FINISHED'} if targets else {'CANCELLED'}):
            errors.append('operator-status')
        if outcome != ('executed' if targets else 'cancelled'):
            errors.append('outcome')
        if not targets and (after != before or current != scope):
            errors.append('cancel-changed-state')
        if targets and route == 'mouse' and registered != dict(id='MESH_OT_loopcut', edge=index, object=0):
            errors.append('registered-seed')
        if current[1] != (False, 0, ()) or after['stable']['hidden']:
            errors.append('other-view-or-hidden')
        if targets and current[0][2]:
            errors.append('stale-component-mask')
        for key in goal:
            if now[key] != goal[key]:
                errors.append(key)
        record('after', name, state=after, actual=now, scopes=current, status=sorted(status),
               outcome=outcome, errors=errors, registered=registered, modal=modals())
        print('M96_END', name, outcome, errors, flush=True)
        if modals():
            raise RuntimeError('Modal loop cut did not terminate')


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('M96_COMPLETE', MODE, flush=True)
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
    import bpy

    directory, MODE, CASE, ROUTE, flag = sys.argv[-5:]
    assert MODE in ('baseline', 'protected', 'candidate') and flag == 'filtered'
    sys.path.insert(0, directory)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as m91

    ROOT, C = panel.ROOT, bpy.context
    assert all(Path(m.__file__).resolve().parent == Path(directory) for m in (m91, panel))
    assert not bpy.app.timers.is_registered(panel.tick)
    assert not C.preferences.filepaths.use_scripts_auto_execute
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
