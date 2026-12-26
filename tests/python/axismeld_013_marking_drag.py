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
art = Path(tempfile.mkdtemp(prefix='drag-', dir=root))
print('AXISMELD_013_MARKING_DRAG_DIR', art, flush=True)
C.preferences.use_preferences_save = C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = C.preferences.view.use_translate_interface = False
C.preferences.view.language = 'en_US'
report = {'steps': []}


def log(name, **data):
    report['steps'].append(dict(step=name, **data))
    (art / 'drag.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), 'utf8')
    print('MARKING_DRAG', name, data, flush=True)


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
    from axismeld.marking_profile import CUSTOM, default_menus
    page = default_menus()[CUSTOM[0]]
    page['labels'] = {'SW': 'From', 'SE': 'To'}
    page['rows'] = [{'action': 'zone.action.' + action, 'label': caption}
                    for action, caption in (('vertex', 'A'), ('edge', 'B'), ('face', 'C'))]
    with view():
        hotbox_runtime.reload_settings(C, session={'schema_version': 1, 'settings': {
            'marking_menus': {CUSTOM[0]: page}}})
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
    toggle.inner = (.90, .02, .75, 1)
    send('MOUSEMOVE', 'NOTHING')
    yield from wait()
    background = capture('00-background')
    editor = marking_editor.WM_OT_axismeld_marking_editor
    native = editor._ring
    state = {}

    def trace(self, layout, context, i, zh):
        state.update(page=i, snapshot=self._snapshot(i), selected=self._swap_source,
                     history=len(self._history[i]), lower=self.lower_list, copied=self._copied_item)
        return native(self, layout, context, i, zh)

    def drag(name, points, *, escape=False):
        first, middle, last = points
        log(name, path=points)
        send('MOUSEMOVE', 'NOTHING', first)
        yield from wait(4)
        send('LEFTMOUSE', 'PRESS', first)
        yield from wait(4)
        for point in (middle, last):
            send('MOUSEMOVE', 'NOTHING', point)
            yield from wait(5)
            assert state['snapshot'] == initial and state['selected'] is None, state
            assert state['history'] == 1 and state['copied'] is None, state
        if escape:
            send('ESC', 'PRESS', last)
            yield from wait(3)
            send('ESC', 'RELEASE', last)
            yield from wait(3)
        send('LEFTMOUSE', 'RELEASE', last)
        yield from wait()

    def pink(image):
        red, green, blue = image.transpose(2, 0, 1)
        changed = np.max(np.abs(image - background), axis=2) > .12
        return changed & (red > .48) & (green < .24) & (blue > .34)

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
        before = capture('02-ring')
        assert state['page'] == 1 and state['history'] == 1, state
        initial = state['snapshot']
        assert initial[1][5][1] == 'From' and initial[1][3][1] == 'To'
        # Each compass header starts with the swap icon, followed by copy and paste.
        # The bottom row has three separated groups, SW, S and SE.
        groups = boxes(pink(before))
        log('toggle bounds', boxes=groups)
        row = next([b for b in groups if b[1] == y] for y in sorted({b[1] for b in groups})
                   if len([b for b in groups if b[1] == y]) == 3)
        points = [(a + (d-b)//2, (b+d)//2) for a, b, c, d in row]
        # Drop over the noninteractive direction label, then cancel a valid drag.
        blank = (points[1][0] - 2*(y1-y0), points[1][1])
        for name, target, escape in (('miss', blank, False), ('escape', points[2], True),
                                     ('return', points[0], False)):
            yield from drag(name, (*points[:2], target), escape=escape)
            assert state['snapshot'] == initial and state['selected'] is None, state
            assert state['history'] == 1 and state['copied'] is None, state
        yield from drag('SW across S to SE', points)
        after = capture('03-swapped')
        expected = list(initial[1])
        expected[3], expected[5] = expected[5], expected[3]
        assert state['snapshot'] == (initial[0], tuple(expected), initial[2]), state
        assert state['history'] == 2 and state['selected'] is None and state['copied'] is None
        log('swapped once', captions=[pair[1] for pair in expected])
        # Undo is the only newly enabled toggle above the three compass rows.
        delta = np.max(np.abs(after - before), axis=2)
        r, g, b = after.transpose(2, 0, 1)
        enabled = (r > .48) & (g < .24) & (b > .34) & (delta > .08)
        enabled[:row[0][3]+1, :] = False
        candidates = boxes(enabled)
        log('enabled bounds', boxes=candidates)
        a, b, c, d = max(candidates, key=lambda box: box[2]-box[0])
        yield from click('undo', ((a+c)//2, (b+d)//2))
        capture('04-undone')
        assert state['snapshot'] == initial and state['selected'] is None and state['history'] == 1, state
        # The first wide toggle immediately under the tab strip is Lower List.
        top = max((g for g in groups if g[2]-g[0] > 3*(y1-y0)), key=lambda g: g[3])
        yield from click('Lower list', (top[0]+(y1-y0), (top[1]+top[3])//2))
        lower = capture('05-list')
        assert state['lower'] and state['history'] == 1, state
        # Three action rows, between the toolbar and the single Append button.
        mask = pink(lower)
        log('lower bounds', boxes=boxes(mask))
        # Aligned rows can touch. Locate each first icon independently from the
        # full-width Append button at the bottom of this native compact column.
        pitch = round(20 * C.preferences.system.ui_scale)
        bottom = next(lo for lo, hi in runs(mask.sum(axis=1) > 10*pitch) if hi-lo > pitch//3)
        handles = []
        for step in (3, 2, 1):
            y = bottom + round((step+.5)*pitch)
            cols = mask[y-pitch//3:y+pitch//3].sum(axis=0) > pitch*.12
            start = next(lo for lo, hi in runs(cols, gap=4) if hi-lo > pitch//3)
            handles.append((start+pitch//2, y))
        yield from drag('row 1 across 2 to 3', handles)
        capture('06-list-swapped')
        assert state['history'] == 2 and state['snapshot'] == (*initial[:2], initial[2][::-1]), state
        assert state['selected'] is None and state['copied'] is None
        log('list swapped once', rows=state['snapshot'][2])
        send('ESC', 'PRESS')
        yield from wait()
        send('ESC', 'RELEASE')
        yield from wait()
    finally:
        editor._ring = native

    assert keys() == original_keys and disk() == original_disk and hotbox_runtime.marking_settings() == base
    log('editor cancelled', unchanged=True)
    print('AXISMELD_013_MARKING_DRAG_PASS', art, flush=True)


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
