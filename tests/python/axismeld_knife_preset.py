# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the Maya General and Modeling - Standard presets during a live Knife duplicate."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
ANCHOR = 'Knife preset anchor'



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
    files = [exe, SCRIPT, fixtures / 'axismeld_knife_duplicate_handoff.py',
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
        expected = ['ready']
        if args.case == 'cached':
            expected.extend(['preflight-away', 'preflight-return'])
        expected.extend(['anchor', 'preview', 'duplicate', 'away', 'returned', 'finish-Q', 'undo'])
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == expected
                            and all((root / (step + '.png')).is_file() for step in
                                    ('duplicate', 'away', 'returned', 'finish-Q', 'undo'))
                            and b'AxisMeld: workspace switch:' not in data and result['hashes'] == hashes(files)
                            and b'KNIFE_PRESET_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def note(kind, **payload):
    with (panel.ROOT / 'progress.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(dict(kind=kind, **payload)), file=out)
    print(kind, payload, flush=True)


def layout():
    return (C.workspace.session_uid, C.screen.session_uid, C.area.as_pointer(),
            C.region.as_pointer(), C.space_data.as_pointer(), C.region.data.as_pointer())


def record(stage):
    stack = C.window_manager.undo_stack
    steps = [(item.name, item.type, item.is_substep) for item in stack.steps]
    visible = [s[0] for s in steps[:stack.active_index+1] if not s[2]]
    info = dict(stage=stage, layout=layout(), workspace=C.workspace.name, mode=C.mode,
                preset=ws._builtin(C.workspace), pending=bool(ws._pending),
                menu=C.window_manager.axismeld_viewport_menus, shelf=C.window_manager.axismeld_shelf,
                graph=C.evaluated_depsgraph_get().as_pointer(),
                operators=[op.as_pointer() for op in C.window.modal_operators],
                window=C.window.as_pointer(), scene=C.scene.session_uid, layer=C.view_layer.as_pointer(),
                modal=[op.bl_idname for op in C.window.modal_operators], active=stack.active_index,
                steps=steps, visible=visible, undo=bpy.ops.ed.undo.poll(), redo=bpy.ops.ed.redo.poll(),
                history=bpy.ops.ed.undo_history.poll(), dirty=bpy.data.is_dirty)
    with (panel.ROOT / 'history.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(info), file=out)
    print('WORKSPACE', info, flush=True)
    assert info['mode'] == 'EDIT_MESH' and C.edit_object == C.active_object
    assert info['modal'] in ([], [live.KNIFE])
    return live.record(stage), info


def check_old_view(workspace, identity):
    screen, = [s for s in workspace.screens if s.session_uid == identity[1]]
    area, = [a for a in screen.areas if a.as_pointer() == identity[2] and a.type == 'VIEW_3D']
    assert panel.region(area).as_pointer() == identity[3]
    assert area.spaces.active.as_pointer() == identity[4]
    assert area.spaces.active.region_3d.as_pointer() == identity[5]


def stable(target):
    draws = []

    def post():
        if C.area and C.region and C.region.type == 'WINDOW':
            draws.append((C.workspace.session_uid, C.area.as_pointer(), C.region.as_pointer()))

    handler = bpy.types.SpaceView3D.draw_handler_add(post, (), 'WINDOW', 'POST_PIXEL')
    try:
        previous, count = None, 0
        for _ in range(100):
            yield
            if ws._pending or ws._builtin(C.workspace) != target:
                previous, count = None, 0
                continue
            identity = layout()
            metrics = (identity, C.region.x, C.region.y, C.region.width, C.region.height)
            if previous != metrics:
                previous, count = metrics, 0
                draws.clear()
                C.area.tag_redraw()
            count += 1
            if count >= 12 and (identity[0], identity[2], identity[3]) in draws:
                assert ws.general.is_maya(C) and not ws._current(C.workspace)
                assert ws._instance(target, C.window) == C.workspace
                assert not ws._live.get(identity[0], {}).get('incomplete')
                assert not C.screen.is_temporary and not C.screen.show_fullscreen
                note('STABLE', target=target, layout=identity, ticks=count, draws=len(draws))
                return identity
        raise AssertionError(('unstable preset', target, ws._builtin(C.workspace), list(ws._pending), draws[-4:]))
    finally:
        bpy.types.SpaceView3D.draw_handler_remove(handler, 'WINDOW')


def switch(target, expected=None):
    assert ws.general.is_maya(C) and not ws._pending and ws._builtin(C.workspace) != target
    before = {w.session_uid for w in bpy.data.workspaces}
    destination = ws._instance(target, C.window)
    assert (destination is None) == (expected is None)
    if expected is not None:
        assert destination.session_uid == expected[0]
    note('REQUEST', source=layout(), target=target, create=expected is None)
    assert bpy.ops.workspace.axismeld_workspace_profile.poll()
    status = bpy.ops.workspace.axismeld_workspace_profile('INVOKE_DEFAULT', False, action='PRESET', target=target)
    assert status == {'FINISHED'}, status
    identity = yield from stable(target)
    after = {w.session_uid for w in bpy.data.workspaces}
    if expected is None:
        assert identity[0] not in before and after == before | {identity[0]}
        assert C.workspace.get('axismeld_builtin') == target
    else:
        assert after == before and identity == expected
    return identity


def suite():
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
    origin = yield from stable('GENERAL')
    source = C.workspace
    assert ws._instance('MODELING', C.window) is None
    name = live.prepare(C.area, cut_face=True)
    yield from panel.settle(12)
    ready, _ = record('ready')
    original = live.validate(ready, name)
    destination = None
    if CASE == 'cached':
        destination = yield from switch('MODELING')
        away, _ = record('preflight-away')
        assert live.validate(away, name) == original and away['ids'] == ready['ids']
        yield from switch('GENERAL', origin)
        home, _ = record('preflight-return')
        assert live.validate(home, name) == original and home['ids'] == ready['ids']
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
        return state

    yield from switch('MODELING', destination)
    boundary('away')
    check_old_view(source, origin)
    yield from switch('GENERAL', origin)
    returned = boundary('returned')
    assert live.validate(returned, name, live=True, copies=1) == pending
    assert layout() == origin and C.window == win and C.area == area
    assert projection() == coordinates and C.window_manager.keyconfigs.active.name == preset
    assert not ws._pending and ws._instance('GENERAL', win) == source
    note('CONTINUE', key='Q', points=coordinates)
    yield from tap('Q', ctrl=False)
    result, finished = record('finish-Q')
    shot('finish-Q')
    final = live.validate(result, name, cut=True, copies=1)
    assert result['ids'] == uid and all(final[k] == pending[k] for k in final if k != name)
    assert finished['visible'][:-1] == anchor['visible'] and finished['active'] > anchor['active']
    assert finished['undo'] and finished['history'] and not finished['modal']
    assert layout() == origin and not ws._pending
    note('CONTINUE', key='Ctrl+Z')
    yield from tap('Z')
    row, hist = record('undo')
    shot('undo')
    assert live.validate(row, name) == original
    assert hist['visible'] == anchor['visible'] and hist['active'] == anchor['active']
    assert hist['redo'] and hist['preset'] == 'GENERAL'


def tick():
    try:
        win, = C.window_manager.windows
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('KNIFE_PRESET_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        note('STOP', error=traceback.format_exc())
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import bmesh
    from bl_ui import space_axismeld_workspaces as ws

    fixtures, CASE, mode = sys.argv[-3:]
    sys.path.insert(0, fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live
    assert Path(live.__file__).resolve() == Path(fixtures) / 'axismeld_knife_duplicate_handoff.py'
    assert Path(panel.__file__).resolve() == Path(fixtures) / 'axismeld_panel_isolate_window.py'
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = False
    live.CUT_FACE = True
    live.CLEAR_AFTER = True
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
