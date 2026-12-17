# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""M77. Compare ordinary mesh editing, object Local View and two component scopes."""
import argparse
from hashlib import file_digest
import json
from math import ceil, radians
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns as clock
import traceback


SCRIPT = Path(__file__).resolve()
MODES = ('ordinary', 'local', 'sparse', 'dense', 'ordinary_again')


def dump(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, indent=2, allow_nan=False), encoding='utf8')
    temp.replace(path)


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def stats(values):
    ordered = sorted(values)
    assert ordered and ordered[0] > 0
    return dict(count=len(ordered), median=median(ordered),
                p95=ordered[ceil(len(ordered)*.95)-1], maximum=ordered[-1])


def summarize(rows, reference=None):
    assert all(r['callbacks'] >= 1 and r['request_ns'] < r['post_ns'] for r in rows)
    assert all(a['post_ns'] < b['request_ns'] for a, b in zip(rows, rows[1:]))
    if reference is not None:
        assert len(reference) == len(rows)
        for i, (r, target) in enumerate(zip(rows, reference)):
            assert max(abs(a-b) for a, b in zip(r['matrix'], target['matrix'])) < 1e-5, i
    interval = [(b['post_ns']-a['post_ns']) / 1e6 for a, b in zip(rows, rows[1:])]
    return dict(post_interval_ms=stats(interval),
                request_to_post_ms=stats([(r['post_ns']-r['request_ns']) / 1e6 for r in rows]),
                extras=sum(r['callbacks']-1 for r in rows))


def launch():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    p.add_argument('--size', type=int, default=320, help='Quads on each axis, 4 to 1000')
    p.add_argument('--frames', type=int, default=24, help='Samples per static and moving segment')
    p.add_argument('--timeout', type=int, default=420)
    args = p.parse_args()
    if not __debug__ or sys.platform != 'win32':
        p.error('Requires Windows and assertions')
    if not 4 <= args.size <= 1000 or args.frames < 3 or args.timeout < 1:
        p.error('Use --size 4..1000, --frames >=3 and a positive --timeout in seconds')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, binary=digest(exe), script=digest(SCRIPT), size=args.size,
                  frames=args.frames, timeout=args.timeout, status='launch')
    path = root / 'result.json'
    dump(path, report)
    log = root / 'events.log'
    try:
        env = isolated_environment(root)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        cmd = [str(exe), '--offline-mode', '--disable-autoexec',
               '--window-geometry', '40', '40', '1440', '900', '--python-exit-code', '1',
               '--python', str(SCRIPT), '--', str(args.size), str(args.frames)]
        report.update(run_private(cmd, env, log, timeout=args.timeout))
        text = log.read_bytes()
        report.update(quit=text.rstrip().endswith(b'Blender quit'),
                      marker=b'ISOLATE_NAVIGATION_OK' in text,
                      errors=[e.decode() for e in (b'Traceback', b'BLI_assert failed:', b'Not freed memory blocks')
                              if e in text])
        sys.stdout.buffer.write(text[-2400:])
        assert report['returncode'] == report['foreground'] == 0 and report['samples'] > 0, report
        assert report['quit'] and report['marker'] and not report['errors'], report
        data = json.loads((root / 'navigation.json').read_text('utf8'))
        assert data['complete'] and tuple(data['modes']) == MODES
        assert data['size'] == args.size and data['frames'] == args.frames
        for mode, info in data['modes'].items():
            assert (root / (mode + '.png')).stat().st_size > 0
            assert info['before']['count'] == info['after']['count'] == info['expected']
            assert all(len(info[k]) == args.frames for k in ('static', 'rotate'))
        report.update(passed=True, status='complete', comparison=data['comparison'])
    except BaseException as exc:
        report.update(status='failed', failure=repr(exc))
        raise
    finally:
        dump(path, report)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bmesh
