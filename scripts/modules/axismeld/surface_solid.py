# SPDX-License-Identifier: GPL-2.0-or-later
"""Exact mesh Booleans on two evaluated closed NURBS surfaces."""

from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from mathutils import Vector

from .surface_seams import _Issue


_ACTIONS = {
    'UNION': ('Surface Union as Mesh', '曲面并集转网格'),
    'DIFFERENCE': ('Surface Difference as Mesh', '曲面差集转网格'),
    'INTERSECT': ('Surface Intersection as Mesh', '曲面交集转网格'),
}


def _targets(context, *, section=False):
    view = context.space_data
    if (context.mode != 'OBJECT' or
            not view or view.type != 'VIEW_3D' or view.local_view or view.use_local_collections or
            not view.show_object_viewport_surf or not view.show_object_select_surf or
            (section and not (view.show_object_viewport_curve and view.show_object_select_curve)) or
            (not section and not (getattr(bpy.app, 'axismeld_exact_boolean', False) and
                                  view.show_object_viewport_mesh and view.show_object_select_mesh)) or
            not context.collection or not context.collection.is_editable or not context.scene.is_editable):
        return ()
    active = context.active_object
    selected = tuple(context.selected_objects)
    if len(selected) != 2 or active not in selected or active != context.view_layer.objects.active:
        return ()
    for obj in selected:
        if (obj.type != 'SURFACE' or obj.mode != 'OBJECT' or obj.parent or obj.constraints or
                obj.animation_data or obj.modifiers or obj.is_instancer or obj.hide_select or
                not obj.visible_get(view_layer=context.view_layer, viewport=view)):
            return ()
        data = obj.data
        if (data.animation_data or data.shape_keys or data.bevel_object or data.taper_object or
                any(x.library or x.override_library for x in (obj, data)) or len(data.splines) != 1):
            return ()
        s = data.splines[0]
        if (s.type != 'NURBS' or s.hide or not (section or s.use_cyclic_u or s.use_cyclic_v) or
                not 2 <= s.order_u <= s.point_count_u <= 64 or not 2 <= s.order_v <= s.point_count_v <= 64):
            return ()
    return active, next(obj for obj in selected if obj != active)


def _shape(s):
    return s.point_count_u * s.resolution_u, s.point_count_v * s.resolution_v


def _read(context, *, section=False):
    objects = _targets(context, section=section)
    if section and not objects:
        raise _Issue('Select two static single-patch NURBS surfaces', '请选择两个静态单片 NURBS 曲面')
    if not objects:
        raise _Issue('Select two static closed NURBS surfaces in an Exact build',
                     '需支持精确布尔的版本，并选中两个静态闭合 NURBS 曲面')
    state = [context.scene.session_uid, context.collection.session_uid,
             context.view_layer.active_layer_collection.as_pointer()]
    for obj in objects:
        s = obj.data.splines[0]
        u, v = _shape(s)
        if max(u, v) > 128 or u * v > 4096:
            raise _Issue('Reduce surface resolution to 4096 samples and 128 per axis',
                         '请将每件曲面采样降至 4096 点以内，每向不超过 128 点')
        det = obj.matrix_world.to_3x3().determinant()
        if (not isfinite(det) or det <= 1e-12 or any(
                p.hide or not 1e-6 <= p.weight <= 1e6 or not all(map(isfinite, p.co)) for p in s.points)):
            raise _Issue('Invalid transform, weights or hidden controls', '变换或权重无效，或存在隐藏控制点')
        state.append((obj.session_uid, obj.name, obj.data.session_uid, tuple(map(tuple, obj.matrix_world)),
                      s.point_count_u, s.point_count_v, u, v, s.order_u, s.order_v,
                      s.use_endpoint_u, s.use_endpoint_v, s.use_bezier_u, s.use_bezier_v,
                      s.use_cyclic_u, s.use_cyclic_v, tuple((tuple(p.co), p.weight) for p in s.points)))
    return objects, tuple(state)


def _span(points):
    if not points or not all(all(map(isfinite, p)) for p in points):
        raise _Issue('Empty or invalid geometry', '几何为空或无效')
    size = max(max(axis) - min(axis) for axis in zip(*points))
    if not 1e-6 <= size <= 1e7:
        raise _Issue('Unsupported world size', '世界尺寸超出范围')
    return size


