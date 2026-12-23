# SPDX-License-Identifier: GPL-2.0-or-later
"""Static projection onto one open NURBS patch with session-local parameter evidence."""

from math import isfinite

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, IntProperty
from mathutils import Vector
from mathutils.geometry import interpolate_bezier

from . import surface_rails
from .parameter_project import ParameterProjector

_records = {}
_MAX = 512
_EPS = 1e-6


@persistent
def _clear(_):
    _records.clear()


def _spline(obj, kind):
    if (not obj or obj.type != kind or obj.mode != 'OBJECT' or obj.is_instancer or
            obj.modifiers or obj.parent or obj.constraints or
            any(x.library or x.override_library or x.animation_data or not x.is_editable
                for x in (obj, obj.data))):
        return None
    data = obj.data
    if (data.shape_keys or len(data.splines) != 1 or data.bevel_object or data.taper_object or
            data.extrude or data.bevel_depth or data.offset):
        return None
    s = data.splines[0]
    if s.hide:
        return None
    if kind == 'CURVE':
        if data.bevel_factor_start != 0 or data.bevel_factor_end != 1:
            return None
        if s.type in {'BEZIER', 'POLY'}:
            count = len(s.bezier_points if s.type == 'BEZIER' else s.points)
            return s if (3 if s.use_cyclic_u else 2) <= count <= _MAX else None
    if (s.type != 'NURBS' or not hasattr(s, 'axismeld_parameter_samples') or
            s.use_cyclic_u or s.use_bezier_u or not 2 <= s.order_u <= min(s.point_count_u, 6)):
        return None
    if kind == 'SURFACE':
        if (s.use_cyclic_v or s.use_bezier_v or not 2 <= s.order_v <= min(s.point_count_v, 6) or
                max(s.point_count_u, s.point_count_v) > 64 or len(s.points) != s.point_count_u * s.point_count_v):
            return None
    elif s.point_count_v != 1 or s.point_count_u > 128:
        return None
    return s


def _stamp(obj, kind):
    s = _spline(obj, kind)
    if s is None:
        raise ValueError('Use a static open NURBS patch and one supported curve')
    matrix = obj.matrix_world
    if (not all(isfinite(v) for row in matrix for v in row) or
            not abs(matrix.to_3x3().determinant()) > 1e-12):
        raise ValueError('Invalid object transform')
    if s.type == 'BEZIER':
        data = tuple((tuple(p.co), tuple(p.handle_left), tuple(p.handle_right))
                     for p in s.bezier_points if not p.hide)
        if len(data) != len(s.bezier_points) or not all(
                isfinite(v) for row in data for point in row for v in point):
            raise ValueError('Reveal all Bézier points and use finite handles')
    else:
        data = tuple((tuple(p.co), p.weight) for p in s.points if not p.hide)
        if len(data) != len(s.points) or not all(
                all(map(isfinite, point)) and (s.type == 'POLY' or 1e-6 <= weight <= 1e6)
                for point, weight in data):
            raise ValueError('Reveal all controls and use finite points and positive NURBS weights')
    return (obj.session_uid, obj.data.session_uid, tuple(map(tuple, matrix)), obj.data.dimensions,
            s.type, s.use_cyclic_u, s.point_count_u, s.point_count_v, s.order_u, s.order_v,
            s.use_endpoint_u, s.use_endpoint_v, data)


