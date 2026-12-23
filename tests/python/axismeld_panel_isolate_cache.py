# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""M74. Redraw an isolated rear face with a dirty corner index, or test Skin fallback."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
STAGES = {
    'loop': ['initial', 'warm', 'steady', 'dirty', 'left', 'right', 'again', 'off'],
    'skin': ['initial', 'fallback', 'left', 'right', 'side', 'off'],
}


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, indent=2), encoding='utf8')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('all', *STAGES), default='all')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Requires Windows and assertions')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe = args.blender.resolve(strict=True)
    helper = (args.helpers / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    report = dict(binary=digest(exe), script=digest(SCRIPT), helper=digest(helper),
                  case=args.case, cases={}, passed=False)
    dump(root / 'result.json', report)
    for case in STAGES if args.case == 'all' else [args.case]:
        work = root / case
        work.mkdir()
        env = isolated_environment(work)
        env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
        cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
               '--python', str(SCRIPT), '--', str(helper), case, 'filtered']
        log = work / 'events.log'
        result = report['cases'][case] = run_private(cmd, env, log, timeout=180)
        dump(root / 'result.json', report)
        raw = log.read_bytes()
        path = work / 'states.jsonl'
        rows = [json.loads(line) for line in path.read_text('utf8').splitlines()] if path.exists() else []
        stages = [row['stage'] for row in rows]
        px = work / 'pixels.json'
        failures = json.loads(px.read_text('utf8'))['failures'] if px.exists() else ['no pixels']
        failures.extend({r['stage']: r['errors']} for r in rows if r['errors'])
        passed = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                  and stages == STAGES[case] and not failures and (work / 'layout.json').is_file()
                  and (work / (case + '.json')).is_file()
                  and all((work / (s + '.png')).is_file() for s in stages)
                  and f'PANEL_CACHE_OK {case}'.encode() in raw and b'Traceback' not in raw
                  and raw.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in raw)
        result.update(passed=passed, stages=stages, failures=failures)
        dump(root / 'result.json', report)
        sys.stdout.buffer.write(raw[-2400:])
        if not passed:
            raise SystemExit(1)
    report['passed'] = True
    dump(root / 'result.json', report)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bmesh
import bpy
import numpy as np
from axismeld import face_bookmarks, face_isolation

HELPER, CASE, mode = sys.argv[-3:]
assert CASE in STAGES and mode == 'filtered' and os.environ['AXISMELD_TEST_ISOLATE_COMPONENTS'] == '1'
sys.path.insert(0, str(Path(HELPER).parent))
import axismeld_panel_isolate_window as panel

assert Path(panel.__file__).resolve() == Path(HELPER) and not bpy.app.timers.is_registered(panel.tick)
C, ROOT = bpy.context, panel.ROOT
assert ROOT.name == CASE
C.preferences.system.viewport_aa = 'OFF'


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def skin_state():
    bm = mesh()
    layer = bm.verts.layers.skin['skin_modifier_radius']
    names = ('skin_modifier_radius', 'skin_modifier_root')
    attrs = C.edit_object.data.attributes
    info = {k: (attrs[k].domain, attrs[k].data_type) for k in names}
    assert list(info.values()) == [('POINT', 'FLOAT2'), ('POINT', 'BOOLEAN')], info
    roots = [i for i, v in enumerate(bm.verts) if v[layer].use_root]
    assert roots == [8] and not C.edit_object.modifiers
    return dict(attrs=info, roots=roots, radii=[tuple(v[layer].radius) for v in bm.verts])


def corners():
    faces = list(mesh().faces)
    assert len(faces) == 3 and all(len(f.loops) == 4 for f in faces)
    loops = [l for f in faces for l in f.loops]
    src = next(l for l in faces[0].loops if l.vert.co.x < -3 and l.vert.co.y < 0)
    dst = next(l for l in faces[2].loops if l.vert.co.x > 1 and l.vert.co.y < 0)
    return loops, src, dst