def _collapse_poles(s, points, faces, *, section=False):
    if s.use_cyclic_u and s.use_cyclic_v:
        return points, faces
    # DL_SURF lays out V samples within each U row. Controls use U as fast axis.
    u, v = _shape(s)
    nu, nv = s.point_count_u, s.point_count_v
    if s.use_cyclic_v and s.use_endpoint_u:
        rings = [(range(i, nu * nv, nu), range(j, j + v)) for i, j in ((0, 0), (nu - 1, (u - 1) * v))]
    elif s.use_cyclic_u and s.use_endpoint_v:
        rings = [(range(i, i + nu), range(j, u * v, v)) for i, j in ((0, 0), ((nv - 1) * nu, v - 1))]
    elif section:
        return points, faces
    else:
        raise _Issue('Expected a closed surface or two clamped poles', '需闭合曲面或两端夹持的极点曲面')
    if section and any(any(tuple(s.points[i].co[:3]) != tuple(s.points[controls[0]].co[:3])
                           for i in controls) for controls, _ in rings):
        return points, faces
    scale = _span(points)
    remap = list(range(len(points)))
    for controls, samples in rings:
        pole = Vector(s.points[controls[0]].co[:3])
        if (any(tuple(pole) != tuple(s.points[i].co[:3]) for i in controls) or
                any((points[j] - pole).length > scale * 1e-6 for j in samples)):
            raise _Issue('Open surface boundary', '检测到开放曲面边界')
        points[samples[0]] = pole
        for j in samples:
            remap[j] = samples[0]
    ids = {i: k for k, i in enumerate(dict.fromkeys(remap))}
    mapped = [tuple(ids[remap[i]] for i in tri) for tri in faces]
    return [points[i] for i in ids], [tri for tri in mapped if len(set(tri)) == 3]


def _sample(obj, depsgraph, *, section=False):
    s = obj.data.splines[0]
    u, v = _shape(s)
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    if not mesh:
        raise _Issue('Surface evaluation failed', '曲面求值失败')
    try:
        if len(mesh.vertices) != u * v or len(mesh.polygons) > u * v:
            raise _Issue('Unexpected surface grid', '求值曲面网格与参数不一致')
        mesh.calc_loop_triangles()
        points, faces = _collapse_poles(s, [p.co.copy() for p in mesh.vertices],
                                       [tuple(t.vertices) for t in mesh.loop_triangles], section=section)
        return [evaluated.matrix_world @ p for p in points], faces
    finally:
        evaluated.to_mesh_clear()


def _solid(points, faces, *, output=False, section=False):
    scale = _span(points)
    if len(points) != len(set(map(tuple, points))) or not (2 if section else 4) <= len(faces) <= 24000:
        raise _Issue('Duplicate points, empty or oversized shell', '存在重合点，或空壳、超大壳')
    bm = bmesh.new()
    try:
        # Center only for the volume sum. Never recalculate inconsistent winding.
        vertices = [bm.verts.new(p - points[0]) for p in points]
        for tri in faces:
            face = bm.faces.new([vertices[i] for i in tri])
            area = face.calc_area()
            if not isfinite(area) or area <= scale ** 2 * 1e-14:
                raise _Issue('Degenerate triangles', '存在退化三角面')
        if (any(not (section and e.is_boundary) and (not e.is_manifold or not e.is_contiguous)
                for e in bm.edges) or
                any(not v.is_manifold or not v.link_edges for v in vertices)):
            if section:
                raise _Issue('Require consistently oriented manifold patches', '要求流形曲面且绕序一致')
            raise _Issue('Require a closed consistently oriented manifold', '要求闭合流形且绕序一致')
        seen = {vertices[0]}
        stack = list(seen)
        while stack:
            current = stack.pop()
            for e in current.link_edges:
                other = e.other_vert(current)
                if other not in seen:
                    seen.add(other)
                    stack.append(other)
        if section and any(e.is_boundary for e in bm.edges):
            if len(seen) != len(points):
                raise _Issue('Disconnected surface', '曲面不连通')
            return None
        volume = bm.calc_volume(signed=True)
        if (len(seen) != len(points) or not isfinite(volume) or abs(volume) <= scale ** 3 * 1e-9 or
                (output and volume < 0)):
            raise _Issue('Require a single nonempty solid shell', '要求单个有明确体积及方向的闭壳')
        if volume < 0:
            faces[:] = [(a, c, b) for a, b, c in faces]
        return abs(volume)
    finally:
        bm.free()


def _sub(a, b):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _normal(t):
    return _cross(_sub(t[1], t[0]), _sub(t[2], t[0]))


def _one_side(values):
    return min(values) > 0 or max(values) < 0


def _edge_contact(p, q, dp, dq, tri, normal):
    # 0 disjoint, 1 transverse interior hit, 2 tangent or endpoint contact.
    if dp * dq > 0:
        return 0
    if dp == dq == 0:
        # Coplanar segment: project on in-plane separating axes.
        for points in (tri, (p, q)):
            for i, a in enumerate(points):
                axis = _cross(normal, _sub(a, points[i - 1]))
                s, t = _dot(axis, p), _dot(axis, q)
                vals = [_dot(axis, x) for x in tri]
                if max(s, t) < min(vals) or max(vals) < min(s, t):
                    return 0
        return 2
    direction = _sub(q, p)
    rays = [_sub(x, p) for x in tri]
    signs = [_dot(direction, _cross(rays[i - 1], x)) for i, x in enumerate(rays)]
    if min(signs) < 0 < max(signs):
        return 0
    return 1 if dp and dq and 0 not in signs else 2


