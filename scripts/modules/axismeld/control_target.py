# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Enter control-point editing only on an explicit RMB release over the command."""

import bpy
from bpy.props import StringProperty

from . import context_view, mask_select
from .cleanup_selection import _text
from .commands import PRESET_NAME


_TYPES = {
    'CURVE': ('control.cv', 'curve', None),
    'SURFACE': ('control.cv', 'surf', 'axismeld_surface_cvs'),
    'LATTICE': ('control.lattice', 'lattice', 'axismeld_lattice_points'),
}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _main_view(context):
    from bl_ui.space_axismeld_layout import is_maya
    return (context.mode == 'OBJECT' and not context.edit_object and
            getattr(context.area, 'type', '') == 'VIEW_3D' and
            getattr(context.region, 'type', '') == 'WINDOW' and context.region_data is not None and
            is_maya(context) and not context.screen.show_fullscreen and
            not context.window_manager.is_interface_locked and not context.screen.is_animation_playing and
            getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME and
            context.scene.is_editable and not context.scene.library and not context.scene.override_library)


def _eligible(context, obj):
    if (not obj or obj.type not in _TYPES or obj.mode != 'OBJECT' or not obj.data or
            obj.data.is_editmode or obj.hide_select or obj.library or obj.override_library or
            not obj.is_editable or not obj.data.is_editable or obj.data.library or obj.data.override_library):
        return False
    view, layer = context.space_data, context.view_layer
    flag = _TYPES[obj.type][1]
    return (not (layer.objects.active == obj and obj.select_get(view_layer=layer)) and
            getattr(view, 'show_object_viewport_' + flag) and getattr(view, 'show_object_select_' + flag) and
            obj.visible_get(view_layer=layer, viewport=view) and not context_view.camera_hidden(context, obj))


def resolve(context, uid):
    """Only resolve the native hit. Neither names nor the current active object are fallbacks."""
    try:
        if (not isinstance(uid, str) or not 1 <= len(uid) <= 10 or not uid.isascii() or
                not uid.isdecimal() or uid.startswith('0') or int(uid) > 0xffffffff or not _main_view(context)):
            return None
        target = int(uid)
        for obj in context.selectable_objects:
            if obj.session_uid == target:
                return obj if _eligible(context, obj) else None
    except _ERRORS:
        pass
    return None


def available(context, obj):
    """Mirror the pre-selection part of mask_points without temporarily changing the active base."""
    invalid = False, 'Point to a visible editable curve, surface or lattice in the main Maya viewport'
    try:
        if not _main_view(context) or not _eligible(context, obj):
            return invalid
        view = context.space_data
        if not view.overlay.show_overlays:
            return False, 'Enable overlays to edit control points'
        if view.local_view is not None and view.axismeld_isolate_counts():
            return False, 'Leave component isolation before changing point masks'
        display = _TYPES[obj.type][2]
        if display and not hasattr(view, display):
            return False, 'Control point display is unavailable'
        if obj.type == 'LATTICE' and (obj.data.users != 1 or not obj.data.points):
            return False, 'Select one editable local single-user lattice in Object Mode'
        selectable = set(context.selectable_objects)
        if obj not in selectable:
            return invalid
        # BASE_SELECTED uses viewport visibility. Never touch selections outside that scope.
        if any(other not in selectable or other.hide_select or other.mode != 'OBJECT' or
               context_view.camera_hidden(context, other) for other in context.selected_objects):
            return False, 'Resolve protected selections before editing another object'
        return True, ''
    except _ERRORS:
        return invalid


def _restore(context, obj, active, selected, display, old_display, started):
    layer, view = context.view_layer, context.space_data
    if started and context.edit_object == obj and tuple(context.objects_in_mode) == (obj,):
        bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')
    if context.mode != 'OBJECT' or obj.mode != 'OBJECT':
        return False
    if display and getattr(view, display) != old_display:
        setattr(view, display, old_display)
    if obj not in selected and obj.select_get(view_layer=layer):
        obj.select_set(False, view_layer=layer)
    for item in selected:
        if not item.select_get(view_layer=layer):
            item.select_set(True, view_layer=layer)
    if layer.objects.active != active:
        layer.objects.active = active
    return (layer.objects.active == active and set(context.selected_objects) == set(selected) and
            (not display or getattr(view, display) == old_display))


class VIEW3D_OT_axismeld_control_target(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_control_target'
    bl_label = 'Edit Control Points Under Pointer'
    bl_options = {'INTERNAL', 'UNDO'}

    uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        obj = resolve(context, self.uid)
        if not obj or self.command != _TYPES[obj.type][0] or not available(context, obj)[0]:
            return {'CANCELLED'}
        layer, view = context.view_layer, context.space_data
        # Native edit-mode exit also considers hidden objects of this type.
        if any(item.type == obj.type and item.mode == 'EDIT' for item in layer.objects):
            return {'CANCELLED'}
        active, selected = layer.objects.active, tuple(context.selected_objects)
        display = _TYPES[obj.type][2]
        old_display = getattr(view, display) if display else None
        lattice = obj.type == 'LATTICE'
        check = mask_select.lattice_available if lattice else mask_select.points_available
        started = False
        try:
            for item in selected:
                if item != obj:
                    item.select_set(False, view_layer=layer)
            if obj not in selected:
                obj.select_set(True, view_layer=layer)
            layer.objects.active = obj
            if layer.objects.active == obj and check(context)[0]:
                started = True
                status = bpy.ops.view3d.axismeld_mask_points('EXEC_DEFAULT', False, show_lattice=lattice)
                if (status == {'FINISHED'} and context.mode == 'EDIT_' + obj.type and
                        context.edit_object == obj and tuple(context.objects_in_mode) == (obj,)):
                    if display and not getattr(view, display):
                        setattr(view, display, True)
                    if not display or getattr(view, display):
                        return {'FINISHED'}
        except _ERRORS:
            pass
        try:
            if _restore(context, obj, active, selected, display, old_display, started):
                return {'CANCELLED'}
        except _ERRORS:
            pass
        self.report({'WARNING'}, _text(context, 'Could not fully restore control editing. Undo this action.',
                                      '无法完整恢复控制点编辑前的状态，请撤销本次操作。'))
        return {'FINISHED'}


def run(context, uid, command):
    if command not in ('control.cv', 'control.lattice') or not isinstance(uid, str):
        return {'CANCELLED'}
    return bpy.ops.view3d.axismeld_control_target('EXEC_DEFAULT', True, uid=uid, command=command)


classes = (VIEW3D_OT_axismeld_control_target,)
