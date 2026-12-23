# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Start shared-pivot placement once the originating marking menu releases its input."""

import bpy

from .commands import PRESET_NAME

_OBJECT = 'Select one independent static mesh with Auto Keying off and global undo on'
_EDIT = 'Select vertices, edges or faces on a single editable mesh'
_VIEW = 'Use a Maya 3D View in Object or Mesh Edit Mode and stop playback'
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def label(context):
    if context.mode == 'OBJECT':
        return 'Edit Object Origin'
    if context.mode == 'EDIT_MESH':
        return 'Edit Component Pivot'
    return 'Edit Shared Pivot'


def _target(context, target='SHARED'):
    from bl_ui.space_axismeld_layout import is_maya_panel

    mode = context.mode
    region, view = context.region, context.space_data
    wm = context.window_manager
    if (mode not in {'OBJECT', 'EDIT_MESH'} or getattr(view, 'type', '') != 'VIEW_3D' or
            getattr(region, 'type', '') != 'WINDOW' or context.area.spaces.active != view or
            context.screen.is_animation_playing or wm.is_interface_locked or not is_maya_panel(context) or
            getattr(wm.keyconfigs.active, 'name', '') != PRESET_NAME):
        return None, _VIEW
    if target != 'SHARED':
        if mode != 'EDIT_MESH' or target not in {'ROTATE', 'SCALE'}:
            return None, _EDIT
        prop = bpy.ops.view3d.axismeld_component_pivot.get_rna_type().properties.get('pivot_target')
        if not prop or target not in prop.enum_items:
            return None, 'Separate rotation and scale pivots require an updated application'
    obj = context.active_object
    if not obj or obj.type != 'MESH' or obj != context.view_layer.objects.active:
        return None, _OBJECT if mode == 'OBJECT' else _EDIT
    mesh = obj.data
    stamp = (mode, context.scene.session_uid, context.view_layer.as_pointer(), view.as_pointer(),
             region.as_pointer(), obj.session_uid, mesh.session_uid)
    if mode == 'OBJECT':
        if (not bpy.ops.view3d.axismeld_pivot.poll() or
                not getattr(view, 'axismeld_can_edit_origin', lambda: False)()):
            return None, _OBJECT
        return stamp, 'Each drag moves the object origin and keeps world geometry. Enter exits'
    if (context.edit_object != obj or tuple(context.objects_in_mode) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            not bpy.ops.view3d.axismeld_component_pivot.poll()):
        return None, _EDIT
    enabled = tuple(context.tool_settings.mesh_select_mode)
    counts = (mesh.total_vert_sel, mesh.total_edge_sel, mesh.total_face_sel)
    if not any(count for flag, count in zip(enabled, counts) if flag):
        return None, _EDIT
    reason = {
        'ROTATE': 'Set only the rotation pivot for this selection. Right-click opens the pivot menu',
        'SCALE': 'Set only the scale pivot for this selection. Right-click opens the pivot menu',
        'SHARED': 'Set a shared rotation and scale pivot in this view. Enter exits',
    }[target]
    return (*stamp, enabled, counts, target), reason


def available(context, target='SHARED'):
    try:
        owner, reason = _target(context, target)
        return owner is not None, reason
    except _ERRORS:
        return False, _VIEW


def run(context, target='SHARED'):
    from bl_ui import space_axismeld_dock as dock

    try:
        original, _ = _target(context, target)
        if not original:
            return {'CANCELLED'}
    except _ERRORS:
        return {'CANCELLED'}

    def released(ctx, _token):
        try:
            if ctx.window.modal_operators or _target(ctx, target)[0] != original:
                return {'CANCELLED'}
            operation = (bpy.ops.view3d.axismeld_pivot if original[0] == 'OBJECT' else
                         bpy.ops.view3d.axismeld_component_pivot)
            kwargs = {} if target == 'SHARED' else {'pivot_target': target}
            return operation('INVOKE_DEFAULT', False, from_menu=True, toggle=True, **kwargs)
        except _ERRORS:
            return {'CANCELLED'}

    return dock._after_hotbox_release(context, released, defer=True)