def _contact(a, b):
    # Exact predicates on the binary coordinates of the actual sampled mesh.
    shared = set(a).intersection(b)
    na = _normal(a)
    db = [_dot(na, _sub(p, a[0])) for p in b]
    if _one_side(db):
        return 0
    nb = _normal(b)
    if len(shared) == 2:
        # Triangles sharing an edge can overlap only on the same side in one plane.
        return 2 if not any(db) and _dot(na, nb) < 0 else 0
    if len(shared) == 3:
        return 2
    da = [_dot(nb, _sub(p, b[0])) for p in a]
    if _one_side(da):
        return 0
    result = 0
    for points, distances, tri, normal in ((a, da, b, nb), (b, db, a, na)):
        for i, q in enumerate(points):
            p = points[i - 1]
            if p in shared or q in shared:
                continue
            hit = _edge_contact(p, q, distances[i - 1], distances[i], tri, normal)
            if hit == 2:
                return 2
            result |= hit
    return result


def _pairs(shells):
    # Sweep instead of building an unbounded list of all overlapping pairs.
    boxes = []
    for owner, (points, faces) in enumerate(shells):
        xyz = [tuple(p) for p in points]
        # float32 coordinates are multiples of 2^-149. Drop shared trailing bits.
        scale = max(x.as_integer_ratio()[1] for p in xyz for x in p)
        exact = [tuple(int(x * scale) for x in p) for p in xyz]
        for face in faces:
            bounds = tuple((min(axis), max(axis)) for axis in zip(*(xyz[i] for i in face)))
            boxes.append((bounds, owner, scale, tuple(exact[i] for i in face)))
    boxes.sort(key=lambda row: row[0][0][0])
    active = []
    total = contacts = 0
    for bounds, owner, scale, tri in boxes:
        total += len(active)
        if total > 6000000:
            raise _Issue('Too many candidate pairs. Reduce resolution', '候选对过多，请降低曲面分辨率')
        active = [row for row in active if row[0][0][1] >= bounds[0][0]]
        for other, side, factor, face in active:
            if (bounds[1][1] < other[1][0] or other[1][1] < bounds[1][0] or
                    bounds[2][1] < other[2][0] or other[2][1] < bounds[2][0]):
                continue
            contacts += 1
            if contacts > 180000:
                raise _Issue('Too many nearby triangles', '邻近三角面数量过多')
            a, b = tri, face
            if factor != scale:
                if factor < scale:
                    b = tuple(tuple(x * (scale // factor) for x in p) for p in b)
                else:
                    a = tuple(tuple(x * (factor // scale) for x in p) for p in a)
            if side == owner:
                if _contact(a, b):
                    raise _Issue('Self-intersecting surface', '曲面自交')
            else:
                yield (a, b, max(scale, factor)) if owner == 0 else (b, a, max(scale, factor))
        active.append((bounds, owner, scale, tri))


def _intersections(shells):
    crossings = 0
    for a, b, _ in _pairs(shells):
        if set(a).intersection(b):
            raise _Issue('Coincident samples between operands', '两个曲面包含重合采样点')
        hit = _contact(a, b)
        if hit == 2:
            raise _Issue('Ambiguous contact. Offset or rotate one surface slightly',
                         '存在相切或边界接触，请微移或旋转一个曲面')
        crossings += hit
        if crossings > 4096:
            raise _Issue('Too many intersections', '交线过于复杂')
    if len(shells) == 2 and not crossings:
        raise _Issue('The two shells must cross. Containment is unsupported',
                     '需两壳横向相交，不支持完全包含或分离')


def _make(context, name, points, faces, objects, meshes):
    mesh = bpy.data.meshes.new(name)
    meshes.append(mesh)
    mesh.from_pydata(points, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    objects.append(obj)
    context.collection.objects.link(obj)
    return obj


def _remove(objects, meshes):
    while objects:
        bpy.data.objects.remove(objects[-1], do_unlink=True)
        objects.pop()
    while meshes:
        if not meshes[-1].users:
            bpy.data.meshes.remove(meshes[-1])
        meshes.pop()


def _solve(context, shells, operation):
    objects, meshes = [], []
    try:
        left, right = [_make(context, 'Surface Operand', *shell, objects, meshes) for shell in shells]
        modifier = left.modifiers.new('Surface Boolean', 'BOOLEAN')
        modifier.operation = operation
        modifier.solver = 'EXACT'
        modifier.object = right
        context.view_layer.update()
        evaluated = left.evaluated_get(context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        if not mesh:
            raise _Issue('Boolean evaluation failed', '布尔求值失败')
        try:
            if (not 4 <= len(mesh.vertices) <= 12002 or not mesh.polygons or
                    len(mesh.loops) - 2 * len(mesh.polygons) > 24000):
                raise _Issue('Empty or oversized result', '结果为空或过大')
            mesh.calc_loop_triangles()
            return [p.co.copy() for p in mesh.vertices], [tuple(t.vertices) for t in mesh.loop_triangles]
        finally:
            evaluated.to_mesh_clear()
    finally:
        _remove(objects, meshes)


def _publish(op, context, sources):
    depsgraph = context.evaluated_depsgraph_get()
    shells = [_sample(obj, depsgraph) for obj in sources]
    if op.operation == 'DIFFERENCE' and op.reverse:
        shells.reverse()
    va, vb = [_solid(*shell) for shell in shells]
    _intersections(shells)
    result = _solve(context, shells, op.operation)
    volume = _solid(*result, output=True)
    lo, hi = {'UNION': (max(va, vb), va + vb),
              'INTERSECT': (0, min(va, vb)),
              'DIFFERENCE': (max(0, va - vb), va)}[op.operation]
    margin = max(va, vb) * 1e-6
    if not lo + margin < volume < hi - margin:
        raise _Issue('Indistinguishable or inconsistent Boolean volume', '结果体积变化过小或与运算不符')
    _intersections([result])
    layer = context.view_layer
    objects, meshes = [], []
    try:
        created = _make(context, _ACTIONS[op.operation][0], *result, objects, meshes)
        created.location.x = op.offset
        layer.update()
        if not created.visible_get(view_layer=layer, viewport=context.space_data):
            raise _Issue('The result collection is hidden', '结果集合不可见')
        created.select_set(True, view_layer=layer)
        if not created.select_get(view_layer=layer):
            raise _Issue('The result is not selectable', '无法选择输出对象')
        for obj in sources:
            obj.select_set(False, view_layer=layer)
        layer.objects.active = created
    except Exception:
        _remove(objects, meshes)
        for obj in sources:
            obj.select_set(True, view_layer=layer)
        layer.objects.active = sources[0]
        raise
    return {'FINISHED'}


class CURVE_OT_axismeld_surface_solid(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_solid'
    bl_label = 'Surface Boolean as Mesh'
    bl_options = {'INTERNAL', 'UNDO'}

    operation: EnumProperty(items=[(k, v[0], '') for k, v in _ACTIONS.items()], options={'SKIP_SAVE'})
    reverse: BoolProperty(default=False, options={'SKIP_SAVE'})
    offset: FloatProperty(default=0, min=-1e6, max=1e6, subtype='DISTANCE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(_targets(context))

    def invoke(self, context, event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            objects, self._state = _read(context)
        except _Issue as exc:
            self.report({'WARNING'}, _t(context, *exc.args))
            return {'CANCELLED'}
        self._names = tuple(obj.name for obj in objects)
        self._operation = self.operation
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, *_ACTIONS[self.operation]), width=445, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.label(text='A · ' + self._names[0], translate=False)
        layout.label(text='B · ' + self._names[1], translate=False)
        if self.operation == 'DIFFERENCE':
            layout.prop(self, 'reverse', text=_t(context, 'B minus A (default A minus B)', 'B 减 A（默认 A 减 B）'),
                        translate=False)
        layout.prop(self, 'offset', text=_t(context, 'Result Offset X', '结果 X 偏移'), translate=False)
        layout.label(text=_t(context, 'Crossing closed shells only. Static triangle mesh.',
                             '仅处理横穿相交的闭壳，输出静态三角网格。'), translate=False)
        layout.label(text=_t(context, 'Viewport sampling. Originals remain visible and may overlap.',
                             '按视窗分辨率采样，原件保留可见，可能与结果重叠。'), translate=False)

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            try:
                objects, state = _read(bpy.context)
                if (state != getattr(self, '_state', None) or self.operation != self._operation or
                        not isfinite(self.offset)):
                    raise _Issue('Inputs changed. Reopen the command', '输入已变化，请重新打开命令')
                return _publish(self, bpy.context, objects)
            except _Issue as exc:
                self.report({'WARNING'}, _t(bpy.context, *exc.args))
            except (ValueError, RuntimeError, TypeError, ReferenceError, ArithmeticError) as exc:
                self.report({'WARNING'}, str(exc))
        return {'CANCELLED'}


def _can(context):
    return bool(_targets(context))


COMMAND_POLLS = {'surface.boolean_' + action + suffix: _can
                 for action in ('union', 'difference', 'intersection') for suffix in ('', '.options')}
classes = (CURVE_OT_axismeld_surface_solid,)
