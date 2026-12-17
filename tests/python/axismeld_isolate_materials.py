# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check edit-mode material ranges and all-faces masks with loose geometry."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
SLOTS = (3, 1, 0, 2, 1, 0)
COLORS = ((.96, .025, .025), (.025, .96, .025), (.025, .025, .96), (.96, .025, .96))
CASES = {'materials': (1, 3, 5), 'loose': tuple(range(6))}
EMPTY = (3.15, .05)
LOOSE = ((4.6, .65, 0), (4.6, 2.55, 0), (4.6, -1.65, 0))


def geometry():
    points, faces, lines, sites, notches = [], [], [], [], []
    shapes = (((0, 0), (2.2, 0), (1.1, 2.2)),
              ((0, 0), (2.2, 0), (2.2, 2.2), (0, 2.2)),
              ((0, 0), (2.2, 0), (2.2, .85), (.85, .85), (.85, 2.2), (0, 2.2)))
    for col, shape in enumerate(shapes):
        for y in (-2.7, .5):
            x = -5.35 + 2.7 * col
            ring = tuple(range(len(points), len(points) + len(shape)))
            points.extend((x + u, y + v, 0) for u, v in shape)
            faces.append(ring)
            lines.extend(zip(ring, ring[1:] + ring[:1]))
            sites.append((x + (.38 if col == 2 else .94), y + .61))
            if col == 2:
                notches.append((x + 1.55, y + 1.56))
    lines.append((len(points), len(points) + 1))
    return points + list(LOOSE), lines, faces, sites, notches


POINTS, EDGES, FACES, SITES, NOTCHES = geometry()


def dump(path, data):
    path.write_text(json.dumps(data, indent=2), encoding='utf8')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('both', *CASES), default='both')
    parser.add_argument('--gpu-backend', choices=('opengl', 'vulkan'), required=True)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Private Windows desktop and assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (args.helpers / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    result = dict(passed=False, case=args.case, requested=args.gpu_backend, binary=digest(exe),
                  script=digest(SCRIPT), helper=digest(helper))
    try:
        env = isolated_environment(root)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--gpu-backend', args.gpu_backend, '--window-geometry', '40', '40', '1680', '960',
               '--python-exit-code', '1', '--python', str(SCRIPT), '--', str(helper),
               args.case, args.gpu_backend, 'filtered']
        result.update(run_private(cmd, env, log, timeout=210))
        text = log.read_bytes()
        sys.stdout.buffer.write(text[-2000:])
        states = [json.loads(s) for s in (root / 'states.jsonl').read_text('utf8').splitlines()]
        pixels = json.loads((root / 'pixels.json').read_text('utf8'))
        result.update(backend=json.loads((root / 'gpu.json').read_text('utf8'))['backend'],
                      steps=[s['stage'] for s in states],
                      errors={s['stage']: s['errors'] for s in states if s['errors']},
                      pixel_errors=pixels['errors'])
        frames = set()
        if args.case != 'loose':
            frames.update('materials-' + k for k in ('before', 'on', 'off'))
        if args.case != 'materials':
            frames.update('loose-' + k + '-' + d for k in ('before', 'on', 'off') for d in ('EDGE', 'POINT'))
        result['passed'] = bool(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                                and b'ISOLATE_MATERIALS_COMPLETE' in text and text.rstrip().endswith(b'Blender quit')
                                and not any(k in text for k in (b'Traceback', b'BLI_assert failed:', b'Not freed memory blocks'))
                                and result['backend'] == args.gpu_backend and states and not result['errors']
                                and not result['pixel_errors'] and set(pixels['frames']) == frames
                                and all((root / (k + '.png')).stat().st_size > 0 for k in frames))
    except Exception:
        result['exception'] = traceback.format_exc()
        raise
    finally:
        dump(root / 'result.json', result)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bmesh
import bpy
import gpu
import numpy as np

HELPER, CASE, BACKEND, MODE = sys.argv[-4:]
assert MODE == 'filtered' and CASE in ('both', *CASES)
sys.path.insert(0, str(Path(HELPER).parent))
import axismeld_panel_isolate_window as panel

assert Path(panel.__file__).resolve() == Path(HELPER) and not bpy.app.timers.is_registered(panel.tick)
C, ROOT = bpy.context, panel.ROOT


