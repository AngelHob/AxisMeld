# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise weighted NURBS position handles in a private AxisMeld window."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Use Windows Python with assertions enabled')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1600', '960', '--python-exit-code', '1',
           '--python', str(Path(__file__).resolve())]
    result = dict(passed=False)
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=100))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1800:])
        stages = [json.loads(line)['stage'] for line in (root / 'states.jsonl').read_text('utf8').splitlines()]
        result['stages'] = stages
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and b'SURFACE_HANDLES_OK' in data and b'Traceback' not in data
                            and data.rstrip().endswith(b'Blender quit')
                            and stages == ['seed', 'cancel-preview', 'cancel', 'stale-preview', 'stale',
                                           'apply-preview', 'apply'])
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def snapshot(spline):
    return tuple((tuple(point.co), point.weight) for point in spline.points)


def basis(t):
    a = 1 - t
    return a**3, 3*a*a*t, 3*a*t*t, t**3


def factors(data, u, v):
    raw = [a * b * row[1] for (a, b), row in zip(
        ((a, b) for b in basis(v) for a in basis(u)), data)]
    return [r / sum(raw) for r in raw]


def position(data, factors):
    return Vector(tuple(sum(row[0][axis] * weight for row, weight in zip(data, factors))
                        for axis in range(3)))


def record(stage, spline, **info):
    with (Path(os.environ['AXISMELD_TEST_ROOT']) / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, controls=snapshot(spline), **info)), file=stream)


def suite():
    assert __debug__ and not bpy.app.background
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield .65
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def panel():
        return C.temp_override(window=win, area=area, region=region)

    with panel():
        assert C.mode == 'OBJECT' and C.window_manager.keyconfigs.active.name == preset
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete()
        assert bpy.ops.surface.primitive_nurbs_surface_surface_add(location=(2, -1, .5)) == {'FINISHED'}
        obj = C.active_object
        sp = obj.data.splines[0]
        assert (sp.point_count_u, sp.point_count_v) == (4, 4)
        sp.order_u = sp.order_v = 4
        sp.use_endpoint_u = sp.use_endpoint_v = True
        for i, point in enumerate(sp.points):
            point.co[:3] = (i % 4 - 1.5, i // 4 - 1.5, 0)
            point.weight = .75 if i in (5, 10) else (1.5 if i in (6, 9) else 1.25)
        C.view_layer.update()
        matrix = obj.matrix_world.copy()
        view, rv = C.space_data, C.region_data
        view.shading.type = 'SOLID'
        view.shading.show_xray = False
        view.overlay.show_overlays = True
        rv.view_rotation = (1, 0, 0, 0)
        rv.view_perspective = 'ORTHO'
        rv.view_location = obj.location
        rv.view_distance = 7
        area.tag_redraw()
    yield .6
    record('seed', sp, stride=len(sp.points[0].co), matrix=list(map(list, matrix)))

    def event(kind, value, xy):
        win.event_simulate(type=kind, value=value, x=region.x + xy[0], y=region.y + xy[1])

    def project(point):
        return view3d_utils.location_3d_to_region_2d(region, rv, point)

    for phase in ('cancel', 'stale', 'apply'):
        before = snapshot(sp)
        assert all(w != 1 and (len(co) == 3 or co[3] == w) for co, w in before)
        aim = matrix @ position(before, factors(before, .5, .5))
        start = tuple(round(n) for n in project(aim))
        end = (start[0] + 43, start[1] - 27)
        event('MOUSEMOVE', 'NOTHING', start)
        yield .14
        with panel():
            assert C.active_object == obj and bpy.ops.curve.axismeld_surface_handles.poll()
            assert bpy.ops.curve.axismeld_surface_handles('INVOKE_DEFAULT', True, locked=True,
                                                    normal_only=False) == {'RUNNING_MODAL'}
        yield .12
        event('LEFTMOUSE', 'PRESS', start)
        yield .12
        s = handles._session
        assert s and s.dragging and s.mode == 'POSITION' and s.locked, phase
        uv = tuple(s.uv)
        assert all(.4 < t < .6 for t in uv)
        weights = factors(before, *uv)
        origin = matrix @ position(before, weights)
        assert (project(origin) - Vector(start)).length < 1
        assert (s.center - origin).length < 2e-5
        event('MOUSEMOVE', 'NOTHING', end)
        yield .13
        assert s.dragging and s.changed and snapshot(sp) == before
        event('LEFTMOUSE', 'RELEASE', end)
        yield .14
        assert handles._session is s and not s.dragging and s.changed and not s.failed
        assert snapshot(sp) == before and (project(s.center) - Vector(end)).length < 1
        record(phase + '-preview', sp, start=start, end=end, params=uv, center=list(s.center))
        if phase == 'stale':
            sp.points[0].weight = 1.375
            expected = snapshot(sp)
            assert expected != before and expected[1:] == before[1:]
        key = 'ESC' if phase == 'cancel' else 'RET'
        event(key, 'PRESS', end)
        event(key, 'RELEASE', end)
        yield .42
        assert handles._session is None and obj.matrix_world == matrix
        after = snapshot(sp)
        changed = [i for i in range(16) if after[i] != before[i]]
        record(phase, sp, changed=changed)
        if phase != 'apply':
            assert after == (before if phase == 'cancel' else expected)
            continue
        assert changed == [5, 6, 9, 10], changed
        assert all(a[1] == b[1] and a[0][3:] == b[0][3:] for a, b in zip(before, after))
        at = view3d_utils.region_2d_to_location_3d
        delta = matrix.to_3x3().inverted() @ (at(region, rv, end, origin) - at(region, rv, start, origin))
        denom = sum(weights[i] ** 2 for i in changed)
        for i in changed:
            actual = Vector(after[i][0][:3]) - Vector(before[i][0][:3])
            assert (actual - delta * (weights[i] / denom)).length < 2e-5, (i, actual, delta)
        assert (project(matrix @ position(after, weights)) - Vector(end)).length < 1


def tick():
    try:
        return next(steps)
    except StopIteration:
        print('SURFACE_HANDLES_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        sys.stdout.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
    else:
        import bpy
        from bpy_extras import view3d_utils
        from mathutils import Vector
        from axismeld import surface_handles as handles
        C = bpy.context
        steps = suite()
        bpy.app.timers.register(tick, first_interval=1.2)
