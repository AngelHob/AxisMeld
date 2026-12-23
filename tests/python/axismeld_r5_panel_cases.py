# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R5 fixed Panels > Panel routes for the isolated R3 window runner."""

import json

import bpy
from axismeld import hotbox_runtime
from bl_ui import space_axismeld_dock as dock


def _row(command, enabled):
    def walk(nodes):
        for node in nodes:
            yield node
            yield from walk(node['children'])

    menus = json.loads(hotbox_runtime.snapshot(bpy.context))['menus']
    parent, = (n for n in walk(menus) if n['id'] == 'maya.pane.panels.panel')
    if command == 'panel.trax_editor':
        aliases = [n for n in parent['children'] if n['command'] in {'panel.time_editor', command}]
        assert len(aliases) == 1 and 'Trax' in aliases[0]['label'], aliases
        command = 'panel.time_editor'
    row, = (n for n in parent['children'] if n['id'] == 'maya.pane.panels.' + command)
    assert row['command'] == command and row['enabled'] == enabled and not row['children'], row
    assert '()' not in row['label'], row


def _switch(win, area, target):
    with bpy.context.temp_override(window=win, area=area):
        token = dock._panel_token(bpy.context, area)
        assert bpy.ops.screen.axismeld_change_panel(editor=target, token=token) == {'FINISHED'}, target


def _panel(api, command, target):
    win = api['win']
    area, _ = api['loc']()
    original = area.spaces.active.as_pointer()
    other = {a.as_pointer(): a.ui_type for a in win.screen.areas if a != area}
    windows = {w.as_pointer() for w in bpy.context.window_manager.windows}
    ws = win.workspace
    key = 'axismeld_layout_locked'
    saved = ws.get(key)
    wait = api['wait']
    try:
        ws[key] = 1
        with api['view']():
            _row(command, False)
            assert hotbox_runtime.dispatch(bpy.context, command) == {'CANCELLED'}
        assert area.spaces.active.as_pointer() == original
        ws[key] = 0
        for step in range(2):
            with api['view']():
                _row(command, True)
                assert hotbox_runtime.dispatch(bpy.context, command) == {'FINISHED'}
            yield from wait(6)
            assert area.ui_type == target and area.axismeld_has_view3d_history, area.ui_type
            page = area.spaces.active
            if target == 'UV':
                assert page.type == 'IMAGE_EDITOR' and page.mode == 'UV'
            else:
                assert page.type == 'NLA_EDITOR'
            if step == 0:
                identity = page.as_pointer()
            assert page.as_pointer() == identity
            _switch(win, area, 'VIEW_3D')
            yield from wait(5)
            assert area.spaces.active.as_pointer() == original and not area.axismeld_has_view3d_history
        if target == 'UV':
            # Simulate an explicit user choice of Image Editor in this same area.
            _switch(win, area, 'IMAGE_EDITOR')
            yield from wait(5)
            assert area.ui_type == 'IMAGE_EDITOR'
            _switch(win, area, 'VIEW_3D')
            yield from wait(5)
            with api['view']():
                _row(command, False)
                assert hotbox_runtime.dispatch(bpy.context, command) == {'CANCELLED'}
            assert area.spaces.active.as_pointer() == original
            assert any(s.as_pointer() == identity and s.mode != 'UV' for s in area.spaces)
            _switch(win, area, 'UV')
            yield from wait(4)
            _switch(win, area, 'VIEW_3D')
            yield from wait(5)
        assert {a.as_pointer(): a.ui_type for a in win.screen.areas if a != area} == other
        assert {w.as_pointer() for w in bpy.context.window_manager.windows} == windows
        api['log']('R5_PANEL', command, target, original, identity)
    finally:
        try:
            if area.type != 'VIEW_3D' and area.axismeld_has_view3d_history:
                _switch(win, area, 'VIEW_3D')
        finally:
            if saved is None:
                del ws[key]
            else:
                ws[key] = saved


def cases():
    return [('panel_trax', lambda api: _panel(api, 'panel.trax_editor', 'NLA_EDITOR')),
            ('panel_uv', lambda api: _panel(api, 'panel.uv_editor', 'UV'))]
