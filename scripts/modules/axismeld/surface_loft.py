# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two matching open profiles, joined by one native linear surface span."""
from math import isfinite

import bpy
from mathutils import Vector


def _profile(obj):
    if obj.type != 'CURVE' or obj.mode != 'OBJECT' or obj.modifiers or obj.instance_type != 'NONE':
        return None
    curve = obj.data
    if (len(curve.splines) != 1 or curve.shape_keys or curve.animation_data or curve.bevel_object
            or curve.taper_object or curve.bevel_depth or curve.extrude or curve.offset):
        return None
    spline = curve.splines[0]
    if (spline.type != 'NURBS' or spline.hide or spline.use_cyclic_u or spline.use_bezier_u
            or spline.point_count_v != 1 or not 2 <= spline.order_u <= len(spline.points)):
        return None
    matrix = obj.matrix_world
    points = tuple((tuple(matrix @ Vector(p.co[:3])), p.weight) for p in spline.points)
    if not all(w > 0 and isfinite(w) and all(map(isfinite, xyz)) for xyz, w in points):
        return None
    return (spline.order_u, spline.use_endpoint_u), points


def _profiles(context):
    if (context.mode != 'OBJECT' or not context.scene.is_editable or not context.area or context.area.type != 'VIEW_3D'
            or context.space_data.local_view or not context.collection or not context.collection.is_editable):
        return None
    selected = context.selected_objects
    active = context.view_layer.objects.active
    if (len(selected) != 2 or active != context.active_object or active not in selected or
            not all(obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) for obj in selected)):
        return None
    other = next(obj for obj in selected if obj != active)
    a, b = _profile(active), _profile(other)
    if (not a or not b or active.data == other.data or a[0] != b[0]
            or [w for _, w in a[1]] != [w for _, w in b[1]]):
        return None
    # Separate parallel planes and one common monotone projection. Never
    # guess a seam or silently reverse a profile to make it fit.
    rows = (a[1], b[1])
    eps = 1e-6 * max(1.0, max(abs(x) for row in rows for xyz, _ in row for x in xyz))
    if not any(abs(rows[0][0][0][i] - rows[1][0][0][i]) > eps and
               all(all(p[i] == row[0][0][i] for p, _ in row) for row in rows) for i in range(3)):
        return None
    if not any(all((q[i] - p[i]) * sign > eps for row in rows for (p, _), (q, _) in zip(row, row[1:]))
               for i in range(3) for sign in (1, -1)):
        return None
    return (active, other), a[0], rows


COMMAND_POLLS = {'surface.loft_linear': lambda context: _profiles(context) is not None}


def _mode(obj, mode):
    if bpy.context.active_object != obj or bpy.context.view_layer.objects.active != obj:
        raise RuntimeError('Active surface changed')
    if bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode=mode) != {'FINISHED'} or obj.mode != mode:
        raise RuntimeError('Cannot change the new surface mode')


class CURVE_OT_axismeld_surface_loft_linear(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_loft_linear'
    bl_label = 'Linear Loft from Two Open NURBS Profiles'
    bl_options = {'INTERNAL', 'UNDO'}

    def execute(self, context):
        inputs = _profiles(context)
        layer = context.view_layer
        if not inputs or any(o.mode == 'EDIT' or (o.type == 'SURFACE' and o.select_get(view_layer=layer))
                             for o in layer.objects):
            self.report({'WARNING'}, 'Select two compatible open NURBS profiles on separate parallel planes')
            return {'CANCELLED'}
        return build_rows(self, context, inputs, 'Linear Loft')


def build_rows(self, context, inputs, title, *, v_order=None, preview_matrix=None, resolution=None):
    """Build on the new surface only. Existing two-profile callers keep native V defaults."""
    layer = context.view_layer
    sources, (order, endpoint), rows = inputs
    a = rows[0]
    data = result = None
    try:
        data = bpy.data.curves.new(title, 'SURFACE')
        data.dimensions = '3D'
        if preview_matrix is not None:
            data.resolution_u = data.resolution_v = 6
        elif resolution:
            data.resolution_u, data.resolution_v = resolution
        row = data.splines.new('NURBS')
        row.points.add(len(a) - 1)
        row.order_u, row.use_endpoint_u = order, endpoint
        for p, (co, weight) in zip(row.points, a):
            p.co[:3], p.weight, p.select = co, weight, True
        result = bpy.data.objects.new(data.name, data)
        if preview_matrix is not None:
            result.hide_render = True
            result.matrix_world = preview_matrix
        context.collection.objects.link(result)
        layer.update()
        if not result.visible_get(view_layer=layer, viewport=context.space_data):
            raise RuntimeError('The new surface is not visible in the active collection')
        for obj in sources:
            obj.select_set(False, view_layer=layer)
        result.select_set(True, view_layer=layer)
        layer.objects.active = result
        if layer.objects.active != result or not result.select_get(view_layer=layer):
            raise RuntimeError('Cannot activate the new surface')
        _mode(result, 'EDIT')
        for _ in range(len(rows) - 1):
            # Native surface extrusion leaves the new terminal control row selected.
            if (tuple(context.objects_in_mode) != (result,) or
                    bpy.ops.curve.extrude('EXEC_DEFAULT', False) != {'FINISHED'}):
                raise RuntimeError('Cannot extrude a single profile')
        _mode(result, 'OBJECT')
        patch, = data.splines
        if (patch.type != 'NURBS' or patch.point_count_u != len(a) or patch.point_count_v != len(rows)
                or patch.order_u != order or patch.order_v != 2 or patch.use_endpoint_u != endpoint
                or patch.use_cyclic_u or patch.use_cyclic_v):
            raise RuntimeError('Unexpected surface topology')
        if v_order is not None:
            patch.order_v = v_order
            patch.use_endpoint_v = True
            if patch.order_v != v_order or not patch.use_endpoint_v:
                raise RuntimeError('Cannot set the requested rail basis')
        if preview_matrix is not None:
            patch.resolution_u = patch.resolution_v = 6
            if not result.hide_render:
                raise RuntimeError('Could not exclude the surface copy from rendering')
        elif resolution:
            patch.resolution_u, patch.resolution_v = resolution
        controls = tuple(point for row in rows for point in row)
        for index, (co, weight) in enumerate(controls[len(a):], len(a)):
            p = patch.points[index]
            p.co[:3], p.weight = co, weight
        if tuple((tuple(p.co[:3]), p.weight) for p in patch.points) != controls:
            raise RuntimeError('Unexpected surface control points or weights')
    except Exception as error:
        try:
            if result is not None:
                if result.mode == 'EDIT':
                    _mode(result, 'OBJECT')
                bpy.data.objects.remove(result, do_unlink=True)
            if data is not None and not data.users:
                bpy.data.curves.remove(data)
            for obj in sources:
                obj.select_set(True, view_layer=layer)
            layer.objects.active = sources[0]
        except Exception as cleanup:
            self.report({'WARNING'}, f'{title} cleanup incomplete, undo required: {cleanup}')
            return {'FINISHED'}
        self.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


classes = (CURVE_OT_axismeld_surface_loft_linear,)
