# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Adjacent Poly Build targets, stale preselection, and ordinary viewport controls."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
FACES = [(0, 1, 4, 3), (1, 2, 5, 4)]
CASES = ('stale', 'vertex', 'create-rejected', 'seam', 'ordinary', 'blank')


DEPTH_CASES = ('notch', 'back', 'front')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--xray', action='store_true')
    mode_flags = parser.add_mutually_exclusive_group()
    mode_flags.add_argument('--asymmetric', action='store_true')
    mode_flags.add_argument('--depth', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    from axismeld_isolate_polybuild import digest

    helpers = [fixtures / ('axismeld_' + n + '.py') for n in ('isolate_polybuild', 'panel_isolate_window')]
    mode = 'depth' if args.depth else 'asymmetric' if args.asymmetric else 'adjacent'
    expected = list(DEPTH_CASES) if args.depth else ['asymmetric'] if args.asymmetric else list(CASES)
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1', '--python',
           str(SCRIPT), '--', str(fixtures), mode, str(int(args.xray)), 'filtered']
    result = dict(passed=False, binary=digest(exe), mode=mode, xray=args.xray,
                  script=digest(SCRIPT), helpers={p.name: digest(p) for p in helpers})
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    try:
        env = isolated_environment(root)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        result.update(run_private(cmd, env, log, timeout=180))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2200:])
        rows = [json.loads(s) for s in (root / 'states.jsonl').read_text('utf8').splitlines()]
        checks = [r for r in rows if r['stage'] == 'check']
        cases = [r['case'] for r in checks]
        result.update(cases=cases, failed=[r['case'] for r in checks if not r['ok']])
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and cases == expected
                            and not result['failed'] and all(r['mode'] == mode for r in rows)
                            and all((root / (case+'.png')).stat().st_size > 0 for case in cases)
                            and ('POLYBUILD_SAFETY_OK '+mode).encode() in data
                            and b'Traceback' not in data and b'Not freed memory blocks' not in data
                            and data.rstrip().endswith(b'Blender quit') and result['binary'] == digest(exe))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def scope():
    v = C.space_data
    return bool(v.local_view), v.axismeld_isolate_session, tuple(v.axismeld_isolate_faces() or ())


def suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    yield from panel.split(win)
    left, right = panel.views(win)
    asymmetric = MODE == 'asymmetric'
    xs = (-1., 0., 3.) if asymmetric else (-2., 0., 2.)
    points = [(x, y, 0.) for y in (-1., 1.) for x in xs]

    def context(area):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context(left):
        base.POINTS, base.FACES = points, FACES
        base.setup()
        assert bpy.ops.wm.tool_set_by_id(name='builtin.poly_build', cycle=False) == {'FINISHED'}
    for area in (left, right):
        with context(area):
            panel.configure(area)
            C.space_data.show_gizmo = C.space_data.show_gizmo_tool = True
            C.space_data.shading.show_xray = XRAY
    yield from panel.settle(14)

    def state(area):
        with context(area):
            return panel.state(), scope()

    original, empty = state(left)
    assert empty == (False, 0, ()) and state(right) == (original, empty)
    geo = original['stable']
    assert geo['vertices'] == points and list(map(tuple, geo['faces'])) == FACES and not geo['hidden']
    seam = next(i for i, edge in enumerate(geo['edges']) if sorted(edge) == [1, 4])
    base.record('fixture', state=original, shared_edge=seam, xray=XRAY)

    cases = ('asymmetric',) if asymmetric else CASES
    isolated = None
    for case in cases:
        area = right if case in ('ordinary', 'blank') else left
        if case == 'asymmetric':
            with context(left):
                assert C.space_data.axismeld_restore_faces((0,))
            yield from panel.settle(12)
            isolated = state(left)[1]
        if case == 'blank':
            with context(right):
                C.space_data.show_gizmo_tool = False
                assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
            yield from panel.settle(8)
        before, previous = state(area)
        if case != 'blank':
            assert before == original
        else:
            assert not before['history']
        if area == left and case != 'stale':
            assert previous == isolated and isolated[1] and isolated == (True, isolated[1], (0,))
        else:
            assert previous == empty
        xy = {'stale': (-1., 0.), 'vertex': (0., 1.), 'create-rejected': (0., 1.),
              'blank': (1., 0.)}.get(case, (.25, 0.))
        with context(area):
            assert C.space_data.shading.show_xray == XRAY
            assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.poly_build'
            reg = panel.region(area)
            u, v = panel.project(area, xy)
            assert 40 < u < reg.width-40 and 40 < v < reg.height-40
            x, y = reg.x+u, reg.y+v
            closest = min((a-u)**2+(b-v)**2 for a, b in
                          (panel.project(area, point[:2]) for point in points))
            if case in ('vertex', 'create-rejected'):
                assert closest == 0
            else:
                assert closest > 45**2
            if case in ('seam', 'ordinary', 'asymmetric'):
                centers = [panel.project(area, (j/2, 0.))[0] for j in (xs[0], xs[-1])]
                assert u > panel.project(area, (0., 0.))[0]+5
                assert (abs(centers[0]-u) < abs(centers[1]-u)) == asymmetric

        def event(button, value, dx=0, **mods):
            win.event_simulate(type=button, value=value, x=x+dx, y=y, **mods)

        mod = 'ctrl' if case == 'create-rejected' else 'shift'
        mods = {} if case == 'blank' else {mod: True}
        event('MOUSEMOVE', 'NOTHING', -6)
        yield from panel.settle(5)
        if mods:
            event('LEFT_'+mod.upper(), 'PRESS', **mods)
        event('MOUSEMOVE', 'NOTHING', -3, **mods)
        yield from panel.settle(3)
        event('MOUSEMOVE', 'NOTHING', **mods)
        yield from panel.settle(6)
        assert state(area) == (before, previous)
        with context(area):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (case+'.png'))) == {'FINISHED'}
            base.record('hover', case=case, pixel=(x, y), xy=xy, scope=previous)
        status = None
        if case == 'stale':
            with context(left):
                assert C.space_data.axismeld_restore_faces((0,))
                status = sorted(bpy.ops.mesh.polybuild_delete_at_cursor('INVOKE_DEFAULT'))
                isolated = scope()
        elif case in ('create-rejected', 'blank'):
            with context(area):
                status = sorted(bpy.ops.mesh.polybuild_face_at_cursor('INVOKE_DEFAULT'))
        else:
            event('LEFTMOUSE', 'PRESS', **mods)
            yield from panel.settle(2)
            event('LEFTMOUSE', 'RELEASE', **mods)
        yield from panel.settle(2)
        if mods:
            event('LEFT_'+mod.upper(), 'RELEASE')
        yield from panel.settle(12)
        after, current = state(area)
        last = C.window_manager.operators[-1].bl_idname if C.window_manager.operators else ''
        g = after['stable']
        if case == 'ordinary':
            ok = (last == 'MESH_OT_polybuild_delete_at_cursor' and current == empty
                  and g['attrs']['FACE'] == [100] and len(g['edges']) == 4
                  and sorted(g['vertices']) == sorted(points[i] for i in FACES[0])
                  and 100+seam in g['attrs']['EDGE'])
        elif case == 'blank':
            old = before['stable']
            added = [p for p in g['vertices'] if p not in old['vertices']]
            ok = (status == ['FINISHED'] and current == empty and len(added) == 1
                  and len(g['vertices']) == 5 and g['faces'] == old['faces'] and g['edges'] == old['edges']
                  and after['selection']['POINT'] == [g['vertices'].index(added[0])]
                  and max(abs(a-b) for a, b in zip(added[0], (*xy, 0.))) < .05)
        else:
            ok = (after == original and current == isolated and current[1] != 0
                  and current == (True, current[1], (0,))
                  and (status == ['CANCELLED'] if case in ('stale', 'create-rejected') else status is None))
        base.record('check', case=case, state=after, scope=current, operator=last, status=status, ok=ok)
        assert ok, case


