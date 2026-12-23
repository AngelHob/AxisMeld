# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Live Knife command remaps and duplicate-only undo in a face-isolated view."""

import argparse
import hashlib
import json
import importlib.util
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
PREFIX = ('initial', 'preview')
HISTORY = ('undo', 'redo')
STAGES = {
    'occupied': PREFIX + ('guard', 'cancel', 'idle-copy') + HISTORY,
    'free': PREFIX + ('duplicate', 'escape') + HISTORY,
    'scope-control': ('initial', 'idle-copy') + HISTORY,
    'scope-escape': PREFIX + ('duplicate', 'escape') + HISTORY,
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
    parser.add_argument('--driver', type=Path)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    helper = (fixtures / 'axismeld_panel_isolate_window.py').resolve(strict=True)
    driver = (args.driver or fixtures / "axismeld_knife_duplicate_handoff.py").resolve(strict=True)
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


def plain(i, key):
    return (i.active and i.type == key and i.value in {'PRESS', 'ANY'} and i.key_modifier == 'NONE'
            and (i.any or not (i.shift or i.ctrl or i.alt or i.oskey or getattr(i, 'hyper', False))))


def duplicate(i):
    return i.active and i.idname == 'wm.axismeld_command' and i.properties.command == 'edit.duplicate'


def setup():
    if SCOPED:
        return
    config = C.window_manager.keyconfigs
    items = config.user.keymaps['Mesh'].keymap_items
    old, = [i for i in items if duplicate(i) and i.type == 'D' and i.ctrl and i.value == 'PRESS']
    for item in items:
        if plain(item, KEY):
            print('DISABLE_MESH', item.idname, item.type, flush=True)
            item.active = False
    old.type = KEY
    old.ctrl = False
    config.update()


def eligibility():
    maps = C.window_manager.keyconfigs.user.keymaps
    items = maps['Mesh'].keymap_items
    old = [i for i in items if duplicate(i) and i.type == 'D' and i.ctrl and i.value == 'PRESS']
    assert len(old) == int(SCOPED)
    live, = old if SCOPED else [i for i in items if plain(i, KEY)]
    inherited = [i for i in maps['Knife Tool Modal Map'].keymap_items if plain(i, KEY)]
    evidence = dict(key=KEY, ctrl=SCOPED, operator=live.idname, command=getattr(live.properties, 'command', ''),
                    target=getattr(live.properties, 'axismeld_tool_target', None),
                    modal=[dict(action=i.propvalue, id=i.id, modified=i.is_user_modified,
                                user=i.is_user_defined) for i in inherited])
    print('BINDINGS', evidence, flush=True)
    (panel.ROOT / 'bindings.json').write_text(json.dumps(evidence, indent=2), encoding='utf8')
    assert duplicate(live) and evidence['target']
    if CASE == 'occupied':
        action, = inherited
        assert action.propvalue == 'ANGLE_SNAP_TOGGLE' and not (action.is_user_modified or action.is_user_defined)
    elif CASE == 'free':
        assert not inherited


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    win, area = C.window, C.area
    if SCOPED:
        class TEST_OT_prepare(bpy.types.Operator):
            bl_idname = 'axismeld.test_knife_prepare'
            bl_label = 'Prepare Knife comparison mesh'
            bl_options = {'UNDO', 'INTERNAL'}

            def execute(self, context):
                base.prepare(context.area, cut_face=True)
                return {'FINISHED'}

        bpy.utils.register_class(TEST_OT_prepare)
        try:
            assert bpy.ops.axismeld.test_knife_prepare('EXEC_DEFAULT', True) == {'FINISHED'}
        finally:
            bpy.utils.unregister_class(TEST_OT_prepare)
        name = C.active_object.name
    else:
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

    failures = []

    def state(stage, *, knife=False, clone=False):
        row = base.record(stage)
        if SCOPED:
            view = C.space_data
            stack = C.window_manager.undo_stack
            details = dict(stage=stage, local=bool(view.local_view), session=view.axismeld_isolate_session,
                           active=stack.active_index,
                           history=[(s.type, s.name, s.is_substep) for s in stack.steps],
                           faces=list(view.axismeld_isolate_faces() or ()),
                           counts=list(view.axismeld_isolate_counts() or ()))
            with (panel.ROOT / 'scope.jsonl').open('a', encoding='utf8') as stream:
                print(json.dumps(details), file=stream)
            if not (details['local'] and details['session'] and details['faces'] == [0]
                    and details['counts'] == [1, 2, 0, 0, 0]):
                failures.append(details)
        if stage in {'preview', 'guard', 'duplicate', 'escape', 'undo', 'redo'}:
            assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / (stage + '.png'))) == {'FINISHED'}
        assert row['mode'] == 'EDIT_MESH' and row['mask'] == [False, False, True] and row['active'] == name
        assert row['modal'] == ([base.KNIFE] if knife else []), row['modal']
        if knife:
            assert row['tool'] == 'builtin.knife'
        meshes = row['meshes']
        assert len(meshes) == 1 + int(clone), list(meshes)
        src = meshes[name]
        assert src['mode'] == 'EDIT' and src['selected'] and not src['hidden']
        for key, obj in meshes.items():
            assert obj['users'] == 1
            if key != name:
                assert obj['mode'] == 'OBJECT' and not obj['selected']
                assert obj['mesh'] != src['mesh'] and obj['location'] == src['location']
            base.proof(obj, False, cut_face=SCOPED)
        return meshes

    yield from move(base.HITS[0])
    if SCOPED:
        stack = C.window_manager.undo_stack
        assert stack.active_index > 0 and stack.steps[stack.active_index].type == 'EDIT_MESH'
        yield from tap('ONE')
    else:
        assert bpy.ops.ed.undo_push(message='Before Knife duplicate comparison') == {'FINISHED'}
    start = state('initial')
    assert not failures, failures
    if CASE != 'scope-control':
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
        assert state('preview', knife=True) == start
    eligibility()
    if CASE == 'occupied':
        yield from tap(KEY, ctrl=False, char='a')
        assert state('guard', knife=True) == start
        yield from tap('ESC', ctrl=False)
        assert state('cancel') == start
    if CASE in {'occupied', 'scope-control'}:
        yield from tap(KEY, ctrl=SCOPED, char='a' if KEY == 'A' else '')
        copied = state('idle-copy', clone=True)
    else:
        yield from tap(KEY, ctrl=SCOPED)
        copied = state('duplicate', knife=True, clone=True)
        yield from tap('ESC', ctrl=False)
        assert state('escape', clone=True) == copied
    assert copied[name] == start[name]
    yield from tap('Z')
    assert state('undo') == start
    yield from tap('Y')
    assert state('redo', clone=True) == copied
    assert not failures, failures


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
    SCOPED = CASE.startswith('scope-')
    KEY = {'occupied': 'A', 'free': 'F18'}.get(CASE, 'D')
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