import bpy
import gpu
from mathutils import Quaternion

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
SIZE, FRAMES = map(int, sys.argv[-2:])
FILE = ROOT / 'navigation.json'
DATA = dict(complete=False, size=SIZE, frames=FRAMES, modes={}, stage='startup')
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert os.environ['AXISMELD_TEST_ISOLATE_COMPONENTS'] == '1'
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
C.preferences.system.viewport_aa = 'OFF'
C.preferences.view.smooth_view = 0


def stage(label):
    DATA['stage'] = label
    dump(FILE, DATA)
    print('M77', label, flush=True)


def rotation(index):
    return Quaternion((0, 0, 1), radians(index * 32 / FRAMES)) @ Quaternion((1, 0, 0), radians(23))


def toggle():
    assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False,
                                    allow_empty=False) == {'FINISHED'}


def suite():
    yield .5
    win, = C.window_manager.windows
    area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    region, = (r for r in area.regions if r.type == 'WINDOW')
    space = area.spaces.active
    rv = space.region_3d

    def context():
        return C.temp_override(window=win, area=area, region=region)

    stage('grid')
    with context():
        assert set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'} and C.mode == 'OBJECT'
        for obj in list(C.scene.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        start = clock()
        assert bpy.ops.mesh.primitive_grid_add(x_subdivisions=SIZE, y_subdivisions=SIZE,
                                               size=6, calc_uvs=False) == {'FINISHED'}
        grid = C.active_object
        assert len(grid.data.polygons) == SIZE**2 and not grid.modifiers
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = (False, False, True)
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        DATA['setup_ms'] = (clock()-start)/1e6
        space.show_region_ui = space.show_region_toolbar = space.show_gizmo = False
        sh = space.shading
        sh.type, sh.light, sh.color_type = 'SOLID', 'FLAT', 'SINGLE'
        sh.show_xray = sh.show_shadows = sh.show_cavity = False
        ov = space.overlay
        ov.show_overlays = True
        ov.show_text = ov.show_floor = ov.show_cursor = ov.show_ortho_grid = False
        ov.show_retopology = ov.show_statvis = ov.show_wireframes = False
        rv.view_perspective = 'ORTHO'
        rv.view_distance = 10.0
        rv.view_location = (0, 0, 0)
        rv.view_rotation = rotation(0)
        area.tag_redraw()
    yield .5
    DATA.update(backend=gpu.platform.backend_type_get(), renderer=gpu.platform.renderer_get(),
                version=bpy.app.version_string, region=[region.width, region.height],
                aa=C.preferences.system.viewport_aa, counts=[(SIZE+1)**2, 2*SIZE*(SIZE+1), SIZE**2])
    mid = SIZE//2
    sparse = tuple(y*SIZE+x for y in (mid-1, mid) for x in (mid-1, mid))
    dense = tuple(range(SIZE**2))
    seen = []
    callback_errors = []

    def post():
        try:
            if C.window == win and C.area == area and C.region == region:
                timestamp = clock()
                seen.append((timestamp, [v for row in C.region_data.perspective_matrix for v in row]))
        except BaseException:
            callback_errors.append(traceback.format_exc())

    def redraw(index=None, action=None):
        first = len(seen)
        requested = clock()
        if action is not None:
            with context():
                begin = clock()
                action()
                action_ms = (clock()-begin)/1e6
        if index is not None:
            rv.view_rotation = rotation(index)
        region.tag_redraw()
        while len(seen) == first:
            yield .001
            assert not callback_errors, callback_errors
        timestamp, matrix = seen[first]
        row = dict(request_ns=requested, post_ns=timestamp, callbacks=len(seen)-first, matrix=matrix)
        if action is not None:
            row.update(action_ms=action_ms, first_post_ms=(timestamp-requested)/1e6)
        return row

    def verify(local, expected):
        with context():
            assert C.mode == 'EDIT_MESH' and C.edit_object == grid
            assert tuple(C.tool_settings.mesh_select_mode) == (False, False, True)
            assert (region.width, region.height) == tuple(DATA['region'])
            assert space.shading.type == 'SOLID' and space.overlay.show_overlays
            bm = bmesh.from_edit_mesh(grid.data)
            assert [len(bm.verts), len(bm.edges), len(bm.faces)] == DATA['counts']
            assert (grid.data.total_vert_sel, grid.data.total_edge_sel, grid.data.total_face_sel) == (0, 0, 0)
            session = space.axismeld_isolate_session
            assert bool(space.local_view) == bool(session) == local
            begin = clock()
            mask = tuple(space.axismeld_isolate_faces() or ())
            elapsed = (clock()-begin)/1e6
            assert mask == expected, (len(mask), len(expected), mask[:8], expected[:8])
            return dict(session=session, count=len(mask), mask_read_ms=elapsed)

    handler = bpy.types.SpaceView3D.draw_handler_add(post, (), 'WINDOW', 'POST_PIXEL')
    try:
        for _ in range(3):
            yield from redraw(0)
        for mode in MODES:
            faces = sparse if mode == 'sparse' else dense if mode == 'dense' else ()
            local = mode in ('local', 'sparse', 'dense')
            info = DATA['modes'][mode] = dict(expected=len(faces), summary={})
            stage(mode + '/enter')

            def enter():
                if faces:
                    assert space.axismeld_restore_faces(faces)
                else:
                    toggle()

            info['entry'] = yield from redraw(action=enter if local else None)
            info['before'] = verify(local, faces)
            session = info['before']['session']
            yield from redraw(0)
            with C.temp_override(window=win):
                assert bpy.ops.screen.screenshot(filepath=str(ROOT / (mode + '.png'))) == {'FINISHED'}
            yield .15
            stage(mode + '/idle')
            n, start = len(seen), clock()
            yield .5
            info['idle'] = dict(duration_ms=(clock()-start)/1e6, callbacks=len(seen)-n)
            for segment in ('static', 'rotate'):
                stage(mode + '/' + segment)
                moving = segment == 'rotate'
                yield from redraw(-1 if moving else 0)
                anchor = yield from redraw(0)
                rows = info[segment] = []
                previous = anchor
                for i in range(1, FRAMES+1):
                    row = yield from redraw(i if moving else None)
                    rows.append(row)
                    assert space.axismeld_isolate_session == session and bool(space.local_view) == local
                    delta = max(abs(a-b) for a, b in zip(row['matrix'], previous['matrix']))
                    assert (delta > 1e-7) == moving, (mode, segment, i, delta)
                    previous = row
                baseline = DATA['modes']['ordinary'][segment] if mode != 'ordinary' else None
                info['summary'][segment] = summarize(rows, baseline)
                print('TIMES', mode, segment, info['summary'][segment], flush=True)
            stage(mode + '/verify')
            info['after'] = verify(local, faces)
            assert info['after']['session'] == session
            yield from redraw(0)
            if local:
                info['exit'] = yield from redraw(action=toggle)
                info['restored'] = verify(False, ())
            assert not callback_errors, callback_errors
        DATA['total_post_callbacks'] = len(seen)
    finally:
        bpy.types.SpaceView3D.draw_handler_remove(handler, 'WINDOW')

    comparison = DATA['comparison'] = {}
    for mode, info in DATA['modes'].items():
        comparison[mode] = {}
        for segment in ('static', 'rotate'):
            summary = info['summary'][segment]
            baseline = DATA['modes']['local']['summary'][segment]
            comparison[mode][segment] = {metric: dict(median_ms=s['median'], p95_ms=s['p95'],
                delta_vs_local_ms=s['median']-baseline[metric]['median'])
                for metric, s in summary.items() if metric.endswith('_ms')}
    DATA['complete'] = True
    stage('done')


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        print('ISOLATE_NAVIGATION_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        DATA.update(complete=False, error=traceback.format_exc())
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        try:
            dump(FILE, DATA)
        finally:
            os._exit(1)
    return None


if __name__ == '__main__':
    bpy.app.timers.register(tick, first_interval=1.0)
