# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""L04. Exercise long control spans and periodic seams, then reopen in another process."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys


CASES = ('poly', 'nurbs', 'bezier', 'surface')
SCRIPT = Path(__file__).resolve()


def need(condition, detail):
    if not condition:
        raise RuntimeError(str(detail))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    with path.open('x', encoding='utf8') as stream:
        json.dump(value, stream, indent=2, allow_nan=False)


def load(path):
    return json.loads(path.read_text(encoding='utf8'))


def launch():
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_monitor_runner import isolated_environment, run_private

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='Fresh evidence directory')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--only', choices=CASES, nargs='+')
    group.add_argument('--reopen-from', type=Path, help='Previous output with a verified write.json')
    args = parser.parse_args()
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    source = args.reopen_from.resolve(strict=True) if args.reopen_from else root
    project = source / 'controls.blend'
    expected = source / 'controls.json'
    binary = digest(exe)
    receipt = load(source / 'write.json') if args.reopen_from else None
    cases = receipt['cases'] if args.reopen_from else list(args.only or CASES)
    need(cases and len(set(cases)) == len(cases) and set(cases) <= set(CASES), cases)

    def run(phase):
        work = root / phase
        work.mkdir()
        env = isolated_environment(work)
        env.update(AXM_CURVE_PHASE=phase, AXM_CURVE_CASES=' '.join(cases), AXM_CURVE_SOURCE=str(source))
        command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec']
        if phase == 'reopen':
            command.append(str(project))
        command.extend(['--python-exit-code', '1', '--python', str(SCRIPT)])
        log = work / 'events.log'
        status = run_private(command, env, log, timeout=180)
        text = log.read_text(encoding='utf8', errors='replace')
        markers = [line for line in text.splitlines() if line.startswith('CONTROL_OK ')]
        status.update(markers=markers, logSha256=digest(log))
        save(work / 'process.json', status)
        need(status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
             and text.rstrip().endswith('Blender quit')
             and not any(s in text for s in ('Traceback', 'BLI_assert', 'ERROR runtime property', 'Not freed memory'))
             and markers == [f'CONTROL_OK {phase} {key}' for key in cases], log)
        return status

    if not args.reopen_from:
        status = run('write')
        receipt = dict(cases=cases, binarySha256=binary, scriptSha256=digest(SCRIPT),
                       blendSha256=digest(project), controlsSha256=digest(expected), process=status)
        save(root / 'write.json', receipt)

    def verify():
        need(receipt['binarySha256'] == binary == digest(exe)
             and receipt['blendSha256'] == digest(project) and receipt['controlsSha256'] == digest(expected)
             and receipt['process']['logSha256'] == digest(source / 'write/events.log')
             and list(load(expected)) == cases, 'Write evidence or host changed')

    verify()
    status = run('reopen')
    verify()
    need(load(root / 'reopen/observed.json') == load(expected), 'Control data changed after reopen')
    complete = set(cases) == set(CASES) and not args.reopen_from
    result = dict(status='PASS' if complete else 'PARTIAL_PASS', source=str(source), write=receipt,
                  reopen=status, scriptSha256=digest(SCRIPT))
    save(root / 'result.json', result)
    print(result['status'], cases, root / 'result.json')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
from axismeld import modeling_adapter as adapter

ctx = bpy.context


def controls(obj):
    row, = obj.data.splines
    if row.type == 'BEZIER':
        return [[list(p.co), p.radius, p.tilt, p.hide, list(p.handle_left), list(p.handle_right),
                 p.handle_left_type, p.handle_right_type] for p in row.bezier_points]
    return [[list(p.co[:3]), p.radius, p.tilt, p.hide, p.weight] for p in row.points]


def snapshot(obj):
    row, = obj.data.splines
    return dict(name=obj.name, data=obj.data.name, kind=obj.type, spline=row.type, dimensions=obj.data.dimensions,
                transform=[list(obj.location), list(obj.rotation_euler), list(obj.scale)],
                topology=[row.point_count_u, row.point_count_v, row.order_u, row.order_v,
                          row.use_cyclic_u, row.use_cyclic_v, row.use_endpoint_u, row.use_endpoint_v,
                          row.use_bezier_u, row.use_bezier_v], points=controls(obj))


