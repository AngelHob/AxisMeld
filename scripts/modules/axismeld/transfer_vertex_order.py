# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transfer the active mesh's vertex numbering to an independent target copy."""

from math import isfinite
from typing import NamedTuple

import bmesh
import bpy
from bpy.props import FloatProperty, IntVectorProperty

from .make_hole_copy import _text
from .reorder_vertices import _Issue, _copy, _local, _order


class _Snapshot(NamedTuple):
    object_uid: int
    mesh_uid: int
    name: str
    matrix: tuple
    edges: int
    coords: tuple
    faces: tuple


def _pair(ctx):
    ref = ctx.active_object
    view = ctx.space_data
    if (ctx.mode != 'OBJECT' or not ref or ref != ctx.view_layer.objects.active or
            not view or view.type != 'VIEW_3D' or view.local_view or view.use_local_collections or
            not view.show_object_viewport_mesh or not view.show_object_select_mesh or
            not _local(ctx.scene) or not _local(ctx.collection)):
        return None
    selected = ctx.selected_objects
    if len(selected) != 2 or ref not in selected or set(ctx.selected_editable_objects) != set(selected):
        return None
    for ob in selected:
        if (ob.type != 'MESH' or ob.mode != 'OBJECT' or not _local(ob) or not _local(ob.data) or
                ob.data.users != 1 or ob.data.shape_keys or ob.modifiers or ob.constraints or ob.parent or
                ob.animation_data or ob.data.animation_data or ob.is_instancer or ob.hide_select or
                not ob.visible_get(view_layer=ctx.view_layer, viewport=view)):
            return None
    target = next(ob for ob in selected if ob != ref)
    if (target.data.has_custom_normals or getattr(target, 'axismeld_component_sets', '') or
            getattr(target, 'axismeld_face_bookmarks', '')):
        return None
    return ref, target


def _snapshot(ob):
    mesh = ob.data
    if (not mesh.polygons or len(mesh.vertices) > 100000 or len(mesh.edges) > 300000 or
            len(mesh.polygons) > 200000 or len(mesh.loops) > 600000 or
            not all(isfinite(x) for row in ob.matrix_world for x in row) or
            abs(ob.matrix_world.to_3x3().determinant()) < 1e-12):
        raise _Issue('Use valid meshes up to 100,000 vertices each', '请使用各自不超过十万点的有效网格')
    bm = bmesh.new(use_operators=False)
    try:
        bm.from_mesh(mesh)
        if (len(bm.verts) != len(mesh.vertices) or len(bm.edges) != len(mesh.edges) or
                len(bm.faces) != len(mesh.polygons) or
                any(v.hide or not v.is_manifold or not all(map(isfinite, v.co)) for v in bm.verts) or
                any(e.hide or not (e.is_boundary or e.is_contiguous) or not e.calc_length() > 0
                    for e in bm.edges) or any(f.hide or not f.calc_area() > 0 for f in bm.faces)):
            raise _Issue('Use fully visible manifold shells without loose or degenerate elements',
                         '请使用完整可见、无松散或退化元素的流形网格')
        bm.verts.index_update()
        faces = tuple(tuple(v.index for v in f.verts) for f in bm.faces)
        coords = tuple(tuple(v.co) for v in bm.verts)
        if (any(tuple(p.vertices) != ring for p, ring in zip(mesh.polygons, faces)) or
                any(tuple(v.co) != co for v, co in zip(mesh.vertices, coords))):
            raise _Issue('Mesh conversion changed the input order', '转换网格时输入顺序发生变化')
    finally:
        bm.free()
    return _Snapshot(ob.session_uid, mesh.session_uid, ob.name, tuple(map(tuple, ob.matrix_world)),
                     len(mesh.edges), coords, faces)


def _read(ctx):
    pair = _pair(ctx)
    if not pair:
        raise _Issue('Select two local static meshes with the numbering reference active',
                     '请选择两个本地静态网格，并使编号参考物体为活动项')
    ref, target = pair
    if (any(attr.name.startswith('.axm_') for attr in target.data.attributes) or
            any(slot.link != 'DATA' for slot in target.material_slots)):
        raise _Issue('Target must use data-linked materials and have no tracking layers',
                     '目标需使用数据材质槽且不含追踪层')
    a, b = _snapshot(ref), _snapshot(target)
    if (len(a.coords), a.edges, len(a.faces)) != (len(b.coords), b.edges, len(b.faces)):
        raise _Issue('Vertex, edge and face counts must match', '两件网格的点、边、面数量须一致')
    return (ctx.scene.session_uid, ctx.view_layer.as_pointer(), ctx.collection.session_uid), a, b


