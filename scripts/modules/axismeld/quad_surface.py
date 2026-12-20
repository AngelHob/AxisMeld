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

    def __init__(self, context, obj, *, validate=True, surface_offset=0.0, snap_to_backfaces=True):
        if not isfinite(surface_offset) or surface_offset < 0:
            raise ValueError('Invalid Quad Draw surface offset')
        self._offset = surface_offset
        self._backfaces = snap_to_backfaces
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
                         _matrix_key(self.mw), live_key, self._offset, self._backfaces)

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
            self._world_normal = self._local.to_3x3().transposed()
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
        found, pos, normal, index = self._target.ray_cast(self._local @ start, local_direction.normalized())
        # Preserve the first occluder even when its normal disqualifies it for snapping.
        return (self._world @ pos, self._unit_normal(normal), index) if found else None

    def _unit_normal(self, local):
        world = (self._world_normal @ local).normalized()
        if not _finite(world) or not world.length_squared:
            raise ValueError('Invalid surface transform')
        return world

    def _through(self, world):
        clip = self._projection @ world.to_4d()
        if not _finite(clip) or clip.w <= 0 or max(map(abs, clip.xyz)) > clip.w:
            raise ValueError('Outside the drawing region')
        return self._ray(((1 + clip.x / clip.w) * self._width * 0.5,
                          (1 + clip.y / clip.w) * self._height * 0.5))

    def _visible(self, world, start, direction, *, displaced):
        first = self._cast(start, direction)
        if first is None:
            return True
        pos, normal, index = first
        tolerance = max(1e-6, max(map(abs, world)) * 1e-6)
        delta = world - pos
        depth = delta.dot(direction)
        back = normal.dot(direction) >= 0.0
        if not self._backfaces and back:
            return depth < -tolerance
        if depth <= tolerance:
            return True
        if not (displaced and self._offset and back and self._backfaces):
            return False
        # A back-facing offset can put a point behind its own support. A larger
        # generic depth epsilon would also expose unrelated, occluded components.
        if abs(delta.dot(normal) - self._offset) > tolerance:
            return False
        base = world - normal * self._offset
        support = self._cast(*self._through(base))
        return (support is not None and support[2] == index and
                support[1].dot(normal) > 0.99999 and (support[0] - base).length <= tolerance)

    def _displaced(self, world, normal):
        if not self._offset:
            return world
        point = world + normal * self._offset
        if not self._visible(point, *self._through(point), displaced=True):
            raise ValueError('No point on the live surface')
        return point

    def hit(self, mouse):
        try:
            start, direction = self._ray(mouse)
            if self.has_live:
                first = self._cast(start, direction)
                if first is None or not self._inside(first[0]):
                    return None
                if not self._backfaces and first[1].dot(direction) >= 0.0:
                    return None
                world = self._displaced(first[0], first[1])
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
            return self._visible(world_co, start, direction, displaced=True)
        except _ERRORS:
            return False

    def _closest(self, point):
        if not _finite(point):
            raise ValueError('Invalid surface position')
        found, pos, normal, _ = self._target.closest_point_on_mesh(point)
        if not found or not _finite(pos):
            raise ValueError('No point on the live surface')
        return pos, self._unit_normal(normal)

    def _nearest(self, co):
        point = self._to_target @ co
        pos, normal = self._closest(point)
        if self._offset:
            # Remove the world-space standoff before reprojecting. On a scaled
            # plane a local nearest-point query alone can slide an offset point.
            delta = self._local.to_3x3() @ (normal * self._offset)
            base, axis = self._closest(point - delta)
            linear = self._world.to_3x3()
            old = linear @ (pos - point) + normal * self._offset
            new = linear @ (base - point) + axis * self._offset
            if new.length_squared <= old.length_squared:
                pos, normal = base, axis
        if not self._backfaces:
            world = self._world @ pos
            start, direction = self._through(world)
            if normal.dot(direction) >= 0.0 or not self._visible(world, start, direction, displaced=False):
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
                pos, normal = self._nearest(co)
                if self._offset:
                    point = self._edit @ self._displaced(self._world @ pos, normal)
                else:
                    point = self._to_edit @ pos
            else:
                world = self.mw @ co
                world[self._axis] = 0.0
                point = self._edit @ world
            if _finite(point):
                return point
        except _ERRORS:
            pass
        return None
