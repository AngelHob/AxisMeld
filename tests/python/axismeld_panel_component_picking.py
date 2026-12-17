# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya point and edge isolation on a 5 x 3 patch with equal, independent viewports."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
CASES = {'point': (6, 7, 11, 12), 'edge': (1, 2, 3, 6, 7, 8)}
POINTS = [(2*x - 5, 2*y - 3, 0) for y in range(4) for x in range(6)]
FACES = [(i, i+1, i+7, i+6) for i in range(18) if i % 6 < 5]
CONTROL = (6.25, .18)
START, END = (-5.55, -3.55), (5.55, 3.55)


def closure(indices, edges):
    points, pairs = set(), set()
    for index in indices:
        ring = FACES[index]
        points.update(ring)
        pairs.update(tuple(sorted((a, b))) for a, b in zip(ring, ring[1:] + ring[:1]))
    lines = [i for i, edge in enumerate(edges) if tuple(sorted(edge)) in pairs]
    assert len(lines) == len(pairs)
    return dict(POINT=sorted(points), EDGE=lines, FACE=list(indices))


def site(vertices):
    return tuple(sum(POINTS[i][d] for i in vertices) / len(vertices) for d in (0, 1))


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, indent=2), encoding='utf8')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('both', *CASES), default='both')
    parser.add_argument('--observe', action='store_true', help='Keep a diagnostic record, never claim acceptance')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (args.helpers / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), args.case, 'filtered']
    result = run_private(cmd, env, log, timeout=210)
    text = log.read_bytes()
    path = root / 'states.jsonl'
    records = [json.loads(line) for line in path.read_text('utf8').splitlines()] if path.exists() else []
    errors = {r['stage']: r['errors'] for r in records if r['errors']}
    pixels = root / 'pixels.json'
    if pixels.exists():
        errors.update(json.loads(pixels.read_text('utf8'))['failures'])
    completed = bool(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                     and b'COMPONENT_PICKS_COMPLETE' in text and b'Traceback' not in text
                     and text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text
                     and pixels.is_file() and records and (root / 'select-all.json').is_file()
                     and all((root / (r['stage'] + '.png')).is_file() for r in records))
    result.update(binary=digest(exe), script=digest(SCRIPT), helper=digest(helper), case=args.case,
                  steps=[r['stage'] for r in records], failures=errors, completed=completed,
                  observe=args.observe, passed=completed and not errors and not args.observe)
    dump(root / 'result.json', result)
    sys.stdout.buffer.write(text[-2700:])
    if not completed or (errors and not args.observe):
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bmesh
import bpy
import numpy as np

HELPER, CASE, mode = sys.argv[-3:]
assert CASE in ('both', *CASES) and mode == 'filtered'
sys.path.insert(0, str(Path(HELPER).parent))
import axismeld_panel_isolate_window as panel

assert Path(panel.__file__).resolve() == Path(HELPER) and not bpy.app.timers.is_registered(panel.tick)
C, ROOT = bpy.context, panel.ROOT


def seed():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    control = [(x, y, 0) for x, y in ((5.75, -.5), (6.75, -.5), (6.75, .5), (5.75, .5))]
    for name, verts, faces in [('Control', control, [(0, 1, 2, 3)]), ('Panel', POINTS, FACES)]:
        data = bpy.data.meshes.new(name)
        data.from_pydata(verts, [], faces)
        data.update()
        obj = bpy.data.objects.new(name, data)
        C.scene.collection.objects.link(obj)
    for domain in ('POINT', 'EDGE', 'FACE'):
        attr = data.attributes.new('Artist' + domain, 'INT', domain)
        for i, item in enumerate(attr.data):
            item.value = i + 100
    data.attributes.active = attr
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}


