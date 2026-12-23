# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare observed Maya dropdowns and an independent Info palette in a disposable GUI."""
from functools import lru_cache
import os
from pathlib import Path
import sys
import traceback

import blf
import bpy
import imbuf
import numpy as np

from bl_ui import space_axismeld_menu_palette as palette

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ART = Path(os.environ.get('AXISMELD_TEST_ARTIFACTS', ROOT)).resolve()
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert not bpy.app.background and not bpy.data.filepath
ART.mkdir(parents=True, exist_ok=True)
prefs = bpy.context.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = prefs.view.show_tooltips = False
prefs.view.language = 'en_US'


def wait(count=7):
    for _ in range(count):
        yield


def pixels(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = image.size
        rgba = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(rgba)
        return rgba.reshape(height, width, 4)
    finally:
        bpy.data.images.remove(image)


def shot(win, name):
    path = ART / (name + '.png')
    area = max(win.screen.areas, key=lambda a: a.width * a.height)
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win, area=area, region=region):
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    print('SCREENSHOT', path, flush=True)
    return pixels(path)[:, :, :3].min(axis=2)


@lru_cache(None)
def glyph(label, size=1):
    scale = prefs.system.ui_scale
    blf.disable(0, blf.WORD_WRAP)
    blf.size(0, prefs.ui_styles[0].widget.points * scale * size)
    blf.color(0, 1, 1, 1, 1)
    blf.position(0, 4, 10 * scale, 0)
    canvas = imbuf.new((int(blf.dimensions(0, label)[0]) + 16, int(45 * scale)))
    with blf.bind_imbuf(0, canvas):
        blf.draw_buffer(0, label)
    path = ROOT / 'palette-glyph.png'
    imbuf.write(canvas, filepath=str(path))
    canvas.free()
    ink = pixels(path)[:, :, 3] > .35
    y, x = np.nonzero(ink)
    return ink[y.min():y.max()+1, x.min():x.max()+1]


