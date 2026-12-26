# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop GUI. Locate real controls from theme colors, then send mouse events."""

import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bpy
import numpy as np

from axismeld import hotbox_runtime, marking_editor, runtime

C = bpy.context
root = Path(os.environ['AM_MARKING_ROOT']).resolve()
assert not bpy.app.background and Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
assert runtime.profile_directory().resolve().is_relative_to(root)
art = Path(tempfile.mkdtemp(prefix='clicks-', dir=root))
print('AXISMELD_013_MARKING_CLICKS_DIR', art, flush=True)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = C.preferences.view.use_translate_interface = False
C.preferences.view.language = 'en_US'
report = {'steps': []}


def log(name, **data):
    report['steps'].append(dict(step=name, **data))
    (art / 'clicks.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), 'utf8')
    print('MARKING_CLICK', name, data, flush=True)


def wait(count=9):
    for _ in range(count):
        yield


def runs(mask, gap=2):
    points, = np.nonzero(mask)
    return [(int(g[0]), int(g[-1])) for g in np.split(points, np.flatnonzero(np.diff(points) > gap) + 1)
            if len(g)]


def boxes(mask, minimum=8):
    result = []
    for y0, y1 in runs(mask.sum(axis=1) >= minimum):
        if y1 - y0 < 6:
            continue
        for x0, x1 in runs(mask[y0:y1+1].sum(axis=0) > (y1-y0) * .28, gap=4):
            if x1-x0 >= minimum:
                result.append((x0, y0, x1, y1))
    return result


def suite():
    win, = C.window_manager.windows
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    center = region.x + region.width // 2, region.y + region.height // 2

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def send(key, value, point=center, window=win):
        window.event_simulate(type=key, value=value, x=int(point[0]), y=int(point[1]))

    def click(name, point):
        log(name, x=int(point[0]), y=int(point[1]))
        send('MOUSEMOVE', 'NOTHING', point)
        yield from wait(3)
        send('LEFTMOUSE', 'PRESS', point)
        yield from wait(2)
        send('LEFTMOUSE', 'RELEASE', point)
        yield from wait()

    def capture(name):
        path = art / (name + '.png')
        with view():
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            w, h = image.size
            data = np.empty(w*h*4, dtype=np.float32)
            image.pixels.foreach_get(data)
            return data.reshape(h, w, 4)[:, :, :3].copy()
        finally:
            bpy.data.images.remove(image)

    preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
                  if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
    assert bpy.utils.keyconfig_set(str(preset))
    configs = C.window_manager.keyconfigs
    km = configs.user.keymaps['3D View']
    for op in ('wm.axismeld_command', 'wm.search_menu'):
        item = km.keymap_items.new(op, 'F10', 'PRESS', ctrl=True, alt=True)
        if op == 'wm.axismeld_command':
            item.properties.command = 'hotbox.personal_1'
    configs.update()
    yield from wait()
    base = hotbox_runtime.marking_settings()
    profile = runtime.profile_directory() / 'hotbox_user.json'

    def disk():
        return profile.read_bytes() if profile.exists() else None

    def keys():
        return [(i.idname, i.type, i.value, i.active, i.ctrl, i.alt, i.shift)
                for i in configs.user.keymaps['3D View'].keymap_items]

    original_keys, original_disk = keys(), disk()
    theme = C.preferences.themes[0].user_interface
    radio, toggle = theme.wcol_radio, theme.wcol_toggle
    radio.inner_sel = (.02, .95, .90, 1)
    radio.inner = toggle.inner = (.90, .02, .75, 1)
    send('MOUSEMOVE', 'NOTHING')
    yield from wait()
    background = capture('00-background')
    editor = marking_editor.WM_OT_axismeld_marking_editor
    native = editor._ring
    state = {}

    class Trace:
        # Only observe direct labels. All controls go to the unmodified native layout.
        def __getattr__(self, name):
            return getattr(self.layout, name)

        def label(self, *args, **kwargs):
            if kwargs.get('icon') == 'ERROR':
                state['warning'] = kwargs.get('text')
            return self.layout.label(*args, **kwargs)

    def trace(self, layout, context, i, zh):
        state.update(page=i, snapshot=self._snapshot(i), selected=(self._swap_source or (None,)*3)[2],
                     warning=None)
        trace_layout = Trace()
        trace_layout.layout = layout
        return native(self, trace_layout, context, i, zh)

    editor._ring = trace
    try:
        with view():
            assert bpy.ops.wm.axismeld_marking_editor('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
        yield from wait(15)
        tabs = capture('01-assign')
        red, green, blue = tabs.transpose(2, 0, 1)
        changed = np.max(np.abs(tabs - background), axis=2) > .12
        selected = boxes(changed & (red < .22) & (blue > .48) & (green > .5))
        log('tab bounds', boxes=selected)
        x0, y0, x1, y1 = max(selected, key=lambda b: b[2]-b[0])
        yield from click('Personal 1', (x1 + (y1-y0), (y0+y1)//2))
        before = capture('02-conflict')
        assert state['page'] == 1 and 'wm.search_menu' in state['warning'] and 'F10' in state['warning'], state
        initial = state['snapshot']
        log('conflict', text=state['warning'])
        red, green, blue = before.transpose(2, 0, 1)
        # Icon-only switches use the regular button theme. Limit the search to the
        # personal dialog, finding the bottom line of three buttons with its two side neighbors above.
        pitch = y1 - y0
        neutral = ((green > .285) & (green < .365) & (np.abs(red - green) < .02) &
                   (np.abs(blue - green) < .02))
        neutral[:, :x0] = False
        right = max(b[2] for b in boxes((red > .48) & (green < .24) & (blue > .34))
                    if x0 < b[0] < x0 + 5 * (x1 - x0) and b[2] - b[0] > 3 * pitch)
        neutral[:, right + 2:] = False
        neutral[y0:, :] = False
        groups = [box for box in boxes(neutral) if 1.6 * pitch < box[2] - box[0] < 3.6 * pitch
                  and .7 * pitch < box[3] - box[1] < 1.3 * pitch]
        log('paired icon bounds', boxes=groups)
        bands = [[b for b in groups if b[1] == y] for y in sorted({b[1] for b in groups})]
        rows = [band for band in bands if len(band) == 3]
        assert rows, groups
        row = rows[0]
        assert any(len(line) == 2 and [b[0] for b in line] == [row[0][0],row[2][0]]
                   and line[0][1] > row[0][3] for line in bands), groups
        points = [(a + (d-b)//2, (b+d)//2) for a, b, c, d in row]
        yield from click('swap SW', points[0])
        capture('03-picked')
        assert state['selected'] == 5 and state['snapshot'] == initial, state
        yield from click('swap S', points[1])
        after = capture('04-swapped')
        expected = list(initial[1])
        expected[4], expected[5] = expected[5], expected[4]
        assert state['snapshot'] == (initial[0], tuple(expected), initial[2]) and state['selected'] is None, state
        # Undo is the only newly enabled toggle above the three compass rows.
        delta = np.max(np.abs(after - before), axis=2)
        r, g, b = after.transpose(2, 0, 1)
        enabled = (r > .48) & (g < .24) & (b > .34) & (delta > .08)
        enabled[:row[0][3]+1, :] = False
        candidates = boxes(enabled)
        log('enabled bounds', boxes=candidates)
        a, b, c, d = max(candidates, key=lambda box: box[2]-box[0])
        yield from click('undo', ((a+c)//2, (b+d)//2))
        capture('05-undone')
        assert state['snapshot'] == initial and state['selected'] is None, state
        send('ESC', 'PRESS')
        yield from wait()
        send('ESC', 'RELEASE')
        yield from wait()
    finally:
        editor._ring = native

    assert keys() == original_keys and disk() == original_disk and hotbox_runtime.marking_settings() == base
    log('editor cancelled', unchanged=True)
    with view():
        assert bpy.ops.wm.axismeld_marking_template_import(
            'INVOKE_DEFAULT', filepath=str(art / 'cancel.axmtemplate')) == {'RUNNING_MODAL'}
    yield from wait(25)
    browser, = [w for w in C.window_manager.windows if w != win]
    files = next(a for a in browser.screen.areas if a.type == 'FILE_BROWSER')
    pane = next(r for r in files.regions if r.type == 'WINDOW')
    point = pane.x + pane.width//2, pane.y + pane.height//2
    send('MOUSEMOVE', 'NOTHING', point, browser)
    yield from wait(4)
    send('ESC', 'PRESS', point, browser)
    yield from wait(16)
    assert list(C.window_manager.windows) == [win] and not win.modal_operators
    assert keys() == original_keys and disk() == original_disk and hotbox_runtime.marking_settings() == base
    assert not (art / 'cancel.axmtemplate').exists()
    log('file selector cancelled', unchanged=True)
    print('AXISMELD_013_MARKING_CLICKS_PASS', art, flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=1)
