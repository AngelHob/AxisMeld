# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Stationary Workbench pixels, real clicks and overlapping face bookmark toggles."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
GROUPS = {'A': (0, 2), 'B': (1, 2)}
# label, operator argument, ordered checks, expected isolated faces (empty = normal view)
PLAN = (
    ('manual', 'key', '', (0,)),
    ('manual-A', 'A', 'A', (0, 2)),
    ('manual-AB', 'B', 'AB', (0, 1, 2)),
    ('manual-B', 'A', 'B', (1, 2)),
    ('restored-manual', 'B', '', (0,)),
    ('ordinary', 'exit', '', ()),
    ('ordinary-A', 'A', 'A', (0, 2)),
    ('restored-ordinary', 'A', '', ()),
)


def shown(mask, right, key):
    if right or not mask:
        return True
    return {'rear': 0 in mask, 'front': 1 in mask, 'side': 2 in mask, 'control': False,
            'overlap': 0 in mask or 1 in mask}[key]


def hit(mask, right, key):
    if key == 'side':
        return [2] if shown(mask, right, 'side') else []
    return [1] if shown(mask, right, 'front') else [0]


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
    parser.add_argument('--observe', action='store_true', help='Diagnostics only, including builds without checks()')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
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
           '--python', str(SCRIPT), '--', str(helper), 'filtered']
    result = run_private(cmd, env, log, timeout=240)
    text = log.read_bytes()
    path = root / 'states.jsonl'
    records = [json.loads(line) for line in path.read_text('utf8').splitlines()] if path.exists() else []
    errors = {r['stage']: r['errors'] for r in records if r['errors']}
    pixels = root / 'pixels.json'
    if pixels.exists():
        errors.update(json.loads(pixels.read_text('utf8'))['failures'])
    completed = bool(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                     and b'UNION_COMPLETE' in text and b'Traceback' not in text and text.rstrip().endswith(b'Blender quit')
                     and b'Not freed memory blocks' not in text and pixels.is_file()
                     and len(records) == len(PLAN) * 5
                     and all((root / f'{label}-{n}.png').is_file() for label, *_ in PLAN for n in (1, 2)))
    result.update(binary=digest(exe), script=digest(SCRIPT), helper=digest(helper),
                  steps=[r['stage'] for r in records], failures=errors, completed=completed,
                  observe=args.observe, passed=completed and not errors and not args.observe)
    dump(root / 'result.json', result)
    sys.stdout.buffer.write(text[-2200:])
    if not completed or (errors and not args.observe):
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
import numpy as np
from axismeld import face_bookmarks as fb, face_isolation as isolation

HELPER, mode = sys.argv[-2:]
assert mode == 'filtered' and fb.available()
sys.path.insert(0, str(Path(HELPER).parent))
import axismeld_panel_isolate_window as panel

assert Path(panel.__file__).resolve() == Path(HELPER) and not bpy.app.timers.is_registered(panel.tick)
C, ROOT = bpy.context, panel.ROOT


def measure(win, pixels):
    # Read saved pixels only after all clicks. Loading image IDs during the
    # stationary test can itself send global notifiers and invalidate drawing.
    samples, failures, deltas = {}, {}, {}
    for label, _, _, mask in PLAN:
        for n in (1, 2):
            key = f'{label}-{n}'
            image = bpy.data.images.load(str(ROOT / (key + '.png')), check_existing=False)
            try:
                image.colorspace_settings.name = 'Non-Color'
                w, h = image.size
                assert (w, h) == (win.width, win.height)
                data = np.empty(w*h*4, dtype=np.float32)
                image.pixels.foreach_get(data)
                rgb = data.reshape(h, w, 4)[:, :, :3]
                values = samples[key] = {}
                for side, sites in pixels.items():
                    def color(site):
                        x, y = sites[site]
                        return np.median(rgb[y-3:y+4, x-3:x+4], axis=(0, 1))

                    background = color('empty')
                    values[side + '-empty'] = dict(rgb=background.tolist())
                    for site in ('rear', 'front', 'side', 'control', 'overlap'):
                        sample = color(site)
                        contrast = float(np.max(abs(sample - background)))
                        expected = shown(mask, side == 'right', site)
                        values[side + '-' + site] = dict(rgb=sample.tolist(), contrast=contrast, expected=expected)
                        if not (contrast > .12 if expected else contrast < .06):
                            failures.setdefault('pixels-' + key, []).append([side, site, expected, contrast])
            finally:
                bpy.data.images.remove(image)
        first, last = samples[label + '-1'], samples[label + '-2']
        deltas[label] = {k: max(abs(a-b) for a, b in zip(first[k]['rgb'], last[k]['rgb'])) for k in first}
        dump(ROOT / 'pixels.json', dict(samples=samples, max_rgb_delta=deltas, failures=failures))


