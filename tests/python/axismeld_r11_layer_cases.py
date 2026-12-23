# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Right-click a real Display row while the circle and active collection stay elsewhere."""

import bpy
from bl_ui import space_axismeld_layer_bar as bar
from bl_ui import space_axismeld_layer_edit as edit
from axismeld_r4_channel_cases import LAYER_FIRST_1X, LAYER_FOCUS_X_1X, LAYER_STEP_1X, _divider, _panel_image


def _layer(api):
    ctx = bpy.context
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    win, wait = api['win'], api['wait']
    master = win.view_layer.layer_collection
    active_layer = win.view_layer.active_layer_collection
    obj = win.view_layer.objects.active
    original = set(obj.users_collection)
    first, = master.children
    first_id = bar._identity(first)
    new = bpy.data.collections.new('R11 Display Target')
    win.scene.collection.children.link(new)
    win.view_layer.update()
    observed = []
    draw = edit.draw_edit_actions

    def observe(layout, context, collection, request=''):
        observed.append((collection.session_uid, request))
        draw(layout, context, collection, request)

    try:
        edit.draw_edit_actions = observe
        yield from wait(7)
        grip = _divider(_panel_image(api, side, 'row-start'))
        focus_x = side.x + LAYER_FOCUS_X_1X
        yield from api['tap']('LEFTMOUSE', (focus_x, side.y + grip - LAYER_FIRST_1X))
        with api['view']():
            state = bar._display(ctx)
            assert state.row == first_id
        point = side.x + 190, side.y + grip - LAYER_FIRST_1X - LAYER_STEP_1X
        yield from api['tap']('RIGHTMOUSE', point)
        api['grab']('row-menu')
        assert observed and all(uid == new.session_uid and req for uid, req in observed), observed
        token, request = str(new.session_uid), observed[-1][1]
        yield from api['tap']('ESC', point)
        assert obj.select_get() and set(obj.users_collection) == original and not new.objects
        with api['view']():
            assert bar.requested_layer(ctx, token, request).collection == new
            assert bar.requested_layer(ctx, str(first.collection.session_uid), request) is None
            other = next(o for o in ctx.selectable_objects if o != obj)
            other.select_set(True)
            assert bpy.ops.outliner.axismeld_layer_edit(token=token, action='ADD', row_request=request) == {'CANCELLED'}
            other.select_set(False)
            assert not new.objects
        # Use the menu's assigned access keys in the driver's English locale.
        yield from api['tap']('RIGHTMOUSE', point)
        yield from api['tap']('A', point)
        assert set(obj.users_collection) == original | {new}
        yield from wait(4)
        observed.clear()
        yield from api['tap']('RIGHTMOUSE', (focus_x, point[1]))
        assert observed and all(uid == new.session_uid and req for uid, req in observed)
        api['grab']('row-circle')
        yield from api['tap']('R', (focus_x, point[1]))
        with api['view']():
            assert set(obj.users_collection) == original and not new.objects
            assert state.row == first_id and win.view_layer.active_layer_collection == active_layer
            assert ctx.active_object == obj and set(ctx.selected_objects) == {obj}
        # The same row's explicit Make Current action must leave the radio choice elsewhere.
        yield from api['tap']('RIGHTMOUSE', point)
        yield from api['tap']('M', point)
        yield from wait(4)
        api['grab']('row-current')
        with api['view']():
            assert win.view_layer.active_layer_collection.collection == new
            assert state.row == first_id and ctx.active_object == obj
            assert set(ctx.selected_objects) == {obj} and set(obj.users_collection) == original
    finally:
        win.view_layer.active_layer_collection = active_layer
        edit.draw_edit_actions = draw
        bpy.data.collections.remove(new, do_unlink=True)
        bar.reset()
        area.tag_redraw()


def cases():
    return [('display_row_context', _layer)]
