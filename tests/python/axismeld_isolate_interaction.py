# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise one dual-viewport interaction per private AxisMeld session.

Bookmarks use the source-pinned UI operator and the check state read by the
menu. Selection changes use projected mouse events in the other 3D region.
Inspect both the evaluated local bits and visibility after the event loop
has settled, without calling the product refresh helper to force a result.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=('bookmarks', 'selected', 'lifecycle', 'transfer', 'ownership', 'menus', 'policy'), required=True)
    parser.add_argument('--mayapy', type=Path)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('Requires the Windows private desktop runner')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    program = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(program.parent)
    root.mkdir(parents=True)
    script = Path(__file__).resolve()
    cmd = [str(program), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1', '--python',
           str(script), '--', args.case]
    log = root / 'events.log'
    if args.case == 'transfer':
        from axismeld_exchange_roundtrip import environment
        assert args.mayapy and args.mayapy.name.lower() == 'mayapy.exe'
        env = environment(root, args.mayapy.resolve(strict=True), False)
    else:
        env = isolated_environment(root)
    result = run_private(cmd, env, log, timeout=360 if args.case == 'transfer' else 120)
    text = log.read_bytes()
    with program.open('rb') as stream:
        binary = hashlib.file_digest(stream, 'sha256').hexdigest()
    result.update(case=args.case, binary=binary, script=hashlib.sha256(script.read_bytes()).hexdigest(),
                  passed=(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                          and ('DUAL_VIEW_OK ' + args.case).encode() in text and b'Traceback' not in text
                          and text.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in text))
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(text[-3500:])
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector
from axismeld import view_isolation as iso
from bl_ui.space_axismeld_view import _isolation_panel, _isolation_source

C = bpy.context
CASE = sys.argv[-1]
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.view.smooth_view = 0
AUTO = 'axismeld_isolate_auto_selected'


def settle(n=7):
    for _ in range(n):
        yield


def region(area):
    return next(r for r in area.regions if r.type == 'WINDOW')


def objects():
    return C.view_layer.objects


def select(names):
    for obj in objects():
        obj.select_set(obj.name in names)
    objects().active = objects()[names[0]] if names else None


def selected():
    return ''.join(sorted(o.name for o in objects() if o.select_get()))


def toggle():
    assert bpy.ops.view3d.localview(frame_selected=False, allow_empty=True) == {'FINISHED'}


def data_state():
    return (getattr(C.scene, iso.BOOKMARKS), sorted(
        (o.session_uid, o.name, getattr(o, iso.TAGS), o.hide_get(), o.hide_render, o.hide_viewport,
         tuple(a.name for a in o.data.attributes)) for o in objects()))


