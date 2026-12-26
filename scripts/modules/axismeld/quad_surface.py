# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Event-local surface queries for Quad Draw. Retain only identity between events."""

from math import isfinite

from mathutils import Vector

from . import context_view, quad_references


# Allow for a few single-precision roundoff steps in transformed box boundaries.
_BOX_MARGIN = 8 * 2 ** -23
_ERRORS = (ArithmeticError, AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _finite(v):
    return all(map(isfinite, v))


def _matrix_key(matrix):
    if not all(_finite(row) for row in matrix):
        raise ValueError('Invalid Quad Draw transform')
    return tuple(map(tuple, matrix))


def _uniform(linear):
    """A local nearest point minimizes world distance only for a similarity."""
    axes = linear.col
    scale = axes[0].length_squared
    tolerance = scale * 1e-6
    return (abs(axes[1].length_squared - scale) <= tolerance and
            abs(axes[2].length_squared - scale) <= tolerance and
            abs(axes[0].dot(axes[1])) <= tolerance and abs(axes[0].dot(axes[2])) <= tolerance and
            abs(axes[1].dot(axes[2])) <= tolerance)


class _Target:
    """An evaluated mesh borrowed for just one event, including any offset re-projections."""

    def __init__(self, context, obj, live, graph):
        view, layer = context.space_data, context.view_layer
        if (live == obj or live.type != 'MESH' or not live.data or live.data == obj.data or
                live.mode != 'OBJECT' or live.select_get(view_layer=layer) or live.hide_surface_pick or
                live.display_type == 'BOUNDS' or context_view.camera_hidden(context, live) or
                not live.visible_get(view_layer=layer, viewport=view)):
            raise ValueError('Restore or clear the live mesh before drawing')
        target = live.evaluated_get(graph)
        if (not target or not target.is_evaluated or target.original != live or
                not target.data or not target.data.polygons or
                (getattr(view, 'axismeld_mesh_bounds', False) and view.axismeld_bounds_candidate(target))):
            raise ValueError('The live mesh has no available surface')
        self.obj = target
        self.world = target.matrix_world.copy()
        self.local = self.world.inverted()
        _matrix_key(self.local)
        self.linear = self.local.to_3x3()
        self.normal_matrix = self.linear.transposed()
        self.uniform = _uniform(self.world.to_3x3())
        self._bounds = None
        self._slabs = None
        self._flat_axes = []
        self.identity = (live.session_uid, live.data.session_uid, target.data.as_pointer(),
                         _matrix_key(self.world), len(target.data.vertices), len(target.data.edges),
                         len(target.data.polygons))

    def _normal(self, normal):
        world = (self.normal_matrix @ normal).normalized()
        if not _finite(world) or not world.length_squared:
            raise ValueError('Invalid surface transform')
        return world

    def _ray_origin(self, start, direction, minimum):
        # Starting at the near plane of a deep orthographic view can round a hit
        # past another shell. Intersect padded local slabs in double precision
        # before narrowing the new origin to Blender's single-precision Vector.
        if self._slabs is None:
            self._slabs = []
            for index, axis in enumerate(zip(*self.obj.bound_box)):
                lo, hi = min(axis), max(axis)
                if lo == hi:
                    self._flat_axes.append((index, lo))
                margin = _BOX_MARGIN * max(1.0, abs(lo), abs(hi))
                self._slabs.append((lo - margin, hi + margin))
        maximum = float('inf')
        for value, step, (lo, hi) in zip(start, direction, self._slabs):
            if not step:
                if not lo <= value <= hi:
                    return None
                continue
            if step < 0.0:
                lo, hi = hi, lo
            minimum = max(minimum, (lo - value) / step)
            maximum = min(maximum, (hi - value) / step)
            if minimum > maximum:
                return None
        return Vector(tuple(value + minimum * step for value, step in zip(start, direction)))

    def cast(self, start, direction, minimum):
        local_direction = self.linear @ direction
        if not _finite(local_direction) or not local_direction.length_squared:
            raise ValueError('Invalid surface transform')
        # Preserve the world ray parameter through nonuniform transforms.
        origin = self._ray_origin(self.local @ start, local_direction, minimum)
        if origin is None:
            return None
        found, pos, normal, index = self.obj.ray_cast(origin, local_direction.normalized())
        if not found:
            return None
        # Degenerate slabs have a known exact coordinate. Otherwise even a tiny
        # ray-cast residual can reverse the order of differently scaled copies.
        for axis, value in self._flat_axes:
            pos[axis] = value
        # Polygon indices are local to the evaluated object, including shared meshes.
        return self.world @ pos, self._normal(normal), (self.identity[0], index)

    def _closest(self, world):
        if self.uniform:
            found, point, normal, _ = self.obj.closest_point_on_mesh(self.local @ world)
            if found:
                point, normal = self.world @ point, self._normal(normal)
        else:
            found, point, normal = self.obj.axismeld_quad_closest_point(world)
        if not found or not _finite(point) or not _finite(normal) or not normal.length_squared:
            raise ValueError('No point on the live surface')
        return point, normal

    def lower_bound(self, world, offset):
        # Limit expensive far-away queries on stretched meshes. A surface offset
        # can shrink the distance to the box by at most its magnitude.
        if self._bounds is None:
            corners = tuple(self.world @ Vector(co) for co in self.obj.bound_box)
            self._bounds = tuple((min(axis), max(axis)) for axis in zip(*corners))
        distance_sq = sum(max(lo - value, value - hi, 0.0) ** 2
                          for value, (lo, hi) in zip(world, self._bounds))
        return max(0.0, distance_sq ** 0.5 - offset) ** 2

    def nearest(self, world, offset):
        point, normal = self._closest(world)
        if not offset:
            return (point - world).length_squared, point, normal
        # Compare displaced candidates in the same metric, even when scale is non-uniform.
        base, axis = self._closest(world - normal * offset)
        old = (point - world + normal * offset).length_squared
        new = (base - world + axis * offset).length_squared
        return (new, base, axis) if new <= old else (old, point, normal)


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

        refs, graph = quad_references.resolve(context, validate=validate, evaluate=True)
        if refs is None:
            raise ValueError('Restore or clear the unavailable Quad Draw reference first')
        self._targets = tuple(_Target(context, obj, live, graph) for live in refs)
        self.has_live = bool(self._targets)
        live_key = tuple(ref.identity for ref in self._targets)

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
        self._ortho_ray = -toward_eye.normalized() if self.has_live and not rv.is_perspective else None
        axis = 2
        if not rv.is_perspective and abs(toward_eye.z) < 1e-5:
            axis = 0 if abs(toward_eye.x) >= abs(toward_eye.y) else 1
        self._axis = axis
        self._up = Vector((0.0, 0.0, 0.0))
        self._up[axis] = -1.0 if toward_eye[axis] < 0 else 1.0
        self._normal = self.mw.to_3x3().transposed()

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
        middle = mid.xyz / mid.w
        minimum = 0.0
        if self._ortho_ray is None:
            direction = (middle - start).normalized()
        else:
            # Anchor near the view center, without losing the original near clip.
            direction = self._ortho_ray
            minimum = (start - middle).dot(direction)
            start = middle
        if not _finite(start) or not _finite(direction) or not direction.length_squared or not isfinite(minimum):
            raise ValueError('Invalid view ray')
        return start, direction, minimum

    def _cast(self, start, direction, minimum):
        # Rank before filtering normals. A rejected front face must still hide all rear targets.
        first = None
        for ref in self._targets:
            hit = ref.cast(start, direction, minimum)
            # Compare nearby hits directly. The earlier registration wins exact ties.
            if hit is not None and (first is None or (hit[0] - first[0]).dot(direction) < 0.0):
                first = hit
        return first

    def _through(self, world):
        clip = self._projection @ world.to_4d()
        if not _finite(clip) or clip.w <= 0 or max(map(abs, clip.xyz)) > clip.w:
            raise ValueError('Outside the drawing region')
        return self._ray(((1 + clip.x / clip.w) * self._width * 0.5,
                          (1 + clip.y / clip.w) * self._height * 0.5))

    def _visible(self, world, start, direction, minimum, *, displaced):
        first = self._cast(start, direction, minimum)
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
            start, direction, minimum = self._ray(mouse)
            if self.has_live:
                first = self._cast(start, direction, minimum)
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
            return self._visible(world_co, *self._ray(co2d), displaced=True)
        except _ERRORS:
            return False

    def _nearest(self, co, *, visible=False):
        world = self.mw @ co
        if not _finite(world):
            raise ValueError('Invalid surface position')
        if len(self._targets) == 1:
            _, pos, normal = self._targets[0].nearest(world, self._offset)
        else:
            ranked = sorted((ref.lower_bound(world, self._offset), i)
                            for i, ref in enumerate(self._targets))
            best = (float('inf'), len(self._targets))
            for bound, i in ranked:
                if bound > best[0] * (1.0 + 1e-5) + 1e-12:
                    break
                distance, point, axis = self._targets[i].nearest(world, self._offset)
                if (distance, i) < best:
                    best, pos, normal = (distance, i), point, axis
        if visible or not self._backfaces or len(self._targets) > 1:
            start, direction, minimum = self._through(pos)
            if ((not self._backfaces and normal.dot(direction) >= 0.0) or
                    not self._visible(pos, start, direction, minimum, displaced=False)):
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

    def project_visible(self, co):
        """Soft selection must not pull a neighbor onto a hidden support or a back shell."""
        return self.project_local(co, visible=True)

    def project_local(self, co, *, visible=False):
        try:
            if self.has_live:
                pos, normal = self._nearest(co, visible=visible)
                world = self._displaced(pos, normal)
            else:
                world = self.mw @ co
                world[self._axis] = 0.0
            point = self._edit @ world
            if _finite(point):
                return point
        except _ERRORS:
            pass
        return None
