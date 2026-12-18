# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Small, ordered M3 curve/surface cases in one isolated AxisMeld session."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import sys
import traceback

# Stable aliases from the menu rows in 2026-09-14-m3-modeling-coverage.md at e60f822b8b4.
CASES = {
    1613: 'curve.duplicate_surface_curves', 1614: 'curve.align', 1622: 'curve.cut_poly',
    1623: 'curve.intersect_poly', 1629: 'curve.cv_hardness', 1640: 'curve.rebuild',
    1642: 'surface.loft_linear', 1645: 'surface.birail1', 1646: 'surface.birail2',
    1647: 'surface.birail3', 1649: 'surface.boundary_linear', 1650: 'surface.square',
    1654: 'surface.align', 1661: 'surface.project_curve', 1662: 'surface.trim',
    1663: 'surface.untrim', 1664: 'surface.extend', 1666: 'surface.offset_mesh',
    1668: 'surface.stitch_corners', 1669: 'surface.stitch_edges', 1670: 'surface.global_stitch',
    1671: 'surface.circular_fillet', 1681: 'surface.rebuild',
}


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--only', nargs='+', choices=[*map(str, CASES), *CASES.values()])
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import isolated_environment, run_private

    cases = [i for i, key in CASES.items() if not args.only or str(i) in args.only or key in args.only]
    root = args.output.resolve()
    root.mkdir(parents=True)
    env = isolated_environment(root)
    env['AXISMELD_CURVE_CASES'] = ' '.join(map(str, cases))
    command = [str(args.blender.resolve(strict=True)), '--factory-startup', '--offline-mode',
               '--disable-autoexec', '--enable-event-simulate', '--python-exit-code', '1',
               '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    status = run_private(command, env, log)
    text = log.read_text(encoding='utf8', errors='replace')
    lines = text.splitlines()
    for line in lines:
        if line.startswith(('CURVE_', 'Traceback', 'Error:', 'AssertionError')):
            print(line)
    observed = [line for line in lines if line.startswith('CURVE_OK ')]
    status.update(cases=cases, observed=observed)
    status['passed'] = (not status['returncode'] and not status['foreground'] and status['samples'] > 0
                        and text.rstrip().endswith('Blender quit') and 'Traceback' not in text
                        and 'CURVE_PASS' in lines and observed == [f'CURVE_OK {i} {CASES[i]}' for i in cases])
    (root / 'result.json').write_text(json.dumps(status, indent=2), encoding='utf8')
    if not status['passed']:
        raise SystemExit(f'Check {log}')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
from mathutils import Vector
from axismeld import modeling_adapter as adapter

ctx = bpy.context
if (not __debug__ or not os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
        or bpy.app.online_access or bpy.data.filepath):
    raise RuntimeError('Isolated factory session with assertions required')
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False


def choose(*objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    ctx.view_layer.objects.active = objects[0]
    ctx.view_layer.update()


def line(coords, order=0, *, cyclic=False, weights=None):
    data = bpy.data.curves.new('Profile', 'CURVE')
    data.dimensions = '3D'
    row = data.splines.new('NURBS' if order else 'POLY')
    row.points.add(len(coords) - 1)
    if order:
        row.order_u, row.use_endpoint_u = order, True
    row.use_cyclic_u = cyclic
    for i, p in enumerate(row.points):
        p.co[:3], p.weight = coords[i], weights[i] if weights else 1.0
    obj = bpy.data.objects.new('Profile', data)
    ctx.collection.objects.link(obj)
    return obj


def plane(x=0, vertical=False):
    assert bpy.ops.surface.primitive_nurbs_surface_surface_add(location=(x, 0, 0)) == {'FINISHED'}
    obj = ctx.active_object
    s, = obj.data.splines
    assert s.point_count_u == s.point_count_v == 4
    s.order_u = s.order_v = 4
    s.use_endpoint_u = s.use_endpoint_v = True
    for i, point in enumerate(s.points):
        u, v = i % 4, i // 4
        point.co[:3] = (0, v, u) if vertical else (u, v, 0)
        point.weight = 1.0
    ctx.view_layer.update()
    return obj


def coords(obj, row=0):
    return [tuple(obj.matrix_world @ Vector(p.co[:3])) for p in obj.data.splines[row].points]


def topology(obj, u, v=1, ku=4, kv=None):
    assert obj.type == ('SURFACE' if v > 1 else 'CURVE')
    s, = obj.data.splines
    assert s.type == 'NURBS' and not s.use_cyclic_u and not s.use_cyclic_v
    shape = (s.point_count_u, s.point_count_v, s.order_u, s.order_v if v > 1 else None)
    assert shape == (u, v, ku, kv), shape
    return s


def snapshot(obj):
    data = obj.data
    if obj.type == 'MESH':
        geometry = (tuple(tuple(v.co) for v in data.vertices), tuple(tuple(p.vertices) for p in data.polygons))
    else:
        geometry = tuple((s.type, s.order_u, s.order_v, s.point_count_u, s.point_count_v, s.use_cyclic_u,
                          s.use_cyclic_v, s.use_endpoint_u, s.use_endpoint_v, s.use_bezier_u, s.use_bezier_v,
                          tuple((tuple(p.co), p.weight, p.radius, p.tilt, p.hide) for p in s.points))
                         for s in data.splines)
    return (obj.session_uid, data.session_uid, obj.name, data.name, tuple(map(tuple, obj.matrix_world)),
            obj.hide_render, tuple(m.name for m in obj.modifiers), geometry)


def inventory():
    return tuple(frozenset(item.session_uid for item in ids)
                 for ids in (bpy.data.objects, bpy.data.curves, bpy.data.meshes, bpy.data.node_groups))


def operation(i, *inputs, count=1, dialog=False, reject=False):
    key = CASES[i]
    print('CURVE_STEP', i, key, 'reject' if reject else 'apply', flush=True)
    choose(*inputs)
    original = list(map(snapshot, inputs))
    ids = inventory()
    allowed, reason = adapter.available(ctx, key)
    assert allowed or reject, (key, reason)
    result = adapter.run(ctx, key) if allowed else {'CANCELLED'}
    if dialog:
        assert result in ({'INTERFACE'}, {'RUNNING_MODAL'}), (key, result)
        yield
        r = ctx.region
        for value in ('PRESS', 'RELEASE'):
            ctx.window.event_simulate(type='RET', value=value, x=r.x + r.width // 2, y=r.y + r.height // 2)
            yield
        yield
    else:
        assert result == ({'CANCELLED'} if reject else {'FINISHED'}), (key, result)
    ctx.view_layer.update()
    assert ctx.mode == 'OBJECT' and original == list(map(snapshot, inputs)), key
    if reject:
        assert inventory() == ids and ctx.active_object == inputs[0] and set(ctx.selected_objects) == set(inputs)
        return
    created = [o for o in bpy.data.objects if o.session_uid not in ids[0]]
    assert len(created) == count and ids[0] <= inventory()[0], (key, [o.name for o in created])
    for obj in created:
        assert obj.mode == 'OBJECT' and all(math.isfinite(x) for row in obj.matrix_world for x in row)
        if obj.type == 'EMPTY':
            continue
        assert obj.data not in [source.data for source in inputs] and obj.data.users == 1
        if obj.type == 'MESH':
            assert len(obj.data.polygons) > 0 and all(len(p.vertices) == 3 and p.area > 0 for p in obj.data.polygons)
            points = obj.data.vertices
        else:
            assert obj.type in {'CURVE', 'SURFACE'} and len(obj.data.splines) > 0
            points = [p for row in obj.data.splines for p in row.points]
            assert points and all(math.isfinite(p.weight) and p.weight > 0 for p in points)
        assert all(math.isfinite(x) for p in points for x in p.co)
    return created


def curves(i):
    if i == 1613:
        src = plane()
        src.data.splines[0].points[1].weight = 0.75
        out, = yield from operation(i, src)
        assert out.type == 'CURVE' and len(out.data.splines) == 4
        border = [range(4), range(12, 16), range(0, 16, 4), range(3, 16, 4)]
        def canonical(values):
            return min(values, values[::-1])
        def controls(obj, j):
            return tuple(zip(coords(obj, j), (p.weight for p in obj.data.splines[j].points)))
        for s in out.data.splines:
            assert (s.type, s.order_u, s.point_count_u, s.use_endpoint_u) == ('NURBS', 4, 4, True)
        src_points = controls(src, 0)
        assert {canonical(controls(out, j)) for j in range(4)} == {
            canonical(tuple(src_points[n] for n in side)) for side in border}
    elif i == 1614:
        ref = line([(4, 3, 0), (4, 5, 0), (5, 6, 0)], 3)
        other = line([(0, 0, 0), (1, 0, 0), (2, 0, 0)], 3)
        out, = yield from operation(i, ref, other)
        topology(out, 3, ku=3)
        assert coords(out) == [(2, 3, 0), (4, 2, 0), (4, 3, 0)]
    elif i in (1622, 1623):
        # The fourth coordinate is a separate spline weight, not a homogeneous position.
        x = line([(-3, 0, 0), (1, 0, 0)], weights=(.75, 2.75))
        x.location.x = 2
        y = line([(0, -2, 0), (0, 2, 0)])
        if i == 1622:
            y.location.z = 1
            yield from operation(i, x, y, reject=True)
            y.location.z = 0
            pieces = yield from operation(i, x, y, count=4)
            assert all(o.type == 'CURVE' and len(o.data.splines) == 1 and
                       o.data.splines[0].type == 'POLY' for o in pieces)
            assert Counter(tuple(coords(o)) for o in pieces) == Counter(
                pair for src in (x, y) for pair in ((coords(src)[0], (0, 0, 0)), ((0, 0, 0), coords(src)[1])))
            assert sorted(tuple(p.weight for p in piece.data.splines[0].points) for piece in pieces) == [
                (.75, 1.25), (1., 1.), (1., 1.), (1.25, 2.75)]
        else:
            mark, = yield from operation(i, x, y)
            assert mark.type == 'EMPTY' and mark.matrix_world.translation.length < 1e-6
    else:
        src = line([(0, 0, 0), (1, 0, 0), (2, 1, 0), (3, 0, 0), (4, 0, 0)], 3)
        out, = yield from operation(i, src)
        if i == 1629:
            assert topology(out, 5, ku=3).use_bezier_u and coords(src) == coords(out)
            yield from operation(i, out, reject=True)
        else:
            assert topology(out, 7).use_endpoint_u
            assert coords(out)[::6] == coords(src)[::4]


def profile(y, h):
    return [(0, y, 0), (1, y, h), (2, y, 0)]


def rails(i):
    weighted = i in (1642, 1649)
    first = line(profile(0, 1), 3, weights=(1, 0.75, 1) if weighted else None)
    if i == 1642:
        mismatch = line(profile(2, 2), 3)
        yield from operation(i, first, mismatch, reject=True)
        mismatch.data.splines[0].points[1].weight = 0.75
        for p, co in zip(mismatch.data.splines[0].points, reversed(profile(2, 2))):
            p.co[:3] = co
        yield from operation(i, first, mismatch, reject=True)
        return
    stations = [0, 2] if weighted else [0, 1, 2]
    left = line([(0, y, 0) for y in stations])
    right = line([(2, y, 0) for y in reversed(stations)])
    inputs = [first, right, left]
    if i != 1645:
        inputs.append(line(profile(2, 3)[::-1], 3, weights=(1, 0.75, 1) if weighted else None))
    if i == 1647:
        inputs.append(line(profile(1, -1), 3))
    if i == 1649:
        left.location.x = 0.1
        yield from operation(i, *inputs, reject=True)
        left.location.x = 0
    out, = yield from operation(i, *inputs)
    s = topology(out, 3, len(stations), 3, 2)
    heights = {1645: (1, 1, 1), 1647: (1, -1, 3)}.get(i, (1, 2, 3))
    expected = [p for y in stations for p in profile(y, heights[y])]
    assert coords(out) == expected, coords(out)
    assert [p.weight for p in s.points] == [1, 0.75 if weighted else 1, 1] * len(stations)


def seams(i):
    gap = 0.0625
    patches = [plane(), plane(-3 - gap)]
    if i == 1670:
        patches.append(plane(3 + gap))
    expected = [coords(obj) for obj in patches]
    for j in range(1 if i == 1668 else 4):
        left, right = 4 * j, 4 * j + 3
        x = 0 if i == 1654 else -gap / 2
        expected[0][left] = expected[1][right] = (x, j, 0)
        if i == 1670:
            expected[0][right] = expected[2][left] = (3 + gap / 2, j, 0)
    if i == 1654:
        expected.pop(0)
    result = yield from operation(i, *patches, count=len(expected), dialog=True)
    for obj in result:
        topology(obj, 4, 4, 4, 4)
    assert sorted(map(coords, result)) == sorted(expected)


def trim(last):
    ctx.region_data.view_rotation = (1, 0, 0, 0)
    ctx.region_data.view_perspective = 'ORTHO'
    yield
    surface = plane()
    corners = [(0.56, 0.61, 1), (2.32, 0.61, 1), (2.32, 2.29, 1), (0.56, 2.29, 1)]
    contour = line(corners, cyclic=True)
    path, = yield from operation(1661, surface, contour, dialog=True)
    s, = path.data.splines
    assert path.type == 'CURVE' and path.hide_render and s.type == 'POLY' and s.use_cyclic_u
    projected = coords(path)
    assert len(projected) == 64 and all(abs(p[2]) < 1e-4 for p in projected)
    for x, y, _ in corners:
        assert min(math.hypot(a-x, b-y) for a, b, _ in projected) < 1e-4
    if last == 1661:
        return
    copy, = yield from operation(1662, surface, path, dialog=True)
    assert copy.type == 'MESH' and copy.hide_render
    mod, = copy.modifiers
    assert mod.type == 'NODES' and mod.show_viewport
    def area():
        mesh = copy.evaluated_get(ctx.evaluated_depsgraph_get()).data
        return sum(p.area for p in mesh.polygons)
    visible = area()
    assert math.isclose(visible, 9 - 1.76 * 1.68, abs_tol=0.002), visible
    if last == 1663:
        render = mod.show_render
        yield from operation(1663, copy, count=0, dialog=True)
        assert not mod.show_viewport and mod.show_render == render and math.isclose(area(), 9, abs_tol=0.002)
        yield from operation(1662, copy, count=0, dialog=True)
        assert mod.show_viewport and mod.show_render == render and abs(area() - visible) < 0.002


def patch_copy(i):
    src = plane()
    if i == 1671:
        out, = yield from operation(i, src, plane(vertical=True), dialog=True)
        s = topology(out, 3, 2, 3, 2)
        for j in (0, 3):
            assert math.isclose(s.points[j+1].weight, math.sqrt(0.5), abs_tol=1e-6)
            a, b, c = (Vector(p) for p in coords(out)[j:j+3])
            assert b.x == b.z == 0 and abs((a-b).dot(c-b)) < 1e-6
            assert 0 < (a-b).length < 3 and math.isclose((a-b).length, (c-b).length, abs_tol=1e-6)
    elif i == 1666:
        deps = ctx.evaluated_depsgraph_get()
        evaluated = src.evaluated_get(deps)
        mesh = evaluated.to_mesh()
        try:
            points = [v.co + v.normal.normalized() for v in mesh.vertices]
            mesh.calc_loop_triangles()
            triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
        finally:
            evaluated.to_mesh_clear()
        out, = yield from operation(i, src, dialog=True)
        assert out.type == 'MESH' and len(points) == len(out.data.vertices)
        assert [tuple(p.vertices) for p in out.data.polygons] == triangles
        assert max((p - v.co).length for p, v in zip(points, out.data.vertices)) < 1e-5
    else:
        out, = yield from operation(i, src)
        if i == 1664:
            topology(out, 2, 4, 2, 4)
            assert coords(out) == [(u, v, 0) for v in range(4) for u in (3, 4)]
        else:
            topology(out, 7, 7, 4, 4)
            assert all(abs(z) < 1e-5 for x, y, z in coords(out))
            assert [coords(out)[k] for k in (0, 6, 42, 48)] == [coords(src)[k] for k in (0, 3, 12, 15)]


def suite():
    cases = list(map(int, os.environ['AXISMELD_CURVE_CASES'].split()))
    chain = {1661, 1662, 1663}.intersection(cases)
    for i in cases:
        if i in chain and i != min(chain):
            continue
        print('CURVE_BEGIN', i, CASES[i], flush=True)
        if i in chain:
            yield from trim(max(chain))
        elif i < 1642:
            yield from curves(i)
        elif i <= 1650:
            yield from rails(i)
        elif i in (1654, 1668, 1669, 1670):
            yield from seams(i)
        else:
            yield from patch_copy(i)
        for done in (sorted(chain) if i in chain else (i,)):
            print('CURVE_OK', done, CASES[done], flush=True)
        yield
    print('CURVE_PASS', flush=True)


steps = suite()


def tick():
    try:
        win, = ctx.window_manager.windows
        area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with ctx.temp_override(window=win, area=area, region=region):
            next(steps)
        return 0.16
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1.2)
