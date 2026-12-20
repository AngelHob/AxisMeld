# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the actual Show / Isolate Select / Bookmarks menu on a private Windows desktop."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
GROUPS = {'Amber Patch': (0, 2), 'Cobalt Wing': (1, 2)}
SAVE = 'Bookmark Current Faces'
STAGES = ('initial', 'single', 'double')


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path, default=SCRIPT.parent)
    parser.add_argument('--resume-options', type=Path, help='Prior menu run with both face bookmarks checked')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (args.helpers / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    image = (fixtures / 'axismeld_hotbox_image_fixture.py').resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    prev = args.resume_options.resolve(strict=True) if args.resume_options else None
    originals = {}

    def checked_inputs():
        files = ['result.json', 'states.jsonl', 'events.log', *(stage + '-2.png' for stage in STAGES)]
        return {key: digest(prev / key) for key in files}

    if prev:
        assert not root.is_relative_to(prev)
        originals = checked_inputs()
        prior = json.loads((prev / 'result.json').read_bytes())
        assert not prior['passed'] and prior['samples'] and prior['foreground'] == 0
        assert (prior['binary'], prior['helper'], prior['image']) == (digest(exe), digest(helper), digest(image))
        assert prior['states'][:18] == [stage for stage in STAGES for _ in range(6)]
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    env['AXM_BOOKMARK_RESUME'] = str(prev) if prev else ''
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(helper), str(image), 'filtered']
    result = run_private(cmd, env, log, timeout=150)
    text = log.read_bytes()
    trace = root / 'states.jsonl'
    states = [json.loads(s)['stage'] for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
    if prev:
        assert checked_inputs() == originals
    marker = b'MENU_BOOKMARK_OPTIONS_OK' if prev else b'MENU_BOOKMARK_OK'
    passed = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and marker in text and b'Traceback' not in text and text.rstrip().endswith(b'Blender quit')
              and b'Not freed memory blocks' not in text and 'cancelled' in states and 'icons' in states)
    result.update(binary=digest(exe), helper=digest(helper), image=digest(image), script=digest(SCRIPT),
                  states=states, passed=passed)
    if prev:
        result.update(partial=True, previous=originals)
    output = 'options.json' if prev else 'result.json'
    (root / output).write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-2400:])
    if not passed:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import blf
import bpy
import imbuf
import numpy as np
from axismeld import face_bookmarks as fb, face_isolation as isolation, view_isolation

HELPER, IMAGE, mode = sys.argv[-3:]
sys.path[:0] = [str(Path(HELPER).parent), str(Path(IMAGE).parent)]
import axismeld_panel_isolate_window as panel
import axismeld_hotbox_image_fixture as images

assert Path(panel.__file__).resolve() == Path(HELPER) and not bpy.app.timers.is_registered(panel.tick)
assert Path(images.__file__).resolve() == Path(IMAGE) and mode == 'filtered' and fb.available()
RESUME = os.environ.get('AXM_BOOKMARK_RESUME')
C, ROOT = bpy.context, panel.ROOT
assert not C.preferences.filepaths.use_scripts_auto_execute


def record(stage, **data):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(stage=stage, **data)), file=stream)
    print(stage, data, flush=True)


