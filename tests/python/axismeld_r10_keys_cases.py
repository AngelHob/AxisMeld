# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run alone in the R3 private window, on an empty with two independent channels."""

import bpy
from bpy_extras.anim_utils import action_get_channelbag_for_slot
from axismeld import edit_keys as keys
from bl_ui import space_axismeld_menubar as bar


def _snap(api):
    ctx = bpy.context
    with api['view']():
        assert not any(a.type == 'GRAPH_EDITOR' for a in ctx.screen.areas)
        assert bar._NODES[keys.ROWS[keys.SNAP]]['command'] == keys.SNAP
        assert bpy.ops.object.empty_add() == {'FINISHED'}
        obj = ctx.active_object
        name = obj.name
        for index in (0, 1):
            for i, frame in enumerate((-1.5, 2.75, 8.0)):
                obj.location[index] = index * 10 + i
                assert obj.keyframe_insert(data_path='location', index=index, frame=frame)
        assert not keys.available(ctx, keys.SNAP)[0]
        graph = next(a for a in ctx.screen.areas if a.ui_type == 'TIMELINE')
        graph.ui_type = 'FCURVES'

    def curve(index):
        ad = bpy.data.objects[name].animation_data
        return action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves.find('location', index=index)

    def select(fc, indices):
        fc.select = True
        for i, point in enumerate(fc.keyframe_points):
            point.select_control_point = point.select_left_handle = point.select_right_handle = i in indices

    def values(index):
        return tuple(tuple(p.co) for p in curve(index).keyframe_points)

    try:
        yield from api['wait'](10)
        graph.spaces.active.dopesheet.show_only_selected = True
        fc, hidden = curve(0), curve(1)
        select(fc, {0, 1})
        select(hidden, {1})
        hidden.hide = True
        other = values(1)
        with api['view']():
            for time in (3, 2.875):
                fc.keyframe_points[2].co.x = time
                fc.update()
                assert not keys.available(ctx, keys.SNAP)[0], time
            fc.keyframe_points[2].co.x = 8
            fc.update()
            fc.keyframe_points[2].select_left_handle = True
            assert not keys.available(ctx, keys.SNAP)[0]
            select(fc, {0, 1})
            start = values(0)
            assert keys.run(ctx, keys.SNAP) == {'RUNNING_MODAL'}
        yield from api['wait'](6)
        select(fc, {0})
        yield from api['tap']('RET', count=7)
        assert values(0) == start and values(1) == other
        select(fc, {0, 1})
        with api['view']():
            bpy.ops.ed.undo_push(message='Before snapping selected graph keys')
        assert api['dispatch'](keys.SNAP) == {'FINISHED'}
        yield from api['wait'](10)
        assert values(0) == start
        yield from api['tap']('RET', count=8)
        assert values(0) == ((-1, 0), (3, 1), (8, 2)), values(0)
        assert values(1) == other and curve(1).hide
        yield from api['tap']('Z', ctrl=True, count=8)
        assert values(0) == start and values(1) == other
    finally:
        with api['view']():
            graph.ui_type = 'TIMELINE'
            obj = bpy.data.objects.get(name)
            if obj:
                action = obj.animation_data.action
                bpy.data.objects.remove(obj, do_unlink=True)
                if not action.users:
                    bpy.data.actions.remove(action)


def cases():
    return [('graph_snap_keys', _snap)]