def suite():
    yield from panel.settle(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    C.preferences.system.viewport_aa = '8'
    yield from panel.settle(10)
    assert C.window_manager.keyconfigs.active.name == preset
    yield from panel.split(win)
    areas = panel.views(win)
    left, right = areas

    def context(area=left):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context():
        panel.seed()
        tokens = {key: fb.edit(C, 'CREATE', name=key, visible_faces=faces) for key, faces in GROUPS.items()}
        assert len(set(tokens.values())) == 2
        for key, token in tokens.items():
            assert fb.members(C, token) == {C.edit_object: {'FACE': GROUPS[key]}}
        directory = getattr(C.edit_object, fb.DIRECTORY)
        assert panel.state()['selection']['FACE'] == [0]
    for area in areas:
        with context(area):
            panel.configure(area)
    yield from panel.settle(16)
    for area in areas:
        r = panel.region(area)
        span = panel.project(area, (3.4, 0))[0] - panel.project(area, (-3.4, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.84*r.width, 1.55*r.height)
        area.tag_redraw()
    yield from panel.settle(24)
    geometry = panel.layout(areas)
    pixels = {}
    for side, area in zip(('left', 'right'), areas):
        r = panel.region(area)
        pixels[side] = {k: (r.x+x, r.y+y) for k, (x, y) in geometry['points'].items()}
    multi = getattr(isolation, 'checks', None)
    dump(ROOT / 'layout.json', dict(pixels=pixels, tokens=tokens, checks=bool(multi), **geometry))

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
            yield from panel.settle(12)

    with context():
        previous = panel.state()

    def check(label, mask, keys, *, selection=None, status=None):
        nonlocal previous
        errors, views = [], {}
        with context():
            actual = panel.state()
            if getattr(C.edit_object, fb.DIRECTORY) != directory:
                errors.append('directory')
        if status is not None and status != {'FINISHED'}:
            errors.append('operator-' + str(status))
        if selection is None:
            errors.extend(panel.differences(previous, actual, (), None))
        else:
            errors.extend(panel.differences(previous, actual, selection, 'click'))
            points = sorted(v for index in selection for v in actual['stable']['faces'][index])
            edges = [i for i, edge in enumerate(actual['stable']['edges']) if all(v in points for v in edge)]
            if actual['selection'] != dict(POINT=points, EDGE=edges, FACE=selection):
                errors.append('click')
        if panel.layout(areas) != geometry or C.preferences.system.viewport_aa != '8':
            errors.append('view-settings')
        for side, area in zip(('left', 'right'), areas):
            expected = mask if area == left else ()
            wanted = [tokens[k] for k in keys] if area == left else []
            with context(area):
                space = C.space_data
                checks = multi(C) if multi else None
                visible = sorted(o.name for o in C.scene.objects if o.visible_get(view_layer=C.view_layer, viewport=space))
                info = views[side] = dict(local=bool(space.local_view), session=space.axismeld_isolate_session,
                                          mask=tuple(space.axismeld_isolate_faces() or ()), checked=isolation.checked(C),
                                          checks=None if checks is None else sorted(checks), objects=visible)
            if info['local'] != bool(expected) or info['mask'] != expected:
                errors.append(side + '-range')
            if visible != (['Panel'] if expected else ['Control', 'Panel']):
                errors.append(side + '-objects')
            if info['checked'] != (wanted[-1] if wanted else ''):
                errors.append(side + '-last')
            if not isinstance(checks, frozenset) or checks != frozenset(wanted):
                errors.append(side + '-checks' if multi else 'missing-checks')
        with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(stage=label, mask=mask, keys=keys, want=selection, views=views,
                                  errors=errors, **actual)), file=stream)
        print(label, views['left']['mask'], actual['selection']['FACE'], errors, flush=True)
        previous = actual

    for label, action, keys, mask in PLAN:
        status = None
        if action in ('key', 'exit'):
            if action == 'key' or left.spaces.active.local_view:
                yield from gesture('left', 'empty', toggle=True)
        else:
            with context():
                status = bpy.ops.view3d.axismeld_isolation_recall('EXEC_DEFAULT', kind='FACE_BOOKMARK',
                                                           toggle=True, token=tokens[action])
        # Do not move the mouse, tag redraw or request a mask before both captures.
        for n, ticks in enumerate((24, 12), 1):
            yield from panel.settle(ticks)
            with C.temp_override(window=win):
                assert bpy.ops.screen.screenshot(filepath=str(ROOT / f'{label}-{n}.png')) == {'FINISHED'}
        check(label, mask, keys, status=status)
        for side in ('left', 'right'):
            for site in ('side', 'overlap'):
                yield from gesture(side, site)
                check(f'{label}-{side}-{site}', mask, keys, selection=hit(mask, side == 'right', site))
    measure(win, pixels)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('UNION_COMPLETE', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1.0)
