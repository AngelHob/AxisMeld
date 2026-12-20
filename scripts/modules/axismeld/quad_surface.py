# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Event-local surface queries for Quad Draw. Retain only identity between events."""

from math import isfinite

import bpy
from mathutils import Vector

from . import context_view


_ERRORS = (ArithmeticError, AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _finite(v):
    return all(map(isfinite, v))


def _matrix_key(matrix):
    if not all(_finite(row) for row in matrix):
        raise ValueError('Invalid Quad Draw transform')
    return tuple(map(tuple, matrix))


def _live(context, obj, *, validate):
    view, layer = context.space_data, context.view_layer
    read = getattr(view, 'axismeld_quad_reference', None)
    if read is not None:
        if not view.axismeld_quad_reference_active():
            return None, None
        graph = context.evaluated_depsgraph_get()
        live = read(validate=validate)
    else:
        if not bpy.ops.view3d.axismeld_live_clear.poll():
            return None, None
        graph = context.evaluated_depsgraph_get()
        live = view.axismeld_live_reference()
        if live and view.axismeld_live_object() != live:
            live = None
    if (not live or live == obj or live.type != 'MESH' or not live.data or live.data == obj.data or
            live.mode != 'OBJECT' or live.select_get(view_layer=layer) or live.hide_surface_pick or
            live.display_type == 'BOUNDS' or context_view.camera_hidden(context, live) or
            not live.visible_get(view_layer=layer, viewport=view)):
        raise ValueError('Restore or clear the live mesh before drawing')
    return live, graph


class QuadSurface:
    """Create once per event. All coordinates except the explicit visibility arguments are edit-local."""

    def __init__(self, context, obj, *, validate=True):
        region, rv, view = context.region, context.region_data, context.space_data
        if (not region or region.type != 'WINDOW' or not rv or not view or view.type != 'VIEW_3D' or
                region.width < 2 or region.height < 2 or rv.use_clip_planes or view.local_view or
                context.mode != 'EDIT_MESH' or not obj or obj != context.edit_object or
                obj != context.view_layer.objects.active or obj.type != 'MESH' or
                len(context.objects_in_mode) != 1):
            raise ValueError('Quad Draw requires a single edit mesh in an unclipped 3D view')

        live, graph = _live(context, obj, validate=validate)
        self.has_live = live is not None
        self._target = None
        live_key = None
        if self.has_live:
            target = live.evaluated_get(graph)
            if (not target or not target.is_evaluated or target.original != live or
                    not target.data or not target.data.polygons or
                    (getattr(view, 'axismeld_mesh_bounds', False) and view.axismeld_bounds_candidate(target))):
                raise ValueError('The live mesh has no available surface')
            self._target = target
            self._world = target.matrix_world.copy()
            self._local = self._world.inverted()
            _matrix_key(self._local)
            live_key = (live.session_uid, live.data.session_uid, target.data.as_pointer(),
                        _matrix_key(self._world),
                        len(target.data.vertices), len(target.data.edges), len(target.data.polygons))

        self.mw = obj.matrix_world.copy()
        self._edit = self.mw.inverted()
        _matrix_key(self._edit)
        self._width, self._height = region.width, region.height
        self._projection = rv.perspective_matrix.copy()
        self._inverse = self._projection.inverted()
        _matrix_key(self._inverse)
        self._region = region.as_pointer(), rv.as_pointer()
        self.identity = (context.window.as_pointer(), context.workspace.session_uid,
                         context.scene.session_uid, context.view_layer.as_pointer(),
                         context.area.as_pointer(), view.as_pointer(), self._region,
                         self._width, self._height, rv.view_perspective, rv.is_perspective,
                         _matrix_key(self._projection), obj.session_uid, obj.data.session_uid,
                         _matrix_key(self.mw), live_key)

        # World XY through zero except for a side-on orthographic grid.
        toward_eye = rv.view_matrix[2].xyz
        axis = 2
        if not rv.is_perspective and abs(toward_eye.z) < 1e-5:
            axis = 0 if abs(toward_eye.x) >= abs(toward_eye.y) else 1
        self._axis = axis
        self._up = Vector((0.0, 0.0, 0.0))
        self._up[axis] = -1.0 if toward_eye[axis] < 0 else 1.0
        self._normal = self.mw.to_3x3().transposed()
        if self.has_live:
            self._normal = self._normal @ self._local.to_3x3().transposed()
            self._to_target = self._local @ self.mw
            self._to_edit = self._edit @ self._world

    def _inside(self, point):
        clip = self._projection @ point.to_4d()
        return _finite(clip) and clip.w > 0 and max(map(abs, clip.xyz)) <= clip.w

    def _ray(self, mouse):
        x, y = mouse
        if not (0 <= x < self._width and 0 <= y < self._height):
            raise ValueError('Outside the drawing region')
        x, y = 2 * x / self._width - 1, 2 * y / self._height - 1
        near = self._inverse @ Vector((x, y, -1.0, 1.0))
        mid = self._inverse @ Vector((x, y, 0.0, 1.0))
        if not (near.w > 0 and mid.w > 0):
            raise ValueError('Invalid view projection')
        start = near.xyz / near.w
        direction = mid.xyz / mid.w - start
        if not _finite(start) or not _finite(direction) or not direction.length_squared:
            raise ValueError('Invalid view ray')
        return start, direction.normalized()

    def _cast(self, start, direction):
        local_direction = self._local.to_3x3() @ direction
        if not _finite(local_direction) or not local_direction.length_squared:
            raise ValueError('Invalid surface transform')
        found, pos, _, _ = self._target.ray_cast(self._local @ start, local_direction.normalized())
        return self._world @ pos if found else None

    def hit(self, mouse):
        try:
            start, direction = self._ray(mouse)
            if self.has_live:
                world = self._cast(start, direction)
            else:
                axis = self._axis
                if abs(direction[axis]) < 1e-6:
                    return None
                distance = -start[axis] / direction[axis]
                if distance < 0:
                    return None
                world = start + direction * distance
                world[axis] = 0.0
            if world is not None and self._inside(world):
                point = self._edit @ world
                if _finite(point):
                    return point
        except _ERRORS:
            pass
        return None

    def is_visible(self, region, rv3d, world_co, co2d):
        try:
            if self._region != (region.as_pointer(), rv3d.as_pointer()) or not self._inside(world_co):
                return False
            if not self.has_live:
                return True
            start, direction = self._ray(co2d)
            first = self._cast(start, direction)
            if first is None:
                return True
            # Compare the difference directly, not two long orthographic ray lengths.
            tolerance = max(1e-6, max(map(abs, world_co)) * 1e-6)
            return (world_co - first).dot(direction) <= tolerance
        except _ERRORS:
            return False

    def _nearest(self, co):
        point = self._to_target @ co
        if not _finite(point):
            raise ValueError('Invalid surface position')
        found, pos, normal, _ = self._target.closest_point_on_mesh(point)
        if not found or not _finite(pos):
            raise ValueError('No point on the live surface')
        return pos, normal

    def normal_local(self, co, fallback):
        try:
            normal = self._normal @ (self._nearest(co)[1] if self.has_live else self._up)
            if _finite(normal) and normal.length_squared:
                return normal.normalized()
        except _ERRORS:
            pass
        return fallback

    def project_local(self, co):
        try:
            if self.has_live:
                point = self._to_edit @ self._nearest(co)[0]
            else:
                world = self.mw @ co
                world[self._axis] = 0.0
                point = self._edit @ world
            if _finite(point):
                return point
        except _ERRORS:
            pass
        return None
