# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Move the selected objects or edit cage by a single view-space pixel."""

from math import fsum, isfinite

import bmesh
import bpy
from bpy.props import EnumProperty
from mathutils import Vector

from .pixel_move_entries import DIRECTIONS, SPECS


def _targets(context):
    from bl_ui.space_axismeld_layout import is_maya_panel

    region, view = context.region, context.space_data
    if (context.mode not in {'OBJECT', 'EDIT_MESH'} or getattr(view, 'type', '') != 'VIEW_3D' or
            not region or region.type != 'WINDOW' or not context.region_data or
            region.width < 2 or region.height < 2 or not is_maya_panel(context) or
            context.window.modal_operators or context.window_manager.is_interface_locked or
            context.screen.is_animation_playing or not context.scene.is_editable or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps or
            not bpy.ops.transform.translate.poll()):
        return ()
    settings = context.tool_settings
    if settings.use_keyframe_insert_auto:
        return ()
    if context.mode == 'OBJECT':
        if settings.use_transform_data_origin or settings.use_transform_skip_children:
            return ()
        objects = tuple(context.selected_objects)
        if not any(not all(obj.lock_location) for obj in objects):
            return ()
        if context.region_data.view_perspective == 'CAMERA':
            camera = view.camera
            while camera:
                if camera in objects:
                    return ()
                camera = camera.parent
    else:
        if settings.use_mesh_automerge or getattr(view, 'axismeld_isolate_session', 0):
            return ()
        objects = tuple(o for o in context.objects_in_mode_unique_data if o.data.total_vert_sel)
        if any(not o.data.is_editable or o.data.users != 1 or
               (o.active_shape_key and o.active_shape_key.lock_shape) for o in objects):
            return ()
    if any(not o.is_editable or o.hide_select or
           not o.visible_get(view_layer=context.view_layer, viewport=view) for o in objects):
        return ()
    return objects


def _allowed(context):
    return bool(_targets(context))


def _depth(context, objects):
    rv = context.region_data
    perspective = rv.is_perspective
    if context.mode == 'OBJECT':
        if not perspective:
            return 1.0
        depths = [(rv.perspective_matrix @ obj.matrix_world)[3][3] for obj in objects]
        if min(depths) <= 0:
            raise ValueError
        return fsum(depths) / len(depths)

    # Evaluate the homogeneous W row in each mesh's local space. Don't retain
    # wrapped BMesh elements across the native transform.
    count = 0
    depth = 0.0
    for obj in objects:
        if not abs(obj.matrix_world.to_3x3().determinant()) > 1e-12:
            raise ValueError
        bm = bmesh.from_edit_mesh(obj.data)
        if not perspective:
            read = getattr(bm, '_axm_selection_v1', None)
            stats = read() if read else None
            visible = stats[0] if stats is not None else sum(v.select and not v.hide for v in bm.verts)
            if visible != obj.data.total_vert_sel:
                raise ValueError
            continue
        a, b, c, d = (rv.perspective_matrix @ obj.matrix_world)[3]
        for vertex in bm.verts:
            if not vertex.select:
                continue
            x, y, z = vertex.co
            w = a * x + b * y + c * z + d
            if vertex.hide or w <= 0:
                raise ValueError
            depth += w
            count += 1
    return depth / count if perspective else 1.0


def _delta(context, objects, direction):
    # Same two-stage inverse as ED_view3d_win_to_delta(..., precise=true).
    # Avoid subtracting two world positions at large scene offsets.
    region, rv = context.region, context.region_data
    dx, dy = DIRECTIONS[direction]
    factor = 2.0 * _depth(context, objects)
    screen = Vector((dx * factor / region.width, dy * factor / region.height, 0.0))
    camera = rv.window_matrix.inverted().to_3x3() @ screen
    world = rv.view_matrix.inverted().to_3x3() @ camera
    if not all(map(isfinite, world)) or not world.length_squared:
        raise ValueError
    return world


class TRANSFORM_OT_axismeld_pixel_move(bpy.types.Operator):
    bl_idname = 'transform.axismeld_pixel_move'
    bl_label = 'Move One Pixel'
    bl_options = {'INTERNAL', 'UNDO'}

    direction: EnumProperty(items=tuple((key, key.title(), '') for key in DIRECTIONS),
                            options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _allowed(context)

    def execute(self, context):
        objects = _targets(context)
        if not objects or not self.properties.is_property_set('direction'):
            return {'CANCELLED'}
        try:
            value = _delta(context, objects, self.direction)
        except (ValueError, ArithmeticError, ReferenceError):
            return {'CANCELLED'}
        return bpy.ops.transform.translate(
            'EXEC_DEFAULT', False, value=value, orient_type='GLOBAL', mirror=False,
            use_proportional_edit=False, snap=False, use_snap_project=False, snap_align=False)


COMMAND_POLLS = {spec.id: _allowed for spec in SPECS}
classes = (TRANSFORM_OT_axismeld_pixel_move,)
