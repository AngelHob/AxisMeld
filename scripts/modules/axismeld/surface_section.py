# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent spatial sections of two sampled static NURBS patches."""

from fractions import Fraction

import bpy
from bpy.props import BoolProperty
from mathutils import Vector

from . import surface_solid as solid
from .surface_seams import _Issue


def _boundary(points, faces, scale):
    # Each non-boundary edge has two users after the manifold check.
    edges = set()
    for tri in faces:
        for i, v in enumerate(tri):
            edges.symmetric_difference_update((frozenset((tri[i - 1], v)),))
    coords = {i: tuple(int(x * scale) for x in points[i]) for edge in edges for i in edge}
    return set(coords.values()), {frozenset(coords[i] for i in edge) for edge in edges}


def _slice(tri, distances, boundary):
    vertices, edges = boundary
    points = {}
    for i, q in enumerate(tri):
        p = tri[i - 1]
        dp, dq = distances[i - 1], distances[i]
        if dq == 0:
            points[q] = q in vertices
        elif dp * dq < 0:
            pt = tuple(Fraction(dp * y - dq * x, dp - dq) for x, y in zip(p, q))
            points[pt] = frozenset((p, q)) in edges
    return points


def _segments(shells):
    # All pairs between the same two meshes share the same power-of-two denominator.
    boundaries = None
    ends, touches = set(), set()
    successor, predecessor = {}, {}
    for a, b, scale in solid._pairs(shells):
        na = solid._normal(a)
        db = [solid._dot(na, solid._sub(p, a[0])) for p in b]
        if solid._one_side(db):
            continue
        if not any(db):
            if set(a).intersection(b) or solid._contact(a, b):
                raise _Issue('Coplanar contact cannot define a unique section', '共面接触无法确定唯一交线')
            continue
        nb = solid._normal(b)
        da = [solid._dot(nb, solid._sub(p, b[0])) for p in a]
        if solid._one_side(da):
            continue
        if boundaries is None:
            boundaries = [_boundary(*shell, scale) for shell in shells]
            denominator = scale
        sa = _slice(a, da, boundaries[0])
        sb = _slice(b, db, boundaries[1])
        # Both intervals lie on one line. The first nonconstant coordinate
        # orders their exact endpoints, even if the cut passes through a vertex.
        start, stop = max(min(sa), min(sb)), min(max(sa), max(sb))
        if start > stop:
            continue
        if start == stop:
            touches.add(start)
            continue
        for tri, d, (_, edges) in ((a, da, boundaries[0]), (b, db, boundaries[1])):
            if frozenset(p for p, value in zip(tri, d) if value == 0) in edges:
                raise _Issue('Section runs along an outer edge', '交线沿外边界重合')
        ends.update(p for p in (start, stop) if sa.get(p) or sb.get(p))
        direction = solid._cross(na, nb)
        if next(c for c in direction if c) < 0:
            start, stop = stop, start
        if (successor.get(start, stop) != stop or predecessor.get(stop, start) != start or
                successor.get(stop) == start):
            raise _Issue('Branched or tangential intersection', '存在分叉或相切交线')
        successor[start] = stop
        predecessor[stop] = start
        if len(successor) > 4096:
            raise _Issue('Reduce sampling resolution. More than 4096 segments',
                         '交段超过 4096 条，请降低采样分辨率')
    if touches.difference(successor, predecessor):
        raise _Issue('Isolated contact points cannot form a curve', '存在无法构成曲线的孤立接触点')
    if not successor:
        raise _Issue('No intersection at this viewport resolution', '当前视窗分辨率下没有交线')
    openings = successor.keys() ^ predecessor.keys()
    if not openings.issubset(ends) or ends - openings:
        raise _Issue('Unresolved interior endpoint or boundary contact', '存在内部断点或不明确的边界接触')
    return successor, sorted(successor.keys() - predecessor.keys()), denominator


