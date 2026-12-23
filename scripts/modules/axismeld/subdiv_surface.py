# SPDX-License-Identifier: GPL-2.0-or-later
"""Approximate one open rectangular Catmull-Clark cage as an independent NURBS patch."""
from math import isfinite

import bpy
from bpy.props import FloatProperty

from . import smooth_display, surface_loft, surface_rails
from .surface_seams import _Issue


def _allowed(context):
    space = context.space_data
    obj = context.active_object
    if (context.mode != 'OBJECT' or getattr(space, 'type', '') != 'VIEW_3D' or space.local_view or
            not space.show_object_viewport_surf or not space.show_object_select_surf or
            not context.scene or not context.scene.is_editable or
            not context.collection or not context.collection.is_editable or
            not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.parent or obj.constraints or
            obj.hide_select or obj.is_instancer or obj.animation_data or obj.data.animation_data or
            obj.data.shape_keys or obj.data.is_editmode or len(obj.modifiers) != 1 or
            any(x.library or x.override_library for x in (obj, obj.data)) or
            context.view_layer.objects.active != obj or tuple(context.selected_objects) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=space)):
        return False
    mesh, mod = obj.data, obj.modifiers[0]
    return (mod.type == 'SUBSURF' and mod.subdivision_type == 'CATMULL_CLARK' and
            mod.show_viewport and mod.levels > 0 and
            4 <= len(mesh.vertices) <= 65 ** 2 and len(mesh.edges) <= 2 * 64 * 65 and
            1 <= len(mesh.polygons) <= 64 ** 2 and len(mesh.loops) == 4 * len(mesh.polygons))


def _grid(mesh):
    invalid = _Issue('Use one consistently wound rectangular quad grid without holes, up to 65 × 65 points',
                     '需单片无孔、绕序一致的矩形四边网格，每向最多 65 点')
    degree = [0] * len(mesh.vertices)
    edges = set()
    for edge in mesh.edges:
        a, b = edge.vertices
        edges.add((min(a, b), max(a, b)))
        degree[a] += 1
        degree[b] += 1
    corners = [i for i, val in enumerate(degree) if val == 2]
    if (len(corners) != 4 or len(edges) != len(mesh.edges) or
            any(d not in {2, 3, 4} for d in degree)):
        raise invalid

    # A directed edge determines the other two vertices of exactly one face.
    opposite = {}
    for poly in mesh.polygons:
        face = tuple(poly.vertices)
        if len(face) != 4 or len(set(face)) != 4:
            raise invalid
        for i in range(4):
            a, b, c, d = face[i:] + face[:i]
            if (a, b) in opposite:
                raise invalid
            opposite[a, b] = c, d
    if {(min(a, b), max(a, b)) for a, b in opposite} != edges:
        raise invalid

    # Native DL_SURF faces walk +V then +U. Start at a true boundary corner.
    a = corners[0]
    outgoing = [b for start, b in opposite if start == a]
    if len(outgoing) != 1:
        raise invalid
    b = outgoing[0]
    first = [a]
    while (a, b) in opposite:
        b, a = opposite[a, b]
        if a in first or len(first) == 65:
            raise invalid
        first.append(a)
    rows = [first]
    seen = set(first)
    while (rows[-1][1], rows[-1][0]) in opposite:
        if len(rows) == 65:
            raise invalid
        row = []
        for left, right in zip(rows[-1], rows[-1][1:]):
            pair = opposite.get((right, left))
            if pair is None or (row and row[-1] != pair[0]):
                raise invalid
            if not row:
                row.append(pair[0])
            row.append(pair[1])
        if len(set(row)) != len(row) or not seen.isdisjoint(row):
            raise invalid
        seen.update(row)
        rows.append(row)
    if (len(seen) != len(degree) or (len(rows) - 1) * (len(first) - 1) != len(mesh.polygons)):
        raise invalid
    return tuple(tuple(row) for row in rows)


