# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify Maya sidebar key routing, field editing and native focus boundaries."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private
    if sys.platform != 'win32':
        raise SystemExit('This test requires a Windows private desktop')
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    scope = p.add_mutually_exclusive_group()
    scope.add_argument('--modes', action='store_true', help='Only compare armature, pose, curve and lattice shortcuts')
    scope.add_argument('--other-areas', action='store_true', help='Only check the Item, add-on and Outliner boundaries')
    args = p.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    binary = args.blender.resolve(strict=True)
    cmd = [str(binary), '--offline-mode', '--disable-autoexec',
           '--enable-event-simulate', '--window-border', '--window-geometry', '70', '70', '1440', '900',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    env = isolated_environment(root)
    variant = 'modes' if args.modes else 'other_areas' if args.other_areas else 'sidebar'
    env['AXISMELD_SIDEBAR_TEST_VARIANT'] = variant
    result = run_private(cmd, env, log, timeout=180)
    result['variant'] = env['AXISMELD_SIDEBAR_TEST_VARIANT']
    with binary.open('rb') as stream:
        result['binarySha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
    data = log.read_bytes()
    path = root / 'events.json'
    cases = json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
    result['cases'] = len(cases)
    result['failures'] = [label for label, record in cases.items() if not record['passed']]
    complete = (set(cases) == {'native-item', 'third-party', 'outliner'} if args.other_areas else
                len(cases) == (8 if args.modes else 28))
    result['passed'] = (complete and not result['returncode'] and
                        not result['foreground'] and not result['failures'] and
                        b'AXISMELD_SIDEBAR_FOCUS_PASS' in data and b'Traceback' not in data)
    (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data)
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.show_tooltips = False
C.preferences.view.language = 'zh_HANS'
C.preferences.view.use_translate_interface = True
C.preferences.edit.use_global_undo = True
records = {}


def settle(n=5):
    for _ in range(n):
        yield


def sidebar(window):
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    ui = next(r for r in area.regions if r.type == 'UI')
    main = next(r for r in area.regions if r.type == 'WINDOW')
    return area, ui, main


def event(window, point, kind, value, **kwargs):
    window.event_simulate(x=point[0], y=point[1], type=kind, value=value, **kwargs)


def key(window, point, kind, char='', **mods):
    event(window, point, kind, 'PRESS', **({'unicode': char} if char else {}), **mods)
    yield from settle(2)
    event(window, point, kind, 'RELEASE', **mods)
    yield from settle(5)


def snap(window, label):
    with C.temp_override(window=window):
        assert bpy.ops.screen.screenshot(filepath=str(ROOT / (label + '.png'))) == {'FINISHED'}


def read(window):
    area, ui, main = sidebar(window)
    tool = C.workspace.tools.from_space_view3d_mode(C.mode, create=False)
    return dict(page=ui.active_panel_category, visible=area.spaces.active.show_region_ui,
                selected=sorted(item.name for item in C.selected_objects),
                tool=tool.idname, obj=C.active_object.name, x=C.active_object.location.x,
                name=C.view_layer.name, lock=C.active_object.lock_location[0], mode=C.mode,
                hidden=C.active_object.hide_viewport)


def save(label, value, passed):
    records[label] = dict(value, passed=passed)
    (ROOT / 'events.json').write_text(json.dumps(records, indent=2), encoding='utf8')
    print('PASS' if passed else 'FAIL', label, flush=True)


def select_page(w, page):
    area, ui, main = sidebar(w)
    if ui.active_panel_category != page:
        ui.active_panel_category = page
        yield from settle(10)
    assert ui.active_panel_category == page and ui.width >= 200
    with C.temp_override(window=w, area=area, region=main):
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
    yield from settle(3)


def centre(w):
    area, ui, main = sidebar(w)
    return area.x + 200, ui.y + 300


def hover(w, point):
    event(w, point, 'MOUSEMOVE', 'NOTHING')
    yield from settle(4)


def point_at(w, px, py):
    _, ui, _ = sidebar(w)
    scale = C.preferences.system.ui_scale
    x = ui.x + round(px * scale)
    y = ui.y + (ui.height if py > 0 else 0) - round(py * scale)
    assert ui.x < x < ui.x + ui.width and ui.y < y < ui.y + ui.height
    return x, y


def seed_history(label):
    for value in (1, 7):
        C.active_object.location.x = value
        C.view_layer.update()
        assert bpy.ops.ed.undo_push(message=label + str(value)) == {'FINISHED'}


def matrix(w):
    # 100% UI scale in the private profile. All sidebar offsets start at its top left.
    for label, px, py in (
        ('view', 0, 0), ('blank', 55, -60), ('number', 153, 71),
        ('title', 55, 71), ('lock', 216, 71), ('visibility', 123, 255),
        ('layer-row', 69, 379), ('layer-eye', 235, 379), ('layer-name', 124, 318),
        ('property-name', 299, 71), ('property-button', 238, 216), ('property-blank', 150, -60),
    ):
        page = 'Attribute Editor' if label.startswith('property') else 'Channel Box'
        target = 'Channel Box' if page == 'Attribute Editor' else 'Attribute Editor'
        yield from select_page(w, page)
        seed_history(label)
        point = centre(w) if label == 'view' else point_at(w, px, py)
        yield from hover(w, point)
        snap(w, label + '-before')
        original = read(w)
        assert original['tool'] == 'builtin.select_box' and original['x'] == 7
        data = {'point': point, 'before': original}
        wanted = dict(original)
        passed = True
        for kind, change in (
            ('Z', dict(x=1)), ('Y', dict(x=7)), ('W', dict(tool='builtin.move')),
            ('E', dict(tool='builtin.rotate')), ('R', dict(tool='builtin.scale')),
            ('Q', dict(tool='builtin.select_box')), ('A', dict(page=target)),
        ):
            ctrl = kind in ('Z', 'Y', 'A')
            yield from key(w, point, kind, '' if ctrl else kind.lower(), ctrl=ctrl)
            data[kind] = read(w)
            wanted.update(change)
            passed = passed and data[kind] == wanted
        save(label, data, passed)
        snap(w, label + '-after')


def edit_test(w, label, numeric, history):
    yield from select_page(w, 'Channel Box')
    seed_history(label)
    point = point_at(w, 153, 71 if numeric else 45)
    yield from hover(w, point)
    # A redoable scene edit must remain untouched during text history operations.
    yield from key(w, point, 'Z', ctrl=True)
    original = read(w)
    assert original['x'] == 1
    yield from key(w, point, 'LEFTMOUSE')
    yield from key(w, point, 'TWO', '2')
    yield from key(w, point, 'A', ctrl=True)
    text = '7' if numeric else 'wer'
    for char in text:
        yield from key(w, point, 'SEVEN' if char == '7' else char.upper(), char)
    data = {'point': point, 'before': original, 'typed': read(w)}
    snap(w, label + '-typed')
    if history:
        yield from key(w, point, 'Z', ctrl=True)
        data['undo'] = read(w)
        if history == 'maya':
            yield from key(w, point, 'Y', ctrl=True)
        else:
            yield from key(w, point, 'Z', ctrl=True, shift=True)
        data['redo'] = read(w)
        snap(w, label + '-redo')
    yield from key(w, point, 'RET')
    yield from settle(5)
    data['after'] = read(w)
    if numeric:
        wanted = dict(original, x=7)
    else:
        wanted = dict(original, obj=text, selected=[text])
    passed = data['after'] == wanted and data['typed'] == original
    if history:
        passed = passed and data['undo'] == original and data['redo'] == original
    if data['after'] != original:
        yield from key(w, point, 'Z', ctrl=True)
        data['undone'] = read(w)
        passed = passed and data['undone'] == original
    save(label, data, passed)


def native_history(w):
    yield from select_page(w, 'Channel Box')
    seed_history('native-history')
    point = point_at(w, 153, 71)
    yield from hover(w, point)
    before = read(w)
    yield from key(w, point, 'Z', ctrl=True)
    undo = read(w)
    yield from key(w, point, 'Z', ctrl=True, shift=True)
    redo = read(w)
    save('native-history', dict(before=before, undo=undo, redo=redo),
         undo == dict(before, x=1) and redo == before)


class AXISMELD_OT_focus_guard(bpy.types.Operator):
    bl_idname = 'axismeld.focus_test_guard'
    bl_label = 'Test Focus Ownership'
    bl_options = {'INTERNAL'}
    received = []

    def invoke(self, context, event):
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'ESC':
            return {'CANCELLED'}
        if event.value == 'PRESS':
            self.received.append(event.type)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        self.received.append('CUSTOM')
        return {'FINISHED'}


def guard_cases(w):
    yield from select_page(w, 'Channel Box')
    area, ui, main = sidebar(w)
    point = point_at(w, 55, -60)
    yield from hover(w, point)
    cls = AXISMELD_OT_focus_guard
    bpy.utils.register_class(cls)
    try:
        with C.temp_override(window=w, area=area, region=main):
            assert bpy.ops.axismeld.focus_test_guard('INVOKE_DEFAULT') == {'RUNNING_MODAL'}
        before = read(w)
        for kind in ('W', 'E', 'R', 'Q', 'A', 'Y'):
            yield from key(w, point, kind, ctrl=kind in {'A', 'Y'})
        yield from key(w, point, 'ESC')
        after = read(w)
        save('modal', dict(before=before, after=after, received=list(cls.received)),
             after == before and cls.received == ['W', 'E', 'R', 'Q', 'A', 'Y'])
        # A pre-existing sidebar key must win. The extra item only lives in this test process.
        km = C.window_manager.keyconfigs.user.keymaps['3D View Generic']
        km.keymap_items.new(cls.bl_idname, 'W', 'PRESS', head=True)
        try:
            # Keyboard map entries default to invoke. A second modal confirms ownership.
            cls.received.clear()
            yield from settle()
            yield from key(w, point, 'W', 'w')
            yield from key(w, point, 'E', 'e')
            yield from key(w, point, 'ESC')
            after = read(w)
            save('custom', dict(before=before, after=after, received=list(cls.received)),
                 after == before and cls.received == ['E'])
        finally:
            # Blender rebuilds the user map on the next event. Its old RNA entries are invalid.
            live = C.window_manager.keyconfigs.user.keymaps['3D View Generic'].keymap_items
            for entry in tuple(live):
                if entry.idname == cls.bl_idname and entry.type == 'W':
                    live.remove(entry)
                    break
            yield from settle()
            assert all(item.idname != cls.bl_idname for item in
                       C.window_manager.keyconfigs.user.keymaps['3D View Generic'].keymap_items)
    finally:
        bpy.utils.unregister_class(cls)


class AXISMELD_PT_test_sidebar(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_label = 'Test Add-on Panel'
    bl_category = 'Test Add-on'

    def draw(self, context):
        self.layout.label(text='Focus fixture')


def other_areas(w):
    bpy.utils.register_class(AXISMELD_PT_test_sidebar)
    yield from settle(10)
    try:
        for label, page in (('native-item', 'Item'), ('third-party', 'Test Add-on'), ('outliner', 'Channel Box')):
            yield from select_page(w, page)
            point = point_at(w, 55, -60)
            if label == 'outliner':
                outliner = next(a for a in w.screen.areas if a.type == 'OUTLINER')
                point = outliner.x + outliner.width // 2, outliner.y + 55
            yield from hover(w, point)
            before = read(w)
            data = {'before': before}
            for kind in ('W', 'E', 'R', 'A'):
                yield from key(w, point, kind, ctrl=kind == 'A')
                data[kind] = read(w)
                yield from key(w, point, 'ESC')
            save(label, data, all(item['tool'] == before['tool'] and item['page'] == before['page']
                                  for item in data.values()))
    finally:
        bpy.utils.unregister_class(AXISMELD_PT_test_sidebar)


def rebound(w):
    yield from select_page(w, 'Channel Box')
    point = point_at(w, 55, -60)
    yield from hover(w, point)
    configs = C.window_manager.keyconfigs

    def binding():
        km = configs.user.keymaps['Object Mode']
        return next(i for i in km.keymap_items if i.idname == 'wm.axismeld_command'
                    and i.properties.command == 'transform.move')

    try:
        binding().type = 'F20'
        yield from settle()
        before = read(w)
        yield from key(w, point, 'W', 'w')
        old = read(w)
        yield from key(w, point, 'F20')
        new = read(w)
        save('rebound', dict(before=before, old=old, new=new),
             old == before and new == dict(before, tool='builtin.move'))
        yield from select_page(w, 'Channel Box')
        binding().active = False
        yield from settle()
        yield from key(w, point, 'F20')
        disabled = read(w)
        save('disabled', dict(before=before, disabled=disabled), before == disabled)
    finally:
        configs.user.keymaps['Object Mode'].restore_to_default()
        yield from settle()


def modeling(w):
    yield from select_page(w, 'Modeling Toolkit')
    point = point_at(w, 55, -60)
    yield from hover(w, point)
    before = read(w)
    yield from key(w, point, 'W', 'w')
    changed = read(w)
    yield from key(w, point, 'Q', 'q')
    selected = read(w)
    save('modeling', dict(before=before, changed=changed, selected=selected),
         changed == dict(before, tool='builtin.move') and selected == before)


def native_interface(w):
    with C.temp_override(window=w):
        assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
    yield from settle(12)
    prefs, area = next((win, a) for win in C.window_manager.windows for a in win.screen.areas if a.type == 'PREFERENCES')
    with C.temp_override(window=prefs, area=area):
        assert bpy.ops.wm.axismeld_interface_mode(native=True) == {'FINISHED'}
    yield from settle(12)
    with C.temp_override(window=prefs, area=area):
        assert bpy.ops.wm.window_close() == {'FINISHED'}
    yield from settle(12)
    assert C.preferences.view.use_axismeld_blender_ui
    assert C.window_manager.keyconfigs.active.name == 'Blender'
    area, ui, main = sidebar(w)
    area.spaces.active.show_region_ui = True
    yield from settle(12)
    yield from select_page(w, 'Item')
    point = point_at(w, 55, -60)
    yield from hover(w, point)
    before = read(w)
    data = {'before': before}
    for kind in ('W', 'E', 'R', 'A'):
        yield from key(w, point, kind, ctrl=kind == 'A')
        data[kind] = read(w)
        yield from key(w, point, 'ESC')
    save('native-interface', data, all(data[kind] == dict(before, tool='builtin.select_circle')
                                       for kind in ('W', 'E', 'R', 'A')))


def suite():
    w = C.window
    assert w.workspace.get('axismeld_maya_layout')
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    yield from settle(10)
    if os.environ['AXISMELD_SIDEBAR_TEST_VARIANT'] == 'other_areas':
        yield from other_areas(w)
        assert all(record['passed'] for record in records.values()), records
        return
    yield from matrix(w)
    for numeric in (True, False):
        for history in (None, 'maya', 'native'):
            name = ('numeric-' if numeric else 'text-') + (history or 'entry')
            yield from edit_test(w, name, numeric, history)
    yield from native_history(w)
    yield from guard_cases(w)
    yield from other_areas(w)
    yield from rebound(w)
    yield from modeling(w)
    yield from native_interface(w)
    failed = [label for label, record in records.items() if not record['passed']]
    assert not failed, failed


def snapshot(w):
    obj = C.active_object
    if C.mode == 'EDIT_ARMATURE':
        selection = [b.select for b in obj.data.edit_bones]
    elif C.mode == 'POSE':
        selection = [b.select for b in obj.pose.bones]
    elif C.mode == 'EDIT_CURVE':
        selection = [p.select_control_point for s in obj.data.splines for p in s.bezier_points]
    elif C.mode == 'EDIT_LATTICE':
        selection = [p.select for p in obj.data.points]
    else:
        raise ValueError(C.mode)
    return dict(read(w), selection=selection, modal=[o.bl_idname for o in w.modal_operators])


def fixture(w, mode):
    area, _, main = sidebar(w)
    with C.temp_override(window=w, area=area, region=main):
        if C.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        if mode in ('EDIT_ARMATURE', 'POSE'):
            bpy.ops.object.armature_add(enter_editmode=True)
            rig = C.active_object
            bones = rig.data.edit_bones
            other = bones.new('Second')
            other.head, other.tail = (2, 0, 0), (2, 0, 1)
            bpy.ops.armature.select_all(action='DESELECT')
            bones.active = bones[0]
            if mode == 'POSE':
                bpy.ops.object.mode_set(mode='POSE')
                bpy.ops.pose.select_all(action='DESELECT')
                rig.data.bones.active = rig.data.bones[0]
        elif mode == 'EDIT_CURVE':
            bpy.ops.curve.primitive_bezier_curve_add(enter_editmode=True)
            bpy.ops.curve.select_all(action='DESELECT')
        elif mode == 'EDIT_LATTICE':
            bpy.ops.object.add(type='LATTICE', enter_editmode=True)
            bpy.ops.lattice.select_all(action='DESELECT')
    assert C.mode == mode
    yield from settle(7)


def live_keys(name):
    keymaps = C.window_manager.keyconfigs.user.keymaps
    return {key: [(km, item.idname, getattr(item.properties, 'name', None), getattr(item.properties, 'cycle', False)) for km in
                  (name, '3D View', '3D View Generic') for item in keymaps[km].keymap_items
                  if item.active and item.type == key and not (item.ctrl or item.shift or item.alt or item.oskey)]
            for key in 'QWER'}


def mode_suite():
    w = C.window
    assert w.workspace.get('axismeld_maya_layout')
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    yield from settle(8)
    for mode, name in (('EDIT_ARMATURE', 'Armature'), ('POSE', 'Pose'), ('EDIT_CURVE', 'Curve'),
                       ('EDIT_LATTICE', 'Lattice')):
        yield from fixture(w, mode)
        keys = live_keys(name)
        for area_name in ('sidebar', 'viewport'):
            yield from select_page(w, 'Channel Box')
            point = centre(w) if area_name == 'viewport' else point_at(w, 55, -60)
            yield from hover(w, point)
            label = mode + '-' + area_name
            before = snapshot(w)
            data = dict(keys=keys, before=before)
            passed = bool(before['selection']) and not all(before['selection'])
            expected = dict(before)
            snap(w, label + '-before')
            for kind in 'QWER':
                yield from key(w, point, kind, kind.lower())
                data[kind] = snapshot(w)
                # The saved Blender tool mappings must survive upgrade unchanged.
                targets = [(value, cycle) for km, op, value, cycle in keys[kind]
                           if km == name and op == 'wm.tool_set_by_id']
                assert len(targets) == 1 and targets[0][0] in {
                    'builtin.select_box', 'builtin.move', 'builtin.rotate', 'builtin.scale'
                }, keys[kind]
                tool, cycle = targets[0]
                # Q stays on box select for bones. Curve and lattice still cycle from box select.
                native_cycle = cycle and name in {'Curve', 'Lattice'}
                expected['tool'] = 'builtin.select' if kind == 'Q' and native_cycle else tool
                passed = passed and data[kind] == expected
                if area_name == 'viewport':
                    other = records[mode + '-sidebar'][kind]
                    passed = passed and data[kind] == other
                yield from key(w, point, 'ESC')
            yield from key(w, point, 'A', ctrl=True)
            yield from settle(4)
            data['ctrl-a'] = snapshot(w)
            final = data['ctrl-a']
            swap = mode in ('EDIT_ARMATURE', 'POSE')
            if swap:
                passed = passed and final['page'] == 'Attribute Editor' and final['selection'] == before['selection']
            else:
                passed = passed and final['page'] == 'Channel Box'
                if area_name == 'viewport':
                    passed = passed and all(final['selection'])
                else:
                    passed = passed and not any(final['selection'])
            snap(w, label + '-after')
            save(label, data, passed)
    failed = [label for label, record in records.items() if not record['passed']]
    assert not failed, failed

steps = mode_suite() if os.environ['AXISMELD_SIDEBAR_TEST_VARIANT'] == 'modes' else suite()


def tick():
    try:
        next(steps)
        return .032
    except StopIteration:
        print('AXISMELD_SIDEBAR_FOCUS_PASS', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    return None


bpy.app.timers.register(tick, first_interval=.9)
