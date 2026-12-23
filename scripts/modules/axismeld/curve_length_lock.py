# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Persistent opt-in for the native edit-curve hull length constraint."""

from math import dist, isfinite

import bpy
from bpy.props import EnumProperty

from .commands import PRESET_NAME
from .translations import iface


_FLAG = '_axismeld_lock_hull_length'
_MISSING = object()
_SOURCE = 'Select one visible, local, single-user curve in a Maya viewport'
_STATIC = 'Use a static curve without modifiers, animation or shape keys'
_POINTS = 'Use one open NURBS with 2 to 4096 visible, finite control points and nonzero hull length'
_CONFLICT = 'A non-boolean property already uses the control polygon lock name'


def _source(context):
    from bl_ui.space_axismeld_layout import is_maya
    if (context.mode not in {'OBJECT', 'EDIT_CURVE'} or not context.window or
            getattr(context.area, 'type', None) != 'VIEW_3D' or
            getattr(context.region, 'type', None) != 'WINDOW' or
            context.area.spaces.active != context.space_data or not is_maya(context) or
            context.screen.show_fullscreen or context.screen.is_animation_playing or
            context.window_manager.is_interface_locked or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME):
        return None
    obj = context.active_object
    if (not obj or obj.type != 'CURVE' or obj != context.view_layer.objects.active or
            obj.hide_select or not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            tuple(context.selected_objects) != (obj,) or obj.data.users != 1 or
            any(not item.is_editable or item.library or item.override_library
                for item in (context.scene, obj, obj.data))):
        return None
    if context.mode == 'EDIT_CURVE' and (context.edit_object != obj or tuple(context.objects_in_mode) != (obj,)):
        return None
    return obj


def _supported(data):
    # Curve.splines uses the edit NURB list in Edit Mode. Never flush it to the original.
    if len(data.splines) != 1:
        return False
    spline = data.splines[0]
    if (spline.type != 'NURBS' or spline.use_cyclic_u or spline.hide or spline.point_count_v != 1 or
            not 2 <= spline.order_u <= len(spline.points) <= 4096):
        return False
    previous = None
    length = 0.0
    for point in spline.points:
        xyz = point.co[:3]
        if point.hide or not isfinite(point.weight) or not all(map(isfinite, xyz)):
            return False
        if previous is not None:
            length += dist(previous, xyz)
        previous = xyz
    return isfinite(length) and length > 1e-8


def _target(context, action):
    obj = _source(context)
    if not obj:
        return None, _SOURCE
    data = obj.data
    value = data.get(_FLAG, _MISSING)
    if value is not _MISSING and type(value) is not bool:
        return None, _CONFLICT
    if action == 'UNLOCK':
        if value is not True:
            return None, 'This curve has no active control polygon length lock'
        return data, ''
    if action != 'LOCK':
        return None, _SOURCE
    if value is True:
        return None, 'Control polygon length is already locked'
    if obj.modifiers or obj.animation_data or data.animation_data or data.shape_keys:
        return None, _STATIC
    if not _supported(data):
        return None, _POINTS
    return data, ''


def available(context, action):
    data, reason = _target(context, action)
    return data is not None, reason


class CURVE_OT_axismeld_curve_length_lock(bpy.types.Operator):
    bl_idname = 'curve.axismeld_curve_length_lock'
    bl_label = 'Control Polygon Length Lock'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('LOCK', 'Lock', ''), ('UNLOCK', 'Unlock', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        if not self.properties.is_property_set('action'):
            return {'CANCELLED'}
        data, reason = _target(context, self.action)
        if data is None:
            self.report({'WARNING'}, iface(reason))
            return {'CANCELLED'}
        try:
            if self.action == 'LOCK':
                data[_FLAG] = True
            else:
                del data[_FLAG]
        except (KeyError, ReferenceError, RuntimeError, TypeError, ValueError):
            self.report({'WARNING'}, iface('Unable to change the control polygon length lock'))
            return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


classes = (CURVE_OT_axismeld_curve_length_lock,)
