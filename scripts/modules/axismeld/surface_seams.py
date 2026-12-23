# SPDX-License-Identifier: GPL-2.0-or-later
"""Static mesh offsets and positional copies of specified NURBS boundaries."""

from itertools import combinations
from math import fsum, isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from mathutils import Vector

from . import surface_rails


_ACTIONS = {
    'BATCH': ('Batch Stitch Complete Edges on Copies', '批量缝合曲面副本完整边界'),
    'OFFSET': ('Offset Static Triangle Mesh Copy', '偏移静态三角网格副本'),
    'ALIGN': ('Align Surface Edge on a Copy', '对齐曲面副本边界'),
    'EDGE': ('Stitch Surface Edges on Copies', '等权缝合曲面副本边界'),
    'CORNER': ('Stitch Surface Corners on Copies', '等权缝合曲面副本角点'),
}
_EDGES = (('U0', 'U 0', ''), ('U1', 'U 1', ''), ('V0', 'V 0', ''), ('V1', 'V 1', ''))
_CORNERS = tuple(('C' + u + v, f'U {u} / V {v}', '') for u in '01' for v in '01')


class _Issue(ValueError):
    pass


def _targets(context, action):
    view = context.space_data
    selected = tuple(context.selected_objects)
    count = len(selected) if action == 'BATCH' else 1 if action == 'OFFSET' else 2
    if action == 'BATCH' and not 2 <= count <= 16:
        return ()
    active = context.view_layer.objects.active
    if (context.mode != 'OBJECT' or not view or view.type != 'VIEW_3D' or view.local_view or
            not context.collection or not context.collection.is_editable or not context.scene.is_editable or
            len(selected) != count or active != context.active_object or active not in selected):
        return ()
    if action == 'OFFSET':
        if not view.show_object_viewport_mesh or not view.show_object_select_mesh:
            return ()
    if not view.show_object_viewport_surf or not view.show_object_select_surf:
        return ()
    for obj in selected:
        if (obj.type != 'SURFACE' or obj.mode != 'OBJECT' or obj.parent or obj.modifiers or
                obj.constraints or obj.animation_data or obj.is_instancer or obj.hide_select or
                not obj.visible_get(view_layer=context.view_layer, viewport=view)):
            return ()
        data = obj.data
        if (data.shape_keys or data.animation_data or data.bevel_object or data.taper_object or
                any(x.library or x.override_library for x in (obj, data)) or len(data.splines) != 1):
            return ()
        s = data.splines[0]
        if (s.type != 'NURBS' or s.hide or s.use_bezier_u or s.use_bezier_v or
                s.use_cyclic_u or s.use_cyclic_v or not 2 <= s.order_u <= min(6, s.point_count_u) or
                not 2 <= s.order_v <= min(6, s.point_count_v) or max(s.point_count_u, s.point_count_v) > 64):
            return ()
    return (active, *(o for o in selected if o != active))


def _read(context, action):
    objects = _targets(context, action)
    if not objects and action == 'BATCH':
        raise _Issue('Select 2 to 16 static open NURBS patches', '请选择 2 至 16 张静态开放 NURBS 曲面')
    if not objects:
        raise _Issue('Select one static open NURBS surface for offset or two for alignment and stitching',
                     '偏移需选一个静态开放 NURBS 曲面，对齐和缝合需选两个')
    if action == 'BATCH' and sum(len(obj.data.splines[0].points) for obj in objects) > 16384:
        raise _Issue('Limit the batch to 16384 controls', '控制点总数不能超过 16384')
    stamp = [context.scene.session_uid, context.collection.session_uid,
             context.view_layer.active_layer_collection.as_pointer()]
    for obj in objects:
        s = obj.data.splines[0]
        det = obj.matrix_world.to_3x3().determinant()
        if not isfinite(det) or abs(det) < 1e-12 or any(
                p.hide or not 1e-6 <= p.weight <= 1e6 or not all(map(isfinite, p.co)) for p in s.points):
            raise _Issue('Hidden or invalid controls or singular transform', '存在隐藏或无效控制点，或变换不可逆')
        if action == 'OFFSET':
            if (max(s.resolution_u, obj.data.resolution_u) * s.point_count_u > 512 or
                    max(s.resolution_v, obj.data.resolution_v) * s.point_count_v > 512):
                raise _Issue('Reduce surface resolution to at most 512 samples per axis',
                             '请降低曲面分辨率，每向最多 512 个采样点')
        elif not s.use_endpoint_u or not s.use_endpoint_v or any(p.weight != 1 for p in s.points):
            raise _Issue('All surfaces need clamped endpoints and unit control weights',
                         '所有曲面均需双向夹持端点，且控制点权重为 1')
        stamp.append((obj.session_uid, obj.data.session_uid, obj.name, tuple(map(tuple, obj.matrix_world)),
                      s.point_count_u, s.point_count_v, s.order_u, s.order_v, s.use_endpoint_u, s.use_endpoint_v,
                      s.resolution_u, s.resolution_v, obj.data.resolution_u, obj.data.resolution_v,
                      tuple((tuple(p.co), p.weight) for p in s.points)))
    return objects, tuple(stamp)


