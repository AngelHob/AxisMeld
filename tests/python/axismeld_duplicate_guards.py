# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ctrl+D guards for live Knife and numeric Translate."""

import argparse
import hashlib
import json
import importlib.util
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
GUARDS = ('initial', 'preview', 'guard', 'committed', 'undo')
STAGES = {
    'empty': GUARDS,
    'modal': ('initial', 'preview', 'cancel', 'idle-copy'),
    'remap': ('initial', 'preview', 'cancel', 'idle-copy'),
    'override': GUARDS + ('select-all',),
    'move': ('initial', 'translate', 'duplicate', 'undo-copy', 'undo-move', 'redo-move', 'redo-copy'),
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', default=SCRIPT.parent, type=Path)
    parser.add_argument('--case', required=True, choices=STAGES)
    parser.add_argument('--driver', type=Path, default=SCRIPT.with_name('axismeld_knife_duplicate_handoff.py'))
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    driver = args.driver.resolve(strict=True)
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    result = dict(binary=digest(exe), script=digest(SCRIPT), helper=digest(helper), case=args.case,
                  driver=digest(driver),
                  passed=False)
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1', '--python', str(SCRIPT),
           '--', str(helper), str(driver), args.case, 'filtered']
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=120))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2400:])
        ok = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and b'DUPLICATE_GUARD_OK' in data and b'Traceback' not in data
              and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
        trace = root / 'states.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['stages'] = [r['stage'] for r in rows]
        result['passed'] = (ok and result['stages'] == list(STAGES[args.case])
                            and result['driver'] == digest(driver) and result['binary'] == digest(exe)
                            and result['script'] == digest(SCRIPT) and result['helper'] == digest(helper))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def check(row, name, *, modal=None, cut=False, clone=False, moved=False, selection='triangle'):
    assert row['mode'] == 'EDIT_MESH' and row['mask'] == [False, False, True] and row['active'] == name
    assert row['modal'] == ([modal] if modal else []), row['modal']
    meshes = row['meshes']
    assert len(meshes) == 1 + int(clone)
    src = meshes[name]
    assert src['mode'] == 'EDIT' and src['selected'] and not src['hidden']
    for key, obj in meshes.items():
        assert obj['users'] == 1
        if key != name:
            assert obj['mode'] == 'OBJECT' and not obj['selected']
            assert obj['mesh'] != src['mesh'] and obj['location'] == src['location']
        geometry = dict(obj)
        if selection != 'triangle':
            selected = geometry.pop('selection')
            assert selected == [list(range(len(obj[d]))) if selection == 'all' else []
                                for d in ('points', 'edges', 'faces')]
        if moved:
            geometry['points'] = [(x, y - int(x > 2.2), z) for x, y, z in obj['points']]
        base.proof(geometry, cut)
    return meshes


def binding():
    return [item for item in C.window_manager.keyconfigs.user.keymaps['Mesh'].keymap_items
            if item.active and item.type == 'D' and item.value == 'PRESS' and item.ctrl
            and not (item.shift or item.alt or item.oskey)]


def setup():
    if CASE == 'empty':
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    elif CASE in {'modal', 'remap'}:
        km = C.window_manager.keyconfigs.user.keymaps['Knife Tool Modal Map']
        if CASE == 'modal':
            km.keymap_items.new_modal('CANCEL', 'D', 'PRESS', ctrl=True)
        else:
            key = next(i for i in km.keymap_items if i.active and i.propvalue == 'CANCEL' and i.type == 'ESC')
            key.type, key.value, key.any, key.ctrl = 'D', 'PRESS', False, True
    elif CASE == 'override':
        km = C.window_manager.keyconfigs.user.keymaps['Mesh']
        old, = binding()
        assert old.idname == 'wm.axismeld_command' and old.properties.command == 'edit.duplicate'
        old.active = False
        item = km.keymap_items.new('mesh.select_all', 'D', 'PRESS', ctrl=True)
        item.properties.action = 'SELECT'
    else:
        assert not C.preferences.inputs.use_numeric_input_advanced
        km = C.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
        km.keymap_items.new('transform.translate', 'F15', 'PRESS')
    C.window_manager.keyconfigs.update()


