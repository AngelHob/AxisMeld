# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window runner, factory preset. Run in its own instance."""

import bpy
from bpy_extras.anim_utils import action_get_channelbag_for_slot

from axismeld import edit_keys as keys


def _edit_keys(api):
    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        assert not any(a.type == 'GRAPH_EDITOR' for a in ctx.screen.areas)
        assert bpy.ops.object.empty_add() == {'FINISHED'}
        obj = ctx.active_object
        name = obj.name
        for frame in (1, 8, 16):
            obj.location.x = frame
            assert obj.keyframe_insert(data_path='location', index=0, frame=frame)
        assert not keys.available(ctx, keys.DELETE)[0]
        area = next(a for a in ctx.screen.areas if a.ui_type == 'TIMELINE')
        area.ui_type = 'FCURVES'

    def curve():
        ad = bpy.data.objects[name].animation_data
        return action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves[0]

    def select(index):
        fc = curve()
        fc.select = True
        for i, p in enumerate(fc.keyframe_points):
            p.select_control_point = p.select_left_handle = p.select_right_handle = i == index

    def frames():
        return tuple(p.co.x for p in curve().keyframe_points)

    try:
        yield from api['wait'](10)
        area.spaces.active.dopesheet.show_only_selected = True
        select(1)
        with api['view']():
            # No Graph Editor copy has occurred and frame 1 is occupied.
            for command in keys.PASTING:
                ok, reason = keys.available(ctx, command)
                assert not ok and reason, (command, reason)
            for command in (*keys.RANGE_OPTIONS, *keys.RANGE_OPTIONS.values()):
                ok, reason = keys.available(ctx, command)
                assert ok, (command, reason)
            extra = bpy.data.objects.new('SharedAction', None)
            try:
                extra.animation_data_create().action = obj.animation_data.action
                assert keys.available(ctx, keys.COPY)[0]
                assert not keys.available(ctx, keys.CUT)[0]
            finally:
                bpy.data.objects.remove(extra)
            assert keys.run(ctx, keys.COPY) == {'FINISHED'}
            assert keys.run(ctx, keys.DELETE) == {'RUNNING_MODAL'}
        yield from api['wait'](5)
        yield from api['tap']('ESC')
        assert frames() == (1, 8, 16)
        with api['view']():
            assert keys.run(ctx, keys.DELETE) == {'RUNNING_MODAL'}
        yield from api['wait'](5)
        select(0)
        yield from api['tap']('RET')
        assert frames() == (1, 8, 16)
        select(1)
        with api['view']():
            bpy.ops.ed.undo_push(message='Before cutting the middle key')
        assert api['dispatch'](keys.CUT) == {'FINISHED'}
        yield from api['wait'](10)
        assert frames() == (1, 8, 16)
        yield from api['tap']('RET', count=8)
        assert frames() == (1, 16)
        yield from api['tap']('Z', ctrl=True, count=8)
        assert frames() == (1, 8, 16)
        select(0)
        with api['view']():
            assert keys.run(ctx, keys.DELETE) == {'RUNNING_MODAL'}
        yield from api['wait'](5)
        yield from api['tap']('RET')
        assert frames() == (8, 16)
        for p in curve().keyframe_points:
            p.select_control_point = True
        with api['view']():
            assert not keys.available(ctx, keys.DELETE)[0]
    finally:
        with api['view']():
            area.ui_type = 'TIMELINE'
            obj = bpy.data.objects.get(name)
            if obj:
                action = obj.animation_data.action
                bpy.data.objects.remove(obj, do_unlink=True)
                if not action.users:
                    bpy.data.actions.remove(action)


def cases():
    return [('graph_keys', _edit_keys)]
