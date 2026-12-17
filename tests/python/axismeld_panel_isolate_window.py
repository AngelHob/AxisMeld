# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two equal viewports. Exercise Maya Ctrl+1, actual solid picks, box drags and displayed pixels."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--baseline', action='store_true', help='Expect unfiltered object-level Local View')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).resolve()
    mode = 'baseline' if args.baseline else 'filtered'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(script), '--', mode]
    log = root / 'events.log'
    env = isolated_environment(root)
    if args.baseline:
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '0'
    else:
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    result = run_private(cmd, env, log, timeout=180)
    data = log.read_bytes()
    with exe.open('rb') as stream:
        result['binary'] = file_digest(stream, 'sha256').hexdigest()
    path = root / 'states.jsonl'
    records = [json.loads(line) for line in path.read_text('utf8').splitlines()] if path.exists() else []
    result.update(mode=mode, script=sha256(script.read_bytes()).hexdigest(),
                  stages=[r['stage'] for r in records], failures=[r['stage'] for r in records if not r['ok']])
    passed = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and records and not result['failures'] and (root / 'pixels.json').is_file()
              and all((root / (r['stage'] + '.png')).is_file() for r in records)
              and ('PANEL_ISOLATE_OK ' + mode).encode() in data and b'Traceback' not in data
              and data.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in data)
    (root / 'result.json').write_text(json.dumps(dict(result, passed=bool(passed)), indent=2), encoding='utf8')
    sys.stdout.buffer.write(data[-3200:])
    if not passed:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bmesh
import bpy
import numpy as np
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

C = bpy.context
MODE = sys.argv[-1]
BASELINE = MODE == 'baseline'
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and MODE in ('baseline', 'filtered') and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
C.preferences.view.smooth_view = 0
# Rear and front have exposed strips as well as an occluded center.
SITES = dict(overlap=(-1.85, -.38), side=(1.15, .28), empty=(.05, -1.55),
             rear=(-2.87, .31), front=(-.73, .31), control=(2.85, .23),
             start=(-2.33, -1.28), end=(-1.30, 1.28))


def settle(n=8):
    for _ in range(n):
        yield


def region(area):
    return next(r for r in area.regions if r.type == 'WINDOW')


def views(win):
    return sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)


def split(win):
    # Leave a narrow non-3D strip to absorb the odd pixel on asymmetric layouts.
    area, = views(win)
    with C.temp_override(window=win, area=area, region=region(area)):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.42) == {'FINISHED'}
    yield from settle(12)
    left, tail = views(win)
    pad = (tail.x - left.x - left.width + 1) // 2
    outer = min(pad, win.width - tail.x - tail.width)
    fraction = (left.width + 2 * pad - 1) / (tail.width + pad + outer)
    print('SPLIT', win.width, left.x, left.width, tail.x, tail.width, pad, outer, fraction, flush=True)
    with C.temp_override(window=win, area=tail, region=region(tail)):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=fraction) == {'FINISHED'}
    yield from settle(12)
    left, right, strip = views(win)
    strip.type = 'TEXT_EDITOR'
    yield from settle()
    if left.width != right.width:
        assert abs(left.width - right.width) <= 3
        with C.temp_override(window=win, area=right, region=region(right)):
            assert bpy.ops.screen.area_move(x=strip.x - pad, y=right.y + right.height // 2,
                                            delta=left.width - right.width, snap=False) == {'FINISHED'}
        yield from settle()
    print('AREAS', [(a.x, a.width, a.height) for a in views(win)], flush=True)


def seed():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for name, rects in [('Panel', [(-3.15, -1.05, .80, 0), (-2.55, -.45, 1.05, .65), (.45, 1.95, .83, 0)]),
                        ('Control', [(2.43, 3.29, .63, 0)])]:
        coords = [(x, y, z) for a, b, h, z in rects for x, y in ((a, -h), (b, -h), (b, h), (a, h))]
        data = bpy.data.meshes.new(name)
        data.from_pydata(coords, [], [tuple(range(i, i + 4)) for i in range(0, len(coords), 4)])
        data.update()
        for domain in ('POINT', 'EDGE', 'FACE'):
            attr = data.attributes.new('Artist' + domain, 'INT', domain)
            for i, item in enumerate(attr.data):
                item.value = 100 + i
        data.attributes.active = attr
        obj = bpy.data.objects.new(name, data)
        C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj = C.scene.objects['Panel']
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, False, True)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(obj.data)
    rear = next(iter(bm.faces))
    rear.select_set(True)
    bm.faces.active = rear
    bm.select_history.clear()
    bm.select_history.add(rear)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}