def _indices(s, side):
    u, v = s.point_count_u, s.point_count_v
    if side.startswith('C'):
        return 0, (int(side[1]) * (u - 1) + int(side[2]) * (v - 1) * u,)
    if side.startswith('U'):
        return s.order_v, tuple(j * u + int(side[1]) * (u - 1) for j in range(v))
    return s.order_u, tuple(int(side[1]) * (v - 1) * u + i for i in range(u))


def _guard(s, net):
    n = s.point_count_u
    if not surface_rails._regular([net[i:i+n] for i in range(0, len(net), n)]):
        raise _Issue('Cannot rule out a fold. Check the boundaries and their direction',
                     '无法排除曲面折叠，请检查所选边界及对应方向')


def _across(net, edge, step, k, tangent):
    """Interior vector projected perpendicular to the common control edge."""
    delta = net[edge[k] + step] - net[edge[k]]
    return delta - tangent * delta.dot(tangent)


def _opposed(a, ia, step_a, b, ib, step_b):
    for k, (i, j) in enumerate(zip(ia, ib)):
        before, after = max(0, k - 1), min(len(ia) - 1, k + 1)
        ta = (a[ia[after]] - a[ia[before]]).normalized()
        tb = (b[ib[after]] - b[ib[before]]).normalized()
        if not ta.dot(tb) > 0:
            return False
        tangent = (ta + tb).normalized()
        da = _across(a, ia, step_a, k, tangent)
        db = _across(b, ib, step_b, k, tangent)
        if not (min(da.length, db.length) > 2 * (a[i] - b[j]).length and
                da.normalized().dot(db.normalized()) <= 1e-6):
            return False
    return True


def _pairs(surfaces, nets, gap):
    edges = []
    for i, s in enumerate(surfaces):
        for side, step in (('U0', 1), ('U1', -1), ('V0', s.point_count_u), ('V1', -s.point_count_u)):
            order, indices = _indices(s, side)
            edges.append((i, side, step, order, indices))
    used = set()
    matches = []
    for (i, edge_a, sa, ka, ia), (j, edge_b, sb, kb, original) in combinations(edges, 2):
        if i == j:
            continue
        a, b = nets[i], nets[j]
        for ib in (original, original[::-1]):
            if any((a[ia[t]] - b[ib[t]]).length > gap for t in (0, -1)):
                continue
            if ka != kb or len(ia) != len(ib) or any(
                    (a[x] - b[y]).length > gap for x, y in zip(ia, ib)):
                raise _Issue('Close corners but incompatible complete boundaries',
                             '端点相邻，但边界阶数、点数或中间控制点间距不匹配')
            if (i, edge_a) in used or (j, edge_b) in used:
                raise _Issue('Ambiguous boundary or direction. Reduce maximum separation',
                             '边界或方向存在多个匹配，请减小最大间隔')
            used.update(((i, edge_a), (j, edge_b)))
            matches.append((i, ia, sa, j, ib, sb))
    if len({i for i, _ in used}) != len(surfaces):
        raise _Issue('Every selected surface needs at least one matching full edge',
                     '每张所选曲面都须至少有一条可匹配的完整边界')
    for i, ia, sa, j, ib, sb in matches:
        if not _opposed(nets[i], ia, sa, nets[j], ib, sb):
            raise _Issue('Overlapping, sharply folded or excessively separated boundaries',
                         '边界同侧重叠、折角过锐或间距相对控制网过大')
    return matches