def enter(obj, key):
    obj.name = 'L04-' + key
    obj.location = (123456.25, -234567.5, 345678.75)
    obj.rotation_euler = (.375, -.25, .625)
    obj.scale = (2.5, .375, 1.75)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    ctx.view_layer.update()
    need(bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}, key)
    need(bpy.ops.curve.select_all(action='DESELECT') == {'FINISHED'}, key)
    return obj.data.splines[0]


def execute(obj, key, *, reject=False):
    before = snapshot(obj)
    allowed, reason = adapter.available(ctx, key)
    print('CONTROL_COMMAND', key, allowed, reason, flush=True)
    if reject:
        need(not allowed, (key, 'unsafe selection allowed'))
        try:
            adapter.run(ctx, key)
        except ValueError as error:
            need(str(error) == str(reason), (key, error))
        else:
            raise RuntimeError(f'{key} accepted invalid selection')
        need(snapshot(obj) == before, (key, 'rejection changed data'))
        return
    need(allowed, (key, reason))
    need(adapter.run(ctx, key) == {'FINISHED'}, key)
    after = snapshot(obj)
    old, new = before.pop('points'), after.pop('points')
    need(before == after and old != new, (key, 'unchanged controls or unexpected metadata edit'))
    return old, new


def span(obj, key):
    row = enter(obj, key)
    n = len(row.points)
    first, last = 31, n - 49
    for i, point in enumerate(row.points):
        point.select = first <= i <= last and i != n // 2
    execute(obj, 'curve.smooth_span', reject=True)
    row.points[n // 2].select = True
    old, new = execute(obj, 'curve.smooth_span')
    need(old[:first + 1] == new[:first + 1] and old[last:] == new[last:], 'Span bounds')
    need(all(a[1:] == b[1:] for a, b in zip(old, new)), 'Smooth altered point attributes')
    # Independent scalar reference for the five fixed-end smoothing passes.
    values = [p[0] for p in old[first:last + 1]]
    for _ in range(5):
        values = [values[0], *[[.3 * (x + z) + .4 * y for x, y, z in zip(a, b, c)]
                                for a, b, c in zip(values, values[1:], values[2:])], values[-1]]
    error = max(math.dist(p[0], target) for p, target in zip(new[first:last + 1], values))
    need(error < .002, ('smooth residual', error))
    execute(obj, 'curve.straighten', reject=True)
    for i, point in enumerate(row.points):
        point.select = i >= n // 2
    old, new = execute(obj, 'curve.straighten')
    start = n // 2
    need(old[:start + 2] == new[:start + 2], 'Straighten changed prefix')
    need(all(a[1:] == b[1:] for a, b in zip(old, new)), 'Straighten altered point attributes')
    origin, tangent = old[start][0], old[start + 1][0]
    axis = [(b - a) / math.dist(origin, tangent) for a, b in zip(origin, tangent)]
    distance = residual = 0.0
    for i in range(start + 1, n):
        distance += math.dist(old[i - 1][0], old[i][0])
        target = [a + d * distance for a, d in zip(origin, axis)]
        residual = max(residual, math.dist(target, new[i][0]))
    need(residual < .002, ('straight residual', residual))
    print('CONTROL_SPAN', key, n, error, residual, flush=True)


def curve(key):
    data = bpy.data.curves.new('L04-' + key, 'CURVE')
    data.dimensions, data.use_path = '3D', False
    obj = bpy.data.objects.new(data.name, data)
    ctx.collection.objects.link(obj)
    row = data.splines.new(key.upper())
    if key == 'bezier':
        row.bezier_points.add(126)
        row.use_cyclic_u = True
        for i, point in enumerate(row.bezier_points):
            angle = math.tau * i / 127
            x, y, z = 15 * math.cos(angle), 11 * math.sin(angle), 2 * math.sin(3 * angle)
            point.handle_left_type = point.handle_right_type = 'FREE'
            point.co = (x, y, z)
            point.handle_left = (x + .2 * math.sin(angle), y - .1 * math.cos(angle), z - .125)
            point.handle_right = (x - .3 * math.sin(angle), y + .2 * math.cos(angle), z + .25)
            point.radius, point.tilt = .5 + i / 128, i / 256
        points = enter(obj, key).bezier_points
        points[83].select_left_handle = True
        execute(obj, 'curve.move_seam', reject=True)
        points[83].select_control_point = True
        old, new = execute(obj, 'curve.move_seam')
        need(new == old[83:] + old[:83], 'Free handles did not follow their anchors')
    else:
        row.points.add(2048)
        if key == 'nurbs':
            row.order_u, row.use_endpoint_u = 4, True
        for i, p in enumerate(row.points):
            p.co[:3] = (i * .25, math.sin(i * .2) * 3 + (i % 2), math.cos(i * .09))
            p.weight, p.radius, p.tilt = .5 + (i % 19) / 16, .75 + (i % 13) / 16, (i % 7) / 8
        span(obj, key)
    return obj


def surface():
    need(bpy.ops.surface.primitive_nurbs_surface_torus_add() == {'FINISHED'}, 'Torus creation')
    obj = ctx.active_object
    row, = obj.data.splines
    u, v = row.point_count_u, row.point_count_v
    need(min(u, v) >= 4, (u, v))
    for axis in ('u', 'v'):
        setattr(row, 'use_bezier_' + axis, False)
        setattr(row, 'use_endpoint_' + axis, False)
        setattr(row, 'use_cyclic_' + axis, True)
    for i, p in enumerate(row.points):
        p.weight, p.radius, p.tilt = .5 + i / 64, .75 + i / 128, i / 256
    row = enter(obj, 'surface')
    for du, dv in ((u - 2, 0), (0, v - 1)):
        bpy.ops.curve.select_all(action='DESELECT')
        indices = list(range(du, u * v, u) if du else range(dv * u, (dv + 1) * u))
        for i in indices[:-1]:
            row.points[i].select = True
        execute(obj, 'surface.move_seam', reject=True)
        row.points[indices[-1]].select = True
        old, new = execute(obj, 'surface.move_seam')
        expected = [old[((y + dv) % v) * u + (x + du) % u] for y in range(v) for x in range(u)]
        need(new == expected, ('Surface seam', du, dv))
        need([p.select for p in row.points] == [i % u == 0 if du else i < u for i in range(u * v)],
             'Selected seam did not follow rotated points')
        print('CONTROL_SURFACE', u, v, du, dv, flush=True)
    return obj


def run_host():
    work = Path(os.environ['AXISMELD_TEST_ROOT'])
    source = Path(os.environ['AXM_CURVE_SOURCE'])
    phase = os.environ['AXM_CURVE_PHASE']
    cases = os.environ['AXM_CURVE_CASES'].split()
    project = source / 'controls.blend'
    need(os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_') and not bpy.app.online_access
         and '--factory-startup' in sys.argv and '--disable-autoexec' in sys.argv
         and Path(adapter.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
         and Path(bpy.utils.user_resource('CONFIG')).resolve() == (work / 'user/config').resolve(),
         'Private offline session required')
    ctx.preferences.use_preferences_save = False
    evidence = {}
    if phase == 'write':
        need(not bpy.data.filepath and not project.exists(), 'Expected an unsaved factory scene')
        for key in cases:
            obj = surface() if key == 'surface' else curve(key)
            edited = snapshot(obj)
            need(bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}, 'Exit editing')
            need(snapshot(obj) == edited, (key, 'edit data did not flush'))
            evidence[key] = edited
        save(source / 'controls.json', evidence)
        need(bpy.ops.wm.save_as_mainfile(filepath=str(project), check_existing=True) == {'FINISHED'}, project)
    else:
        need(phase == 'reopen' and bpy.data.filepath and Path(bpy.data.filepath).samefile(project), project)
        expected = load(source / 'controls.json')
        for key in cases:
            evidence[key] = snapshot(bpy.data.objects[expected[key]['name']])
        save(work / 'observed.json', evidence)
        for key in cases:
            for field, value in expected[key].items():
                need(evidence[key][field] == value, (key, 'reopen mismatch', field))
    for key in cases:
        print('CONTROL_OK', phase, key, flush=True)


def tick():
    import traceback
    try:
        win, = ctx.window_manager.windows
        area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with ctx.temp_override(window=win, area=area, region=region):
            run_host()
    except Exception:
        traceback.print_exc()
    finally:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')


bpy.app.timers.register(tick, first_interval=1.2)