def _read(context):
    if not _allowed(context):
        raise _Issue('Select one static mesh with only an active Catmull-Clark modifier',
                     '请选择一个仅启用一项 Catmull-Clark 修改器的静态网格')
    obj = context.active_object
    mesh = obj.data
    for name in ('crease_edge', 'crease_vert'):
        attr = mesh.attributes.get(name)
        if attr is not None and (attr.data_type != 'FLOAT' or any(item.value != 0 for item in attr.data)):
            raise _Issue('Creases cannot be represented by this single patch', '单片曲面无法保留此笼上的折痕')
    if any(elem.hide for seq in (mesh.vertices, mesh.edges, mesh.polygons) for elem in seq):
        raise _Issue('Reveal all control geometry first', '请先显示全部控制笼元素')
    matrix = obj.matrix_world.copy()
    if not matrix.to_3x3().determinant() > 1e-12:
        raise _Issue('Use a non-mirrored, invertible transform', '请使用可逆的非镜像变换')
    grid = _grid(mesh)
    net = [[mesh.vertices[i].co.copy() for i in row] for row in grid]
    points = [matrix @ p for row in net for p in row]
    extents = [max(axis) - min(axis) for axis in zip(*points)]
    if (not all(isfinite(x) for p in points for x in p) or not 1e-6 <= max(extents) <= 1e7 or
            not surface_rails._regular(net)):
        raise _Issue('Cannot confirm a regular patch. Check for folds or collapsed edges',
                     '无法确认规则面片，请检查折叠或塌缩边')
    rows = tuple(tuple((tuple(p), 1.0) for p in row) for row in net)
    mod = obj.modifiers[0]
    stamp = (context.scene.session_uid, context.collection.session_uid,
             context.view_layer.active_layer_collection.as_pointer(), obj.session_uid, obj.name,
             smooth_display._signature(obj, mod), tuple(map(tuple, matrix)), grid, rows)
    return obj, stamp, rows, extents[0], extents[0] + 0.1 * max(extents)


class MESH_OT_axismeld_subdiv_surface_copy(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_subdiv_surface_copy'
    bl_label = 'Subdivision Cage to Approximate NURBS Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    offset: FloatProperty(min=0, max=2e7, precision=6, subtype='DISTANCE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.space_data, 'type', '') == 'VIEW_3D'

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        self._token = runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            obj, self._stamp, rows, self._width, self.offset = _read(context)
        except _Issue as exc:
            self.report({'WARNING'}, _t(context, *exc.args))
            return {'CANCELLED'}
        self._summary = f'{obj.name} · {len(rows[0])} × {len(rows)}'
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, self.bl_label, '细分笼转近似 NURBS 副本'), width=420, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.label(text=self._summary, translate=False)
        layout.prop(self, 'offset', text=_t(context, 'World +X Offset', '世界 +X 偏移'), translate=False)
        if self.offset <= self._width:
            layout.label(text=_t(context, 'Zero keeps the original position. Surfaces may overlap.',
                                 '零偏移保留原位，副本可能与原件重叠。'), translate=False, icon='INFO')
        layout.label(text=_t(context, 'Both edges and interior can differ from the subdivided mesh.',
                             '曲面边界和内部都可能偏离细分结果。'), translate=False)
        layout.label(text=_t(context, 'Keep the source. Exclude the NURBS copy from rendering.',
                             '保留原件，NURBS 副本不参与渲染。'), translate=False)

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            ctx = bpy.context
            try:
                obj, stamp, rows, _, _ = _read(ctx)
                if stamp != getattr(self, '_stamp', None) or not isfinite(self.offset):
                    raise _Issue('Inputs changed. Reopen the command', '输入已变化，请重新打开命令')
                if any(o.mode == 'EDIT' or (o.type == 'SURFACE' and o.select_get(view_layer=ctx.view_layer))
                       for o in ctx.view_layer.objects):
                    raise _Issue('Leave Edit Mode and deselect other surfaces', '请退出编辑模式并取消其他曲面的选择')
                matrix = obj.matrix_world.copy()
                matrix[0][3] += self.offset
                inputs = ((obj,), (min(4, len(rows[0])), True), rows)
                return surface_loft.build_rows(self, ctx, inputs, 'NURBS Cage Copy',
                                               v_order=min(4, len(rows)), preview_matrix=matrix)
            except _Issue as exc:
                self.report({'WARNING'}, _t(ctx, *exc.args))
        return {'CANCELLED'}


COMMAND_POLLS = {'surface.from_subdiv': _allowed, 'surface.from_subdiv.options': _allowed}
classes = (MESH_OT_axismeld_subdiv_surface_copy,)
