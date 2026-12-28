# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ordered three-point traversal on a private copy of an edit mesh."""

from math import isfinite

import bmesh
import bpy
from bpy.props import FloatProperty

from . import component_pick_order as picks
from .make_hole_copy import _text


class _Issue(ValueError):
    pass


def _local(block):
    return block and block.is_editable and not block.library and not block.override_library


def _usable(ctx):
    ob = ctx.edit_object
    view = ctx.space_data
    return bool(ctx.mode == 'EDIT_MESH' and ob and ob == ctx.active_object == ctx.view_layer.objects.active and
                len(ctx.objects_in_mode) == 1 and tuple(ctx.tool_settings.mesh_select_mode) == (True, False, False)
                and ob.data.total_vert_sel == 3 and view and view.type == 'VIEW_3D' and not view.local_view
                and not view.use_local_collections and view.show_object_viewport_mesh and view.show_object_select_mesh
                and _local(ctx.scene) and _local(ctx.collection) and _local(ob) and _local(ob.data)
                and ob.data.users == 1 and not ob.data.shape_keys and not ob.data.has_custom_normals
                and not ob.modifiers and not ob.parent and not ob.constraints and not ob.animation_data
                and not ob.data.animation_data and not ob.is_instancer and not ob.hide_select
                and ob.visible_get(view_layer=ctx.view_layer, viewport=view)
                and not getattr(ob, 'axismeld_component_sets', '') and not getattr(ob, 'axismeld_face_bookmarks', ''))


def _read(ctx):
    if not _usable(ctx):
        raise _Issue('Select three vertices on one local, static single-user mesh',
                     '请选择单个本地静态单用户网格的三个顶点')
    ob = ctx.edit_object
    bm = bmesh.from_edit_mesh(ob.data)
    if (len(bm.verts) > 100000 or len(bm.edges) > 300000 or len(bm.faces) > 200000 or
            not all(isfinite(x) for row in ob.matrix_world for x in row) or
            abs(ob.matrix_world.to_3x3().determinant()) < 1e-12 or
            any(a.name.startswith('.axm_') for a in ob.data.attributes) or
            any(s.link != 'DATA' for s in ob.material_slots)):
        raise _Issue('Use an untracked mesh of up to 100,000 vertices with data-linked materials',
                     '需无追踪层、使用数据材质槽且不超过十万点的网格')
    history = picks.history(ob, bm)
    if len(history) != 3:
        raise _Issue('Click three consecutive vertices of one face in order',
                     '请按顺序逐个点选同一面的三个连续顶点')
    if (any(v.hide or not v.is_manifold or not all(map(isfinite, v.co)) for v in bm.verts) or
            any(e.hide or not (e.is_boundary or e.is_contiguous) or not e.calc_length() > 0 for e in bm.edges)
            or any(f.hide or not f.calc_area() > 0 for f in bm.faces)):
        raise _Issue('Use visible manifold geometry without loose or degenerate elements',
                     '请使用全部可见、无松散或退化元素的流形网格')
    index = {v: i for i, v in enumerate(bm.verts)}
    stamp = (ctx.scene.session_uid, ctx.view_layer.as_pointer(), ctx.collection.session_uid,
             ob.session_uid, ob.data.session_uid, picks.token(ctx, ob, bm), tuple(map(tuple, ob.matrix_world)))
    return (stamp, tuple(tuple(v.co) for v in bm.verts),
            tuple(tuple(index[v] for v in f.verts) for f in bm.faces),
            tuple(index[v] for v in history))


_ORDER_ERRORS = {
    'Ambiguous mesh winding': '网格绕向不唯一',
    'Invalid vertex or face count': '顶点、面或面角数量超出范围',
    'Invalid vertex number': '顶点编号无效',
    'Enter three distinct vertex numbers on each mesh': '请为每个网格指定三个互不相同的有效顶点编号',
    'Face repeats a vertex': '同一面上存在重复顶点',
    'Pick consecutive vertices along exactly one face': '请沿唯一一个面的边界依次选取三个相邻顶点',
    'Use one connected mesh shell': '网格必须只有一个连通外壳',
    'Vertices already have this order': '顶点已是该顺序',
    'The selected triples do not match the full face topology': '按这两组三点无法匹配全部面的拓扑',
    'Target vertices already match the reference order': '目标顶点已经与参考编号一致',
}


def _native_order(function, *args):
    try:
        return function(*args)
    except (ValueError, OverflowError, TypeError) as exc:
        reason = str(exc)
        raise _Issue(reason, _ORDER_ERRORS.get(reason, reason)) from exc


def _order(count, faces, seed, *, allow_identity=False):
    return _native_order(bmesh.axismeld_reorder_vertices, count, faces, seed, allow_identity)


