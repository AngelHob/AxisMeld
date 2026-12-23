# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reject fresh or cached Modeling during isolated Knife + Ctrl+D, then finish the original."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback
import time


SCRIPT = Path(__file__).resolve()
TARGETS = ('MODELING',)
ANCHOR = 'Knife isolated fresh preset'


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
    parser.add_argument('--case', choices=('fresh', 'cached'), default='fresh')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    files = [exe, SCRIPT, fixtures / 'axismeld_knife_preset_click.py', fixtures / 'axismeld_knife_preset.py',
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
        result['pages'] = [e for e in events if e['kind'] in {'AFTER_APPLY', 'PAGES', 'OBSERVED'}]
        result['cached'] = [e for e in events if e['kind'] == 'CACHED']
        result['schedules'] = [e for e in events if e['kind'] == 'SCHEDULE']
        expected = ['ready', 'anchor', 'preview', 'duplicate', 'rejected', 'focused', 'finish-Q']
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == expected and not result['schedules']
                            and len(result['cached']) == int(args.case == 'cached')
                            and result['actions'] == [['PRESET', key] for key in TARGETS]
                            and result['clicks'] == [k + s for k in TARGETS for s in ('-button', '-item')]
                            and all((root / (k + s + '.png')).is_file() for k in TARGETS
                                    for s in ('-bar', '-popup', '-hover', '-closed'))
                            and all((root / (step + '.png')).is_file() for step in
                                    ('duplicate', 'rejected', 'focused', 'finish-Q'))
                            and any(e['kind'] == 'OBSERVED' and e['safe'] for e in events)
                            and result['hashes'] == hashes(files)
                            and b'KNIFE_REFUSAL_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)



def registry():
    # Keep layout contents out of the log. Include identities to catch replacement by equal values.
    def digest(value):
        return hashlib.sha256(repr(value).encode('utf8')).hexdigest()

    return dict(live=[(uid, id(entry), id(entry.get('data')), digest(entry))
                      for uid, entry in sorted(ws._live.items())],
                presets=sorted(ws._presets.items()), carry=digest(ws._carry),
                timer=bpy.app.timers.is_registered(ws._complete_switch))


def pages():
    modeling = ws._instance('MODELING', C.window)
    return dict(workspaces=sorted((w.session_uid, w.name, ws._builtin(w)) for w in bpy.data.workspaces),
                screens=sorted((s.session_uid, s.name) for s in bpy.data.screens),
                current=(C.window.workspace.session_uid, C.window.screen.session_uid),
                instance=modeling.session_uid if modeling else None,
                pending=sorted(ws._pending), registry=registry() if case == 'cached' else None)


def fresh(snapshot):
    return not (snapshot['pending'] or snapshot['instance'] or
                any(row[2] == 'MODELING' for row in snapshot['workspaces']))


def cached(snapshot, target):
    return (not snapshot['pending'] and snapshot['instance'] == target
            and [uid for uid, _, key in snapshot['workspaces'] if key == 'MODELING'] == [target]
            and target in {row[0] for row in snapshot['registry']['live']}
            and not snapshot['registry']['timer'])


def watch_schedule(window, workspace, *args, **kwargs):
    schedules.append(workspace.session_uid)
    try:
        return real_schedule(window, workspace, *args, **kwargs)
    finally:
        base.note('SCHEDULE', target=workspace.session_uid, pages=pages())


def isolation():
    view = C.space_data
    return bool(view.local_view), view.axismeld_isolate_session, list(view.axismeld_isolate_faces() or ())


def watch_apply(context, action, target, name):
    before = pages()
    snapshots.append(before)
    actions.append((action, target))
    base.note('APPLY', action=action, target=target, pages=before)
    error = None
    try:
        return real_apply(context, action, target, name)
    except Exception as exc:
        error = [type(exc).__name__, str(exc)]
        raise
    finally:
        snapshots.append(pages())
        base.note('AFTER_APPLY', pages=snapshots[-1], error=error)


def request(initial):
    target = 'MODELING'
    source = base.layout()
    assert pages() == initial and not actions and not schedules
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
    bar = ui.shot(target + '-bar')
    rect, label = ui.bars[source[0]]
    base.note('BAR', target=target, rect=rect, label=label, scale=scale)
    assert label == ws.PRESETS[ws._builtin(C.workspace)][1]
    assert rect[1] >= C.region.y + C.region.height - 1
    point = ui.locate(bar, target + '-title', label, [rect])
    yield from motion(point)
    verify = ui.shot(target + '-title-hover')
    assert ui.bars[source[0]] == (rect, label)
    again = ui.locate(verify, target + '-verify', label, [rect])
    assert max(abs(a-b) for a, b in zip(point, again)) <= 2
    ui.rows.clear()
    yield from click(target + '-button', point)
    yield from panel.settle(10)
    popup = ui.shot(target + '-popup')
    points = ui.popup_points(bar, popup, target + '-popup', scale)
    assert actions == prior
    xy = points[target]
    yield from motion(xy)
    hovered = ui.shot(target + '-hover')
    confirmed = ui.popup_points(bar, hovered, target + '-hover', scale)[target]
    assert max(abs(a-b) for a, b in zip(xy, confirmed)) <= 2
    yield from click(target + '-item', xy)

def observe(before):
    start = time.monotonic()
    last = None
    while True:
        current = pages()
        elapsed = time.monotonic() - start
        if current != last:
            snapshots.append(current)
            base.note('PAGES', elapsed=elapsed, pages=current)
            last = current
        if elapsed >= .75:
            break
        yield
    changed = sorted({key for item in snapshots for key in before if item[key] != before[key]})
    safe = (current == before and not changed and not schedules and actions == [('PRESET', 'MODELING')])
    base.note('OBSERVED', elapsed=elapsed, safe=safe, changed=changed, pages=current,
              newPages=sorted(set(current['workspaces']) - set(before['workspaces'])),
              newScreens=sorted(set(current['screens']) - set(before['screens'])))
    frame = ui.shot('MODELING-closed')
    assert safe, ('Workspace state changed or command not delivered', changed, schedules, actions)
    scale = C.preferences.system.ui_scale
    assert not observed_menu_rectangles(menu_background_mask(frame), 75 * scale, 65 * scale)


def exercise():
    yield from panel.settle(12)
    assert ws._root().resolve() == panel.ROOT / 'user' / 'config' / 'axismeld'
    assert not list(ws._root().parent.glob('*.blend')) and not ws._pending
    assert not C.preferences.use_preferences_save and not C.preferences.view.use_axismeld_blender_ui
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == preset
    if not ws.general.is_maya(C):
        assert bpy.ops.workspace.axismeld_maya_layout('EXEC_DEFAULT', False) == {'FINISHED'}
    origin = yield from base.stable('GENERAL')
    assert ws._instance('MODELING', C.window) is None
    initial = pages()
    assert fresh(initial), initial
    base.note('PAGES', pages=initial)
    if case == 'cached':
        target = yield from base.switch('MODELING')
        restored = yield from base.switch('GENERAL', origin)
        assert restored == origin and target[0] != origin[0] and target[1] != origin[1]
        initial = pages()
        assert cached(initial, target[0]), initial
        assert ws._presets.get((C.window.as_pointer(), 'MODELING')) == target[0]
        base.check_old_view(ws._instance('MODELING', C.window), target)
        base.note('CACHED', origin=origin, target=target, pages=initial)
    name = live.prepare(C.area, cut_face=True)
    yield from panel.settle(12)
    ready, _ = record('ready')
    original = live.validate(ready, name)
    panel.configure(C.area)
    yield from panel.settle(12)
    assert bpy.ops.ed.undo_push(message=ANCHOR) == {'FINISHED'}
    row, anchor = record('anchor')
    assert live.validate(row, name) == original and anchor['visible'][-1] == ANCHOR
    win, area = C.window, C.area
    point = [0, 0]

    def event(key, value='PRESS', **kw):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1], **kw)

    def move(xy):
        region = panel.region(area)
        x, y = panel.project(area, xy)
        assert 20 < x < region.width - 20 and 20 < y < region.height - 20
        point[:] = x + region.x, y + region.y
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)

    def tap(key, ctrl=True, shift=False):
        print('INPUT', key, ctrl, shift, point, flush=True)
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        event(key, ctrl=ctrl, shift=shift, **({} if ctrl else dict(unicode=key.lower())))
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    yield from move(live.HITS[0])
    yield from tap('ONE')
    scope = isolation()
    base.note('SCOPE', scope=scope)
    assert scope[0] and scope[1] and scope[2] == [0]
    assert pages() == initial
    yield from tap('X', shift=True)
    assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.knife'

    def click(xy):
        yield from move(xy)
        event('LEFTMOUSE')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in win.modal_operators] == [live.KNIFE]

    for xy in live.HITS:
        yield from click(xy)
    yield from move((0, -2))
    row, history = record('preview')
    assert live.validate(row, name, live=True) == original
    yield from tap('D')
    row, history = record('duplicate')
    pending = live.validate(row, name, live=True, copies=1)
    assert pending[name] == original[name] and history['steps'] == anchor['steps']
    assert not any(history[k] for k in ('undo','redo','history'))
    uid = row['ids']
    assert uid[name] == ready['ids'][name]

    def shot(stage):
        assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / (stage + '.png'))) == {'FINISHED'}

    def projection():
        return [(C.region.x + x, C.region.y + y) for x, y in
                (panel.project(C.area, xy) for xy in (*live.HITS, (0, -2)))]

    bm = bmesh.from_edit_mesh(C.edit_object.data)
    elements = tuple(bm.verts) + tuple(bm.edges) + tuple(bm.faces)
    coordinates = projection()
    assert coordinates[-1] == tuple(point)
    assert layout() == origin
    shot('duplicate')

    def boundary(stage):
        state, hist = record(stage)
        shot(stage)
        same_edit = bm.is_valid and bmesh.from_edit_mesh(C.edit_object.data) is bm
        same_elements = same_edit and all(elem.is_valid for elem in elements)
        same_scene = all(hist[k] == history[k] for k in ('window', 'scene', 'layer', 'graph'))
        same_operator = hist['modal'] == [live.KNIFE] and hist['operators'] == history['operators']
        same_geometry = state['ids'] == uid and state['meshes'] == pending
        same_stack = hist['steps'] == anchor['steps'] and hist['active'] == anchor['active']
        blocked = not any(hist[k] for k in ('undo', 'redo', 'history'))
        note('BOUNDARY', stage=stage, edit=same_edit, elements=same_elements, scene=same_scene,
             operator=same_operator, geometry=same_geometry, stack=same_stack, blocked=blocked)
        assert same_elements and same_scene and same_operator and same_geometry and same_stack and blocked
        assert isolation() == scope and pages() == initial and base.layout() == origin
        return state

    assert isolation() == scope and pages() == initial
    ws._apply, ws._schedule = watch_apply, watch_schedule
    try:
        yield from request(initial)
        yield from observe(initial)
    finally:
        ws._apply, ws._schedule = real_apply, real_schedule
    if case == 'cached':
        base.check_old_view(ws._instance('MODELING', C.window), target)
    assert base.layout() == origin
    assert live.validate(boundary('rejected'), name, live=True, copies=1) == pending
    assert layout() == origin and C.window == win and C.area == area
    assert projection() == coordinates and C.window_manager.keyconfigs.active.name == preset
    yield from move((0, -2))
    assert live.validate(boundary('focused'), name, live=True, copies=1) == pending
    note('CONTINUE', key='Q', points=coordinates)
    yield from tap('Q', ctrl=False)
    result, finished = record('finish-Q')
    shot('finish-Q')
    final = live.validate(result, name, cut=True, copies=1)
    assert result['ids'] == uid and all(final[k] == pending[k] for k in final if k != name)
    assert finished['visible'][:-1] == anchor['visible'] and finished['active'] > anchor['active']
    assert finished['undo'] and finished['history'] and not finished['modal']
    assert layout() == origin and not ws._pending
    assert pages() == initial
    note('COMPLETE', pages=pages())