def seed():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    data = bpy.data.meshes.new('Panel')
    data.from_pydata(POINTS, EDGES, FACES)
    data.update()
    assert len(data.edges) == len(EDGES) and not data.validate()
    for i, rgb in enumerate(COLORS):
        mat = bpy.data.materials.new('Slot' + str(i))
        mat.diffuse_color = (*rgb, 1)
        data.materials.append(mat)
    for face, slot in zip(data.polygons, SLOTS, strict=True):
        face.material_index = slot
    data.calc_loop_triangles()
    probes = [(t.polygon_index, tuple(sum(POINTS[v][d] for v in t.vertices) / 3 for d in (0, 1))) for t in data.loop_triangles]
    assert [sum(i == f for i, _ in probes) for f in range(6)] == [1, 1, 2, 2, 4, 4]
    for domain in ('POINT', 'EDGE', 'FACE'):
        attr = data.attributes.new('Artist' + domain, 'INT', domain)
        for i, item in enumerate(attr.data):
            item.value = 100 + i
        data.attributes.active = attr
    obj = bpy.data.objects.new('Panel', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    return probes


def reset(domain, faces=()):
    C.tool_settings.mesh_select_mode = tuple(domain == k for k in ('POINT', 'EDGE', 'FACE'))
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    bm.select_mode = {'VERT' if domain == 'POINT' else domain}
    bm.select_history.clear()
    for i, face in enumerate(bm.faces):
        if i in faces:
            face.select_set(True)
            bm.faces.active = face
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def suite():
    yield from panel.settle(12)
    backend = gpu.platform.backend_type_get().lower()
    dump(ROOT / 'gpu.json', dict(backend=backend, renderer=gpu.platform.renderer_get()))
    assert backend == BACKEND, backend
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(10)
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    areas = panel.views(win)
    left, right = areas

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        probes = seed()
        reset('FACE')
    for area in areas:
        panel.configure(area)
        area.spaces.active.shading.color_type = 'MATERIAL'
    yield from panel.settle(16)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (6, 0))[0] - panel.project(area, (-6, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(r.width, 1.5 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    layout = panel.layout(areas)
    dump(ROOT / 'layout.json', dict(layout=layout, probes=probes, slots=SLOTS))
    with context():
        initial = panel.state()['stable']
    assert [tuple(f) for f in initial['faces']] == FACES and not initial['hidden']
    edges = [tuple(sorted(e)) for e in initial['edges']]
    assert set(edges) == {tuple(sorted(e)) for e in EDGES}
    loose = dict(POINT=(LOOSE[2][:2], len(POINTS)-1),
                 EDGE=((4.6, 1.6), edges.index(EDGES[-1])))
    normal = dict(POINT=(POINTS[0][:2], 0), EDGE=((-4.25, -2.7), edges.index((0, 1))))
    if CASE != 'materials':
        for area in areas:
            gap = panel.project(area, (4.6, 0))[0] - panel.project(area, (2.25, 0))[0]
            assert gap > 75 * C.preferences.system.pixel_size + 4, gap
    evidence = dict(frames={}, errors=[])

    def screen(area, xy):
        r = panel.region(area)
        x, y = panel.project(area, xy)
        assert 12 < x < r.width - 12 and 12 < y < r.height - 12
        return x + r.x, y + r.y

    def gesture(area, xy=EMPTY, toggle=False):
        x, y = screen(area, xy)

        def event(key, value, **mods):
            win.event_simulate(type=key, value=value, x=x, y=y, **mods)
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)
        if toggle:
            event('LEFT_CTRL', 'PRESS', ctrl=True)
            event('ONE', 'PRESS', ctrl=True)
            event('ONE', 'RELEASE', ctrl=True)
            event('LEFT_CTRL', 'RELEASE')
        else:
            event('LEFTMOUSE', 'PRESS')
            yield from panel.settle(2)
            event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(14)

    def check(label, domain, expected, scope):
        errors = []
        with context():
            state = panel.state()
            slots = [f.material_index for f in bmesh.from_edit_mesh(C.edit_object.data).faces]
        views = []
        for area in areas:
            with context(area):
                view = C.space_data
                views.append((bool(view.local_view), tuple(view.axismeld_isolate_faces() or ())))
                if view.shading.color_type != 'MATERIAL' or view.shading.light != 'FLAT':
                    errors.append('material-mode')
        if views != [(bool(scope), scope), (False, ())]:
            errors.append('views')
        if panel.layout(areas) != layout:
            errors.append('projection')
        if tuple(slots) != SLOTS:
            errors.append('slots')
        for k, value in initial.items():
            if k not in ('dirty', 'domains') and state['stable'][k] != value:
                errors.append(k)
        if state['stable']['domains'] != tuple(domain == k for k in ('POINT', 'EDGE', 'FACE')):
            errors.append('domain')
        if domain == 'FACE':
            points = sorted(v for f in expected for v in FACES[f])
            lines = [i for i, edge in enumerate(edges) if all(v in points for v in edge)]
        elif domain == 'EDGE':
            points = sorted(v for e in expected for v in edges[e])
            lines = list(expected)
        else:
            points, lines = list(expected), []
        target = dict(POINT=points, EDGE=lines, FACE=list(expected) if domain == 'FACE' else [])
        if state['selection'] != target:
            errors.append('selection')
        with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(stage=label, views=views, expected=target, slots=slots,
                                  errors=errors, **state)), file=stream)
        print(label, state['selection'][domain], errors, flush=True)

    def sample(label, domain, scope):
        check(label, domain, (), scope)
        path = ROOT / (label + '.png')
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            w, h = image.size
            assert (w, h) == (win.width, win.height)
            values = np.empty(w*h*4, dtype=np.float32)
            image.pixels.foreach_get(values)
            rgb = values.reshape(h, w, 4)[:, :, :3]
            frame = evidence['frames'][label] = {}
            for side, area in (('right', right), ('left', left)):
                def patch(xy, radius=3):
                    x, y = screen(area, xy)
                    return rgb[y-radius:y+radius+1, x-radius:x+radius+1]

                def color(xy):
                    return np.median(patch(xy), axis=(0, 1))
                bg = color(EMPTY)
                record = frame[side] = dict(background=bg.tolist(), colors=[])
                for n, (i, xy) in enumerate(probes + [(-1, xy) for xy in NOTCHES]):
                    shown = i >= 0 and (not scope or side == 'right' or i in scope)
                    actual = color(xy)
                    record['colors'].append(actual.tolist())
                    if shown:
                        high = np.array(COLORS[SLOTS[i]]) > .5
                        ok = actual[high].min() > actual[~high].max() + .18
                        if side == 'left':
                            ok = ok and np.max(abs(actual-frame['right']['colors'][n])) < .06
                    else:
                        ok = np.max(abs(actual-bg)) < .045
                    if not ok:
                        evidence['errors'].append([label, side, i, n, shown])
                if domain in loose:
                    xy, _ = loose[domain]
                    contrast = float(np.max(abs(patch(xy, 6)-bg)))
                    record['contrast'] = contrast
                    shown = not scope or side == 'right'
                    if not (contrast > .055 if shown else contrast < .03):
                        evidence['errors'].append([label, side, domain, shown, contrast])
        finally:
            bpy.data.images.remove(image)
        dump(ROOT / 'pixels.json', evidence)

    for case in CASES if CASE == 'both' else (CASE,):
        scope = CASES[case]

        def frames(phase):
            for domain in (('FACE',) if case == 'materials' else ('EDGE', 'POINT')):
                with context():
                    reset(domain)
                for area in areas:
                    area.spaces.active.overlay.show_overlays = case == 'loose'
                    area.tag_redraw()
                yield from panel.settle(14)
                sample(case + '-' + phase + ('' if domain == 'FACE' else '-' + domain),
                       domain, scope if phase == 'on' else ())
                if phase == 'on' and case == 'loose':
                    for name, area, item in (('normal', left, normal), ('outside', left, loose),
                                              ('control', right, loose), ('clear', left, loose)):
                        xy, index = item[domain]
                        yield from gesture(area, xy)
                        check(case + '-' + domain + '-' + name, domain,
                              () if name in ('outside', 'clear') else (index,), scope)
            for area in areas:
                area.spaces.active.overlay.show_overlays = True
                area.tag_redraw()
            yield from panel.settle()

        yield from frames('before')
        with context():
            reset('FACE', scope)
        yield from panel.settle()
        check(case + '-seed', 'FACE', scope, ())
        yield from gesture(left, toggle=True)
        check(case + '-entered', 'FACE', scope, scope)
        yield from frames('on')
        if case == 'materials':
            for i in (1, 3, 5, 0, 2, 4):
                for side, area in (('left', left), ('right', right)):
                    yield from gesture(area, SITES[i])
                    check(f'{case}-{side}-{i}', 'FACE', (i,) if area == right or i in scope else (), scope)
            yield from gesture(left, NOTCHES[1])
            check(case + '-notch', 'FACE', (), scope)
        with context():
            reset('FACE')
        yield from panel.settle()
        yield from gesture(left, toggle=True)
        check(case + '-exit', 'FACE', (), ())
        yield from frames('off')


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('ISOLATE_MATERIALS_COMPLETE', CASE, BACKEND, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.0)
