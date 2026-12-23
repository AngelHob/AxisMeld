# SPDX-License-Identifier: GPL-2.0-or-later
"""Exact four-sided boundaries with compatible profiles and two straight rails."""
from collections import Counter
from math import isfinite

import bpy
from mathutils import Vector

from . import surface_loft


def _edge(obj):
    if (obj.type != 'CURVE' or obj.mode != 'OBJECT' or obj.instance_type != 'NONE' or
            obj.modifiers or obj.constraints or obj.animation_data or obj.parent or obj.hide_select):
        return None
    data = obj.data
    if (len(data.splines) != 1 or data.animation_data or data.shape_keys or data.bevel_object or
            data.bevel_depth or data.extrude or data.offset or data.taper_object or
            data.bevel_factor_start != 0 or data.bevel_factor_end != 1):
        return None
    row = data.splines[0]
    if (row.type not in {'POLY', 'NURBS'} or row.hide or row.use_cyclic_u or
            not 2 <= len(row.points) <= 256 or any(p.hide for p in row.points)):
        return None
    if row.type == 'NURBS':
        if not row.use_endpoint_u:
            return None
        profile = surface_loft._profile(obj)
        if not profile:
            return None
        (order, _endpoint), points = profile
    else:
        # Degree-one clamped NURBS preserve every straight segment without resampling.
        order = 2
        points = tuple((tuple(obj.matrix_world @ Vector(point.co[:3])), 1.0) for point in row.points)
    if (points[0][0] == points[-1][0] or
            any(not all(map(isfinite, xyz)) or not 1e-6 <= weight <= 1e6 for xyz, weight in points)):
        return None
    return order, points


def _regular(first, second):
    """Sufficient condition for a consistently oriented, non-folded control net."""
    a, b = (tuple(Vector(xyz) for xyz, _ in row) for row in (first, second))
    x = (a[-1] - a[0]) + (b[-1] - b[0])
    up = (b[0] - a[0]) + (b[-1] - a[-1])
    normal = x.cross(up)
    if not all(isfinite(v.length) and v.length > 0 for v in (x, up, normal)):
        return False
    x.normalize()
    y = normal.normalized().cross(x)
    slopes = []
    for row in (a, b):
        for p, q in zip(row, row[1:]):
            delta = q - p
            run = delta.dot(x)
            if not run > 1e-5 * delta.length:
                return False
            slopes.append(delta.dot(y) / run)
    # For any column, the cross product sign is affine in the projected row slope.
    limits = min(slopes), max(slopes)
    for p, q in zip(a, b):
        delta = q - p
        if not all(delta.dot(y) - s * delta.dot(x) > 1e-5 * delta.length * (1 + abs(s))
                   for s in limits):
            return False
    return True


def _boundary(context):
    view = context.space_data
    if (context.mode != 'OBJECT' or not view or view.type != 'VIEW_3D' or view.local_view or
            not view.show_object_viewport_surf or not view.show_object_select_surf or
            not context.scene.is_editable or not context.collection or not context.collection.is_editable):
        return None
    layer = context.view_layer
    active = layer.objects.active
    selected = tuple(context.selected_objects)
    if (len(selected) != 4 or active != context.active_object or active not in selected or
            not all(obj.visible_get(view_layer=layer, viewport=view) for obj in selected)):
        return None
    sources = (active, *(obj for obj in selected if obj != active))
    edges = tuple(_edge(obj) for obj in sources)
    if not all(edges):
        return None
    counts = Counter(row[i][0] for _, row in edges for i in (0, -1))
    if len(counts) != 4 or any(n != 2 for n in counts.values()):
        return None

    order, first = edges[0]
    start, end = first[0][0], first[-1][0]
    rails = {}
    opposite = None
    for degree_order, row in edges[1:]:
        p, q = row[0][0], row[-1][0]
        if p not in (start, end) and q not in (start, end):
            if opposite or degree_order != order or len(row) != len(first):
                return None
            opposite = row
        else:
            if len(row) != 2 or row[0][1] != row[1][1]:
                return None
            if q in (start, end):
                p, q = q, p
            if q in (start, end):
                return None
            rails[p] = q
    if not opposite or set(rails) != {start, end}:
        return None
    if opposite[0][0] != rails[start]:
        opposite = opposite[::-1]
    if (opposite[0][0] != rails[start] or opposite[-1][0] != rails[end] or
            any(p[1] != q[1] for p, q in zip(first, opposite)) or not _regular(first, opposite)):
        return None
    return sources, (order, True), (first, opposite)


COMMAND_POLLS = {'surface.boundary_linear': lambda context: _boundary(context) is not None}


class CURVE_OT_axismeld_surface_boundary_linear(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_boundary_linear'
    bl_label = 'Four-Curve Boundary with Straight Sides'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.space_data, 'type', '') == 'VIEW_3D'

    def execute(self, context):
        inputs = _boundary(context)
        if not inputs or any(obj.mode == 'EDIT' or
                             (obj.type == 'SURFACE' and obj.select_get(view_layer=context.view_layer))
                             for obj in context.view_layer.objects):
            self.report({'WARNING'}, 'Use matching open profiles joined exactly by two straight sides')
            return {'CANCELLED'}
        return surface_loft.build_rows(self, context, inputs, 'Four-Curve Boundary')


classes = (CURVE_OT_axismeld_surface_boundary_linear,)
