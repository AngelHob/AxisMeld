# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Select real edit vertices on existing subdivision cages."""

import bmesh
import bpy

from . import context_view, mask_select, polygon_display, smooth_display
from .commands import PRESET_NAME


_VIEW = 'Use an idle Maya mesh view with overlays, outside isolation and clipping'
_TARGET = 'Select one editable local single-user mesh or edit only eligible meshes together'
_PREVIEW = 'Each mesh needs visible faces and one active Subdivision Surface with Edit Mode and On Cage enabled'
_HINT = 'Pick original cage vertices on the subdivision preview. Generated vertices are not selectable.'


def _problem(context, obj):
    view = context.space_data
    if (obj.type != 'MESH' or obj.is_evaluated or obj.library or obj.override_library or
            not obj.is_editable or obj.hide_select or obj.display_type == 'BOUNDS' or
            not obj.select_get(view_layer=context.view_layer) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            context_view.camera_hidden(context, obj)):
        return _TARGET
    mesh = obj.data
    editing = context.mode == 'EDIT_MESH'
    if (mesh.library or mesh.override_library or not mesh.is_editable or mesh.users != 1 or
            mesh.is_editmode != editing):
        return _TARGET
    if mesh.shape_keys:
        return 'Subdivision cage picking requires meshes without shape keys'

    # Read the actual cage flags, not session ownership. No modifier will be changed.
    if len(obj.modifiers) != 1:
        return _PREVIEW
    mod = obj.modifiers[0]
    if (mod.type != 'SUBSURF' or not mod.show_viewport or not mod.show_in_editmode or
            not mod.show_on_cage or mod.levels < 1):
        return _PREVIEW
    faces = bmesh.from_edit_mesh(mesh).faces if editing else mesh.polygons
    if not any(not face.hide for face in faces):
        return _PREVIEW
    return ''


def available(context):
    view = getattr(context, 'space_data', None)
    region = getattr(context, 'region_data', None)
    if (context.mode not in {'OBJECT', 'EDIT_MESH'} or getattr(view, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW' or not region or region.use_clip_planes or
            not polygon_display.in_maya(context) or not polygon_display.can_draw(context) or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME or
            not view.show_object_select_mesh or view.shading.type == 'RENDERED' or
            getattr(view, 'axismeld_isolate_session', False) or smooth_display._busy(context)):
        return False, _VIEW
    render = context.scene.render
    if render.use_simplify and render.simplify_subdivision == 0:
        return False, 'Scene Simplify disables viewport subdivision'

    obj = context.active_object
    if not obj or obj.type != 'MESH' or not context.scene.is_editable:
        return False, _TARGET
    if context.mode == 'OBJECT':
        if not mask_select.points_available(context)[0] or obj not in context.selectable_objects:
            return False, _TARGET
        members = (obj,)
    else:
        members = tuple(context.objects_in_mode)
        if (context.edit_object != obj or obj not in members or not bpy.ops.mesh.select_mode.poll() or
                set(members) != set(context.selected_objects)):
            return False, _TARGET
        if len(members) == 1 and not mask_select.points_available(context)[0]:
            return False, _TARGET

    for member in members:
        problem = _problem(context, member)
        if problem:
            return False, problem
    return True, _HINT


def run(context):
    if not available(context)[0]:
        return {'CANCELLED'}
    if context.mode == 'EDIT_MESH':
        if tuple(context.tool_settings.mesh_select_mode) == (True, False, False):
            return {'FINISHED'}
        if len(context.objects_in_mode) > 1:
            # One undoable domain change for every edit mesh, never one call per object.
            return bpy.ops.mesh.select_mode('EXEC_DEFAULT', True, type='VERT',
                                            use_extend=False, use_expand=False)
    return bpy.ops.view3d.axismeld_mask_points('EXEC_DEFAULT', True, show_lattice=False)