def _rings(faces, mapping):
    """Return unrooted face identities and winding, rejecting coincident duplicates."""
    result = {}
    for face in faces:
        ring = tuple(mapping[i] for i in face)
        if len(set(ring)) != len(ring):
            raise _Issue('Face repeats a vertex', '同一面上存在重复顶点')
        start = ring.index(min(ring))
        ring = ring[start:] + ring[:start]
        reverse = ring[:1] + ring[:0:-1]
        key = min(ring, reverse)
        if key in result:
            raise _Issue('Overlapping duplicate faces are ambiguous', '重复面无法唯一对应')
        result[key] = ring == key
    return result


def _transfer(count, ref_faces, target_faces, ref_seed, target_seed):
    for seed in (ref_seed, target_seed):
        if len(set(seed)) != 3 or not all(0 <= i < count for i in seed):
            raise _Issue('Enter three distinct vertex numbers on each mesh',
                         '请为两个网格分别输入三个有效且互不相同的顶点编号')
    ref = _order(count, ref_faces, ref_seed, allow_identity=True)
    target = _order(count, target_faces, target_seed, allow_identity=True)
    inverse = [0] * count
    for i, rank in enumerate(ref):
        inverse[rank] = i
    mapping = [inverse[rank] for rank in target]
    if len(set(mapping)) != count or tuple(mapping[i] for i in target_seed) != ref_seed:
        raise _Issue('No unique vertex correspondence', '无法建立一一对应的顶点映射')
    original = _rings(ref_faces, range(count))
    mapped = _rings(target_faces, mapping)
    if original.keys() != mapped.keys() or len({original[k] == mapped[k] for k in original}) != 1:
        raise _Issue('The selected triples do not match the full face topology',
                     '按这两组三点无法匹配全部面的拓扑')
    if all(i == new for i, new in enumerate(mapping)):
        raise _Issue('Target vertices already match the reference order', '目标顶点已经与参考编号一致')
    return mapping


class AXISMELD_OT_transfer_vertex_order(bpy.types.Operator):
    bl_idname = 'axismeld.transfer_vertex_order'
    bl_label = 'Transfer Vertex Order to Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    reference: IntVectorProperty(size=3, default=(-1, -1, -1), min=-1, max=99999, options={'SKIP_SAVE'})
    target: IntVectorProperty(size=3, default=(-1, -1, -1), min=-1, max=99999, options={'SKIP_SAVE'})
    offset: FloatProperty(default=0, subtype='DISTANCE', unit='LENGTH', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _pair(context) is not None

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._start = _read(context)
        except _Issue as exc:
            self.report({'WARNING'}, _text(context, *exc.args))
            return {'CANCELLED'}
        target = self._start[2]
        axis = target.matrix[0]
        xs = [sum(x * y for x, y in zip(axis, p)) for p in target.coords]
        self.offset = max(0.1, (max(xs) - min(xs)) * 1.1)
        return context.window_manager.invoke_props_dialog(
            self, title=_text(context, 'Transfer Vertex Order to Copy', '向副本传递顶点编号'),
            width=470, translate=False)

    def draw(self, context):
        layout = self.layout
        _, ref, target = self._start
        layout.label(text=_text(context, 'Enter corresponding triples along one face on each mesh.',
                                '分别沿同一面依次输入三个连续点的对应编号。'), translate=False)
        for prop, item, role in (('reference', ref, _text(context, 'Reference (active)', '参考（活动）')),
                                 ('target', target, _text(context, 'Target', '目标'))):
            col = layout.column(align=True)
            col.label(text=f'{role} · {item.name}    [0 … {len(item.coords) - 1}]', translate=False)
            row = col.row(align=True)
            for index in range(3):
                row.prop(self, prop, index=index, text=str(index + 1), translate=False)
        layout.prop(self, 'offset', text=_text(context, 'World X Offset', '世界 X 偏移'), translate=False)
        layout.label(text=_text(context, 'Both originals stay. Only the target copy is added, with rendering off.',
                                '保留两件原物体，仅新增目标副本，默认不渲染。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            ctx = bpy.context
            try:
                current = _read(ctx)
                if current != getattr(self, '_start', None) or not isfinite(self.offset):
                    raise _Issue('Inputs changed. Reopen the command', '输入已改变，请重新打开命令')
                _, ref, target = current
                rank = _transfer(len(ref.coords), ref.faces, target.faces,
                                 tuple(self.reference), tuple(self.target))
                name = _copy(ctx, rank, self.offset, target=_pair(ctx)[1])
                self.report({'INFO'}, _text(ctx, 'Renumbered copy', '已重排顶点的副本') + ' ' + name)
                return {'FINISHED'}
            except _Issue as exc:
                self.report({'WARNING'}, _text(ctx, *exc.args))
            except (ValueError, TypeError, ArithmeticError, ReferenceError, RuntimeError, KeyError, AttributeError) as exc:
                self.report({'WARNING'}, str(exc))
        return {'CANCELLED'}
