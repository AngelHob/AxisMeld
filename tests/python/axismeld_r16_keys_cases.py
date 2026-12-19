# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private window. Paste into one visible F-Curve, never its selected hidden sibling."""

import bpy
from bpy_extras.anim_utils import action_get_channelbag_for_slot
from axismeld import edit_keys as keys
from bl_ui import space_axismeld_menubar as bar


def _paste(api):
    ctx = bpy.context
    with api['view']():
        assert bar._NODES[keys.ROWS[keys.PASTE]]['command'] == keys.PASTE
        assert not any(a.type == 'GRAPH_EDITOR' for a in ctx.screen.areas)
        graph = next(a for a in ctx.screen.areas if a.ui_type == 'TIMELINE')
        saved = ctx.scene.frame_current, ctx.scene.frame_subframe
        assert bpy.ops.object.empty_add() == {'FINISHED'}
        obj = ctx.active_object
        name = obj.name
        for i, time in enumerate((1, 3, 20)):
            obj.location.x = i
            obj.location.y = 8 + i
            for index in (0, 1):
                assert obj.keyframe_insert(data_path='location', index=index, frame=time)
        graph.ui_type = 'FCURVES'

    def curve(index):
        data = bpy.data.objects[name].animation_data
        bag = action_get_channelbag_for_slot(data.action, data.action_slot)
        return bag.fcurves.find('location', index=index)

    def values(index):
        return tuple(tuple(p.co) for p in curve(index).keyframe_points)

    try:
        yield from api['wait'](10)
        graph.spaces.active.dopesheet.show_only_selected = True
        graph.spaces.active.use_normalization = False
        with api['view']():
            x, y = curve(0), curve(1)
            x.select = y.select = True
            y.hide = True
            for i, p in enumerate(x.keyframe_points):
                p.select_control_point = p.select_left_handle = p.select_right_handle = i < 2
            before, hidden = values(0), values(1)
            assert keys.run(ctx, keys.COPY) == {'FINISHED'}
            ctx.scene.frame_set(18)  # Last key would replace the existing key at 20.
            assert not keys.available(ctx, keys.PASTE)[0]
            ctx.scene.frame_set(10)
            y.hide = False
            y.select = True
            assert not keys.available(ctx, keys.PASTE)[0]
            y.hide = True
            assert keys.run(ctx, keys.PASTE) == {'RUNNING_MODAL'}
        yield from api['wait'](5)
        with api['view']():
            # Even an identical new copy must invalidate the open confirmation.
            assert keys.run(ctx, keys.COPY) == {'FINISHED'}
        yield from api['tap']('RET', count=8)
        assert (values(0), values(1)) == (before, hidden)
        with api['view']():
            bpy.ops.ed.undo_push(message='Before single-channel paste')
        assert api['dispatch'](keys.PASTE) == {'FINISHED'}
        yield from api['wait'](10)
        assert values(0) == before
        yield from api['tap']('RET', count=8)
        assert values(0) == ((1, 0), (3, 1), (10, 0), (12, 1), (20, 2)), values(0)
        assert values(1) == hidden
        yield from api['tap']('Z', ctrl=True, count=8)
        assert (values(0), values(1)) == (before, hidden)
    finally:
        with api['view']():
            graph.ui_type = 'TIMELINE'
            ctx.scene.frame_set(saved[0], subframe=saved[1])
            obj = bpy.data.objects.get(name)
            if obj:
                action = obj.animation_data.action
                bpy.data.objects.remove(obj, do_unlink=True)
                if not action.users:
                    bpy.data.actions.remove(action)


def cases():
    return [('graph_paste_single', _paste)]
