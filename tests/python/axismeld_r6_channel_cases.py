# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Channel Box lead selection cases for the isolated R3 window driver."""

from contextlib import contextmanager

import bpy
from bl_ui import space_axismeld_dock as dock


@contextmanager
def _selection(api, count):
    win = api['win']
    layer = win.view_layer
    with api['view']():
        ctx = bpy.context
        assert ctx.mode == 'OBJECT'
        selected, old = tuple(ctx.selected_objects), ctx.active_object
        objects = []
        for obj in selected:
            obj.select_set(False)
    try:
        with api['view']():
            for i in range(count):
                obj = bpy.data.objects.new(f'R6_Lead_{i:02}', None)
                objects.append(obj)
                win.scene.collection.objects.link(obj)
                obj.location.x = i
            layer.update()
            for obj in objects:
                obj.select_set(True)
            layer.objects.active = objects[0]
        yield objects
    finally:
        with api['view']():
            for obj in objects:
                bpy.data.objects.remove(obj, do_unlink=True)
            for obj in selected:
                obj.select_set(True)
            layer.objects.active = old


def _lead(api):
    with _selection(api, 3) as objects:
        yield from api['wait'](5)
        with api['view']():
            ctx = bpy.context
            a, b, c = objects
            op = bpy.ops.ui.axismeld_channel_lead
            first, candidates = dock._channel_leads(ctx)
            assert first and candidates[0] == a and set(candidates) == set(objects)
            args = dict(source=first, target_uid=str(b.session_uid))
            c.select_set(False)
            assert op(**args) == {'CANCELLED'} and ctx.active_object == a
            c.select_set(True)
            b.name = 'R6_Renamed'
            assert op(**args) == {'CANCELLED'} and ctx.active_object == a
            b.hide_select = True
            ctx.view_layer.update()
            assert b not in dock._channel_leads(ctx)[1]
            b.hide_select = False
            ctx.view_layer.update()
            b.select_set(True)
            args['source'] = dock._channel_leads(ctx)[0]
            assert op(**args) == {'FINISHED'} and dock._target(ctx) == b
            assert op(**args) == {'CANCELLED'}
            assert set(ctx.selected_objects) == set(objects)
            assert op(source=dock._channel_leads(ctx)[0], target_uid=str(a.session_uid)) == {'FINISHED'}
            assert ctx.active_object == a and set(ctx.selected_objects) == set(objects)
            assert [obj.location.x for obj in objects] == [0, 1, 2]


def _search(api):
    with _selection(api, 13) as objects:
        yield from api['wait'](5)
        with api['view']():
            ctx = bpy.context
            _, candidates = dock._channel_leads(ctx)
            wanted = candidates[-1]
            wanted.name = 'zzzzR6'
        yield from api['wait'](5)
        for key in ('ESC', 'RET'):
            with api['view']():
                source, candidates = dock._channel_leads(ctx)
                assert wanted not in candidates[:10]
                assert bpy.ops.ui.axismeld_channel_lead('INVOKE_DEFAULT', source=source) == {'INTERFACE'}
            yield from api['wait'](6)
            for _ in range(4):
                api['put']('Z', unicode='z')
                api['put']('Z', 'RELEASE')
                yield from api['wait'](2)
            api['grab']('r6-channel-search-' + key)
            api['put'](key)
            api['put'](key, 'RELEASE')
            yield from api['wait'](8)
            with api['view']():
                assert ctx.active_object == (wanted if key == 'RET' else objects[0])
                assert set(ctx.selected_objects) == set(objects)


def cases():
    return [('channel_lead', _lead), ('channel_lead_search', _search)]