def _batch(surfaces, nets, gap):
    if not isfinite(gap) or gap <= 0:
        raise _Issue('Maximum separation must be positive', '最大间隔必须为正数')
    pairs = _pairs(surfaces, nets, gap)
    # Identical corners visited from two matching sides count only once.
    links = {}
    for i, ia, _, j, ib, _ in pairs:
        for x, y in zip(ia, ib):
            links.setdefault((i, x), set()).add((j, y))
            links.setdefault((j, y), set()).add((i, x))
    groups = {}
    result = [net.copy() for net in nets]
    changed = False
    for key in links:
        if key in groups:
            continue
        pending = [key]
        members = []
        owners = set()
        while pending:
            node = pending.pop()
            if node in groups:
                continue
            if node[0] in owners:
                raise _Issue('A stitch would join two controls of the same patch',
                             '接缝会把同一曲面的不同控制点合并')
            groups[node] = key
            owners.add(node[0])
            members.append(node)
            pending.extend(links[node])
        coords = [nets[i][p] for i, p in members]
        if any((p - q).length > gap for p, q in combinations(coords, 2)):
            raise _Issue('A shared corner exceeds maximum separation', '共享角点的总间距超过最大间隔')
        center = Vector(tuple(fsum(axis) / len(coords) for axis in zip(*coords)))
        for i, p in members:
            changed |= tuple(nets[i][p]) != tuple(center)
            result[i][p] = center

    corners = [(i, _indices(s, side)[1][0]) for i, s in enumerate(surfaces) for side, _, _ in _CORNERS]
    for a, b in combinations(corners, 2):
        if a[0] == b[0] or groups.get(a, a) == groups.get(b, b):
            continue
        for rows in (nets, result):
            if (rows[a[0]][a[1]] - rows[b[0]][b[1]]).length <= gap:
                raise _Issue('Nearby corners are not joined by complete edges. Reduce maximum separation',
                             '附近角点未由完整边界连接，请减小最大间隔')
    if not changed:
        raise _Issue('All matching boundaries already coincide', '所有匹配边界均已重合')
    if _pairs(surfaces, result, gap) != pairs:
        raise _Issue('Stitching changes the set of matched edges', '缝合会改变边界的匹配关系')
    return result


def _copies(op, objects):
    surfaces = [o.data.splines[0] for o in objects]
    nets = [[o.matrix_world @ Vector(p.co[:3]) for p in s.points] for o, s in zip(objects, surfaces)]
    for s, net in zip(surfaces, nets):
        _guard(s, net)
    originals = [list(net) for net in nets]
    if op.action == 'BATCH':
        nets = _batch(surfaces, nets, op.max_separation)
    else:
        sides = ((op.corner_a, op.corner_b) if op.action == 'CORNER' else (op.side_a, op.side_b))
        (ka, ia), (kb, ib) = (_indices(s, side) for s, side in zip(surfaces, sides))
        if ka != kb or len(ia) != len(ib):
            raise _Issue('Boundary orders and point counts must match', '两条边界的阶数和点数须相同')
        if op.action != 'CORNER' and op.reverse:
            ib = ib[::-1]
        a, b = nets
        if all(tuple(a[i]) == tuple(b[j]) for i, j in zip(ia, ib)):
            raise _Issue('The selected positions already coincide', '所选位置已重合')
        for i, j in zip(ia, ib):
            if op.action == 'ALIGN':
                b[j] = a[i]
            else:
                a[i] = b[j] = a[i].lerp(b[j], 0.5)
    for s, net, original in zip(surfaces, nets, originals):
        _guard(s, net)
        n = s.point_count_u
        for i in range(len(net) - n):
            if i % n == n - 1:
                continue
            old = (original[i+1] - original[i]).cross(original[i+n] - original[i])
            new = (net[i+1] - net[i]).cross(net[i+n] - net[i])
            if not old.dot(new) > 0:
                raise _Issue('Surface control cells would reverse direction', '控制网局部朝向将翻转')
    return tuple(zip(objects, nets))[1 if op.action == 'ALIGN' else 0:]