def tick():
    try:
        win, = C.window_manager.windows
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('KNIFE_REFUSAL_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        note('STOP', error=traceback.format_exc())
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


def suite():
    C.preferences.view.language = 'zh_HANS'
    C.preferences.view.use_translate_interface = True
    theme = C.preferences.themes[0].user_interface
    for item in (theme.wcol_menu_back, theme.wcol_menu_item):
        item.inner = item.inner_sel = (.8, .04, .65, 1)
    ws.general.draw_topbar, ws._button = ui.watch_bar, ui.watch_button
    try:
        yield from exercise()
    finally:
        ws.general.draw_topbar, ws._button = ui.real_bar, ui.real_button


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

    import axismeld_knife_preset_click as ui
    for module in (panel, live, base, image_helper, ui):
        assert Path(module.__file__).resolve() == Path(fixtures) / (module.__name__ + '.py')
    assert case in ('fresh', 'cached') and mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    assert ws._root().resolve() == panel.ROOT / 'user' / 'config' / 'axismeld'
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = False
    live.CUT_FACE = live.CLEAR_AFTER = True
    base.C, base.CASE, base.bpy, base.bmesh, base.panel, base.live, base.ws = C, case, bpy, bmesh, panel, live, ws
    record, layout, note = base.record, base.layout, base.note
    ui.C, ui.base, ui.blf, ui.bpy, ui.imbuf, ui.np, ui.panel, ui.ws = C, base, blf, bpy, imbuf, np, panel, ws
    ui.real_bar, ui.real_button, real_apply = ws.general.draw_topbar, ws._button, ws._apply
    ui.menu_background_mask, ui.observed_menu_rectangles = menu_background_mask, observed_menu_rectangles
    ui.bars, ui.rows, actions, snapshots = {}, {}, [], []
    real_schedule, schedules = ws._schedule, []
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
