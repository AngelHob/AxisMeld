# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Material filter control at the bottom of the UV canvas."""
import blf
import bpy
from bpy.types import Gizmo, GizmoGroup

from . import can_edit, translate as t
from .drawing import draw
from .material_filter import filter_id
from .navigation import visible_bounds


def _bounds(ctx):
    scale = ctx.preferences.system.ui_scale
    _, bottom, right, _ = visible_bounds(ctx)
    return right - 120 * scale, bottom + 9 * scale, right - 10 * scale, bottom + 33 * scale


def visible(context):
    left, bottom, right, top = visible_bounds(context, context.preferences.system.ui_scale)
    return right - left > 145 and top - bottom > 72


def _backdrop(x, y, u, v, r, color):
    points = ((x + r, y), (u - r, y), (u, y + r), (u, v - r),
              (u - r, v), (x + r, v), (x, v - r), (x, y + r))
    triangles = [p for i in range(1, len(points) - 1) for p in (points[0], points[i], points[i + 1])]
    draw('TRIS', triangles, color)


class UV_OT_axismeld_uv_id_menu(bpy.types.Operator):
    bl_idname = 'uv.axismeld_uv_id_menu'
    bl_label = 'Filter by Material ID'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return can_edit(context)

    def invoke(self, context, event):
        # Native menus act on the release that follows their opening press.
        # Open on release so the item under the cursor cannot run immediately.
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        return bpy.ops.wm.call_menu('INVOKE_DEFAULT', name='IMAGE_MT_axismeld_uv_id_filter')

    def modal(self, context, event):
        if not can_edit(context):
            return {'CANCELLED'}
        if event.type in {'ESC', 'RIGHTMOUSE', 'WINDOW_DEACTIVATE'}:
            return {'CANCELLED'}
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            x, y, u, v = _bounds(context)
            if x <= event.mouse_region_x < u and y <= event.mouse_region_y < v:
                bpy.ops.wm.call_menu('INVOKE_DEFAULT', name='IMAGE_MT_axismeld_uv_id_filter')
                return {'FINISHED'}
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}


class AXISMELD_GT_uv_id_filter(Gizmo):
    bl_idname = 'AXISMELD_GT_uv_id_filter'
    bl_label = 'Filter by Material ID'

    def draw(self, context):
        x, y, u, v = _bounds(context)
        scale = context.preferences.system.ui_scale
        current = filter_id(context)
        color = (.13, .36, .59, 1.) if current else (.2, .2, .2, 1.)
        if self.is_highlight:
            color = (.25, .45, .64, 1.)
        _backdrop(x, y, u, v, 3 * scale, (.11, .11, .11, 1.))
        _backdrop(x + scale, y + scale, u - scale, v - scale, 2 * scale, color)
        mid = (v + y) / 2

        def points(coords):
            return tuple((x + a * scale, mid + b * scale) for a, b in coords)

        ink = (.94, .94, .94, 1.)
        draw('LINE_STRIP', points(((7, 5), (19, 5), (14, 0), (14, -5), (12, -4), (12, 0), (7, 5))), ink)
        draw('TRIS', points(((94, 2), (102, 2), (98, -2))), ink)
        label = f'ID {current}' if current else t(context, 'All IDs', '全部 ID')
        blf.size(0, round(12 * scale))
        blf.position(0, round(x + 26 * scale), round(mid - 4 * scale), 0)
        blf.color(0, .97, .97, .97, 1.)
        blf.draw(0, label)

    def test_select(self, context, location):
        x, y, u, v = _bounds(context)
        return 0 if x <= location[0] < u and y <= location[1] < v else -1


class AXISMELD_GGT_uv_id_filter(GizmoGroup):
    bl_idname = 'AXISMELD_GGT_uv_id_filter'
    bl_label = 'Filter by Material ID'
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'WINDOW'
    bl_options = {'PERSISTENT'}

    @classmethod
    def poll(cls, context):
        return (can_edit(context) and any(obj.material_slots for obj in context.objects_in_mode_unique_data)
                and visible(context))

    def setup(self, context):
        gz = self.gizmos.new('AXISMELD_GT_uv_id_filter')
        gz.target_set_operator('uv.axismeld_uv_id_menu')


classes = (UV_OT_axismeld_uv_id_menu, AXISMELD_GT_uv_id_filter, AXISMELD_GGT_uv_id_filter)