def find(screen, label, left=0, bottom=0, *, size=1):
    """Locate the rendered glyphs independently of operator labels and layout coordinates."""
    template = glyph(label, size)
    h, w = screen.shape
    gh, gw = template.shape
    assert h >= gh and w >= gw, (label, screen.shape, template.shape)
    shape = (h + gh - 1, w + gw - 1)
    spectrum = np.fft.rfft2(template[::-1, ::-1], s=shape)
    best = (0., 0, 0)
    for level in (.15, .3, .08, .055, .45):
        ink = screen > level
        hits = np.fft.irfft2(np.fft.rfft2(ink, s=shape) * spectrum, s=shape)[gh-1:h, gw-1:w]
        sums = np.pad(ink, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        counts = sums[gh:, gw:] - sums[:-gh, gw:] - sums[gh:, :-gw] + sums[:-gh, :-gw]
        scores = 2 * hits / (counts + template.sum())
        y, x = np.unravel_index(scores.argmax(), scores.shape)
        best = max(best, (float(scores[y, x]), int(x), int(y)))
        if best[0] > .80:
            break
    score, x, y = best
    assert score > .73, ('missing or clipped text', label, best)
    print('LABEL', label, round(score, 3), x + left, y + bottom, flush=True)
    return x + left + gw // 2, y + bottom + gh // 2


def gesture(win, point, *, click=True):
    for key, value in [('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'RELEASE')]:
        win.event_simulate(type=key, value=value, x=int(point[0]), y=int(point[1]))
        yield from wait(3)
        if not click:
            break
    yield from wait()


def escape(win):
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type='ESC', value=value, x=20, y=20)
    yield from wait()


def dropdown(win, name):
    scale = prefs.system.ui_scale
    before = shot(win, name + '-bar')
    start = max(0, before.shape[0] - round(62 * scale))
    title = find(before[start:], name, bottom=start)
    yield from gesture(win, title)
    screen = shot(win, name + '-menu')
    # Single-pixel gray dashes, separated by narrow gaps. Choose the longest run
    # below the active title and require a visible change at that row on hover.
    x0 = max(0, title[0] - round(180 * scale))
    x1 = min(win.width, title[0] + round(520 * scale))
    rows = []
    for y in range(title[1] - 2, max(0, title[1] - round(80 * scale)), -1):
        line = screen[y, x0:x1]
        changed = abs(line - before[y, x0:x1]) > .025
        # PNG byte pixels may be read as sRGB (120/255) or converted to linear light.
        spans = np.diff(np.pad(((line > .13) & (line < .5) & changed).astype('i'), (1, 1)))
        begins, ends = np.flatnonzero(spans == 1), np.flatnonzero(spans == -1)
        good = begins[(ends - begins >= 3 * scale) & (ends - begins <= 8 * scale)]
        for run in np.split(good, np.flatnonzero(np.diff(good) > 11 * scale) + 1):
            if len(run) >= 8:
                rows.append((len(run), y, x0 + int(run[len(run) // 2]) + 1))
    assert rows, ('tear-off grip missing', name, title)
    _, y, x = max(rows)
    yield from gesture(win, (x, y), click=False)
    hover = shot(win, name + '-grip-hover')
    assert hover[y, x] > screen[y, x] + .04, ('grip hover', name, x, y, screen[y, x], hover[y, x])
    return screen[:, x0:x1], x0, (x, y)


def suite():
    win = bpy.context.window
    manager = bpy.context.window_manager
    assert list(manager.windows) == [win]
    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    yield from wait(12)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(22)

    screen, left, grip = yield from dropdown(win, 'Create')
    def edge(label, size=1):
        x, _ = find(screen, label, left, size=size)
        return x - glyph(label, size).shape[1] // 2
    aids, management = edge('Construction Aids', .83), edge('Scene Management', .83)
    assert abs(aids - management) <= 3 and aids < edge('NURBS Primitives') - 7 * prefs.system.ui_scale
    yield from escape(win)

    screen, left, grip = yield from dropdown(win, 'Windows')
    labels = ('Files and Projects', 'Workspaces', 'General Editors', 'Outliner', 'USD Layer Editor')
    def locations(image, origin=0):
        # The application catalog also contains "Outliner Commands" further down.
        # Resolve the actual editor entry within the same original editor group.
        lower = find(image, labels[-1], origin)
        return [find(image[lower[1]:], name, origin, bottom=lower[1]) for name in labels[:-1]] + [lower]

    original = locations(screen, left)
    heading = find(screen, 'Editors', left, size=.83)
    assert original[1][1] > heading[1] > original[2][1]
    # Two normal command centers with a compact heading between them:
    # one full row plus half a row (and the popup spacing), not two full rows.
    assert 31 <= (original[1][1] - original[2][1]) / prefs.system.ui_scale <= 37
    assert original[0][1] < grip[1] and all(a[1] > b[1] for a, b in zip(original, original[1:]))
    yield from gesture(win, grip)
    yield from wait(14)
    route = 'grip-click'
    assert len(manager.windows) == 2, 'Clicking the grip must open a palette'

    child, = [w for w in manager.windows if w != win]
    assert child.parent == win and child.screen.is_temporary
    token = palette._token(child)
    entry = palette._windows[token]
    assert entry.root == 'common.windows'
    print('PALETTE', route, child.width, child.height, flush=True)
    detached = shot(child, 'Windows-detached')
    points = locations(detached)
    assert points[1][1] > find(detached, 'Editors', size=.83)[1] > points[2][1]
    assert all(a[1] > b[1] for a, b in zip(points, points[1:])), points
    # Compare leading edges relative to a separate row, independent of OS window margins.
    for i, name in enumerate(labels):
        drift = (points[i][0] - points[0][0]) - (original[i][0] - original[0][0])
        assert abs(drift) <= 5 * prefs.system.ui_scale, ('horizontal row drift', name, drift)
        dy = (points[i][1] - points[0][1]) - (original[i][1] - original[0][1])
        assert abs(dy) <= 5 * prefs.system.ui_scale, ('vertical row drift', name, dy)

    yield from gesture(child, points[-1])
    assert len(manager.windows) == 2 and not win.modal_operators and not child.modal_operators
    find(shot(child, 'Windows-disabled'), 'USD Layer Editor')
    yield from gesture(child, points[0])
    files = shot(child, 'Windows-files')
    find(files, 'File Browser')
    find(files, 'Project')
    yield from escape(child)

    # Change the captured scene identity without closing the Maya workspace or its child.
    with bpy.context.temp_override(window=win):
        win.scene = bpy.data.scenes.new('Palette relink')
    area, = child.screen.areas
    region = next(r for r in area.regions if r.type == 'WINDOW')
    area.tag_redraw()
    yield from wait(12)
    with bpy.context.temp_override(window=child, area=area, region=region):
        assert palette._source(bpy.context, entry) is None
    stale = shot(child, 'Windows-source-changed')
    find(stale, 'The source view has changed.')
    yield from gesture(child, find(stale, 'Connect to Current View'))
    linked = palette._windows[token]
    assert linked.revision != entry.revision and linked.identity != entry.identity
    with bpy.context.temp_override(window=child, area=area, region=region):
        assert palette._source(bpy.context, linked).scene == win.scene
        assert bpy.ops.wm.axismeld_relink_menu(revision=entry.revision) == {'CANCELLED'}
    find(shot(child, 'Windows-relinked'), labels[0])
    with bpy.context.temp_override(window=child, area=area, region=region):
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield from wait(10)
    assert list(manager.windows) == [win]
    print('AXISMELD_MENU_PALETTE_EVENTS_PASS', route, flush=True)


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == "__main__":
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1)
