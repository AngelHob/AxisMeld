# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check first and warm frames on a coordinate edit then invalidate the same masked copy."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
WEST = (0, 1, 7, 8)
COLUMNS = (-3.20, -2.23, -1.13, .21, 3.08, 3.94)
SITES = [(x, y) for y in (-.5, .5, 2.5, 3.5) for x in COLUMNS]
FRAMES = ('initial-warm', 'coords-first', 'coords-warm', 'invalid-first', 'invalid-warm')
COLORS = ((1, 1, 0), (0, 1, 0), (1, 0, 1), (0, 0, 1), (0, 1, 1))


def visible(stage, side, x, y):
    if y > 2.:
        if stage.startswith('invalid') and side == 'left':
            return False
        if not stage.startswith('initial'):
            x -= .75
    return -3.5 < x < (-1.5 if side == 'left' else 3.5)


def verdict(row):
    name = row['stage']
    first = name.endswith('-first')
    if len(row['markers']) != 2 or len(row['pixels']) != 2:
        return 'unverified'
    if row['before'] != row['after'] or (first and row['before'] != [1, 1]):
        return 'unverified'
    if not first and min(row['before']) < 12:
        return 'unverified'
    for rgb in row['markers']:
        if any(abs(c-v) > .22 for c, v in zip(rgb, COLORS[FRAMES.index(name)], strict=True)):
            return 'unverified'
    errors = []
    for side, values in zip(('left', 'right'), row['pixels'], strict=True):
        for (x, y), v in zip(SITES, values, strict=True):
            if not (v > .12 if visible(name, side, x, y) else v < .06):
                errors.append((side, x, y, v))
    return errors or 'passed'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=('flip', 'replace'), default='flip')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    modules = [helper, fixtures / 'axismeld_isolate_loop_events.py', fixtures / 'axismeld_duplicate_scope.py']
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    result = dict(case=args.case, binary=digest(exe), script=digest(SCRIPT),
                  helpers={p.name: digest(p) for p in modules}, passed=False)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), args.case, 'filtered']
    try:
        env = isolated_environment(root)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        result.update(run_private(cmd, env, log, timeout=180))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2600:])
        trace = root / 'diagnostics.jsonl'
        records = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        frames = [r for r in records if r['stage'] in FRAMES]
        result['frames'] = {r['stage']: verdict(r) for r in frames}
        result['last'] = records[-1] if records else None
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and b'MASKED_VALIDITY_DONE' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit')
                            and [r['stage'] for r in frames] == list(FRAMES)
                            and all(r['verdict'] == verdict(r) == 'passed' for r in frames)
                            and all((root / (f + '.png')).stat().st_size for f in FRAMES)
                            and result['helpers'] == {p.name: digest(p) for p in modules}
                            and result['script'] == digest(SCRIPT) and result['binary'] == digest(exe))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def note(stage, **values):
    with (ROOT / 'diagnostics.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **values)), file=stream)
    print('VALIDITY', stage, values, flush=True)


def topology(mesh):
    return dict(uid=mesh.session_uid, xyz=[tuple(v.co) for v in mesh.vertices],
                edges=[tuple(e.vertices) for e in mesh.edges],
                faces=[list(p.vertices) for p in mesh.polygons],
                corners=[(l.vertex_index, l.edge_index) for l in mesh.loops])


def save_frame(stage, pixels):
    height, width, channels = pixels.shape
    assert pixels.dtype == np.uint8 and channels == 4
    image = imbuf.new((width, height))
    try:
        with image.with_buffer(write=True) as buf:
            rgba = np.asarray(buf)
            assert rgba.shape == pixels.shape and rgba.dtype == np.uint8
            rgba[:, :, :3] = pixels[:, :, :3]
            rgba[:, :, 3] = 255
            del rgba
        imbuf.write(image, filepath=str(ROOT / (stage + '.png')))
    finally:
        image.free()
    return hashlib.sha256(pixels[:, :, :3].tobytes()).digest()


def read_frame(row, probes, markers, size, rgb_digest):
    image = imbuf.load(str(ROOT / (row['stage'] + '.png')))
    try:
        with image.with_buffer() as buf:
            rgb = np.array(buf, copy=True)[:, :, :3]
        assert rgb.dtype == np.uint8 and rgb.shape[:2] == size
        assert hashlib.sha256(rgb.tobytes()).digest() == rgb_digest
    finally:
        image.free()

    def color(xy):
        x, y = xy
        return np.median(rgb[y-3:y+4, x-3:x+4], axis=(0, 1)) / 255.

    row['markers'] = [color(p).tolist() for p in markers]
    row['pixels'] = [[float(np.max(abs(color(p) - color(bg)))) for p in pts] for bg, *pts in probes]
    row['verdict'] = verdict(row)
    note(**row)


def context(win, area):
    return C.temp_override(window=win, area=area, region=panel.region(area))


def source_state():
    state = panel.state()
    for key in ('objects', 'dirty'):
        del state['stable'][key]
    state['matrix'] = list(map(tuple, C.edit_object.matrix_world))
    return state


def suite():
    yield from panel.settle(14)
    C.preferences.system.viewport_aa = '8'
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    C.preferences.edit.use_global_undo = True
    yield from panel.settle()
    assert C.window_manager.keyconfigs.active.name == preset
    win, = C.window_manager.windows
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.split(win)
    left, right = areas = panel.views(win)
    with context(win, left):
        grid.setup()
        C.tool_settings.mesh_select_mode = (False, False, True)
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    for area in areas:
        with context(win, area):
            panel.configure(area)
            C.space_data.region_3d.view_location = (.375, 1.5, 0)
            C.space_data.shading.show_backface_culling = False
    yield from panel.settle(14)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.73 * r.width, 1.04 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    for area in areas:
        assert panel.project(area, (1, 0))[0] - panel.project(area, (0, 0))[0] >= 48
    with context(win, left):
        assert C.space_data.axismeld_restore_faces(WEST)
    yield from panel.settle(14)
    xy = scope.point(left, (-2., -.5))
    for button, value, wait in (('MOUSEMOVE', 'NOTHING', 5), ('LEFTMOUSE', 'PRESS', 2), ('LEFTMOUSE', 'RELEASE', 10)):
        win.event_simulate(type=button, value=value, x=xy[0], y=xy[1])
        yield from panel.settle(wait)
    x, y = scope.point(left, (0, 1.5))
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from panel.settle(10)
    with context(win, left):
        source = source_state()
        session = C.space_data.axismeld_isolate_session
        assert session and source['selection']['FACE'] == [1] and len(C.scene.objects) == 1
    for key, value in (('LEFT_CTRL', 'PRESS'), ('D', 'PRESS'), ('D', 'RELEASE'), ('LEFT_CTRL', 'RELEASE')):
        win.event_simulate(type=key, value=value, ctrl=(key, value) != ('LEFT_CTRL', 'RELEASE'), x=x, y=y)
    yield from panel.settle(16)
    with context(win, left):
        assert source_state() == source
        copy, = (o for o in C.scene.objects if o != C.edit_object)
        assert copy.data != C.edit_object.data and copy.matrix_world == C.edit_object.matrix_world
        assert copy.mode == 'OBJECT' and not copy.select_get() and not win.modal_operators
        matrix = copy.matrix_world.copy()
        matrix.translation.y += 3.
        copy.matrix_world = matrix
        C.view_layer.update()
        start = topology(copy.data)
        assert start['faces'] == source['stable']['faces'] and len(start['faces']) == 14
    yield from panel.settle(14)

    def points():
        return [[scope.point(a, p) for p in [(0, 1.5), *SITES]] for a in areas]

    probes = points()
    markers = [(panel.region(a).x + 30, panel.region(a).y + 48) for a in areas]
    pointers = [panel.region(a).as_pointer() for a in areas]
    assert C.preferences.system.viewport_aa == '8'
    note('setup', session=session, markers=markers, probes=probes, mesh=start, aa=C.preferences.system.viewport_aa,
         backend=gpu.platform.backend_type_get(), copy=copy.session_uid, case=CASE)
    counts, records, faults = [0, 0], [], []
    phase = 0

    def post():
        if C.window != win or not C.region or C.region.as_pointer() not in pointers:
            return
        try:
            side = pointers.index(C.region.as_pointer())
            counts[side] += 1
            slot = phase if not phase or counts[side] == 1 else phase + 1
            shader = gpu.shader.from_builtin('UNIFORM_COLOR')
            batch = batch_for_shader(shader, 'TRI_STRIP', {'pos': ((18, 36), (42, 36), (18, 60), (42, 60))})
            shader.bind()
            shader.uniform_float('color', (*COLORS[slot], 1.))
            batch.draw(shader)
        except Exception:
            faults.append(traceback.format_exc())

    size = (win.width, win.height)
    snapshots, rgb_digests = {}, {}

    def composed(_xy):
        # POST_PIXEL identifies the frame, but its active buffer can contain only overlays.
        # wm_draw_window_onscreen has blitted both 3D regions before drawing paint cursors.
        if faults or C.window != win or not C.region or C.region.as_pointer() not in pointers:
            return
        try:
            if phase and counts == [1, 1]:
                slot = phase
            elif min(counts) >= 12:
                slot = phase + 1 if phase else 0
            else:
                return
            stage = FRAMES[slot]
            if stage in snapshots or stage in rgb_digests:
                return
            before = counts.copy()
            fb = gpu.state.active_framebuffer_get()
            assert tuple(fb.viewport_get()) == (0, 0, *size), (fb.viewport_get(), size)
            raw = fb.read_color(0, 0, *size, 4, 0, 'UBYTE')
            pixels = np.frombuffer(raw, dtype=np.uint8).reshape(size[1], size[0], 4).copy()
            snapshots[stage] = (before, counts.copy(), pixels)
        except Exception:
            faults.append(traceback.format_exc())

    def capture(stage):
        assert not faults, faults
        assert stage in snapshots, (stage, 'missing composed frame', counts, list(snapshots))
        before, after, pixels = snapshots.pop(stage)
        row = dict(stage=stage, before=before, after=after)
        rgb_digests[stage] = save_frame(stage, pixels)
        records.append(row)
        note('capture', name=stage, before=row['before'], after=row['after'])
        assert probes == points()
        for area in areas:
            with context(win, area):
                assert C.preferences.system.viewport_aa == '8'
                assert source_state() == source and copy.matrix_world == matrix
                assert len(C.scene.objects) == 2 and not copy.select_get() and copy.mode == 'OBJECT'
                assert not C.space_data.shading.show_backface_culling
                view = C.space_data
                assert bool(view.local_view) == (area == left)
                assert tuple(view.axismeld_isolate_faces() or ()) == (WEST if area == left else ())
                if area == left:
                    assert view.axismeld_isolate_session == session

    def frames():
        for attempt in range(100):
            if min(counts) >= 1:
                break
            assert not faults, faults
            for area in areas:
                area.tag_redraw()
            yield .001
        assert min(counts) >= 1, counts
        if phase:
            capture(FRAMES[phase])
        for attempt in range(100):
            if min(counts) >= 12:
                break
            for area in areas:
                area.tag_redraw()
            yield .02
        capture(FRAMES[phase + 1 if phase else 0])

    handler = bpy.types.SpaceView3D.draw_handler_add(post, (), 'WINDOW', 'POST_PIXEL')
    cursor = None
    try:
        cursor = bpy.types.WindowManager.draw_cursor_add(composed, (), 'VIEW_3D', 'WINDOW')
        yield from frames()
        phase = 1
        counts[:] = [0, 0]
        with context(win, left):
            mesh = copy.data
            for v in mesh.vertices:
                v.co.x += .75
            mesh.update()
            C.view_layer.update()
            moved = topology(mesh)
            expected = dict(start, xyz=[(x + .75, y, z) for x, y, z in start['xyz']])
            assert moved == expected
            note('coords', mesh=moved)
        yield from frames()
        phase = 3
        counts[:] = [0, 0]
        with context(win, left):
            if CASE == 'flip':
                mesh.polygons[13].flip()
                mesh.update()
            else:
                copy.data = mesh.copy()
            C.view_layer.update()
            changed = topology(copy.data)
            note('changed', mesh=changed)
            if CASE == 'flip':
                assert all(changed[k] == moved[k] for k in ('uid', 'xyz', 'edges'))
                assert len(changed['faces']) == 14 and changed['faces'][:13] == moved['faces'][:13]
                assert len(changed['corners']) == len(moved['corners']) == 56
                assert changed['corners'][:52] == moved['corners'][:52]
                old = moved['faces'][13]
                assert changed['faces'][13] == [old[0], *old[:0:-1]]
            else:
                assert changed['uid'] != moved['uid'] and changed == dict(moved, uid=changed['uid'])
        yield from frames()
    finally:
        try:
            if cursor is not None:
                bpy.types.WindowManager.draw_cursor_remove(cursor)
        finally:
            bpy.types.SpaceView3D.draw_handler_remove(handler, 'WINDOW')

    assert not faults and not snapshots and (win.width, win.height) == size, (faults, list(snapshots))
    for row in records:
        read_frame(row, probes, markers, (win.height, win.width), rgb_digests[row['stage']])
    assert [r['stage'] for r in records] == list(FRAMES)
    assert all(r['verdict'] == 'passed' for r in records), [(r['stage'], r['verdict']) for r in records]


def tick():
    try:
        delay = next(steps)
        return delay if delay is not None else .035
    except StopIteration:
        print('MASKED_VALIDITY_DONE', CASE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        note('exception', error=traceback.format_exc())
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import gpu
    import imbuf
    import numpy as np
    from gpu_extras.batch import batch_for_shader

    helper, CASE, mode = sys.argv[-3:]
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel
    import axismeld_duplicate_scope as scope
    import axismeld_isolate_loop_events as grid

    assert mode == 'filtered' and CASE in ('flip', 'replace')
    assert all(Path(m.__file__).resolve().parent == Path(helper).parent for m in (panel, scope, grid))
    assert not bpy.app.timers.is_registered(panel.tick)
    ROOT, C = panel.ROOT, bpy.context
    grid.C, grid.bpy, scope.panel = C, bpy, panel
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