def configure(area):
    v = area.spaces.active
    v.show_region_ui = v.show_region_toolbar = v.show_gizmo = False
    sh = v.shading
    sh.type, sh.light, sh.color_type = 'SOLID', 'FLAT', 'SINGLE'
    sh.single_color = (.72, .72, .72)
    sh.background_type, sh.background_color = 'VIEWPORT', (.025, .025, .025)
    sh.show_xray = sh.show_shadows = sh.show_cavity = sh.show_specular_highlight = False
    ov = v.overlay
    ov.show_overlays = True
    ov.show_ortho_grid = False
    ov.show_text = ov.show_floor = ov.show_cursor = ov.show_axis_x = ov.show_axis_y = ov.show_axis_z = False
    ov.show_retopology = ov.show_statvis = ov.show_wireframes = ov.show_face_orientation = False
    rv = v.region_3d
    rv.view_perspective = 'ORTHO'
    rv.view_rotation = (1, 0, 0, 0)
    rv.view_location = (0, 0, 0)
    rv.view_distance = 9
    area.tag_redraw()


def project(area, xy):
    r = region(area)
    p = location_3d_to_region_2d(r, r.data, Vector((*xy, 0)))
    return round(p.x), round(p.y)


def layout(areas):
    info = []
    for area in areas:
        r = region(area)
        v = area.spaces.active
        assert v.shading.type == 'SOLID' and not v.shading.show_xray and v.region_3d.view_perspective == 'ORTHO'
        points = {k: project(area, xy) for k, xy in SITES.items()}
        assert all(25 < x < r.width - 25 and 25 < y < r.height - 25 for x, y in points.values()), points
        info.append(dict(size=(r.width, r.height), transform=[tuple(row) for row in r.data.perspective_matrix],
                         points=points))
    assert info[0] == info[1], info
    return info[0]


def state():
    obj = C.scene.objects['Panel']
    assert C.mode == 'EDIT_MESH' and C.edit_object == C.active_object == obj
    bm = bmesh.from_edit_mesh(obj.data)
    values = dict(POINT=bm.verts, EDGE=bm.edges, FACE=bm.faces)
    ids = {elem: (kind, i) for kind, seq in values.items() for i, elem in enumerate(seq)}
    marks, attrs = {}, {}
    for kind, seq in values.items():
        attr = seq.layers.int['Artist' + kind]
        attrs[kind] = [e[attr] for e in seq]
        marks[kind] = [i for i, e in enumerate(seq) if e.select]
    stable = dict(mode=C.mode, domains=tuple(C.tool_settings.mesh_select_mode), attrs=attrs,
                  active_attr=obj.data.attributes.active.name, vertices=[tuple(v.co) for v in bm.verts],
                  edges=[[ids[v][1] for v in e.verts] for e in bm.edges],
                  faces=[[ids[v][1] for v in f.verts] for f in bm.faces],
                  hidden=[ids[e] for e in ids if e.hide], dirty=bpy.data.is_dirty,
                  objects=sorted((o.name, o.session_uid, o.data.session_uid, o.mode, o.select_get(),
                                  o.hide_get(), o.hide_viewport, sorted(o.data.attributes.keys()))
                                 for o in C.scene.objects))
    return dict(stable=stable, selection=marks, active=ids.get(bm.faces.active),
                history=[ids[e] for e in bm.select_history])


def differences(before, actual, expected, gesture):
    """Allow undo to mark the file dirty only on real selection events."""
    if gesture is None:
        return [key for key in before if actual[key] != before[key]]
    old, new = before['stable'], actual['stable']
    errors = [key for key in old if old[key] != new[key] and not (key == 'dirty' and new[key])]
    # SET box and blank clicks clear history but keep the previous active face.
    if gesture == 'box' or not expected:
        active, history = before['active'], []
    else:
        active = ('FACE', expected[0])
        history = [active]
    if actual['active'] != active:
        errors.append('active')
    if actual['history'] != history:
        errors.append('history')
    return errors