def _chains(context, sources):
    depsgraph = context.evaluated_depsgraph_get()
    shells = [solid._sample(obj, depsgraph, section=True) for obj in sources]
    for shell in shells:
        solid._solid(*shell, section=True)
    edges, starts, scale = _segments(shells)
    seen = set()
    paths = []
    # Each point has at most one predecessor and successor. Consume open
    # chains from their unique start before taking any remaining cycles.
    for start in starts + sorted(edges):
        if start not in edges:
            continue
        chain = [start]
        while chain[-1] in edges:
            chain.append(edges.pop(chain[-1]))
        cyclic = chain[-1] == start
        if cyclic:
            chain.pop()
        if (cyclic and len(chain) < 3) or len(paths) >= 256:
            raise _Issue('Invalid loop or more than 256 curves', '无效闭环或交线超过 256 条')
        coords = []
        for point in chain:
            co = tuple(Vector(tuple(float(x / scale) for x in point)))
            if co in seen:
                raise _Issue('Section points coincide at curve precision', '交点在曲线精度下重合')
            seen.add(co)
            coords.append(co)
        paths.append((coords, cyclic))
    return paths


def _publish(context, sources, paths, keep_selection, *, projection=None):
    layer = context.view_layer
    result = None
    title = 'Surface Projection' if projection is not None else 'Surface Section'
    data = bpy.data.curves.new(title, 'CURVE')
    try:
        data.dimensions = '3D'
        for coords, cyclic in paths:
            line = data.splines.new('POLY')
            line.points.add(len(coords) - 1)
            for point, co in zip(line.points, coords):
                point.co[:3] = co
                point.weight = 1.0
                if tuple(point.co[:3]) != co:
                    raise _Issue('Section coordinates could not be stored', '无法完整写入交线坐标')
            line.use_cyclic_u = cyclic
        result = bpy.data.objects.new(title, data)
        if projection is not None:
            result.hide_render = True
            result.show_in_front = True
        context.collection.objects.link(result)
        layer.update()
        if not result.visible_get(view_layer=layer, viewport=context.space_data):
            raise _Issue('Destination hides the curve', '目标集合会隐藏曲线')
        if not keep_selection:
            result.select_set(True, view_layer=layer)
            if not result.select_get(view_layer=layer):
                raise _Issue('Destination prevents curve selection', '目标集合不允许选择曲线')
            for obj in sources:
                obj.select_set(False, view_layer=layer)
            layer.objects.active = result
        if projection is not None:
            if not result.hide_render or not result.show_in_front or layer.objects.active != result:
                raise ValueError('Could not activate the non-rendering projection')
            projection(result)
    except Exception:
        if result:
            bpy.data.objects.remove(result, do_unlink=True)
        if not data.users:
            bpy.data.curves.remove(data)
        if not keep_selection:
            for obj in sources:
                obj.select_set(True, view_layer=layer)
            layer.objects.active = sources[0]
        raise
    return {'FINISHED'}


class CURVE_OT_axismeld_surface_section(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_section'
    bl_label = 'Surface Intersection as 3D Polyline'
    bl_options = {'INTERNAL', 'UNDO'}

    keep_selection: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _can(context)

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            objects, self._state = solid._read(context, section=True)
        except _Issue as exc:
            self.report({'WARNING'}, _t(context, *exc.args))
            return {'CANCELLED'}
        self._names = tuple(obj.name for obj in objects)
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, self.bl_label, '曲面相交生成三维折线'), width=420, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        for name in self._names:
            self.layout.label(text=name, icon='SURFACE_DATA', translate=False)
        self.layout.label(text=_t(context, 'Approximate 3D polylines at viewport resolution.',
                                  '按视窗分辨率生成近似三维折线。'), translate=False)
        self.layout.label(text=_t(context, 'Originals remain visible. No trimming or construction history.',
                                  '原曲面保持可见，不裁剪，无构建历史。'), translate=False)
        self.layout.prop(self, 'keep_selection', text=_t(context, 'Keep Source Selection', '保持原曲面选择'),
                         translate=False)

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            try:
                objects, state = solid._read(bpy.context, section=True)
                if state != getattr(self, '_state', None):
                    raise _Issue('Inputs changed. Reopen the command', '输入已变化，请重新打开命令')
                paths = _chains(bpy.context, objects)
                return _publish(bpy.context, objects, paths, self.keep_selection)
            except _Issue as exc:
                self.report({'WARNING'}, _t(bpy.context, *exc.args))
            except (ValueError, RuntimeError, TypeError, ReferenceError, ArithmeticError) as exc:
                self.report({'WARNING'}, str(exc))
        return {'CANCELLED'}


def _can(context):
    return bool(solid._targets(context, section=True))


COMMAND_POLLS = {'surface.intersect_polyline': _can, 'surface.intersect_polyline.options': _can}
classes = (CURVE_OT_axismeld_surface_section,)
