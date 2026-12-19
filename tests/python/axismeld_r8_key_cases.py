# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 isolated Maya window. Never accept a menu search result."""

import bpy
from axismeld_r4_channel_cases import _changed, _panel_image


def _find(api):
    tap, wait = api['tap'], api['wait']
    with api['view']():
        ctx = bpy.context
        assert ctx.mode == 'OBJECT'
        space = ctx.space_data
        addon = ctx.window_manager.keyconfigs.addon
        active = ctx.active_object
        selected = {obj.session_uid for obj in ctx.selected_objects}
        gizmo = space.show_gizmo

    def image(name):
        return _panel_image(api, api['loc']()[1], 'find-' + name)

    api['put']('MOUSEMOVE', 'NOTHING', api['mid']())
    yield from wait(8)
    before = image('before')
    with api['view']():
        result = bpy.ops.wm.search_menu('INVOKE_DEFAULT', False)
        assert 'CANCELLED' not in result, result
    yield from wait(9)
    reference = image('native')
    yield from tap('ESC', count=8)
    area = _changed(before, reference)
    assert area > 2500, area
    yield from tap('F', ctrl=True, count=6)
    actual = image('ctrl-f')
    yield from tap('ESC', count=8)
    restored = image('closed')
    diff, residual = _changed(reference, actual), _changed(before, restored)
    api['log']('R8_FIND', area, diff, residual)
    assert diff < area * .15 and residual < area * .05, (area, diff, residual)

    # Add a more specific owner after preset initialization and leave no preference changes.
    km = addon.keymaps.get('3D View')
    made = km is None
    if made:
        km = addon.keymaps.new(name='3D View', space_type='VIEW_3D', region_type='WINDOW')
    item = None
    try:
        item = km.keymap_items.new('wm.context_toggle', 'F', 'PRESS', ctrl=True)
        item.properties.data_path = 'space_data.show_gizmo'
        yield from wait(8)
        yield from tap('F', ctrl=True)
        assert space.show_gizmo != gizmo, 'An existing Ctrl+F should take priority'
    finally:
        if item is not None:
            km.keymap_items.remove(item)
        if made:
            addon.keymaps.remove(km)
        space.show_gizmo = gizmo
    yield from wait(6)
    with api['view']():
        assert ctx.active_object == active and ctx.mode == 'OBJECT'
        assert {obj.session_uid for obj in ctx.selected_objects} == selected


def cases():
    return [('view_search', _find)]
