# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Click a project workspace with a pending Knife duplicate, then finish and undo there."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
PROJECT = '工程测试甲'
ANCHOR = 'Project click anchor'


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
    parser.add_argument('--case', choices=('duplicate', 'tool-source'), default='duplicate')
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
        result['actions'] = [e for e in events if e['kind'] in ('CHOOSE', 'PROFILE')]
        result['clicks'] = [e['stage'] for e in events if e['kind'] == 'CLICK']
        expected = ['ready', 'anchor', 'preview', 'duplicate', 'project', 'focused', 'finish-Q', 'undo']
        shots = ['duplicate', 'bar', 'title-hover', 'popup', 'hover', 'project', 'focused', 'finish-Q', 'undo']
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == expected
                            and result['actions'] == [dict(kind='CHOOSE', name=PROJECT,
                                                          source=rows[3]['layout'][0], target=rows[4]['layout'][0])]
                            and rows[3]['layout'][0] != rows[4]['layout'][0]
                            and all(r['workspace'] == PROJECT and r['layout'] == rows[4]['layout']
                                    for r in rows[4:])
                            and result['clicks'] == ['button', 'item']
                            and all((root / (step + '.png')).is_file() for step in shots)
                            and b'AxisMeld: workspace switch:' not in data and result['hashes'] == hashes(files)
                            and b'KNIFE_PROJECT_CLICK_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)



def popup(before, image, stage, scale):
    changed = np.max(np.abs(before - image), axis=2) > .004
    boxes = observed_menu_rectangles(menu_background_mask(image) & changed, 75 * scale, 65 * scale)
    base.note('POPUP', stage=stage, rows=dict(ui.rows), boxes=boxes)
    assert len(boxes) == 1 and list(ui.rows) == list(ws.PRESETS)
    last = next(reversed(ws.PRESETS))
    assert ui.rows[last] == ws._picker_title(C, last)
    above = ui.locate(image, stage + '-last', ui.rows[last], boxes)
    point = ui.locate(image, stage + '-project', PROJECT, boxes)
    assert 25 * scale < above[1] - point[1] < 90 * scale
    return point


def stable_project(target):
    draws = []

    def post():
        if C.area and C.region and C.region.type == 'WINDOW':
            draws.append((C.workspace.session_uid, C.area.as_pointer(), C.region.as_pointer()))

    handler = bpy.types.SpaceView3D.draw_handler_add(post, (), 'WINDOW', 'POST_PIXEL')
    try:
        previous, count = None, 0
        for _ in range(100):
            yield
            if ws._pending or C.workspace.session_uid != target:
                previous, count = None, 0
                continue
            identity = base.layout()
            metrics = (identity, C.region.x, C.region.y, C.region.width, C.region.height)
            if previous != metrics:
                previous, count = metrics, 0
                draws.clear()
                C.area.tag_redraw()
            count += 1
            if count >= 12 and (identity[0], identity[2], identity[3]) in draws:
                assert ws.general.is_maya(C) and not ws._current(C.workspace)
                assert not ws._builtin(C.workspace) and C.workspace.name == PROJECT
                assert not ws._live.get(identity[0], {}).get('incomplete')
                assert not C.screen.is_temporary and not C.screen.show_fullscreen
                base.note('STABLE', target=target, layout=identity, ticks=count, draws=len(draws))
                return identity
        raise AssertionError(('unstable project', target, ws._builtin(C.workspace), list(ws._pending), draws[-4:]))
    finally:
        bpy.types.SpaceView3D.draw_handler_remove(handler, 'WINDOW')


