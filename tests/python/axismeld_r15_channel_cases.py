# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private R3 window: copy highlighted transform values without using the clipboard."""

import bpy
from bl_ui import space_axismeld_dock as dock


def _duplicate(api):
    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        layer = ctx.view_layer
        active, selected = ctx.active_object, tuple(ctx.selected_objects)
        clipboard = dock._channel_clipboard.copy()
        auto = ctx.scene.tool_settings.use_keyframe_insert_auto
        created, token = [], None
        try:
            ctx.scene.tool_settings.use_keyframe_insert_auto = False
            for obj in selected:
                obj.select_set(False)
            for name in ('Source', 'Receiver', 'Peer'):
                obj = bpy.data.objects.new('R15 ' + name, None)
                created.append(obj)
                ctx.collection.objects.link(obj)
            layer.update()
            source, receiver, peer = created
            for obj in created:
                obj.select_set(True)
            layer.objects.active = source
            source.location = (3, 4, 5)
            source.scale = (2, 2, 2)
            receiver.lock_location[1] = True
            receiver.driver_add('location', 2).driver.expression = '8.0'
            layer.update()
            assert receiver.location.z == 8
            token = dock._channel_token(ctx)
            mask = 7
            dock._channel_selection[token] = (mask, 0)
            stamp, *_ = dock._duplicate_values(ctx, mask)
            request = dict(operation='DUPLICATE_VALUES', token=token, mask=mask, targets=stamp,
                           display=dock._channel_stamp(ctx, token))
            execute = bpy.ops.ui.axismeld_channel_action
            source.location.x = 6
            assert execute(**request) == {'CANCELLED'}
            source.location.x = 3
            peer.select_set(False)
            assert execute(**request) == {'CANCELLED'}
            assert tuple(receiver.location) == (0, 0, 8) and not peer.location.length
            peer.select_set(True)
            request['targets'] = dock._duplicate_values(ctx, mask)[0]
            assert execute(**request) == {'FINISHED'}
            assert tuple(receiver.location) == (3, 0, 8) and tuple(peer.location) == (3, 4, 5)
            assert tuple(source.location) == (3, 4, 5) and source.animation_data is None
            assert tuple(peer.scale) == tuple(receiver.scale) == (1, 1, 1)
            assert receiver.animation_data.drivers.find('location', index=2)
            assert ctx.active_object == source and set(ctx.selected_objects) == set(created)
            assert dock._channel_clipboard == clipboard
            api['log']('R15_DUPLICATE_VALUES', tuple(receiver.location), tuple(peer.location))
        finally:
            if token:
                dock._channel_selection.pop(token, None)
            ctx.scene.tool_settings.use_keyframe_insert_auto = auto
            for obj in created:
                bpy.data.objects.remove(obj, do_unlink=True)
            for obj in selected:
                obj.select_set(True)
            layer.objects.active = active
    yield from api['wait'](4)


def cases():
    return [('channel_duplicate_values', _duplicate)]