def compare(win, pixels):
    failures, values, crops, deltas = [], {}, {}, {}
    for stage in STAGES[CASE]:
        image = bpy.data.images.load(str(ROOT / (stage + '.png')), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            w, h = image.size
            assert (w, h) == (win.width, win.height)
            data = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(data)
            rgb = data.reshape(h, w, 4)[:, :, :3]
            values[stage] = {}
            for side, sites in pixels.items():
                def color(key):
                    x, y = sites[key]
                    return np.median(rgb[y-3:y+4, x-3:x+4], axis=(0, 1))

                bg = color('empty')
                local = stage not in ('initial', 'off') and side == 'left'
                for key in ('corner', 'rear', 'overlap', 'front', 'side', 'control'):
                    visible = not (local and (key == 'control' or (CASE == 'loop' and key in ('front', 'side'))))
                    diff = float(np.max(np.abs(color(key) - bg)))
                    values[stage][side + '-' + key] = dict(visible=visible, contrast=diff)
                    if not (diff > .12 if visible else diff < .06):
                        failures.append([stage, side, key, diff])
                if stage in ('warm', 'steady', 'dirty'):
                    x0, y0 = sites['lo']
                    x1, y1 = sites['hi']
                    crop = rgb[y0:y1, x0:x1]
                    assert crop.size > 0
                    if stage == 'warm':
                        crops[side] = crop.copy()
                    else:
                        changed = int(np.count_nonzero(np.max(np.abs(crops[side] - crop), axis=2) > .06))
                        deltas[stage + '-' + side] = changed
                        if changed > 8:
                            failures.append([stage, side, 'changed pixels', changed])
        finally:
            bpy.data.images.remove(image)
    dump(ROOT / 'pixels.json', dict(values=values, changed=deltas, failures=failures))
    return failures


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
        panel.seed()
        if CASE == 'skin':
            bm = mesh()
            layer = bm.verts.layers.skin.verify()
            for i, v in enumerate(bm.verts):
                v[layer].radius = (.17, .17)
                v[layer].use_root = i == 8
            bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
            original_skin = skin_state()
            dump(ROOT / 'skin.json', original_skin)
    for area in areas:
        with context(area):
            panel.configure(area)
    yield from panel.settle(16)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.4, 0))[0] - panel.project(area, (-3.4, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.84 * r.width, 1.55 * r.height)
        area.tag_redraw()
    yield from panel.settle(12)
    panel.SITES.update(corner=(-2.91, -.61), lo=(-3.28, -1.18), hi=(3.32, 1.18))
    geometry = panel.layout(areas)
    pixels = {}
    for side, area in zip(('left', 'right'), areas):
        r = panel.region(area)
        pixels[side] = {k: (r.x + x, r.y + y) for k, (x, y) in geometry['points'].items()}
    dump(ROOT / 'layout.json', dict(pixels=pixels, **geometry))
    failures, token, sessions = [], '', None
    with context():
        previous = panel.state()

    def check(stage, expected, *, click=False):
        nonlocal previous, sessions
        with C.temp_override(window=win):
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (stage + '.png'))) == {'FINISHED'}
        with context():
            actual = panel.state()
            if CASE == 'skin':
                assert skin_state() == original_skin
        errors = panel.differences(previous, actual, expected, 'click' if click else None)
        points = sorted(i for f in expected for i in actual['stable']['faces'][f])
        edges = [i for i, e in enumerate(actual['stable']['edges']) if all(v in points for v in e)]
        if actual['selection'] != dict(POINT=points, EDGE=edges, FACE=expected) or actual['stable']['hidden']:
            errors.append('selection or hidden')
        previous = actual
        views = []
        for i, area in enumerate(areas):
            with context(area):
                view = C.space_data
                local = i == 0 and stage not in ('initial', 'off')
                masked = local and CASE == 'loop'
                visible = sorted(o.name for o in C.scene.objects if o.visible_get(view_layer=C.view_layer, viewport=view))
                mask = list(view.axismeld_isolate_faces() or ())
                checked = face_isolation.checked(C)
                views.append(dict(local=bool(view.local_view), visible=visible, mask=mask, checked=checked,
                                  session=view.axismeld_isolate_session))
                if (bool(view.local_view) != local or visible != (['Panel'] if local else ['Control', 'Panel'])
                        or mask != ([0] if masked else []) or checked != (token if masked else '')):
                    errors.append('view ' + str(i))
        if stage not in ('initial', 'off'):
            current = [v['session'] for v in views]
            if sessions is None:
                sessions = current
            if sessions != current or current[0] <= 0 or current[1]:
                errors.append('session')
        if geometry != panel.layout(areas):
            errors.append('projection')
        with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(stage=stage, views=views, errors=errors, expected=expected, **actual)), file=stream)
        print(stage, views, errors, flush=True)
        if errors:
            failures.append(stage)

    def gesture(side, site, toggle=False):
        x, y = pixels[side][site]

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

    check('initial', [0])
    yield from gesture('left', 'empty', True)
    if CASE == 'loop':
        with context():
            assert tuple(C.space_data.axismeld_isolate_faces()) == (0,)
            assert bpy.ops.view3d.axismeld_isolation_bookmark('EXEC_DEFAULT', kind='FACE_BOOKMARK',
                                                       action='CREATE', name='Rear') == {'FINISHED'}
        yield from panel.settle(12)
        with context():
            row, = face_bookmarks.rows(C)
            token = row[0]
            assert token and face_isolation.members(C, token) == (0,)
            assert bpy.ops.view3d.axismeld_isolation_recall('EXEC_DEFAULT', kind='FACE_BOOKMARK',
                                                     token=token) == {'FINISHED'}
        yield from panel.settle(14)
        with context():
            previous = panel.state()
        draws = [0, 0]

        def count_draw():
            for i, area in enumerate(areas):
                if C.area == area and C.region == panel.region(area):
                    draws[i] += 1

        handler = bpy.types.SpaceView3D.draw_handler_add(count_draw, (), 'WINDOW', 'POST_PIXEL')
        for stage in ('warm', 'steady'):
            for area in areas:
                area.tag_redraw()
            yield from panel.settle(10)
            check(stage, [0])
        assert not failures, failures
        draws[:] = [0, 0]
        with context():
            loops, src, dst = corners()
            before = [l.index for l in loops]
            assert before == list(range(12)), before
            proof = dict(before=before, source=src.index, replacement=dst.index, token=token)
            assert src.index < 4 and 8 <= dst.index < len(loops)
            src.index = dst.index
            proof['assigned'] = [l.index for l in loops]
            assert proof['assigned'][proof['source']] == proof['replacement']
        dump(ROOT / 'loop.json', proof)
        for area in areas:
            area.tag_redraw()
        yield from panel.settle(12)
        proof['redraws'] = draws.copy()
        dump(ROOT / 'loop.json', proof)
        assert all(draws), draws
        check('dirty', [0])
        bpy.types.SpaceView3D.draw_handler_remove(handler, 'WINDOW')
        with context():
            proof['after_redraw'] = [l.index for l in corners()[0]]
        dump(ROOT / 'loop.json', proof)
        rear = [0]
    else:
        check('fallback', [0])
        rear = [1]
    for stage, side, site, expected in [('left', 'left', 'overlap', rear), ('right', 'right', 'overlap', [1]),
                                        ('again', 'left', 'overlap', [0]) if CASE == 'loop'
                                        else ('side', 'left', 'side', [2])]:
        yield from gesture(side, site)
        check(stage, expected, click=True)
    if CASE == 'loop':
        with context():
            loops, src, dst = corners()
            proof['after_picks'] = [l.index for l in loops]
            if src.index == proof['replacement']:
                src.index = proof['source']
            proof['restored'] = [l.index for l in loops]
            assert proof['restored'] == proof['before']
        dump(ROOT / 'loop.json', proof)
    yield from gesture('left', 'empty', True)
    check('off', [0] if CASE == 'loop' else [2])
    failures.extend(compare(win, pixels))
    assert not failures, failures


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('PANEL_CACHE_OK', CASE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    bpy.app.timers.register(tick, first_interval=1.0)