def depth_mesh():
    points, faces = [], []
    for x, z in [(-2., .75), (-1.25, -.75), (2., -.75), (1.25, .75)]:
        offset = len(points)
        points.extend((x+dx, -1.5+dy, z) for dx, dy in
                      ((-1.25, -1.), (1.25, -1.), (1.25, 1.), (-1.25, 1.)))
        faces.append(tuple(range(offset, offset+4)))
    points.extend((x, y, 0.) for x, y in
                  ((-2., .25), (2., .25), (2., 3.), (1., 3.), (1., 1.), (-1., 1.), (-1., 3.), (-2., 3.)))
    faces.append(tuple(range(16, 24)))
    return points, faces


def evidence(area, u, v):
    from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d
    from mathutils.geometry import intersect_ray_tri

    reg = panel.region(area)
    origin = region_2d_to_origin_3d(reg, reg.data, (u, v), clamp=10.)
    direction = region_2d_to_vector_3d(reg, reg.data, (u, v))
    assert direction.z < -.99999 and origin.z > 1.
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    marker = bm.faces.layers.int['ArtistFACE']
    vert = bm.verts.layers.int['ArtistPOINT']
    triangles, hits = [], {}
    for tri in bm.calc_loop_triangles():
        tag = tri[0].face[marker]
        triangles.append((tag, [loop.vert[vert] for loop in tri]))
        point = intersect_ray_tri(*(loop.vert.co for loop in tri), direction, origin, True)
        if point is not None:
            hits[tag] = (point-origin).dot(direction)
    centers = {f[marker]: (f.calc_center_median()-origin).cross(direction).length for f in bm.faces}
    return dict(looptris=triangles, hits=sorted(hits, key=hits.get), depths=hits,
                centroid=min(centers, key=centers.get), distances=centers,
                origin=tuple(origin), direction=tuple(direction))


def geometry(state):
    geo = state['stable']
    ids = geo['attrs']
    result = {}
    for tag, ring in zip(ids['FACE'], geo['faces'], strict=True):
        indices = [ids['POINT'][i] for i in ring]
        start = indices.index(min(indices))
        result[tag] = indices[start:]+indices[:start]
    edges = {tag: sorted(ids['POINT'][i] for i in edge)
             for tag, edge in zip(ids['EDGE'], geo['edges'], strict=True)}
    coords = dict(zip(ids['POINT'], geo['vertices'], strict=True))
    assert (len(result), len(edges), len(coords)) == tuple(len(ids[k]) for k in ('FACE', 'EDGE', 'POINT'))
    return result, edges, coords


