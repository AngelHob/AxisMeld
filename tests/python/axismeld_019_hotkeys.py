# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Effective maps in a private GUI, with a removable synthetic add-on."""

from pathlib import Path
import sys

import bpy
import rna_keymap_ui
from axismeld import hotkey_assign, hotkey_diagnostics as diag, hotkey_keyboard as keys, hotkey_row

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_019_window import ART, C, mouse_in_view, run_cases, send_key, view, wait


DONE = {'FINISHED'}
MODAL = {'RUNNING_MODAL'}
PLAIN = (0, 0, 0)


def prefs():
    window, = C.window_manager.windows
    area = next(a for a in window.screen.areas if a.type == 'PREFERENCES')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return C.temp_override(window=window, area=area, region=region)


def signature():
    return tuple((km.name, item.id, item.active, item.idname, item.type, item.value, item.any,
                  item.ctrl, item.shift, item.alt, item.oskey, item.hyper, item.key_modifier,
                  item.is_user_modified, item.is_user_defined) for km in C.window_manager.keyconfigs.user.keymaps
                 for item in km.keymap_items)


def open_keys(key):
    if not any(a.type == 'PREFERENCES' for a in C.window_manager.windows[0].screen.areas):
        with view():
            area = C.area
        area.type = 'PREFERENCES'
    C.preferences.active_section = 'KEYMAP'
    yield from wait()
    with prefs():
        keys._active(C).hotkey_keyboard = True
        for event in ('clear', key):
            assert bpy.ops.wm.axismeld_hotkey_lookup(event=event) == DONE
        assert keys.selected(C.space_data) == (key, PLAIN)
        C.window.event_simulate(type='MOUSEMOVE', value='NOTHING',
                                x=C.region.x + C.region.width // 2, y=C.region.y + C.region.height // 2)
    yield from wait(7)


def dismiss(key):
    with prefs():
        for phase in ('PRESS', 'RELEASE'):
            C.window.event_simulate(type=key, value=phase, x=C.region.x+C.region.width//2,
                                    y=C.region.y+C.region.height//2)
    yield from wait(9)


def screen(name):
    with prefs():
        assert bpy.ops.screen.screenshot(filepath=str(ART / (name + '.png'))) == DONE


def modal(report):
    yield from mouse_in_view()
    with view():
        assert bpy.ops.mesh.primitive_cube_add(size=1) == DONE
        assert C.active_object and C.mode == 'OBJECT'
        assert not any(r.group == 'RUNNING' for r in diag.inspect(C, 'X', PLAIN))
        assert bpy.ops.transform.translate('INVOKE_DEFAULT') == MODAL
    yield from wait()
    with view():
        rows = diag.inspect(C, 'X', PLAIN)
        report['during'] = [(r.group, r.map_name, r.title) for r in rows]
        assert [(r.group, r.title) for r in rows if r.group == 'RUNNING'] == [('RUNNING', 'AXIS_X')], rows
        assert not any(r.overlap for r in rows)
    send_key('ESC')
    yield from wait(8)
    with view():
        assert not any(r.group == 'RUNNING' for r in diag.inspect(C, 'X', PLAIN))


def focus(report):
    yield from open_keys('F')
    with prefs():
        before = signature()
        rows = diag.inspect(C, 'F', PLAIN)
        report['F'] = [(r.group, r.map_name, r.title, r.overlap) for r in rows]
        assert rows[0].group == 'VIEW' and rows[0].map_name == '3D View', rows[:2]
        assert {r.map_name for r in rows if r.group == 'UV'} >= {'UV Editor', 'Image'}
        assert not any(r.overlap for r in rows)
        assert not any(r.group == 'VIEW' for r in diag.inspect(C, 'E', (1, 0, 0)) if r.map_name == 'Mesh')
        assert bpy.ops.wm.axismeld_hotkey_diagnose('INVOKE_REGION_WIN') == MODAL
    yield from wait(12)
    screen('focus')
    observed = []
    original = rna_keymap_ui.draw_kmi

    def trace(maps, kc, km, kmi, *args, **kwargs):
        if kwargs.get('related') and kwargs['related'][0] is None:
            observed.append(diag.row_token(km, kmi))
        return original(maps, kc, km, kmi, *args, **kwargs)

    rna_keymap_ui.draw_kmi = trace
    try:
        yield from dismiss('RET')
        with prefs():
            assert keys._route(C) == (None, rows[0].token), keys._route(C)
            assert observed and set(observed) == {rows[0].token}, observed[:1]
            assert bpy.ops.wm.axismeld_hotkey_related() == DONE
            assert not keys._route(C) and keys.selected(C.space_data) == ('F', PLAIN)
            assert signature() == before
    finally:
        rna_keymap_ui.draw_kmi = original


def preview(report):
    yield from open_keys('F')
    with prefs():
        before = signature()
        km = C.window_manager.keyconfigs.user.keymaps['3D View'].active()
        command = 'view.focus_selected'
        item = next(i for i in km.keymap_items if (keys.binding_command(km, i) or i).id == command)
        token = hotkey_row.stamp(km, item, command)
        assert token and bpy.ops.wm.axismeld_hotkey_related(command=command) == DONE
        assert bpy.ops.wm.axismeld_hotkey_pick(owner=km.name, item_id=item.id, snapshot=repr(token)) == DONE
        draft = hotkey_assign.current(C)
        draft.choose(C, 'E', (1, 0, 0))
        assert draft.key == 'E' and draft.occupied, draft
        report['occupied'] = draft.occupied
        assert bpy.ops.wm.axismeld_hotkey_diagnose('INVOKE_REGION_WIN') == MODAL
    yield from wait(10)
    screen('preview')
    yield from dismiss('RET')
    with prefs():
        assert hotkey_assign.current(C) is draft and draft.key == 'E'
        assert bpy.ops.wm.axismeld_hotkey_candidate(event='cancel') == DONE
        assert signature() == before


def addons(report):
    yield from open_keys('F')
    with prefs():
        configs = C.window_manager.keyconfigs
        km = configs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
        rows = km.keymap_items
        added = [rows.new('wm.call_menu', 'F', 'PRESS'),
                 rows.new('wm.call_menu', 'F', 'RELEASE', any=True),
                 rows.new('wm.call_menu', 'G', 'PRESS', key_modifier='F'),
                 rows.new('wm.call_menu', 'F', 'CLICK')]
        for i, item in enumerate(added):
            item.properties.name = 'TEST_MT_binding' + str(i)
        added[-1].active = False
        configs.update()
    yield from wait(8)
    try:
        with prefs():
            found = diag.inspect(C, 'F', PLAIN)
            matches = [r for r in found if r.title == 'wm.call_menu' and r.map_name == '3D View']
            report['plugin'] = [(r.group, r.event, r.source, r.overlap) for r in matches]
            assert len(matches) == 4 and {r.group for r in matches} == {'VIEW', 'OFF'}, matches
            assert any(r.overlap for r in matches)
            assert all(not r.overlap for r in matches if r.group == 'OFF')
            assert all('Add-on' in r.source or '插件' in r.source for r in matches)
            assert len([r for r in diag.inspect(C, 'F', (0, 1, 0))
                        if r.title == 'wm.call_menu' and r.map_name == '3D View']) == 1
            assert all(diag.exists(configs, r.token) for r in matches)
            assert bpy.ops.wm.axismeld_hotkey_diagnose('INVOKE_REGION_WIN') == MODAL
        yield from wait(9)
        screen('addon')
    finally:
        with prefs():
            for item in added:
                rows.remove(item)
            configs.update()
    yield from wait(6)
    with prefs():
        assert all(not diag.exists(configs, r.token) for r in matches)
    yield from dismiss('ESC')
    with prefs():
        assert not keys._route(C)


def uv_priority(report):
    from types import SimpleNamespace
    from axismeld.uv_editor import shortcuts as uvkeys

    with view():
        configs = C.window_manager.keyconfigs
        image = configs.addon.keymaps['Image']
        # A is already bound to image.view_all. Blender deduplicates identical overrides.
        plugin = image.keymap_items.new('wm.call_menu', 'F', 'PRESS')
        plugin.properties.name = 'TEST_MT_image'
        configs.update()
    yield from wait(8)

    def owner():
        km = configs.user.keymaps['Image'].active()
        return next(i for i in km.keymap_items if i.idname == 'wm.call_menu' and i.type == 'F')

    def check(key, expected):
        event = SimpleNamespace(type=key, ctrl=False, shift=False, alt=False, oskey=False, hyper=False)
        actual = uvkeys.reserved(C, event)
        report.setdefault('UV', []).append((key, expected, actual))
        assert actual == expected, report['UV']

    try:
        with view():
            assert owner().active
            check('F', True)
            owner().active = False
            configs.update()
        yield from wait(6)
        with view():
            assert not owner().active and plugin.active
            check('F', False)
            unbound = diag.inspect(C, 'F', PLAIN)
            assert not any(row.overlap for row in unbound)
            owner().active = True
            configs.update()
        yield from wait(6)
        with view():
            check('F', True)
            found = diag.inspect(C, 'F', PLAIN)
            assert any(row.overlap and row.map_name == 'Image' and row.title == 'wm.call_menu' for row in found)
            assert any(row.overlap and row.map_name == 'UV Editor' for row in found)
            assert not any(row.overlap and row.map_name == '3D View' for row in found)
            owner().type = 'A'
            configs.update()
        yield from wait(6)
        with view():
            check('F', False)
            check('A', True)
    finally:
        with view():
            image.keymap_items.remove(plugin)
            configs.update()


def inactive_uv(report):
    yield from open_keys('F')
    with prefs():
        config = C.window_manager.keyconfigs.user
        fields = C.window_manager.axismeld_uv_fields
        C.preferences.view.language = 'zh_HANS'
        C.preferences.view.use_translate_interface = True
        fields.use_shortcuts = False
    yield from wait(6)
    with prefs():
        rows = diag.inspect(C, 'F', PLAIN)
        uv = [r for r in rows if r.group == 'UV' and r.title.startswith('框显当前选择')]
        assert len(uv) == 2 and all('总开关' in r.reason for r in uv), rows[:4]
        report['disabled'] = [(r.source, r.title, r.reason) for r in uv]
        assert bpy.ops.wm.axismeld_hotkey_diagnose('INVOKE_REGION_WIN') == MODAL
    yield from wait(8)
    screen('chinese')
    with prefs():
        token = rows[0].token
        km = config.keymaps['3D View'].active()
        item = km.keymap_items.from_id(token[0][-1])
        assert diag.matches(token, km, item)
        item.active = False
        C.window_manager.keyconfigs.update()
    yield from wait()
    yield from dismiss('RET')
    with prefs():
        assert not keys._route(C) and not diag.exists(C.window_manager.keyconfigs, token)
        fields.use_shortcuts = True


run_cases('hotkeys', {'modal': modal, 'uv_priority': uv_priority, 'focus': focus, 'preview': preview,
                      'addons': addons, 'inactive_uv': inactive_uv})