def _simple(coords, cyclic):
    """Reject self-contacts, including the seam, in the two-dimensional parameter domain."""
    segments = list(zip(coords, coords[1:] + (coords[:1] if cyclic else ())))
    units = []
    for a, b in segments:
        x, y = b[0] - a[0], b[1] - a[1]
        length = (x * x + y * y) ** 0.5
        if length <= _EPS:
            return False
        units.append((x / length, y / length))
    pairs = zip(units, units[1:] + (units[:1] if cyclic else []))
    if any(x * a + y * b < -1 + 1e-9 for (x, y), (a, b) in pairs):
        return False

    def separate(i, c, d):
        x, y = units[i]
        a, b = segments[i][0]
        p = x * (c[1] - b) - y * (c[0] - a)
        q = x * (d[1] - b) - y * (d[0] - a)
        return min(p, q) > _EPS or max(p, q) < -_EPS

    bounds = [(min(a, c), min(b, d), max(a, c), max(b, d)) for (a, b), (c, d) in segments]
    for i, (a, b) in enumerate(segments):
        left, low, right, high = bounds[i]
        for j in range(i + 2, len(segments) - int(cyclic and i == 0)):
            x, y, u, v = bounds[j]
            if x > right + _EPS or y > high + _EPS or left > u + _EPS or low > v + _EPS:
                continue
            if not separate(i, *segments[j]) and not separate(j, a, b):
                return False
    return True


def _extent(surface):
    controls = [surface.matrix_world @ Vector(p.co[:3]) for p in surface.data.splines[0].points]
    size = max(max(axis) - min(axis) for axis in zip(*controls))
    if not 1e-5 <= size <= 1e7 or not all(isfinite(v) for p in controls for v in p):
        raise ValueError('Unsupported surface scale')
    return controls, size


def _identity(surface, projected):
    state = _stamp(surface, 'SURFACE'), _stamp(projected, 'CURVE')
    if projected.data.dimensions != '3D' or projected.data.splines[0].type != 'POLY':
        raise ValueError('Expected one 3D poly spline')
    return state


def register(surface, projected, parameters):
    """Store a checked static correspondence. No references to Blender IDs are retained."""
    try:
        state = _identity(surface, projected)
        line = projected.data.splines[0]
        if len(parameters) != len(line.points):
            raise ValueError('One pair of normalized parameters is required per point')
        pairs = tuple((float(u), float(v)) for u, v in parameters)
        if (len(pairs) != len(line.points) or any(not (0 <= u <= 1 and 0 <= v <= 1) for u, v in pairs)
                or not _simple(pairs, line.use_cyclic_u)):
            raise ValueError('Invalid, collapsed or intersecting parameter path')
        _, size = _extent(surface)
        patch = surface.data.splines[0]
        for (u, v), point in zip(pairs, line.points):
            sample = patch.axismeld_parameter_samples(mode='POINT', u=u, v=v)
            if (len(sample) != 5 or
                    not (surface.matrix_world @ Vector(sample[:3]) -
                         projected.matrix_world @ Vector(point.co[:3])).length <= 1e-6 * size):
                raise ValueError('A projected point does not match its surface parameters')
    except (ReferenceError, AttributeError, RuntimeError, ArithmeticError, TypeError) as error:
        raise ValueError('Invalid projection inputs') from error
    uid = projected.session_uid
    if len(_records) >= 128 and uid not in _records:
        alive = {o.session_uid for o in bpy.data.objects}
        for stale in _records.keys() - alive:
            del _records[stale]
        if len(_records) >= 128:
            raise ValueError('At most 128 live surface projections per session')
    _records[uid] = state, pairs


def registered_owner_uid(projected):
    """Only a lookup hint. A caller must re-read parameters() on the original surface."""
    saved = _records.get(projected.session_uid)
    return saved[0][0][0] if saved else None


def parameters(surface, projected):
    """Return immutable pairs in spline order, or () for an unknown or stale result."""
    try:
        saved = _records.get(projected.session_uid)
        if saved and saved[0] == _identity(surface, projected):
            return saved[1]
    except (ReferenceError, AttributeError, RuntimeError, ValueError, ArithmeticError, TypeError):
        pass
    return ()