def _offset(context, obj, distance):
    if not isfinite(distance) or abs(distance) < 1e-7:
        raise _Issue('Enter a nonzero offset', '请输入非零偏移距离')
    evaluated = obj.evaluated_get(context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    if not mesh:
        raise _Issue('Surface evaluation unavailable', '无法求值曲面')
    try:
        if not 3 <= len(mesh.vertices) <= 262144 or not 1 <= len(mesh.polygons) <= 262144:
            raise _Issue('Empty or oversized mesh', '求值网格为空或过大')
        world = evaluated.matrix_world
        source = [world @ v.co for v in mesh.vertices]
        normals = world.to_3x3().inverted().transposed()
        moved = []
        for v, p in zip(mesh.vertices, source):
            n = (normals @ v.normal).normalized()
            q = p + n * distance
            if (not all(map(isfinite, q)) or abs((q - p).dot(n) - distance) > 1e-3 * abs(distance)):
                raise _Issue('Invalid normal or indistinguishable offset', '法线无效或偏移量超出可表示精度')
            moved.append(q)
        reflected = world.to_3x3().determinant() < 0
        faces = []
        mesh.calc_loop_triangles()
        for tri in mesh.loop_triangles:
            i, j, k = tri.vertices
            before = (source[j] - source[i]).cross(source[k] - source[i])
            after = (moved[j] - moved[i]).cross(moved[k] - moved[i])
            dot = before.dot(after)
            if not isfinite(dot) or not dot > 1e-6 * before.length_squared:
                raise _Issue('Degenerate or flipped triangles. Try a smaller distance',
                             '三角面退化或翻转，请减小偏移距离')
            faces.append((k, j, i) if reflected else (i, j, k))
        if not faces:
            raise _Issue('No surface triangles', '求值网格没有三角面')
        return moved, faces
    finally:
        evaluated.to_mesh_clear()


def _publish(operator, context, objects):
    layer = context.view_layer
    created = []
    blocks = []
    try:
        if operator.action == 'OFFSET':
            moved, faces = _offset(context, objects[0], operator.distance)
            mesh = bpy.data.meshes.new('Offset Mesh')
            blocks.append((bpy.data.meshes, mesh))
            mesh.from_pydata(moved, [], faces)
            mesh.update()
            created.append(bpy.data.objects.new('Offset Mesh', mesh))
        else:
            for source, net in _copies(operator, objects):
                data = source.data.copy()
                blocks.append((bpy.data.curves, data))
                data.use_fake_user = False
                keep_input = operator.action == 'BATCH' and operator.keep_input
                initial = ([source.matrix_world @ Vector(p.co[:3]) for p in source.data.splines[0].points]
                           if keep_input else net)
                for p, co in zip(data.splines[0].points, initial):
                    p.co[:3] = co
                    if tuple(p.co[:3]) != tuple(co):
                        raise _Issue('Surface position was not preserved', '曲面控制点写入不一致')
                created.append(bpy.data.objects.new('Aligned Surface' if operator.action == 'ALIGN'
                                                    else 'Stitched Surface', data))
                if keep_input:
                    from . import stitch_evaluation
                    stitch_evaluation.store(created[-1], net)
        for result in created:
            context.collection.objects.link(result)
        layer.update()
        for result in created:
            if not result.visible_get(view_layer=layer, viewport=context.space_data):
                raise _Issue('The destination collection hides the result', '目标集合会隐藏结果')
            result.select_set(True, view_layer=layer)
            if not result.select_get(view_layer=layer):
                raise _Issue('The destination does not allow selection', '目标集合禁止选择')
        for obj in objects:
            obj.select_set(False, view_layer=layer)
        layer.objects.active = created[0]
    except Exception:
        try:
            for obj in created:
                bpy.data.objects.remove(obj, do_unlink=True)
            for pool, data in blocks:
                if not data.users:
                    pool.remove(data)
            for obj in objects:
                obj.select_set(True, view_layer=layer)
            layer.objects.active = objects[0]
        except Exception as error:
            operator.report({'WARNING'}, f'Cleanup incomplete. Undo required. {error}')
            return {'FINISHED'}
        raise
    return {'FINISHED'}


class CURVE_OT_axismeld_surface_seams(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_seams'
    bl_label = 'Surface Copies'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((k, v[0], '') for k, v in _ACTIONS.items()),
                         options={'HIDDEN', 'SKIP_SAVE'})
    keep_input: BoolProperty(default=False, options={'SKIP_SAVE'})
    max_separation: FloatProperty(name='Maximum Separation', default=0.1, min=1e-7, max=1e6,
                                  precision=6, options={'SKIP_SAVE'})
    distance: FloatProperty(name='World Distance', default=1, min=-1e6, max=1e6,
                            precision=5, options={'SKIP_SAVE'})
    side_a: EnumProperty(items=_EDGES, default='U0', options={'SKIP_SAVE'})
    side_b: EnumProperty(items=_EDGES, default='U1', options={'SKIP_SAVE'})
    corner_a: EnumProperty(items=_CORNERS, default='C00', options={'SKIP_SAVE'})
    corner_b: EnumProperty(items=_CORNERS, default='C10', options={'SKIP_SAVE'})
    reverse: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.space_data, 'type', '') == 'VIEW_3D'

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            objects, self._state = _read(context, self.action)
        except _Issue as exc:
            self.report({'WARNING'}, _t(context, *exc.args))
            return {'CANCELLED'}
        self._names = tuple(o.name for o in objects)
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, *_ACTIONS[self.action]), width=395, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        if self.action == 'BATCH':
            layout.prop(self, 'max_separation', text=_t(context, 'Max World Separation', '最大世界间隔'),
                        translate=False)
            layout.label(text=_t(context, f'{len(self._names)} patches. Complete edges only.',
                                 f'已选 {len(self._names)} 张曲面，仅匹配完整边界。'), translate=False)
            layout.prop(self, 'keep_input', text=_t(context, 'Store Pre-Stitch Shape with Shape Keys',
                                                    '用形态键保留缝合前形状'), translate=False)
            if self.keep_input:
                layout.label(text=_t(context, 'Static shapes · Toggle in Modify → Evaluate Nodes',
                                     '静态形状 · 在“修改 → 计算节点”中切换'), translate=False, icon='INFO')
            note = _t(context, 'Equal weights at shared corners. No welding.',
                      '共享角点等权平均，保持独立，不焊接。')
        elif self.action == 'OFFSET':
            layout.prop(self, 'distance', text=_t(context, 'World Distance', '世界距离'), translate=False)
            note = _t(context, 'Static mesh only. Self-intersections are possible.',
                      '仅生成静态网格，可能产生自相交。')
        else:
            corner = self.action == 'CORNER'
            for name, suffix in zip(self._names, ('a', 'b')):
                prefix = _t(context, 'Active', '活动项') if suffix == 'a' else _t(context, 'Other', '另一项')
                layout.prop(self, ('corner_' if corner else 'side_') + suffix,
                            text=prefix + ' · ' + name, translate=False)
            if not corner:
                layout.prop(self, 'reverse', text=_t(context, 'Reverse correspondence', '反向对应'), translate=False)
            if self.action == 'ALIGN':
                note = _t(context, 'Align the other copy to the active surface.',
                          '仅生成另一项的副本，对齐至活动曲面。')
            else:
                note = _t(context, 'Two separate copies. Equal weight, position only.',
                          '生成两份独立副本，等权对齐位置，不焊接。')
        layout.label(text=note, translate=False)
        layout.label(text=_t(context, 'Keep original surfaces', '保留原曲面'), translate=False)

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            try:
                objects, state = _read(bpy.context, self.action)
                if state != getattr(self, '_state', None):
                    raise _Issue('Inputs changed. Reopen the command', '输入已变化，请重新打开命令')
                return _publish(self, bpy.context, objects)
            except _Issue as exc:
                self.report({'WARNING'}, _t(bpy.context, *exc.args))
            except (ValueError, RuntimeError, TypeError, ReferenceError, ArithmeticError) as exc:
                self.report({'WARNING'}, str(exc))
        return {'CANCELLED'}


def _can(action):
    return lambda context: bool(_targets(context, action))


COMMAND_POLLS = {'surface.' + key + suffix: _can(action)
                 for key, action in (('offset_mesh', 'OFFSET'), ('align', 'ALIGN'),
                                     ('stitch_edges', 'EDGE'), ('stitch_corners', 'CORNER'),
                                     ('global_stitch', 'BATCH'))
                 for suffix in ('', '.options')}
classes = (CURVE_OT_axismeld_surface_seams,)
