# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Click both Chinese workspace menus during a Knife preview with a pending duplicate."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
TARGETS = ('MODELING', 'GENERAL')

def hashes(files):
    values = {}
    for path in files:
        with path.open('rb') as stream:
            values[path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return values


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('fresh',), default='fresh')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    files = [exe, SCRIPT, fixtures / 'axismeld_knife_preset.py',
             fixtures / 'axismeld_hotbox_image_fixture.py', fixtures / 'axismeld_knife_duplicate_handoff.py',
             fixtures / 'axismeld_panel_isolate_window.py']
    result = dict(passed=False, case=args.case, hashes=hashes(files))
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), args.case, 'filtered']
    try:
        try:
            result.update(run_private(cmd, isolated_environment(root), log, timeout=125))
        except Exception:
            result['launchError'] = traceback.format_exc()
            raise
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2200:])
        trace = root / 'history.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['visible'] = {r['stage']: r['visible'] for r in rows}
        result['stages'] = [r['stage'] for r in rows]
        progress = root / 'progress.jsonl'
        events = [json.loads(s) for s in progress.read_text('utf8').splitlines()] if progress.exists() else []
        result['actions'] = [[e['action'], e['target']] for e in events if e['kind'] == 'APPLY']
        result['clicks'] = [e['stage'] for e in events if e['kind'] == 'CLICK']
        expected = ['ready', 'anchor', 'preview', 'duplicate', 'away', 'returned', 'finish-Q', 'undo']
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == expected
                            and result['actions'] == [['PRESET', key] for key in TARGETS]
                            and result['clicks'] == [k + s for k in TARGETS for s in ('-button', '-item')]
                            and all((root / (k + s + '.png')).is_file() for k in TARGETS
                                    for s in ('-bar', '-popup', '-hover', '-closed'))
                            and all((root / (step + '.png')).is_file() for step in
                                    ('duplicate', 'away', 'returned', 'finish-Q', 'undo'))
                            and b'AxisMeld: workspace switch:' not in data and result['hashes'] == hashes(files)
                            and b'KNIFE_PRESET_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def pixels(image):
    try:
        with image.with_buffer() as buffer:
            data = np.array(buffer, copy=True)
        assert data.dtype == np.uint8 and data.shape[2] == 4, (data.shape, data.dtype)
        return data.astype(np.float32) / 255.
    finally:
        image.free()


def shot(stage):
    path = panel.ROOT / (stage + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    rgb = pixels(imbuf.load(str(path)))[:, :, :3]
    assert rgb.shape[:2] == (C.window.height, C.window.width)
    return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055)**2.4)