def _pair(context):
    space = context.space_data
    if (context.mode != 'OBJECT' or getattr(space, 'type', '') != 'VIEW_3D' or space.local_view or
            not space.show_object_viewport_curve or not space.show_object_select_curve or
            not space.show_object_viewport_surf or not context.scene.is_editable or
            not context.collection or not context.collection.is_editable or
            not context.view_layer.active_layer_collection.is_visible):
        return None
    selected = tuple(context.selected_objects)
    if (len(selected) != 2 or {o.type for o in selected} != {'CURVE', 'SURFACE'} or
            context.view_layer.objects.active not in selected or
            any(o.hide_select or not _spline(o, o.type) or
                not o.visible_get(view_layer=context.view_layer, viewport=space) for o in selected)):
        return None
    return sorted(selected, key=lambda ob: ob.type)


def _read(context):
    pair = _pair(context)
    if not pair or not context.region_data or context.region_data.use_clip_planes:
        raise ValueError('Select one static curve and one open NURBS surface in an unclipped view')
    curve, surface = pair
    direction = context.region_data.view_rotation @ Vector((0, 0, -1))
    stamp = (context.scene.session_uid, context.collection.session_uid,
             context.view_layer.active_layer_collection.as_pointer(), context.active_object.session_uid,
             curve.name, surface.name, _stamp(curve, 'CURVE'), _stamp(surface, 'SURFACE'), tuple(direction))
    return curve, surface, stamp


class _Parallel:
    """Supply a line and a scaled perpendicular residual to the existing BVH solver."""

    def __init__(self, patch, direction):
        points, self.size = _extent(patch)
        self.axis = direction.normalized()
        self.x = self.axis.orthogonal().normalized()
        self.y = self.axis.cross(self.x)
        self.origin = points[0]
        spline = patch.data.splines[0]
        width = spline.point_count_u
        net = [Vector((*self.xy(p), 0.0)) for p in points]
        if (any(p.weight != spline.points[0].weight for p in spline.points) or
                not surface_rails._regular([net[i:i + width] for i in range(0, len(net), width)])):
            raise ValueError('Use an equal-weight patch without folds along the projection direction')

    def xy(self, point):
        delta = point - self.origin
        return Vector((delta.dot(self.x), delta.dot(self.y))) * (10000.0 / self.size)

    def ray(self):
        return self.start, self.axis

    def residual(self, sample):
        return self.xy(sample[2]) - self.goal

    def project(self, solver, point):
        self.goal = self.xy(point)
        self.start = (self.origin - self.axis * (2 * self.size) +
                      (self.x * self.goal.x + self.y * self.goal.y) * (self.size / 10000.0))
        closest = min(solver._surface_candidates(self),
                      key=lambda row: self.residual(row).length_squared, default=None)
        if closest is None or not self.residual(closest).length <= 0.1:
            raise ValueError('A sample missed the surface or exceeded the projection tolerance')
        return closest


def _samples(context, curve, density):
    s = curve.data.splines[0]
    if s.type == 'NURBS':
        source = ParameterProjector(context, curve, 'CURVE')
        # Keep all true span boundaries, even when a sharp turn falls between uniform samples.
        locations = {u for u, _, _ in source._samples('KNOTS')}
        knots = tuple(locations)
        locations.update(i / density for i in range(density + 1)
                         if all(abs(i / density - knot) > 1e-7 for knot in knots))
        return [source.at(u, 0.0)[2] for u in sorted(locations)]
    bezier = s.type == 'BEZIER'
    points = tuple(s.bezier_points if bezier else s.points)
    segments = len(points) if s.use_cyclic_u else len(points) - 1
    steps = max(4 if bezier else 1, (density + segments - 1) // segments)
    if segments * steps + int(not s.use_cyclic_u) > _MAX:
        raise ValueError('Reduce the number of source spans or samples')
    world = curve.matrix_world
    out = []
    for i in range(segments):
        a, b = points[i], points[(i + 1) % len(points)]
        if bezier:
            samples = interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, steps + 1)
            out.extend(world @ p for p in samples[:-1])
        else:
            start, end = Vector(a.co[:3]), Vector(b.co[:3])
            out.extend(world @ start.lerp(end, j / steps) for j in range(steps))
    if not s.use_cyclic_u:
        out.append(world @ Vector(points[-1].co[:3]))
    return out