def _copy(ctx, rank, offset, *, target=None):
    source = ctx.edit_object if target is None else target
    old = source.data
    bm = bmesh.from_edit_mesh(old).copy() if target is None else bmesh.new()
    mesh = ob = None
    try:
        if target is not None:
            bm.from_mesh(old)
        bm.verts.index_update()
        # BMVertSeq.sort uses BM_mesh_remap. No element wrapper is retained across sort.
        bm.verts.sort(key=lambda vertex: rank[vertex.index])
        bm.verts.index_update()
        name = source.name + '_Reordered'
        mesh = bpy.data.meshes.new(name)
        ob = bpy.data.objects.new(name, mesh)
        ob.hide_render = True
        ob.matrix_world = source.matrix_world.copy()
        ob.location.x += offset
        for material in old.materials:
            mesh.materials.append(material)
        for group in source.vertex_groups:
            new = ob.vertex_groups.new(name=group.name)
            new.lock_weight = group.lock_weight
        if source.vertex_groups:
            ob.vertex_groups.active_index = source.vertex_groups.active_index
        bm.to_mesh(mesh)
        if (len(mesh.vertices) != len(rank) or len(mesh.edges) != len(bm.edges) or
                len(mesh.polygons) != len(bm.faces) or
                len(ob.vertex_groups) != len(source.vertex_groups)):
            raise _Issue('Could not preserve the mesh or groups', '无法完整保留网格或顶点组')
        for attr in old.attributes:
            if attr.name.startswith(('.select_', '.hide_')):
                continue
            dest = mesh.attributes.get(attr.name)
            if not dest or dest.domain != attr.domain or dest.data_type != attr.data_type:
                raise _Issue('Could not preserve all attribute layers', '无法完整保留属性层')
        active = old.attributes.active
        if active:
            mesh.attributes.active = mesh.attributes[active.name]
        colors = mesh.color_attributes
        for key in ('active_color_name', 'default_color_name'):
            color = getattr(old.color_attributes, key)
            if color:
                setattr(colors, key, color)
        weights = bm.verts.layers.deform.active
        if weights is not None:
            for vertex, out in zip(bm.verts, mesh.vertices):
                if dict(vertex[weights].items()) != {g.group: g.weight for g in out.groups}:
                    raise _Issue('Could not preserve vertex weights', '无法完整保留顶点权重')
        ctx.collection.objects.link(ob)
        ctx.view_layer.update()
        if (tuple(ob.users_scene) != (ctx.scene,) or
                not ob.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data)):
            raise _Issue('Choose a visible collection exclusive to this scene',
                         '请选择仅供此场景使用的可见集合')
        return ob.name
    except Exception:
        if ob is not None:
            bpy.data.objects.remove(ob, do_unlink=True)
        if mesh is not None and not mesh.users:
            bpy.data.meshes.remove(mesh)
        raise
    finally:
        bm.free()


class MESH_OT_axismeld_reorder_vertices(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_reorder_vertices'
    bl_label = 'Reorder Vertices on Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    offset: FloatProperty(default=0, subtype='DISTANCE', unit='LENGTH', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _usable(context)

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._start = _read(context)
            stamp, coords, faces, seed = self._start
            self._rank = _order(len(coords), faces, seed)
            axis = stamp[-1][0]
            xs = [sum(x * y for x, y in zip(axis, p)) for p in coords]
            self.offset = max(0.1, (max(xs) - min(xs)) * 1.1)
        except _Issue as exc:
            self.report({'WARNING'}, _text(context, *exc.args))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, title=_text(context, 'Reorder Vertices on Copy', '在副本上重排顶点'), width=450, translate=False)

    def draw(self, context):
        layout = self.layout
        a, b, c = self._start[-1]
        origin = (_text(context, 'Picked', '本次点选') if self._start[0][-2] else
                  _text(context, 'Blender history', 'Blender 选择历史'))
        layout.label(text=f'{origin}    {a} → {b} → {c}    ⇒    0 → 1 → 2', translate=False)
        layout.prop(self, 'offset', text=_text(context, 'World X Offset', '世界 X 偏移'), translate=False)
        layout.label(text=_text(context, 'Geometry copy only. Excluded from rendering.',
                                '仅生成独立几何副本，默认不渲染。'), translate=False)
        layout.label(text=_text(context, 'Keep editing the original. Object memberships stay on it.',
                                '继续编辑原件，物体级集合关系保留在原件。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            ctx = bpy.context
            try:
                if _read(ctx) != getattr(self, '_start', None) or not isfinite(self.offset):
                    raise _Issue('Inputs changed. Reopen the command', '输入已改变，请重新打开命令')
                name = _copy(ctx, self._rank, self.offset)
                self.report({'INFO'}, _text(ctx, 'Renumbered copy', '已重排顶点的副本') + ' ' + name)
                return {'FINISHED'}
            except _Issue as exc:
                self.report({'WARNING'}, _text(ctx, *exc.args))
            except (ValueError, TypeError, ArithmeticError, ReferenceError, RuntimeError, KeyError, AttributeError) as exc:
                self.report({'WARNING'}, str(exc))
        return {'CANCELLED'}