# Full glyph matching from axismeld_duplicate_menu_input. Keep buffers outside bpy.data.
def locate(screen, stage, label, boxes):
    scale = C.preferences.system.ui_scale
    blf.disable(0, blf.WORD_WRAP)
    blf.size(0, C.preferences.ui_styles[0].widget.points * scale)
    blf.color(0, 1, 1, 1, 1)
    blf.position(0, 4, 10 * scale, 0)
    canvas = imbuf.new((int(blf.dimensions(0, label)[0]) + 16, int(45 * scale)))
    with blf.bind_imbuf(0, canvas):
        blf.draw_buffer(0, label)
    mask = pixels(canvas)[:, :, 3] > .35
    y, x = np.nonzero(mask)
    glyph = mask[y.min():y.max()+1, x.min():x.max()+1]
    gh, gw = glyph.shape
    best, point = 0., None
    for left, bottom, right, top in boxes:
        light = np.min(screen[bottom:top, left:right, :3], axis=2)
        h, w = light.shape
        if h < gh or w < gw:
            continue
        size = (h + gh - 1, w + gw - 1)
        template = np.fft.rfft2(glyph[::-1, ::-1], s=size)
        for level in (.10, .16, .22, .28, .39, .5):
            ink = light > level
            hits = np.fft.irfft2(np.fft.rfft2(ink, s=size) * template, s=size)[gh-1:h, gw-1:w]
            sums = np.pad(ink, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
            counts = sums[gh:, gw:] - sums[:-gh, gw:] - sums[gh:, :-gw] + sums[:-gh, :-gw]
            scores = 2 * hits / (counts + glyph.sum())
            y, x = np.unravel_index(scores.argmax(), scores.shape)
            if scores[y, x] > best:
                best = float(scores[y, x])
                point = (round(left + int(x) + gw / 2), round(bottom + int(y) + gh / 2))
    base.note('MATCH', stage=stage, label=label, boxes=boxes, score=best, point=point)
    assert best > .75 and point, (stage, label, best)
    return point


def watch_bar(layout, context):
    result = real_bar(layout, context)
    headers = [r for r in context.area.regions if r.type == 'HEADER']
    r = context.region
    if headers.index(r) == 1 and r.width > 1 and r.height > 1:
        bars[context.workspace.session_uid] = (
            (r.x, r.y, r.x + r.width, r.y + r.height), ws._label(context, context.workspace))
    return result


def watch_button(layout, context, action, target='', label=None, icon='NONE'):
    result = real_button(layout, context, action, target, label, icon)
    if action == 'PRESET':
        rows[target] = label
    return result


def watch_apply(context, action, target, name):
    base.note('APPLY', action=action, target=target, source=context.workspace.session_uid)
    actions.append((action, target))
    return real_apply(context, action, target, name)


def popup_points(before, image, stage, scale):
    changed = np.max(np.abs(before - image), axis=2) > .004
    boxes = observed_menu_rectangles(menu_background_mask(image) & changed, 75 * scale, 65 * scale)
    base.note('POPUP', stage=stage, rows=dict(rows), boxes=boxes)
    assert len(boxes) == 1, ('No unique workspace popup', boxes)
    assert list(rows) == list(ws.PRESETS)
    points = {}
    for key in TARGETS:
        assert rows[key] == ws.PRESETS[key][1], rows
        points[key] = locate(image, stage + '-' + key, rows[key], boxes)
    # Only accept the first two adjacent rows of the real workspace menu.
    gap = points['GENERAL'][1] - points['MODELING'][1]
    assert 12 * scale <= gap <= 33 * scale, (gap, points)
    assert 0 < boxes[0][3] - points['GENERAL'][1] < 38 * scale, (boxes, points)
    return points


def switch(target, expected=None):
    assert ws.general.is_maya(C) and not ws._pending and ws._builtin(C.workspace) != target
    before = {w.session_uid for w in bpy.data.workspaces}
    destination = ws._instance(target, C.window)
    assert (destination is None) == (expected is None)
    if expected is not None:
        assert destination.session_uid == expected[0]
    source = base.layout()
    win = C.window
    scale = C.preferences.system.ui_scale
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    knife, = win.modal_operators
    pointer = knife.as_pointer()
    del knife
    prior = list(actions)

    def guard():
        assert C.window == win and C.mode == 'EDIT_MESH'
        assert [(op.bl_idname, op.as_pointer()) for op in win.modal_operators] == [(live.KNIFE, pointer)]
        assert bm.is_valid and bmesh.from_edit_mesh(C.edit_object.data) is bm
        assert not bpy.ops.ed.undo.poll() and not bpy.ops.ed.redo.poll()

    def motion(xy):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=xy[0], y=xy[1])
        yield from panel.settle(5)

    def click(stage, xy):
        guard()
        assert base.layout() == source and not ws._pending and actions == prior
        base.note('CLICK', stage=stage, xy=xy, source=source)
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='LEFTMOUSE', value=value, x=xy[0], y=xy[1])
            yield from panel.settle(2)

    guard()
    bar = shot(target + '-bar')
    rect, label = bars[source[0]]
    base.note('BAR', target=target, rect=rect, label=label, scale=scale)
    assert label == ws.PRESETS[ws._builtin(C.workspace)][1]
    assert rect[1] >= C.region.y + C.region.height - 1
    point = locate(bar, target + '-title', label, [rect])
    yield from motion(point)
    verify = shot(target + '-title-hover')
    assert bars[source[0]] == (rect, label)
    again = locate(verify, target + '-verify', label, [rect])
    assert max(abs(a-b) for a, b in zip(point, again)) <= 2
    rows.clear()
    yield from click(target + '-button', point)
    yield from panel.settle(10)
    popup = shot(target + '-popup')
    points = popup_points(bar, popup, target + '-popup', scale)
    assert actions == prior
    xy = points[target]
    yield from motion(xy)
    hovered = shot(target + '-hover')
    confirmed = popup_points(bar, hovered, target + '-hover', scale)[target]
    assert max(abs(a-b) for a, b in zip(xy, confirmed)) <= 2
    yield from click(target + '-item', xy)
    identity = yield from base.stable(target)
    assert actions == prior + [('PRESET', target)]
    guard()
    active = C.workspace.tools.from_space_view3d_mode('EDIT_MESH')
    base.note('TOOL', target=target, tool=active.idname if active else None)
    assert active and active.idname == 'builtin.knife'
    after = {w.session_uid for w in bpy.data.workspaces}
    if expected is None:
        assert identity[0] not in before and after == before | {identity[0]}
        assert C.workspace.get('axismeld_builtin') == target
    else:
        assert after == before and identity == expected
    frame = shot(target + '-closed')
    assert not observed_menu_rectangles(menu_background_mask(frame), 75 * scale, 65 * scale)
    if target == 'GENERAL':
        x, y = panel.project(C.area, (0, -2))
        assert 20 < x < C.region.width - 20 and 20 < y < C.region.height - 20
        yield from motion((x + C.region.x, y + C.region.y))
        guard()
    return identity


def suite():
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    theme = C.preferences.themes[0].user_interface
    for item in (theme.wcol_menu_back, theme.wcol_menu_item):
        item.inner = item.inner_sel = (.8, .04, .65, 1)
    ws.general.draw_topbar = watch_bar
    ws._button = watch_button
    ws._apply = watch_apply
    base.switch = switch
    try:
        yield from base.suite()
        assert actions == [('PRESET', key) for key in TARGETS]
    finally:
        ws.general.draw_topbar = real_bar
        ws._button = real_button
        ws._apply = real_apply
        base.switch = real_switch


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import blf
    import bpy
    import bmesh
    import imbuf
    import numpy as np
    from bl_ui import space_axismeld_workspaces as ws

    fixtures, case, mode = sys.argv[-3:]
    sys.path.insert(0, fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live
    import axismeld_knife_preset as base
    import axismeld_hotbox_image_fixture as image_helper
    from axismeld_hotbox_image_fixture import menu_background_mask, observed_menu_rectangles

    for module in (panel, live, base, image_helper):
        assert Path(module.__file__).resolve() == Path(fixtures) / (module.__name__ + '.py')
    assert case == 'fresh' and mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    assert ws._root().resolve() == panel.ROOT / 'user' / 'config' / 'axismeld'
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = False
    live.CUT_FACE = live.CLEAR_AFTER = True
    base.C, base.CASE, base.bpy, base.bmesh, base.panel, base.live, base.ws = C, case, bpy, bmesh, panel, live, ws
    real_bar, real_button, real_apply, real_switch = ws.general.draw_topbar, ws._button, ws._apply, base.switch
    bars, rows, actions = {}, {}, []
    base.steps = suite()
    bpy.app.timers.register(base.tick, first_interval=1.0)