def read_pixels(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = image.size
        return np.asarray(image.pixels[:], dtype=np.float32).reshape(h, w, 4)
    finally:
        bpy.data.images.remove(image)


def shot(stage):
    path = ROOT / (stage + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    return read_pixels(path)


def glyph(label):
    # Render the caption with the current Blender font, as in axismeld_edit_object_menu.
    scale = C.preferences.system.ui_scale
    blf.disable(0, blf.WORD_WRAP)
    blf.size(0, C.preferences.ui_styles[0].widget.points * scale)
    blf.color(0, 1, 1, 1, 1)
    blf.position(0, 4, 10 * scale, 0)
    path = ROOT / ('glyph-' + label + '.png')
    if not path.exists():
        canvas = imbuf.new((int(blf.dimensions(0, label)[0]) + 16, int(45 * scale)))
        with blf.bind_imbuf(0, canvas):
            blf.draw_buffer(0, label)
        imbuf.write(canvas, filepath=str(path))
        canvas.free()
    mask = read_pixels(path)[:, :, 3] > .35
    y, x = np.nonzero(mask)
    return mask[y.min():y.max()+1, x.min():x.max()+1]


def caption(stage, screen, label, boxes):
    template = glyph(label)
    gh, gw = template.shape
    best, bounds = 0., None
    for left, bottom, right, top in boxes:
        light = screen[bottom:top, left:right, :3].min(axis=2)
        h, w = light.shape
        if h < gh or w < gw:
            continue
        shape = (h + gh - 1, w + gw - 1)
        spectrum = np.fft.rfft2(template[::-1, ::-1], s=shape)
        for level in (.12, .18, .3, .5):
            ink = light > level
            hits = np.fft.irfft2(np.fft.rfft2(ink, s=shape) * spectrum, s=shape)[gh-1:h, gw-1:w]
            sums = np.pad(ink, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
            counts = sums[gh:, gw:] - sums[:-gh, gw:] - sums[gh:, :-gw] + sums[:-gh, :-gw]
            scores = 2 * hits / (counts + template.sum())
            y, x = np.unravel_index(scores.argmax(), scores.shape)
            if scores[y, x] > best:
                best = float(scores[y, x])
                bounds = left + int(x), bottom + int(y), gw, gh
    record(stage, label=label, boxes=boxes, score=best, bounds=bounds)
    assert best > .75, (stage, label, best)
    return bounds


def center(bounds):
    x, y, w, h = bounds
    return round(x + w / 2), round(y + h / 2)


def mouse(point, click):
    x, y = point
    C.window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    if click:
        yield from panel.settle(3)
        C.window.event_simulate(type='LEFTMOUSE', value='PRESS', x=x, y=y)
        yield from panel.settle(2)
        C.window.event_simulate(type='LEFTMOUSE', value='RELEASE', x=x, y=y)
    yield from panel.settle(15 if click else 26)


def escape(point):
    x, y = point
    for value in ('PRESS', 'RELEASE'):
        C.window.event_simulate(type='ESC', value=value, x=x, y=y)
        yield from panel.settle(3)
    yield from panel.settle(10)


def open_menu(stage):
    header = next(r for r in C.area.regions if r.type == 'TOOL_HEADER')
    assert header.height > 1
    scale = C.preferences.system.ui_scale
    screen = shot(stage + '-header')
    boxes = [(header.x, header.y, header.x + header.width, header.y + header.height)]
    for level, label in enumerate(('Show', 'Isolate Select', 'Bookmarks')):
        bounds = caption(stage, screen, label, boxes)
        yield from mouse(center(bounds), level == 0)
        popup = shot(stage + '-' + str(level))
        changed = np.abs(popup[:, :, :3] - screen[:, :, :3]).max(axis=2) > .004
        boxes = images.observed_menu_rectangles(images.menu_background_mask(popup) & changed,
                                                 50 * scale, 12 * scale)
        screen = popup
    rows = {label: caption(stage, screen, label, boxes) for label in GROUPS}
    return screen, boxes, rows, icon_slots(screen, rows, scale)


def icon_slots(screen, rows, scale):
    # Compare the icon slots just left of the text, independent of popup placement.
    icons = {}
    for name, bounds in rows.items():
        x, y = bounds[0], center(bounds)[1]
        radius = round(10 * scale)
        icons[name] = screen[y-radius:y+radius, x-round(27*scale):x-1, :3].copy()
    return icons


def prior_icons(folder):
    states = [json.loads(s) for s in (folder / 'states.jsonl').read_text('utf8').splitlines()]
    for count, stage in enumerate(STAGES):
        state, *rows = [row for row in states if row['stage'] == stage]
        expected = list(GROUPS)[:count]
        assert state['expected'] == expected and len(set(state['checked'])) == count
        assert state['faces'] == sorted({i for key in expected for i in GROUPS[key]})
        assert [r['label'] for r in rows] == ['Show', 'Isolate Select', 'Bookmarks', *GROUPS]
        assert all(r['score'] > .75 for r in rows)
        screen = read_pixels(folder / (stage + '-2.png'))
        locations = {r['label']: r['bounds'] for r in rows if r['label'] in GROUPS}
        yield icon_slots(screen, locations, C.preferences.system.ui_scale)


def save_options(screen, boxes):
    # The main button now saves immediately. Only the gear opens the name dialog.
    bounds = caption('save', screen, SAVE, boxes)
    x, y = center(bounds)
    right, = [r for l, b, r, t in boxes if l <= x < r and b <= y < t]
    radius = round(9 * C.preferences.system.ui_scale)
    assert right - 2 * radius > bounds[0] + bounds[2]
    slot = screen[y-radius:y+radius, right-2*radius:right, :3]
    assert int((slot.min(axis=2) > .16).sum()) >= 8
    return right - radius, y


def compare_icons(samples):
    # Align the two labels' different ascenders and side bearings before comparison.
    def distance(a, b):
        a, b = (rgb.min(axis=2) > .16 for rgb in (a, b))
        assert min(a.sum(), b.sum()) >= 8
        return min(float(np.logical_xor(a, np.roll(b, (dy, dx), (0, 1))).sum()) / (int(a.sum()) + int(b.sum()))
                   for dx in range(-3, 4) for dy in range(-3, 4))

    first = next(iter(GROUPS))
    face, check = samples[0][first], samples[1][first]
    gap = distance(face, check)
    errors = {}
    for i, icons in enumerate(samples):
        for key in GROUPS:
            d0, d1 = distance(face, icons[key]), distance(check, icons[key])
            errors[f'{i}-{key}'] = [d0, d1]
    record('icons', gap=gap, distances=errors)
    assert gap > .12, 'No visible transition from face icon to checked icon'
    for i, expected in enumerate(((), (first,), GROUPS, GROUPS)):
        for key in GROUPS:
            face_error, check_error = errors[f'{i}-{key}']
            assert (check_error < face_error if key in expected else face_error < check_error), (i, key)


def suite():
    yield from panel.settle(14)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    C.window.workspace['axismeld_maya_layout'] = 1
    C.preferences.view.language = 'en_US'
    C.preferences.view.use_translate_interface = True
    theme = C.preferences.themes[0].user_interface
    for item in (theme.wcol_menu_back, theme.wcol_menu_item):
        item.inner = item.inner_sel = (.8, .04, .65, 1)
    yield from panel.settle(14)
    assert C.window_manager.keyconfigs.active.name == preset and bpy.app.translations.locale == 'en_US'
    panel.seed()
    panel.configure(C.area)
    tokens = {name: fb.edit(C, 'CREATE', name=name, visible_faces=ids) for name, ids in GROUPS.items()}
    assert len(set(tokens.values())) == 2
    yield from panel.settle(20)
    assert isolation.supported(C)
    before = panel.state()
    assert before['selection']['FACE'] == [0]

    def directories():
        return getattr(C.edit_object, fb.DIRECTORY), getattr(C.scene, view_isolation.BOOKMARKS)

    original = directories()

    def verify(stage, count):
        expected = list(GROUPS)[:count]
        wanted = sorted({i for key in expected for i in GROUPS[key]})
        actual, checked = list(isolation.visible(C)), sorted(isolation.checks(C))
        record(stage, faces=actual, checked=checked, expected=expected)
        assert actual == wanted and checked == sorted(tokens[k] for k in expected)
        assert (C.space_data.local_view is not None) == bool(count)
        assert directories() == original and panel.state() == before
        for name, ids in GROUPS.items():
            assert fb.members(C, tokens[name]) == {C.edit_object: {'FACE': ids}}

    if RESUME:
        samples = list(prior_icons(Path(RESUME)))
        for token in tokens.values():
            assert isolation.change(C, token, True) == {'FINISHED'}
        yield from panel.settle(15)
        verify('ready', 2)
        screen, boxes, _, _ = yield from open_menu('options')
    else:
        samples = []
        for count, stage in enumerate(STAGES):
            verify(stage, count)
            screen, boxes, rows, icons = yield from open_menu(stage)
            samples.append(icons)
            if count < 2:
                yield from mouse(center(rows[list(GROUPS)[count]]), True)
    save = save_options(screen, boxes)
    yield from mouse(save, True)
    dialog = shot('dialog')
    changed = np.abs(dialog[:, :, :3] - screen[:, :, :3]).max(axis=2) > .03
    y, x = np.nonzero(changed)
    rect = [(int(x.min()), int(y.min()), int(x.max()) + 1, int(y.max()) + 1)]
    cancel = caption('dialog', dialog, 'Cancel', rect)
    name = caption('dialog', dialog, 'Name', rect)
    assert center(name)[1] > center(cancel)[1]
    yield from escape(save)
    verify('cancelled', 2)
    _, _, rows, icons = yield from open_menu('restored')
    samples.append(icons)
    compare_icons(samples)
    yield from escape(center(rows[next(iter(GROUPS))]))


steps = suite()


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('MENU_BOOKMARK_OPTIONS_OK' if RESUME else 'MENU_BOOKMARK_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