def depth_suite():
    yield from panel.settle(14)
    win, = C.window_manager.windows
    area, = panel.views(win)

    def context():
        return C.temp_override(window=win, area=area, region=panel.region(area))

    points, faces = depth_mesh()
    with context():
        base.POINTS, base.FACES = points, faces
        base.setup()
        panel.configure(area)
        C.space_data.show_gizmo = C.space_data.show_gizmo_tool = True
        C.space_data.shading.show_xray = XRAY
        assert bpy.ops.wm.tool_set_by_id(name='builtin.poly_build', cycle=False) == {'FINISHED'}
    yield from panel.settle(12)
    with context():
        initial = panel.state()
        rings, edges, coords = geometry(initial)
        assert coords == dict(enumerate(points, 100))
        assert rings == {i: [100+j for j in ring] for i, ring in enumerate(faces, 100)}
        assert not initial['stable']['hidden'] and len(edges) == len(points)
        base.record('fixture', state=initial, xray=XRAY)
    sites = [('notch', (0., 2.), [], 104, None),
             ('back', (-2., -1.25), [100, 101], 100, 101),
             ('front', (2., -1.25), [103, 102], 102, 103)]
    for case, xy, all_hits, nearest_center, delete in sites:
        if case == 'front':
            with context():
                if C.space_data.local_view:
                    assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False,
                                                    allow_empty=False) == {'FINISHED'}
            yield from panel.settle(10)
        with context():
            if case != 'back':
                assert not C.space_data.local_view
            marked = panel.state()['stable']['attrs']['FACE']
            wanted = {'notch': [104], 'back': [101], 'front': [102, 103]}[case]
            mask = tuple(sorted(marked.index(i) for i in wanted))
            assert C.space_data.axismeld_restore_faces(mask)
        yield from panel.settle(12)
        with context():
            reg = panel.region(area)
            span = panel.project(area, (0., 3.))[1]-panel.project(area, (0., -2.5))[1]
            C.space_data.region_3d.view_distance *= span/min(.77*reg.height, .54*reg.width)
            C.space_data.region_3d.view_location = (0., .25, 0.)
            area.tag_redraw()
        yield from panel.settle(10)
        with context():
            before, previous = panel.state(), scope()
            assert geometry(before) == (rings, edges, coords)
            assert previous[1] and previous == (True, previous[1], mask)
            assert C.space_data.shading.show_xray == XRAY and C.space_data.show_gizmo_tool
            assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.poly_build'
            u, v = panel.project(area, xy)
            assert 45 < u < reg.width-45 and 45 < v < reg.height-45
            assert min((a-u)**2+(b-v)**2 for a, b in
                       (panel.project(area, p[:2]) for p in coords.values())) > 45**2
            proof = evidence(area, u, v)
            x, y = reg.x+u, reg.y+v

        def event(button, value, shift=True, dx=0):
            win.event_simulate(type=button, value=value, x=x+dx, y=y, shift=shift)

        event('MOUSEMOVE', 'NOTHING', False, -6)
        yield from panel.settle(5)
        event('LEFT_SHIFT', 'PRESS')
        event('MOUSEMOVE', 'NOTHING', dx=-3)
        yield from panel.settle(3)
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(6)
        with context():
            assert panel.state() == before and scope() == previous
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (case+'.png'))) == {'FINISHED'}
            base.record('hover', case=case, pixel=(x, y), xy=xy, scope=previous, before=before, **proof)
        assert proof['hits'] == all_hits and proof['centroid'] == nearest_center
        assert next((tag for tag in all_hits if tag in wanted), None) == delete
        event('LEFTMOUSE', 'PRESS')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(2)
        event('LEFT_SHIFT', 'RELEASE', False)
        yield from panel.settle(12)
        with context():
            after, current = panel.state(), scope()
            last = C.window_manager.operators[-1].bl_idname if C.window_manager.operators else ''
        if delete is None:
            ok = after == before and current == previous
        else:
            removed = set(rings.pop(delete))
            coords = {k: p for k, p in coords.items() if k not in removed}
            edges = {k: pair for k, pair in edges.items() if removed.isdisjoint(pair)}
            ok = (last == 'MESH_OT_polybuild_delete_at_cursor' and not after['stable']['hidden']
                  and geometry(after) == (rings, edges, coords))
        base.record('check', case=case, state=after, scope=current, operator=last, deleted=delete, ok=ok)
        assert ok, case


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('POLYBUILD_SAFETY_OK', MODE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    fixtures, MODE, xray, flag = sys.argv[-4:]
    assert MODE in ('adjacent', 'asymmetric', 'depth') and flag == 'filtered'
    XRAY = bool(int(xray))
    sys.path.insert(0, fixtures)
    import axismeld_isolate_polybuild as base
    import axismeld_panel_isolate_window as panel

    ROOT, C = panel.ROOT, bpy.context
    assert not bpy.app.timers.is_registered(panel.tick) and not C.preferences.filepaths.use_scripts_auto_execute
    base.ROOT, base.C, base.MODE, base.bpy, base.bmesh = ROOT, C, MODE, bpy, bmesh
    steps = depth_suite() if MODE == 'depth' else suite()
    bpy.app.timers.register(tick, first_interval=1.0)
