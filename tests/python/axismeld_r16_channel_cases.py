# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window runner: hide highlighted Channel Box rows without changing data."""

import bpy
from bl_ui import space_axismeld_dock as dock


def _hide(api):
    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        layer = ctx.view_layer
        active, selected = ctx.active_object, tuple(ctx.selected_objects)
        clipboard = dock._channel_clipboard.copy()
        obj = bpy.data.objects.new('R16 ' + 'LongName' * 6, None)
        token = None
        try:
            ctx.collection.objects.link(obj)
            layer.update()
            for item in selected:
                item.select_set(False)
            obj.select_set(True)
            layer.objects.active = obj
            token = dock._channel_token(ctx)
            assert token

            def view():
                return dock._channel_view(ctx, token)

            def show(mode='HIDE', stamp=None):
                return bpy.ops.ui.axismeld_channel_filter(token=token, display=stamp or repr(view()), mode=mode)

            def pick(row):
                return bpy.ops.ui.axismeld_select_channel('INVOKE_DEFAULT', False, token=token,
                                                      display=repr(view()), row=row)

            initial = view()
            assert show() == {'CANCELLED'}
            dock._channel_selection[token] = (7, 0)
            assert show('SELECTED') == {'FINISHED'}
            stale = repr(view())
            assert pick(1) == {'FINISHED'}
            assert view() == ('SELECTED', 7, 2, 1), view()
            assert show(stamp=stale) == {'CANCELLED'}
            assert show() == {'FINISHED'}
            assert view() == ('HIDE', 5, 0, -1), view()
            assert token not in dock._scrub_targets and pick(1) == {'CANCELLED'}
            assert bpy.ops.ui.axismeld_channel_action(token=token, display=repr(view()), operation='KEY',
                                                  mask=2, targets=dock._channel_targets(ctx)) == {'CANCELLED'}
            dock._channel_clipboard.update({('location', i): float(i) for i in range(3)})
            assert set(dock._paste_values(ctx, view())) == {('location', 0), ('location', 2)}
            assert pick(-1) == {'FINISHED'} and view()[2] == 5
            stamp = repr(view())
            layer.objects.active = None
            assert show(stamp=stamp) == {'CANCELLED'}
            layer.objects.active = obj
            assert show() == {'FINISHED'} and view() == ('HIDE', 0, 0, -1)
            assert show('ALL') == {'FINISHED'} and view() == initial
            assert obj.animation_data is None and not any(obj.lock_location)
            api['log']('R16_HIDE_ROWS', token, view())
        finally:
            for store in (dock._channel_selection, dock._channel_filters, dock._scrub_targets):
                store.pop(token, None)
            dock._channel_clipboard.clear()
            dock._channel_clipboard.update(clipboard)
            bpy.data.objects.remove(obj, do_unlink=True)
            for item in selected:
                item.select_set(True)
            layer.objects.active = active
    yield from api['wait'](4)


def cases():
    return [('channel_hide_rows', _hide)]