def eligibility():
    from axismeld import menubar_runtime as menu
    items = binding()
    keys = [(i.idname, getattr(i.properties, 'command', ''), getattr(i.properties, 'axismeld_tool_target', None))
            for i in items]
    print('MESH_CTRL_D', keys, flush=True)
    assert len(keys) == 1
    if CASE == 'override':
        assert keys[0][0] == 'mesh.select_all' and items[0].properties.action == 'SELECT'
    else:
        assert keys[0][:2] == ('wm.axismeld_command', 'edit.duplicate')
    token = menu.source_token(C)
    assert token and menu.shortcut_source(C, 'command', 'edit.duplicate', token)
    for kind, value in [('live', token), ('bad', '[]')]:
        args = (C, 'command', 'edit.duplicate', value)
        valid, reason = menu.available(*args)
        target = menu.is_tool_target(*args)
        print('MENU_ELIGIBILITY', kind, valid, reason, target, flush=True)
        if CASE == 'empty' or kind == 'bad':
            assert not valid and not target
        else:
            assert valid and target


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    win, area = C.window, C.area
    name = base.prepare(area)
    setup()
    yield from panel.settle(12)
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

    def tap(key, ctrl=True, shift=False, char=''):
        print('INPUT', key, ctrl, shift, point, flush=True)
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        event(key, ctrl=ctrl, shift=shift, **(dict(unicode=char) if char else {}))
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    selection = 'none' if CASE == 'empty' else 'triangle'
    start = check(base.record('initial'), name, selection=selection)
    assert bpy.ops.ed.undo_push(message='Before Ctrl+D guard') == {'FINISHED'}
    yield from move(base.HITS[0])
    if CASE == 'move':
        yield from tap('F15', ctrl=False)
        assert [op.bl_idname for op in win.modal_operators] == ['TRANSFORM_OT_translate']
        yield from tap('Y', ctrl=False, char='y')
        yield from tap('ONE', ctrl=False, char='1')
        moved = check(base.record('translate'), name, modal='TRANSFORM_OT_translate', moved=True)
        eligibility()
        yield from tap('D')
        copied = check(base.record('duplicate'), name, moved=True, clone=True)
        assert copied[name] == moved[name]
        for key, stage, expected, translated, cloned in (
                ('Z', 'undo-copy', moved, True, False), ('Z', 'undo-move', start, False, False),
                ('Y', 'redo-move', moved, True, False), ('Y', 'redo-copy', copied, True, True)):
            yield from tap(key)
            assert check(base.record(stage), name, moved=translated, clone=cloned) == expected, stage
        return

    yield from tap('X', shift=True)
    assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.knife'
    for xy in base.HITS:
        yield from move(xy)
        event('LEFTMOUSE')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in win.modal_operators] == [base.KNIFE]
    yield from move((0, -2))
    assert check(base.record('preview'), name, modal=base.KNIFE, selection=selection) == start
    eligibility()
    if CASE in {'modal', 'remap'}:
        km = C.window_manager.keyconfigs.user.keymaps['Knife Tool Modal Map']
        item, = (i for i in km.keymap_items if i.active and i.type == 'D' and i.ctrl and i.value == 'PRESS')
        print('MODAL_CTRL_D', item.propvalue, item.id, item.is_user_defined, item.is_user_modified, flush=True)
        assert item.propvalue == 'CANCEL' and (item.is_user_defined or item.is_user_modified)
        yield from tap('D')
        assert check(base.record('cancel'), name) == start
        yield from tap('D')
        check(base.record('idle-copy'), name, clone=True)
        return
    yield from tap('D')
    assert check(base.record('guard'), name, modal=base.KNIFE, selection=selection) == start
    yield from tap('Q', ctrl=False, char='q')
    check(base.record('committed'), name, cut=True, selection=selection)
    yield from tap('Z')
    assert check(base.record('undo'), name, selection=selection) == start
    if CASE == 'override':
        yield from tap('D')
        check(base.record('select-all'), name, selection='all')


def tick():
    try:
        win = next(w for w in C.window_manager.windows if not w.parent)
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('DUPLICATE_GUARD_OK', CASE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bmesh
    import bpy

    helper, driver, CASE, mode = sys.argv[-4:]
    sys.path.insert(0, str(Path(helper).parent))
    import axismeld_panel_isolate_window as panel

    C = bpy.context
    spec = importlib.util.spec_from_file_location('knife_driver', driver)
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    base.bpy, base.bmesh, base.panel, base.C, base.ROOT = bpy, bmesh, panel, C, panel.ROOT
    assert Path(panel.__file__).resolve() == Path(helper) and not bpy.app.timers.is_registered(panel.tick)
    assert mode == 'filtered' and not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