def sample(win, areas, expected):
    values, failures = {}, {}
    for label, included in expected.items():
        image = bpy.data.images.load(str(ROOT / (label + '.png')), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            w, h = image.size
            assert (w, h) == (win.width, win.height)
            data = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(data)
            rgb = data.reshape(h, w, 4)[:, :, :3]
            for side, area in zip(('left', 'right'), areas):
                r = panel.region(area)

                def color(xy):
                    x, y = panel.project(area, xy)
                    x, y = x + r.x, y + r.y
                    return np.median(rgb[y-3:y+4, x-3:x+4], axis=(0, 1))

                background = color(START)
                key = label + '-' + side
                values[key] = {}
                for i in range(16):
                    x, y = site(FACES[i]) if i < 15 else CONTROL
                    contrast = float(np.max(abs(color((x+.14, y+.13)) - background)))
                    values[key][str(i) if i < 15 else 'control'] = contrast
                    shown = side == 'right' or included is None or i in included
                    if not (contrast > .12 if shown else contrast < .06):
                        failures.setdefault('pixels-' + key, []).append([i, shown, contrast])
        finally:
            bpy.data.images.remove(image)
    dump(ROOT / 'pixels.json', dict(values=values, failures=failures))


def suite():
    yield from panel.settle(12)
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
        seed()
    for area in areas:
        with context(area):
            panel.configure(area)
            area.spaces.active.region_3d.view_location = (.6, 0, 0)
    yield from panel.settle(16)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (7, 0))[0] - panel.project(area, (-7, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(r.width, 1.52 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    layout = panel.layout(areas)
    # The outer test edge must not be within Blender's pick radius of
    # the rightmost visible edge. Test masking independently of snap distance.
    if CASE != 'point':
        for area in areas:
            gap = panel.project(area, (5, 0))[0] - panel.project(area, (3, 0))[0]
            assert gap > 75 * C.preferences.system.pixel_size + 4, gap
    dump(ROOT / 'layout.json', layout)
    all_observations, frames = {}, {}

    def gesture(area, xy, *, key=None, shift=False, drag=False):
        region = panel.region(area)
        a = panel.project(area, xy)
        b = panel.project(area, END) if drag else a
        for x, y in (a, b):
            assert 12 < x < region.width-12 and 12 < y < region.height-12

        def event(kind, value, point=a, **mods):
            win.event_simulate(type=kind, value=value, x=region.x+point[0], y=region.y+point[1], **mods)
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)
        if key:
            event('LEFT_CTRL', 'PRESS', ctrl=True)
            if shift:
                event('LEFT_SHIFT', 'PRESS', ctrl=True, shift=True)
            event(key, 'PRESS', ctrl=True, shift=shift)
            event(key, 'RELEASE', ctrl=True, shift=shift)
            if shift:
                event('LEFT_SHIFT', 'RELEASE', ctrl=True)
            event('LEFT_CTRL', 'RELEASE')
        else:
            event('LEFTMOUSE', 'PRESS')
            yield from panel.settle(2)
            if drag:
                for i in range(1, 9):
                    point = tuple(round(x + (y-x)*i/8) for x, y in zip(a, b))
                    event('MOUSEMOVE', 'NOTHING', point)
                    yield from panel.settle(2)
            event('LEFTMOUSE', 'RELEASE', b)
        yield from panel.settle(12)

    for case in CASES if CASE == 'both' else (CASE,):
        domain = case.upper()
        vertices = case == 'point'
        with context():
            C.tool_settings.mesh_select_mode = (vertices, not vertices, False)
            bm = bmesh.from_edit_mesh(C.edit_object.data)
            bm.select_mode = {'VERT' if vertices else 'EDGE'}
            assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
            bm.select_history.clear()
            bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
        yield from panel.settle()
        with context():
            previous = panel.state()
        stable = previous['stable']
        assert stable['vertices'] == POINTS and [tuple(f) for f in stable['faces']] == FACES
        assert len(stable['edges']) == 38 and not stable['hidden']
        edges = [tuple(sorted(e)) for e in stable['edges']]
        scope = closure(CASES[case], edges)
        whole = closure(range(15), edges)
        seed_item, inside, outside = ((14,), (13,), (11,)) if vertices else ((8, 9), (10, 16), (11, 17))

        def index(item):
            return item[0] if vertices else edges.index(item)

        assert index(inside) in scope[domain] and index(outside) not in scope[domain]

        def check(step, *, local=True, expected=None, toggle=False, observe=False):
            nonlocal previous
            label = case + '-' + step
            with C.temp_override(window=win):
                assert bpy.ops.screen.screenshot(filepath=str(ROOT / (label + '.png'))) == {'FINISHED'}
            with context():
                actual = panel.state()
            views = []
            for area in areas:
                with context(area):
                    space = C.space_data
                    views.append((bool(space.local_view), tuple(space.axismeld_isolate_faces() or ()),
                                  sorted(o.name for o in C.scene.objects
                                         if o.visible_get(view_layer=C.view_layer, viewport=space))))
            errors = []
            full = (False, (), ['Control', 'Panel'])
            if views != ([(True, CASES[case], ['Panel']), full] if local else [full, full]):
                errors.append('views')
            if panel.layout(areas) != layout:
                errors.append('projection')
            if toggle and actual != previous:
                errors.append('toggle-state')
            for k, v in stable.items():
                if k != 'dirty' and actual['stable'][k] != v:
                    errors.append(k)
            selection = actual['selection']
            if expected is not None and selection[domain] != expected:
                errors.append('primary-selection')
            if expected is not None and len(expected) <= 1:
                points = expected if vertices else sorted(v for i in expected for v in edges[i])
                if selection != dict(POINT=points, EDGE=[] if vertices else expected, FACE=[]):
                    errors.append('click-closure')
            if step == 'left-box' and any(set(v) - set(scope[k]) for k, v in selection.items()):
                errors.append('outside-closure')
            if step == 'seed' and actual['history'] != [(domain, index(seed_item))]:
                errors.append('seed-history')
            if observe:
                all_observations[label] = dict(selected=selection, scope=scope,
                    outside={k: sorted(set(v) - set(scope[k])) for k, v in selection.items()},
                    missing={k: sorted(set(scope[k]) - set(v)) for k, v in selection.items()})
                dump(ROOT / 'select-all.json', all_observations)
            if step in ('on', 'left-box', 'native-all', 'off'):
                frames[label] = CASES[case] if local else None
            with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
                print(json.dumps(dict(stage=label, errors=errors, views=views, expected=expected, **actual)), file=stream)
            print(label, domain, selection[domain], views, errors, flush=True)
            previous = actual

        yield from gesture(left, site(seed_item))
        check('seed', local=False, expected=[index(seed_item)])
        yield from gesture(left, START, key='ONE')
        check('on', toggle=True)
        yield from gesture(left, site(inside))
        check('inside', expected=[index(inside)])
        for step, area in (('left-out', left), ('right-out', right), ('left-clear', left)):
            yield from gesture(area, site(outside))
            check(step, expected=[index(outside)] if area == right else [])
        for step, area in (('right-box', right), ('left-box', left)):
            yield from gesture(area, START, drag=True)
            check(step, expected=(whole if area == right else scope)[domain])
        for step in ('maya-all', 'native-all'):
            yield from gesture(left, site(inside))
            check('reset-' + step, expected=[index(inside)])
            if step == 'maya-all':
                yield from gesture(left, START, key='A', shift=True)
            else:
                with context():
                    assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
                yield from panel.settle()
            check(step, observe=True)
        yield from gesture(left, START, key='ONE')
        check('off', local=False, toggle=True)
    sample(win, areas, frames)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('COMPONENT_PICKS_COMPLETE', CASE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.0)