def choose_project(source, destination):
    win = C.window
    scale = C.preferences.system.ui_scale
    initial = {w.session_uid for w in bpy.data.workspaces}
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    pointer, = [op.as_pointer() for op in win.modal_operators]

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
        assert base.layout() == source and not ws._pending and not actions
        base.note('CLICK', stage=stage, xy=xy, source=source)
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='LEFTMOUSE', value=value, x=xy[0], y=xy[1])
            yield from panel.settle(2)

    guard()
    bar = ui.shot('bar')
    rect, label = ui.bars[source[0]]
    base.note('BAR', rect=rect, label=label, scale=scale)
    assert label == ws._picker_title(C, 'GENERAL') and rect[1] >= C.region.y + C.region.height - 1
    point = ui.locate(bar, 'title', label, [rect])
    yield from motion(point)
    again = ui.locate(ui.shot('title-hover'), 'title-check', label, [rect])
    assert ui.bars[source[0]] == (rect, label) and max(abs(a-b) for a,b in zip(point, again)) <= 2
    ui.rows.clear()
    yield from click('button', point)
    yield from panel.settle(10)
    xy = popup(bar, ui.shot('popup'), 'popup', scale)
    yield from motion(xy)
    again = popup(bar, ui.shot('hover'), 'hover', scale)
    assert max(abs(a-b) for a,b in zip(xy, again)) <= 2
    yield from click('item', xy)
    try:
        reached = yield from stable_project(destination[0])
    except AssertionError:
        ui.shot('unresolved')
        base.note('UNRESOLVED', layout=base.layout(), actions=actions)
        raise
    assert reached == destination and actions == [(source[0], destination[0], PROJECT)]
    assert initial == {w.session_uid for w in bpy.data.workspaces}
    guard()
    frame = ui.shot('project')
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
    source = C.workspace
    assert bpy.ops.workspace.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from panel.settle(16)
    other, destination = C.workspace, base.layout()
    assert ws.general._tagged(other) and all(a != b for a, b in zip(origin, destination))
    other.name = PROJECT
    if 'axismeld_builtin' in other:
        del other['axismeld_builtin']
    assert other.name == PROJECT and not ws._current(other) and not ws._builtin(other)
    panel.configure(C.area)
    yield from panel.settle(10)
    C.window.workspace = source
    restored = yield from base.stable('GENERAL')
    assert restored == origin and ws._available(other, C.window)
    if case == 'tool-source':
        outline, = (a for a in C.screen.areas if a.type == 'OUTLINER')
        with C.temp_override(area=outline, region=panel.region(outline)):
            assert bpy.ops.screen.axismeld_dock(action='SELECT', index=2) == {'FINISHED'}
        yield from panel.settle(12)
        assert outline.type == 'VIEW_3D' and not outline.axismeld_active_view_region
        assert len(panel.views(C.window)) == 2 and base.layout() == origin
        base.note('TOOL_SOURCE', width=panel.region(outline).width, height=panel.region(outline).height)
    base.note('FIXTURE', origin=origin, project=destination, name=other.name)
    name = live.prepare(C.area, cut_face=True)
    yield from panel.settle(12)
    ready, _ = base.record('ready')
    original = live.validate(ready, name)
    panel.configure(C.area)
    yield from panel.settle(12)
    assert bpy.ops.ed.undo_push(message=ANCHOR) == {'FINISHED'}
    row, anchor = base.record('anchor')
    assert live.validate(row, name) == original and anchor['visible'][-1] == ANCHOR
    win = C.window
    point = [0, 0]

    def event(key, value='PRESS', **kw):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1], **kw)

    def move(xy):
        region = panel.region(C.area)
        x, y = panel.project(C.area, xy)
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
    row, history = base.record('preview')
    assert live.validate(row, name, live=True) == original
    yield from tap('D')
    row, history = base.record('duplicate')
    pending = live.validate(row, name, live=True, copies=1)
    assert pending[name] == original[name] and history['steps'] == anchor['steps']
    assert not any(history[k] for k in ('undo','redo','history'))
    uid = row['ids']
    assert uid[name] == ready['ids'][name]

    bm = bmesh.from_edit_mesh(C.edit_object.data)
    elements = tuple(bm.verts) + tuple(bm.edges) + tuple(bm.faces)
    assert base.layout() == origin
    ui.shot('duplicate')

    def watch_choose(context, workspace):
        pair = context.workspace.session_uid, workspace.session_uid, workspace.name
        actions.append(pair)
        base.note('CHOOSE', source=pair[0], target=pair[1], name=pair[2])
        assert actions == [(origin[0], destination[0], PROJECT)]
        return real_choose(context, workspace)

    def reject_profile(*args, **kwargs):
        base.note('PROFILE')
        raise AssertionError('Unexpected workspace profile command')

    real_choose, real_apply = ws.choose, ws._apply
    ws.choose, ws._apply = watch_choose, reject_profile
    try:
        yield from choose_project(origin, destination)
    finally:
        ws.choose, ws._apply = real_choose, real_apply

    def boundary(stage):
        assert base.layout() == destination and not ws._pending and C.window == win
        state, hist = base.record(stage)
        assert bm.is_valid and bmesh.from_edit_mesh(C.edit_object.data) is bm
        assert all(elem.is_valid for elem in elements)
        assert all(hist[k] == history[k] for k in ('window', 'scene', 'layer', 'graph', 'modal', 'operators'))
        assert state['ids'] == uid and state['meshes'] == pending
        assert hist['steps'] == anchor['steps'] and hist['active'] == anchor['active']
        assert not any(hist[k] for k in ('undo', 'redo', 'history'))
        assert live.validate(state, name, live=True, copies=1) == pending

    boundary('project')
    base.check_old_view(source, origin)
    yield from move((0, -2))
    ui.shot('focused')
    boundary('focused')
    assert C.window_manager.keyconfigs.active.name == preset
    base.note('CONTINUE', key='Q', point=point)
    yield from tap('Q', ctrl=False)
    result, finished = base.record('finish-Q')
    ui.shot('finish-Q')
    final = live.validate(result, name, cut=True, copies=1)
    assert result['ids'] == uid and all(final[k] == pending[k] for k in final if k != name)
    assert finished['visible'][:-1] == anchor['visible'] and finished['active'] > anchor['active']
    assert finished['undo'] and finished['history'] and not finished['modal']
    assert base.layout() == destination and not ws._pending
    base.note('CONTINUE', key='Ctrl+Z')
    yield from tap('Z')
    row, hist = base.record('undo')
    ui.shot('undo')
    assert live.validate(row, name) == original
    assert hist['visible'] == anchor['visible'] and hist['active'] == anchor['active']
    assert hist['redo'] and base.layout() == destination and not ws._pending


def tick():
    try:
        win, = C.window_manager.windows
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('KNIFE_PROJECT_CLICK_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        base.note('STOP', error=traceback.format_exc())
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
    ws.general.draw_topbar = ui.watch_bar
    ws._button = ui.watch_button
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
    assert case in {'duplicate', 'tool-source'} and mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    assert ws._root().resolve() == panel.ROOT / 'user' / 'config' / 'axismeld'
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = False
    live.CUT_FACE = live.CLEAR_AFTER = True
    base.C, base.CASE, base.bpy, base.bmesh, base.panel, base.live, base.ws = C, case, bpy, bmesh, panel, live, ws
    ui.C, ui.base, ui.blf, ui.bpy, ui.imbuf, ui.np, ui.panel, ui.ws = C, base, blf, bpy, imbuf, np, panel, ws
    ui.real_bar, ui.real_button = ws.general.draw_topbar, ws._button
    ui.bars, ui.rows, actions = {}, {}, []
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
