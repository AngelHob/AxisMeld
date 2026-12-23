# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private R3 window. Verify real nearest-second snapping, not the integer-frame body."""

import bpy
from bpy_extras.anim_utils import action_get_channelbag_for_slot
from axismeld import edit_keys as keys
from bl_ui import space_axismeld_menubar as bar


def _snap_grid(api):
    ctx = bpy.context
    command = keys.SNAP_OPTIONS
    with api['view']():
        assert bar._NODES[keys.ROWS[keys.SNAP]]['options']['command'] == command
        assert not any(a.type == 'GRAPH_EDITOR' for a in ctx.screen.areas)
        graph = next(a for a in ctx.screen.areas if a.ui_type == 'TIMELINE')
        original = ctx.scene.render.fps, ctx.scene.render.fps_base
        assert bpy.ops.object.empty_add() == {'FINISHED'}
        obj = ctx.active_object
        name = obj.name
        for i, time in enumerate((-1, 5, 48)):
            obj.location.x = i
            assert obj.keyframe_insert(data_path='location', index=0, frame=time)
        graph.ui_type = 'FCURVES'

    def curve():
        data = bpy.data.objects[name].animation_data
        return action_get_channelbag_for_slot(data.action, data.action_slot).fcurves.find('location', index=0)

    def values():
        return tuple(tuple(p.co) for p in curve().keyframe_points)

    try:
        yield from api['wait'](10)
        graph.spaces.active.dopesheet.show_only_selected = True
        with api['view']():
            ctx.scene.render.fps, ctx.scene.render.fps_base = 24, 1.001
            fc = curve()
            fc.select = True
            for i, p in enumerate(fc.keyframe_points):
                p.select_control_point = p.select_left_handle = p.select_right_handle = i < 2
            before = values()
            # Both selected keys would land at zero. The dialog must not execute the body.
            assert bpy.ops.anim.axismeld_edit_keys('INVOKE_DEFAULT', True, command=command,
                                             grid='NEAREST_SECOND') == {'RUNNING_MODAL'}
        yield from api['wait'](6)
        yield from api['tap']('RET', count=8)
        assert values() == before
        with api['view']():
            fc.keyframe_points[1].co.x = 20
            fc.update()
            start = values()
            assert keys.run(ctx, command) == {'RUNNING_MODAL'}
        yield from api['wait'](5)
        ctx.scene.render.fps = 30
        yield from api['tap']('RET', count=8)
        assert values() == start
        with api['view']():
            ctx.scene.render.fps = 24
            bpy.ops.ed.undo_push(message='Before whole-second snapping')
        # Whole frames are already satisfied, so the useful grid offered is whole seconds.
        assert api['dispatch'](command) == {'FINISHED'}
        yield from api['wait'](10)
        assert values() == start
        yield from api['tap']('RET', count=8)
        result = values()
        assert len(result) == 3 and result[0] == (0, 0) and result[2] == (48, 2), result
        assert abs(result[1][0] - 24 / 1.001) < 0.00001 and result[1][1] == 1, result
        yield from api['tap']('Z', ctrl=True, count=8)
        assert values() == start
    finally:
        with api['view']():
            graph.ui_type = 'TIMELINE'
            ctx.scene.render.fps, ctx.scene.render.fps_base = original
            obj = bpy.data.objects.get(name)
            if obj:
                action = obj.animation_data.action
                bpy.data.objects.remove(obj, do_unlink=True)
                if not action.users:
                    bpy.data.actions.remove(action)


def cases():
    return [('graph_snap_options', _snap_grid)]
