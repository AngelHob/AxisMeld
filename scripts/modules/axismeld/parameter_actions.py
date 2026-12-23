# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Consume refreshed parameter selections. The caller owns context and undo."""

from math import isfinite

import bpy
from mathutils import Vector


def _point(record, surface):
    mode, u, v, xyz = record
    if (mode not in (('SURFACE',) if surface else ('CURVE', 'KNOT')) or
            not (0 <= u <= 1 and 0 <= v <= 1) or (not surface and v != 0)):
        return None
    point = tuple(Vector(xyz))
    return point if len(point) == 3 and all(map(isfinite, point)) else None


def _plan(context, obj, records, action):
    view = context.space_data
    layer = context.view_layer
    editing = context.mode != 'OBJECT'
    if editing and (action != 'CURSOR' or context.mode not in {'EDIT_CURVE', 'EDIT_SURFACE'} or
                    context.edit_object != obj or tuple(context.objects_in_mode) != (obj,)):
        return None
    if (not records or not obj or obj.mode != ('EDIT' if editing else 'OBJECT') or
            obj.type not in {'CURVE', 'SURFACE'} or obj != context.active_object or
            obj != layer.objects.active or tuple(context.selected_objects) != (obj,) or
            getattr(view, 'type', '') != 'VIEW_3D' or not context.scene.is_editable or
            not obj.visible_get(view_layer=layer, viewport=view) or
            len(obj.data.splines) != 1 or obj.data.splines[0].type != 'NURBS'):
        return None
    surface = obj.type == 'SURFACE'
    if action == 'CURSOR':
        if view.lock_cursor or not view.overlay.show_overlays or not view.overlay.show_cursor:
            return None
        return _point(records[-1], surface)

    collection = context.collection
    if (view.local_view or view.use_local_collections or not collection or not collection.is_editable or
            collection.library or collection.override_library or collection.hide_select or
            collection.hide_viewport or collection != layer.active_layer_collection.collection or
            not layer.active_layer_collection.visible_get()):
        return None
    if action == 'DUPLICATE':
        from .surface_copy import CURVE_OT_axismeld_duplicate_surface_curves
        mode, u, v, _ = records[-1]
        if (not surface or mode not in {'ISO_U', 'ISO_V'} or not (0 <= u <= 1 and 0 <= v <= 1) or
                not CURVE_OT_axismeld_duplicate_surface_curves.poll(context)):
            return None
        return mode == 'ISO_V', v if mode == 'ISO_V' else u

    if (action not in {'LOCATORS', 'MEASURE'} or not view.show_object_viewport_empty or
            not view.show_object_select_empty or not view.overlay.show_overlays or
            not view.overlay.show_extras):
        return None
    if action == 'MEASURE' and (len(records) != 2 or not view.overlay.show_text):
        return None
    unique = {}
    for row in records:
        point = _point(row, surface)
        if point is None:
            return None
        unique[point] = None
        if len(unique) > 256:
            return None
    if action == 'MEASURE':
        if len(unique) != 2:
            return None
        start, end = unique
        delta = Vector(end) - Vector(start)
        if not 0.0001 <= delta.length <= 1000.0:
            return None
        return start, delta
    return tuple(unique) or None


def _safe_plan(context, obj, records, action):
    try:
        return _plan(context, obj, records, action)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError):
        return None


def available(context, obj, records, action):
    return _safe_plan(context, obj, records, action) is not None


def distance_text(scene, distance):
    units = scene.unit_settings
    if units.system == 'NONE':
        text = f'{distance:.6g} BU'
    else:
        text = bpy.utils.units.to_string(units.system, 'LENGTH', distance * units.scale_length,
                                         precision=6, split_unit=units.use_separate)
    return text


def _distance_label(scene, distance):
    return f'{distance_text(scene, distance)} · Static Distance'


def _empties(context, action, plan):
    created = []
    try:
        measure = action == 'MEASURE'
        if measure:
            start, delta = plan
            name = _distance_label(context.scene, delta.length)
            points = (start,)
        else:
            name = 'Parameter Point'
            points = plan
        for point in points:
            empty = bpy.data.objects.new(name, None)
            created.append(empty)
            empty.hide_render = True
            empty.location = point
            if measure:
                empty.empty_display_type = 'SINGLE_ARROW'
                empty.empty_display_size = delta.length
                empty.rotation_mode = 'QUATERNION'
                empty.rotation_quaternion = delta.to_track_quat('Z', 'Y')
                empty.show_name = True
            else:
                empty.empty_display_type = 'PLAIN_AXES'
                empty.empty_display_size = 0.1
            context.collection.objects.link(empty)
        layer = context.view_layer
        layer.update()
        if not all(item.visible_get(view_layer=layer, viewport=context.space_data) for item in created):
            raise RuntimeError('Parameter output is not visible in this collection')
        if not measure:
            from .position_markers import register_points
            register_points(context, created)
    except Exception:
        incomplete = False
        for item in reversed(created):
            try:
                bpy.data.objects.remove(item, do_unlink=True)
            except (RuntimeError, ReferenceError):
                incomplete = True
        # Keep the outer undo step if an ID could not be removed.
        return {'FINISHED'} if incomplete else {'CANCELLED'}
    return {'FINISHED'}


def execute(context, obj, records, action):
    plan = _safe_plan(context, obj, records, action)
    if plan is None:
        return {'CANCELLED'}
    if action == 'DUPLICATE':
        fixed_v, parameter = plan
        try:
            return bpy.ops.curve.axismeld_duplicate_isoparm(
                'EXEC_DEFAULT', False, boundaries=False, fixed_v=fixed_v, parameter=parameter)
        except RuntimeError:
            return {'CANCELLED'}
    if action == 'CURSOR':
        cursor = context.scene.cursor
        original = cursor.location.copy()
        try:
            cursor.location = plan
        except (AttributeError, TypeError, RuntimeError, ValueError):
            if cursor.location != original:
                try:
                    cursor.location = original
                except (AttributeError, TypeError, RuntimeError, ValueError):
                    return {'FINISHED'}
            return {'CANCELLED'}
        return {'FINISHED'}
    return _empties(context, action, plan)