def suite():
    yield from settle(12)
    win = next(w for w in C.window_manager.windows if not w.parent)
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    win.workspace['axismeld_maya_layout'] = 1
    yield from settle(10)
    assert C.window_manager.keyconfigs.active.name == preset
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)

    def panel(area):
        return C.temp_override(window=win, area=area, region=region(area))

    with panel(area):
        assert C.mode == 'OBJECT' and set(objects().keys()) == {'Cube', 'Camera', 'Light'}
        for obj in list(objects()):
            bpy.data.objects.remove(obj, do_unlink=True)
        for name, x in zip('ABCD', (-2, 0, 2, 4)):
            assert bpy.ops.mesh.primitive_cube_add(size=1.1, location=(x, 0, 0)) == {'FINISHED'}
            C.object.name = name
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.5) == {'FINISHED'}
    yield from settle(12)
    left, right = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
    tags = {}
    with panel(left):
        for name in ('AB', 'BC', 'D', 'ABC'):
            tags[name] = iso.edit(bpy.data, C.scene, 'CREATE', name=name, members=[objects()[k] for k in name])
        assert len(set(tags.values())) == len(tags) and all(tags.values())
    for area, names in ((left, 'D'), (right, 'BC')):
        with panel(area):
            assert not getattr(C.space_data, AUTO) and not iso.checked(C)
            select(names)
            toggle()
            C.space_data.show_gizmo = False
            C.space_data.overlay.show_overlays = False
            rv = C.space_data.region_3d
            rv.view_perspective = 'ORTHO'
            rv.view_rotation = (1, 0, 0, 0)
            rv.view_location = (0, 0, 0)
            rv.view_distance = 9
            area.tag_redraw()
    yield from settle(12)
    stable = data_state()

    def state(area):
        with panel(area):
            assert C.mode == 'OBJECT' and C.space_data.local_view and win.view_layer == C.view_layer
            view = C.space_data
            graph = C.view_layer.depsgraph
            bits = ''.join(sorted(o.name for o in objects() if o.evaluated_get(graph).local_view_get(view)))
            visible = ''.join(sorted(o.name for o in objects() if o.visible_get(view_layer=C.view_layer, viewport=view)))
            checked = iso.checked(C)
            assert checked <= set(tags.values()), checked
            marks = sorted(k for k, token in tags.items() if token in checked)
            return bits, visible, marks, getattr(view, AUTO)

    def check(label, lhs, rhs='BC', *, lc=(), rc=(), auto=False, selection=None):
        expected = ((lhs, lhs, sorted(lc), auto), (rhs, rhs, sorted(rc), False))
        deadline = time.monotonic() + 3
        consecutive = 0
        yield from settle(5)
        while True:
            pair = state(left), state(right)
            picked = selected()
            matches = pair == expected and (selection is None or picked == selection)
            consecutive = consecutive + 1 if matches else 0
            if consecutive == 3 or time.monotonic() > deadline:
                print('CHECK', label, pair, 'selected', picked, flush=True)
                assert consecutive == 3, (label, expected, selection, pair, picked)
                assert stable == data_state(), label
                return
            yield

    def source(name):
        checked, proofs = iso.menu_state(C, iso.bookmarks(C.scene))
        assert checked == iso.checked(C)
        return dict(source=_isolation_source(_isolation_panel(C), tags[name], name),
                    proof=proofs.get(tags[name], 'INVALID'))

    def recall(name='', *, area=left, bound=None, legacy=False, cancelled=False):
        with panel(area):
            before = selected(), objects().active, data_state()
            options = dict(token=tags[name]) if name else {}
            if not legacy:
                options.update(toggle=True, **(bound if bound is not None else source(name)))
                if not cancelled:
                    assert options['proof'] not in ('', 'INVALID')
                assert options['source'] not in ('', 'INVALID')
            result = bpy.ops.view3d.axismeld_isolation_recall(**options)
            assert result == ({'CANCELLED'} if cancelled else {'FINISHED'}), (name, result)
            assert before == (selected(), objects().active, data_state())

    def manual(action, names):
        with panel(left):
            select(names)
            assert bpy.ops.view3d.axismeld_isolate_members(action=action) == {'FINISHED'}

    yield from check('initial', 'D')
    if CASE == 'policy':
        from axismeld import hotbox_runtime as runtime

        recall('AB')
        recall('BC')
        yield from check('before preference', 'ABC', lc=['AB', 'BC'])
        for value in (False, True):
            with panel(left):
                assert runtime.dispatch(C, 'display.isolate_auto_new') == {'FINISHED'}
                assert C.space_data.axismeld_isolate_auto_new == value
            yield from check('preference ' + str(value), 'ABC', lc=['AB', 'BC'])
        recall('BC')
        yield from check('remove BC', 'AB', lc=['AB'])
        recall('AB')
        yield from check('restore manual after switch', 'D')
        recall('BC')
        with panel(left):
            select('A')
            assert runtime.dispatch(C, 'display.isolate_auto_selected') == {'FINISHED'}
        yield from check('selection supersedes groups', 'A', auto=True, selection='A')
        return

    if CASE == 'menus':
        from axismeld import hotbox_runtime as runtime, viewport_actions as actions

        new, follow = 'display.isolate_auto_new', 'display.isolate_auto_selected'
        assert set(actions.AUTO_LOAD) == {new, follow}
        history = runtime.recent.items()
        r = region(left)
        x, y = r.x + r.width // 2, r.y + r.height // 2

        def mouse():
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
            yield from settle(5)

        def key(symbol, ctrl=False):
            for side in ('PRESS', 'RELEASE'):
                win.event_simulate(type=symbol, value=side, x=x, y=y, ctrl=ctrl)
                yield from settle(4)

        def snapshot(title, load, selected, enabled=True):
            with panel(left):
                tree = json.loads(runtime.snapshot(C))['menus']
                seen = {}
                pending = list(tree)
                while pending:
                    item = pending.pop()
                    pending.extend(item['children'])
                    cmd = item['command']
                    if cmd in actions.AUTO_LOAD:
                        assert cmd not in seen and item['indicator'] == 'checkbox', item
                        seen[cmd] = (item['checked'], item['enabled'])
                print('MENU', title, seen, flush=True)
                assert seen == {new: (load, enabled), follow: (selected, enabled)}
                assert runtime.recent.items() == history
                assert iso.checked(C) == frozenset()

        def dispatch(command, enabled=True):
            with panel(left):
                assert runtime.dispatch(C, command) == ({'FINISHED'} if enabled else {'CANCELLED'})
                assert runtime.recent.items() == history

        def popup(menu, screenshot):
            yield from mouse()
            with panel(left):
                if menu:
                    result = bpy.ops.wm.call_menu(name=menu)
                    assert result in ({'FINISHED'}, {'INTERFACE'})
                else:
                    assert runtime.dispatch(C, 'display.isolation_list') == {'FINISHED'}
            yield from settle(10)
            with C.temp_override(window=win):
                assert bpy.ops.screen.screenshot(filepath=str(ROOT / (screenshot + '.png'))) == {'FINISHED'}
            yield from key('ESC')
            yield from settle(5)

        with panel(left):
            select('B')
        snapshot('initial', True, False)
        dispatch(new)
        snapshot('do not load', False, False)
        dispatch(follow)
        yield from check('hotbox selection', 'B', auto=True, selection='B')
        snapshot('follow selection', False, True)
        yield from popup('VIEW3D_MT_axismeld_isolate', 'selection-en')
        dispatch(follow)
        snapshot('preference restored', False, False)
        yield from mouse()
        yield from key('ONE', ctrl=True)
        assert not left.spaces.active.local_view and right.spaces.active.local_view
        snapshot('inactive', True, False, False)
        dispatch(new, enabled=False)
        dispatch(follow, enabled=False)
        with panel(left):
            select('D')
        yield from key('ONE', ctrl=True)
        yield from check('ctrl-1', 'D', selection='D')
        assert left.spaces.active.axismeld_isolate_new_override == 1
        snapshot('after ctrl-1', True, False)
        with panel(left):
            C.preferences.view.language = 'zh_HANS'
            C.preferences.view.use_translate_interface = True
        yield from settle(10)
        yield from popup('VIEW3D_MT_axismeld_isolate', 'menu-zh')
        recall('AB')
        recall('BC')
        yield from check('checked groups', 'ABC', lc=['AB', 'BC'])
        yield from popup('VIEW3D_MT_axismeld_isolation_bookmarks', 'groups-zh')
        yield from popup('', 'list-zh')
        yield from check('list cancel', 'ABC', lc=['AB', 'BC'])
        with panel(left):
            assert runtime.recent.items() == history
        return

    if CASE == 'ownership':
        def space():
            return left.spaces.active

        def flags():
            return (space().axismeld_isolate_auto_selected,
                    getattr(space(), 'axismeld_isolate_new_override', 0))

        def arm():
            with panel(left):
                select('D')
                if hasattr(space(), 'axismeld_isolate_auto_new'):
                    space().axismeld_isolate_auto_new = False
                space().axismeld_isolate_auto_selected = True
                assert flags() == (True, -int(hasattr(space(), 'axismeld_isolate_auto_new'))), flags()

        def inactive(label):
            assert flags() == (False, 0), (label, flags())
            assert not getattr(right.spaces.active, AUTO)
            print('BOUNDARY', label, flags(), flush=True)

        arm()
        yield from settle()
        with panel(left):
            assert C.mode == 'OBJECT'
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        yield from settle(12)
        inactive('edit mode')
        with panel(left):
            assert C.mode == 'EDIT_MESH'
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        yield from settle()
        inactive('object mode')
        with panel(left):
            original_layer = win.view_layer
            other_layer = C.scene.view_layers.new('Separate')
            other_layer.update()
        arm()
        yield from settle(8)
        win.view_layer = other_layer
        yield from settle(12)
        assert win.view_layer == other_layer
        inactive('other layer')
        win.view_layer = original_layer
        yield from settle(10)
        inactive('return to original layer')
        with panel(left):
            assert not bpy.app.factory_startup and not C.preferences.view.use_axismeld_blender_ui
            try:
                C.preferences.view.use_axismeld_blender_ui = True
                if hasattr(space(), 'axismeld_isolate_auto_new'):
                    space().axismeld_isolate_auto_new = False
                space().axismeld_isolate_auto_selected = True
                inactive('native interface')
            finally:
                C.preferences.view.use_axismeld_blender_ui = False
        yield from settle()
        with panel(left):
            assert bpy.ops.ed.undo_push(message='Before panel data') == {'FINISHED'}
            objects()['D']['test_record'] = 1
            assert bpy.ops.ed.undo_push(message='Panel data') == {'FINISHED'}
        arm()
        yield from settle()
        with panel(left):
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from settle(12)
        win = next(w for w in C.window_manager.windows if not w.parent)
        left, right = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
        assert 'test_record' not in objects()['D']
        inactive('undo')
        with panel(left):
            assert bpy.ops.ed.redo() == {'FINISHED'}
        yield from settle(12)
        win = next(w for w in C.window_manager.windows if not w.parent)
        left, right = sorted((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.x)
        assert objects()['D']['test_record'] == 1
        inactive('redo')
        return

    if CASE == 'transfer':
        from axismeld.exchange import native_scene

        # Only the four generated cubes are inputs. Never open an existing scene.
        test_file = ROOT / 'panel-item.ma'
        assert not test_file.exists()
        with panel(left):
            select('D')
            result = native_scene.save(C, test_file, selected=True, patch=False)
            assert result['objects'] == 1, result
            C.space_data.axismeld_isolate_auto_new = False
        digest = hashlib.sha256(test_file.read_bytes()).hexdigest()
        with panel(right):
            C.space_data.axismeld_isolate_auto_new = False
            C.space_data.axismeld_isolate_auto_new = True
        yield from settle()
        before = {obj.session_uid: (obj.name, obj.hide_render, obj.hide_viewport) for obj in objects()}
        for i in range(2):
            with panel(right):
                select('B')
            yield from settle()
            if i:
                with panel(left):
                    C.space_data.axismeld_isolate_auto_selected = True
                yield from settle()
            known = {obj.session_uid for obj in objects()}
            with panel(right):
                targets = iso.import_targets(C)
                assert len(targets) == 2 - i, targets
                result = native_scene.load(C, test_file)
                assert result['objects'] == 1 and result['isolate_sets'] == 1, result
            assert digest == hashlib.sha256(test_file.read_bytes()).hexdigest()
            yield from settle(12)
            obj, = [obj for obj in objects() if obj.session_uid not in known]
            expected = 'D.%03d' % (i + 1)
            assert obj.name == expected and selected() == expected and objects().active == obj
            assert not (obj.hide_render or obj.hide_viewport or obj.hide_get())
            assert all(before[o.session_uid] == (o.name, o.hide_render, o.hide_viewport)
                       for o in objects() if o.session_uid in before)
            stable = data_state()
            yield from check('direct import ' + expected, expected if i else 'D',
                             'BCD.001D.002' if i else 'BCD.001', auto=bool(i), selection=expected)
        with panel(left):
            C.space_data.axismeld_isolate_auto_selected = False
            assert not C.space_data.axismeld_isolate_auto_new
        yield from check('policy restored after import', 'D.002', 'BCD.001D.002', selection='D.002')
        return

    if CASE == 'bookmarks':
        with panel(left):
            pinned = source('AB')
        recall('AB', area=right, bound=pinned, cancelled=True)
        yield from check('wrong panel', 'D')
        with panel(left):
            stale = source('BC')
        recall('AB')
        yield from check('left checked', 'AB', lc=['AB'])
        recall('BC', bound=stale, cancelled=True)
        yield from check('stale row proof', 'AB', lc=['AB'])
        recall('AB', area=right)
        yield from check('both checked', 'AB', 'AB', lc=['AB'], rc=['AB'])
        recall('BC')
        yield from check('overlap union', 'ABC', 'AB', lc=['AB', 'BC'], rc=['AB'])
        recall('AB')
        yield from check('shared B survives', 'BC', 'AB', lc=['BC'], rc=['AB'])
        recall('BC')
        yield from check('left restored', 'D', 'AB', rc=['AB'])
        recall('AB', area=right)
        yield from check('right restored', 'D')
        manual('REMOVE', 'D')
        yield from check('empty manual', '')
        recall('AB')
        yield from check('from empty', 'AB', lc=['AB'])
        recall('AB')
        yield from check('empty restored', '')
        recall('BC', legacy=True)
        yield from check('script recall', 'BC')
        recall('BC', legacy=True)
        yield from check('script repeat', 'BC')
        recall(legacy=True)
        yield from check('script previous', '')
        recall(legacy=True)
        yield from check('previous swap', 'BC')
        recall('AB')
        yield from check('manual precondition', 'AB', lc=['AB'])
        manual('ADD', 'D')
        yield from check('manual add invalidates', 'ABD')
        recall('BC')
        yield from check('updated baseline', 'BC', lc=['BC'])
        manual('REMOVE', 'B')
        yield from check('manual remove invalidates', 'C')
        recall('AB')
        yield from check('load precondition', 'AB', lc=['AB'])
        manual('LOAD', 'D')
        yield from check('manual load invalidates', 'D')
        return

    def session():
        return C.space_data.axismeld_isolate_session

    def auto(value):
        with panel(left):
            before = session()
            setattr(C.space_data, AUTO, value)
            assert session() != before

    if CASE == 'selected':
        def click(name, shift=False):
            r = region(right)
            point = objects()[name].matrix_world.translation if name else Vector((0, 2, 0))
            p = location_3d_to_region_2d(r, r.data, point)
            assert p is not None and 35 < p.x < r.width - 35 and 35 < p.y < r.height - 35, (name, p)
            x, y = r.x + round(p.x), r.y + round(p.y)

            def event(key, value, mod=False):
                win.event_simulate(type=key, value=value, shift=mod, x=x, y=y)

            print('CLICK', name or 'empty', x, y, shift, flush=True)
            event('MOUSEMOVE', 'NOTHING')
            yield from settle(3)
            if shift:
                event('LEFT_SHIFT', 'PRESS', True)
            event('LEFTMOUSE', 'PRESS', shift)
            event('LEFTMOUSE', 'RELEASE', shift)
            if shift:
                event('LEFT_SHIFT', 'RELEASE')
            yield from settle(4)

        recall('ABC', area=right)
        recall('AB')
        yield from check('two independent checks', 'AB', 'ABC', lc=['AB'], rc=['ABC'])
        yield from click('C')
        yield from check('disabled', 'AB', 'ABC', lc=['AB'], rc=['ABC'], selection='C')
        with panel(left):
            pinned = source('BC')
        auto(True)
        yield from check('enable follows immediately', 'C', 'ABC', auto=True, rc=['ABC'], selection='C')
        with panel(left):
            assert iso.menu_state(C, iso.bookmarks(C.scene)) == (frozenset(), {})
        for hit, shift, picked in [('A', False, 'A'), ('B', True, 'AB'), ('', False, ''), ('B', False, 'B')]:
            yield from click(hit, shift)
            yield from check('follow ' + (hit or 'clear'), picked, 'ABC', auto=True, rc=['ABC'], selection=picked)
            if picked == 'AB':
                assert objects().active in (objects()['A'], objects()['B'])
        auto(False)
        yield from check('freeze', 'B', 'ABC', rc=['ABC'], selection='B')
        recall('BC', bound=pinned, cancelled=True)
        yield from check('stale auto session', 'B', 'ABC', rc=['ABC'], selection='B')
        yield from click('C')
        yield from check('disabled after change', 'B', 'ABC', rc=['ABC'], selection='C')
        auto(True)
        yield from check('resume', 'C', 'ABC', auto=True, rc=['ABC'], selection='C')
        with panel(left):
            previous_session = session()
            toggle()
        yield from settle()
        with panel(left):
            assert C.space_data.local_view is None and not iso.checked(C)
            select('D')
            toggle()
            assert session() != previous_session
        yield from check('new session disabled', 'D', 'ABC', rc=['ABC'])
        yield from click('A')
        yield from check('does not resume after reentry', 'D', 'ABC', rc=['ABC'], selection='A')
        return

    assert CASE == 'lifecycle'
    recall('AB')
    yield from check('checked before exit', 'AB', lc=['AB'])
    with panel(left):
        pinned = source('AB')
        original = session()
        toggle()
        assert not iso.checked(C)
        select('D')
        toggle()
        assert session() != original
    yield from check('rapid reentry', 'D')
    recall('AB', bound=pinned, cancelled=True)
    yield from check('old menu rejected', 'D')
    recall('AB')
    yield from check('new session', 'AB', lc=['AB'])
    with panel(left):
        old = tags['AB']
        pinned = source('AB')
        iso.edit(bpy.data, C.scene, 'DELETE', token=old)
        replacement = iso.edit(bpy.data, C.scene, 'CREATE', name='AB', members=[objects()['C']])
        assert replacement != old
        stable = data_state()
    yield from check('removed bookmark', 'AB')
    recall('AB', bound=pinned, cancelled=True)
    tags['AB'] = replacement
    yield from check('same label no substitution', 'AB')
    recall('AB')
    yield from check('new label resolves to C', 'C', lc=['AB'])
    with panel(left):
        tags['AB'] = iso.edit(bpy.data, C.scene, 'UPDATE', token=replacement, members=[objects()['A']])
        assert tags['AB'] != replacement
        stable = data_state()
    yield from check('external update invalidates', 'C')
    manual('LOAD', 'D')
    yield from check('manual baseline for deletion', 'D')
    recall('BC')
    yield from check('saved D', 'BC', lc=['BC'])
    with panel(left):
        select('B')
        removed = objects()['D']
        identity = removed.session_uid
        mesh = removed.data
        bpy.data.objects.remove(removed, do_unlink=True)
        other = bpy.data.objects.new('D', mesh)
        C.scene.collection.objects.link(other)
        C.view_layer.update()
        assert other.name == 'D' and other.session_uid != identity and not getattr(other, iso.TAGS)
        # New objects may be admitted to Local View by native creation policy.
        # Normalize only this new Base before testing stale identity restoration.
        for side in (left, right):
            other.local_view_set(side.spaces.active, False)
        C.view_layer.update()
        stable = data_state()
    yield from check('missing manual ID invalidates', 'BC')
    recall('D', cancelled=True)
    yield from check('replacement not in old bookmark', 'BC')
    recall('AB')
    yield from check('new baseline after loss', 'A', lc=['AB'])
    recall('AB')
    yield from check('restore surviving baseline only', 'BC')


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('DUAL_VIEW_OK', CASE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.6)