def _path(context, curve, surface, direction, density):
    rays = _Parallel(surface, direction)
    solver = ParameterProjector(context, surface, 'SURFACE')
    closed = curve.data.splines[0].use_cyclic_u
    samples = _samples(context, curve, density)
    hits = [rays.project(solver, p) for p in samples]
    for i in range(len(hits) if closed else len(hits) - 1):
        j = (i + 1) % len(hits)
        u, v, a = hits[i]
        x, y, b = hits[j]
        if (a - b).length <= rays.size * 1e-7:
            raise ValueError('Projection collapsed a segment')
        # Check the closing chord too. Never jump past an unsuccessful midpoint.
        mid = rays.project(solver, samples[i].lerp(samples[j], 0.5))
        if (max(abs(u - x), abs(v - y)) > 0.125 or
                (mid[2] - a.lerp(b, 0.5)).length > 0.001 * rays.size):
            raise ValueError('Projection changes too quickly. Increase the sampling density')
    pairs = tuple((u, v) for u, v, _ in hits)
    if not _simple(pairs, closed):
        raise ValueError('The projected path crosses or touches itself')
    return pairs, [tuple(p) for _, _, p in hits], closed


class CURVE_OT_axismeld_surface_project(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_project'
    bl_label = 'Project Curve onto NURBS as 3D Polyline'
    bl_options = {'INTERNAL', 'UNDO'}

    axis: EnumProperty(items=(('VIEW', 'View (Parallel)', ''), ('X', 'X', ''), ('Y', 'Y', ''),
                              ('Z', 'Z', '')), default='VIEW', options={'SKIP_SAVE'})
    density: IntProperty(default=64, min=16, max=256, options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        if _clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(_clear)

    @classmethod
    def unregister(cls):
        _clear(None)
        if _clear in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.remove(_clear)

    @classmethod
    def poll(cls, context):
        return _pair(context) is not None

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            curve, surface, self._state = _read(context)
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        self._names = curve.name, surface.name
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, self.bl_label, '曲线投射到 NURBS 曲面生成三维折线'),
            width=430, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.label(text=' → '.join(self._names), translate=False)
        layout.prop(self, 'axis', text=_t(context, 'Parallel View or World Axis', '平行视向或世界轴'),
                    translate=False)
        layout.prop(self, 'density', text=_t(context, 'Minimum Segments', '最少分段'), translate=False)
        layout.label(text=_t(context, 'Static copy. Only sampled points lie on the patch.',
                             '静态副本，仅采样点保证落在曲面上。'), translate=False)
        layout.label(text=_t(context, 'Shown in front, excluded from rendering. Session-only parameters.',
                             '置前显示，不参与渲染。曲面参数仅当前会话可用。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime, surface_section
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            try:
                curve, surface, stamp = _read(ctx)
                if stamp != getattr(self, '_state', None):
                    raise ValueError('Projection inputs changed. Reopen the command')
                axis = Vector(stamp[-1]) if self.axis == 'VIEW' else Vector(
                    tuple(float(c == self.axis) for c in 'XYZ'))
                pairs, points, cyclic = _path(ctx, curve, surface, axis, self.density)
                inputs = sorted((curve, surface), key=lambda obj: obj != ctx.active_object)
                return surface_section._publish(
                    ctx, inputs, [(points, cyclic)], False,
                    projection=lambda result: register(surface, result, pairs))
            except (ValueError, RuntimeError, TypeError, ReferenceError, ArithmeticError) as error:
                self.report({'WARNING'}, str(error))
        return {'CANCELLED'}


COMMAND_POLLS = {key: CURVE_OT_axismeld_surface_project.poll
                 for key in ('surface.project_curve', 'surface.project_curve.options')}
classes = (CURVE_OT_axismeld_surface_project,)