def coverage(win, pixels):
    # Inspect saved full-window screenshots only after all input and data checks.
    results, failures = {}, []
    for label, local in [('initial', False), ('clear', True), ('right-side', True), ('off', False)]:
        image = bpy.data.images.load(str(ROOT / (label + '.png')), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            w, h = image.size
            assert (w, h) == (win.width, win.height)
            data = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(data)
            rgb = data.reshape(h, w, 4)[:, :, :3]
            values = {}
            for panel, sites in pixels.items():
                def color(key):
                    x, y = sites[key]
                    return np.median(rgb[y - 3:y + 4, x - 3:x + 4], axis=(0, 1))

                background = color('empty')
                for key in ('rear', 'front', 'side', 'control', 'overlap'):
                    contrast = float(np.max(abs(color(key) - background)))
                    shown = not (local and panel == 'left' and
                                 (key == 'control' or (not BASELINE and key in {'front', 'side'})))
                    values[panel + '-' + key] = dict(contrast=contrast, expected=shown)
                    if not (contrast > .12 if shown else contrast < .06):
                        failures.append((label, panel, key, contrast))
            results[label] = values
        finally:
            bpy.data.images.remove(image)
    (ROOT / 'pixels.json').write_text(json.dumps(dict(values=results, failures=failures), indent=2), encoding='utf8')
    return failures


def suite():
    yield from settle(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from settle(10)
    assert C.window_manager.keyconfigs.active.name == preset
    yield from split(win)
    areas = views(win)
    left, right = areas

    def panel(area):
        return C.temp_override(window=win, area=area, region=region(area))

    with panel(left):
        seed()
    for area in areas:
        with panel(area):
            configure(area)
    yield from settle(16)
    for area in areas:
        r = region(area)
        span = project(area, (3.4, 0))[0] - project(area, (-3.4, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.84 * r.width, 1.55 * r.height)
        area.tag_redraw()
    yield from settle(12)
    geometry = layout(areas)
    pixels = {}
    for name, area in zip(('left', 'right'), areas):
        r = region(area)
        pixels[name] = {k: (r.x + x, r.y + y) for k, (x, y) in geometry['points'].items()}
    (ROOT / 'layout.json').write_text(json.dumps(dict(mode=MODE, pixels=pixels, **geometry), indent=2), encoding='utf8')
    with panel(left):
        original = state()
    assert original['active'] == ('FACE', 0) and original['history'] == [('FACE', 0)]
    assert original['stable']['domains'] == (False, False, True)
    failures = []

    previous = original

    def check(label, local, expected, gesture=None):
        nonlocal previous
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (label + '.png'))) == {'FINISHED'}
        with panel(left):
            actual = state()
        masks = []
        for area in areas:
            with panel(area):
                view = C.space_data
                visible = sorted(o.name for o in C.scene.objects
                                 if o.visible_get(view_layer=C.view_layer, viewport=view))
                masks.append((bool(view.local_view), visible))
        full = (False, ['Control', 'Panel'])
        selected = actual['selection']
        wanted_points = sorted(i for f in expected for i in original['stable']['faces'][f])
        wanted_edges = [i for i, e in enumerate(original['stable']['edges']) if all(v in wanted_points for v in e)]
        errors = differences(previous, actual, expected, gesture)
        if masks != ([(True, ['Panel']), full] if local else [full, full]):
            errors.append('views')
        if layout(areas) != geometry:
            errors.append('projection')
        if selected != dict(POINT=wanted_points, EDGE=wanted_edges, FACE=expected):
            errors.append('selection')
        previous = actual
        ok = not errors
        with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(stage=label, ok=ok, errors=errors, expected=expected, views=masks, **actual)), file=stream)
        print('PASS' if ok else 'FAIL', label, 'faces', selected['FACE'], 'expected', expected, masks, errors, flush=True)
        if not ok:
            failures.append(label)
        return actual

    def event(point, kind, value, **mods):
        win.event_simulate(type=kind, value=value, x=point[0], y=point[1], **mods)

    def toggle():
        point = pixels['left']['empty']
        event(point, 'MOUSEMOVE', 'NOTHING')
        yield from settle(4)
        event(point, 'LEFT_CTRL', 'PRESS', ctrl=True)
        event(point, 'ONE', 'PRESS', ctrl=True)
        event(point, 'ONE', 'RELEASE', ctrl=True)
        event(point, 'LEFT_CTRL', 'RELEASE')
        yield from settle(14)

    def pick(label, side, site, expected, *, local=True):
        start = pixels[side][site]
        event(start, 'MOUSEMOVE', 'NOTHING')
        yield from settle(4)
        event(start, 'LEFTMOUSE', 'PRESS')
        yield from settle(2)
        end = start
        if site == 'start':
            end = pixels[side]['end']
            for step in range(1, 7):
                xy = tuple(round(a + (b - a) * step / 6) for a, b in zip(start, end))
                event(xy, 'MOUSEMOVE', 'NOTHING')
                yield from settle(2)
        event(end, 'LEFTMOUSE', 'RELEASE')
        yield from settle(10)
        return check(label, local, expected, 'box' if site == 'start' else 'click')

    check('initial', False, [0])
    yield from toggle()
    check('on', True, [0])
    yield from pick('clear', 'left', 'empty', [])
    rear = [1] if BASELINE else [0]
    yield from pick('left-first', 'left', 'overlap', rear)
    yield from pick('right-front', 'right', 'overlap', [1])
    yield from pick('left-again', 'left', 'overlap', rear)
    yield from pick('left-side', 'left', 'side', [2] if BASELINE else [])
    yield from pick('right-side', 'right', 'side', [2])
    yield from pick('box-left', 'left', 'start', rear)
    yield from pick('box-right', 'right', 'start', [1])
    last = yield from pick('box-left-again', 'left', 'start', rear)
    yield from toggle()
    check('off', False, last['selection']['FACE'])
    yield from pick('restored', 'left', 'overlap', [1], local=False)
    failures.extend(coverage(win, pixels))
    assert not failures, failures


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('PANEL_ISOLATE_OK', MODE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    bpy.app.timers.register(tick, first_interval=1.0)
