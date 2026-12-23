# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Persistent native crease drag and selection-only numerical crease editing."""
from array import array
from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty

from . import crease_sets, menubar_runtime, set_management
from .cleanup_selection import _text

TOOL = 'builtin.axismeld_crease'
_ERRORS = crease_sets._ERRORS + (ArithmeticError, MemoryError)


def _domain(context):
    return crease_sets._MODE.get(tuple(context.tool_settings.mesh_select_mode))


def can_activate(context):
    obj, view = context.edit_object, context.space_data
    return bool(context.mode == 'EDIT_MESH' and obj and obj == context.active_object and
                getattr(view, 'type', '') == 'VIEW_3D' and not view.local_view and
                not context.preferences.view.use_axismeld_blender_ui and
                context.workspace.get('axismeld_maya_layout') == 1 and
                tuple(context.objects_in_mode) == (obj,) and obj.data.users == 1 and
                obj.visible_get(view_layer=context.view_layer, viewport=view) and
                set_management.writable(obj) and set_management.writable(obj.data))


def can_edit(context, domain):
    if domain not in crease_sets._ATTR or domain != _domain(context) or not can_activate(context):
        return False
    mesh = context.edit_object.data
    attr = mesh.attributes.get(crease_sets._ATTR[domain])
    return bool((mesh.total_vert_sel if domain == 'POINT' else mesh.total_edge_sel) and
                (attr is None or (attr.domain == domain and attr.data_type == 'FLOAT')))


def _tool_properties(context):
    tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    if not tool or tool.idname != TOOL:
        raise ValueError
    return tool.operator_properties('mesh.axismeld_crease_drag')


def _settings(context, domain):
    props = _tool_properties(context)
    return props.relative_mode, domain == 'EDGE' and props.extend_selection


def _connected_edges(seeds, layer):
    # Preserve the seeds as a prefix even if two selections cover the same chain.
    ordered = list(seeds)
    seen = set(seeds)
    visited = set()
    for edge in ordered:
        for vert in edge.verts:
            if vert.hide:
                raise ValueError
            if vert in visited:
                continue
            visited.add(vert)
            for other in vert.link_edges:
                if other in seen or other.hide or other.other_vert(vert).hide:
                    continue
                seen.add(other)
                if other[layer] > 0:
                    ordered.append(other)
    return tuple(ordered)


def _capture(context, domain, extend=False):
    if not can_edit(context, domain):
        raise ValueError
    obj = context.edit_object
    mesh = obj.data
    bm = bmesh.from_edit_mesh(mesh)
    seq = bm.verts if domain == 'POINT' else bm.edges
    name = crease_sets._ATTR[domain]
    layer = seq.layers.float.get(name)
    if (layer is None) != (mesh.attributes.get(name) is None):
        raise ValueError
    selected = tuple(item for item in seq if item.select and not item.hide)
    if not selected or len(selected) != (mesh.total_vert_sel if domain == 'POINT' else mesh.total_edge_sel):
        raise ValueError
    seed_count = len(selected)
    if extend and domain == 'EDGE' and layer is not None:
        selected = _connected_edges(selected, layer)
    weights = (array('f', (item[layer] for item in selected)) if layer is not None else
               array('f', [0]) * len(selected))
    if not all(0 <= v <= 1 for v in weights):
        raise ValueError
    identity = (obj.session_uid, mesh.session_uid, context.space_data.as_pointer(), domain,
                len(bm.verts), len(bm.edges), len(bm.faces), layer is not None, seed_count)
    return identity, selected, weights


def _write(mesh, domain, items, before, after):
    bm = bmesh.from_edit_mesh(mesh)
    seq = bm.verts if domain == 'POINT' else bm.edges
    name = crease_sets._ATTR[domain]
    active = getattr(mesh.attributes.active, 'name', None)
    layer = seq.layers.float.get(name)
    created = layer is None
    if created:
        # A new custom-data layer invalidates the Python wrappers for the selected
        # elements. Topology cannot change inside this synchronous layer allocation.
        seq.index_update()
        indices = array('I', (item.index for item in items))
        layer = seq.layers.float.new(name)
    try:
        if created:
            seq.ensure_lookup_table()
            items = (seq[i] for i in indices)
        if layer.name != name:
            raise ValueError
        for item, value in zip(items, after):
            item[layer] = value
        crease_sets._flush(mesh, active)
    except _ERRORS:
        try:
            if created:
                seq.layers.float.remove(layer)
            else:
                for item, value in zip(items, before):
                    item[layer] = value
            crease_sets._flush(mesh, active)
        except _ERRORS:
            return False
        raise
    return True


def draw_settings(context, layout):
    domain = _domain(context)
    if not domain:
        layout.label(text=_text(context, 'Use vertex or edge mode', '请切换到点或边模式'), translate=False)
        return
    try:
        props = _tool_properties(context)
    except _ERRORS:
        return
    header = context.region.type == 'TOOL_HEADER'
    # One control, shared with the marking menu. Off means an absolute weight.
    layout.prop(props, 'relative_mode', text=_text(context, 'Relative Mode', '相对模式'), translate=False)
    if domain == 'EDGE':
        label = (_text(context, 'Extend', '扩展') if header else
                 _text(context, 'Extend to Creased Edges', '扩展到相连折痕边'))
        layout.prop(props, 'extend_selection', text=label, translate=False)
    row = layout.row(align=True)
    row.operator_context = 'INVOKE_DEFAULT'
    label = (_text(context, 'Vertex Crease…', '点折痕…') if domain == 'POINT' else
             _text(context, 'Edge Crease…', '边折痕…'))
    op = row.operator('mesh.axismeld_crease_components', text=label, translate=False,
                      icon='VERTEX_CREASE' if domain == 'POINT' else 'EDGE_CREASE')
    op.domain = domain
    op.from_tool = True
    if not header:
        layout.label(text=_text(context, 'MMB drag · Weight 0–1', '中键拖动 · 权重 0–1'), translate=False)


class MESH_OT_axismeld_crease_drag(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_crease_drag'
    bl_label = 'Adjust Selected Creases'
    bl_options = {'INTERNAL'}

    relative_mode: BoolProperty(name='Relative Mode', default=False)
    extend_selection: BoolProperty(name='Extend to Creased Edges', default=False)

    @classmethod
    def poll(cls, context):
        if not can_activate(context) or not context.region or context.region.type != 'WINDOW':
            return False
        tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        return bool(tool and tool.idname == TOOL)

    def invoke(self, context, event):
        domain = _domain(context)
        if context.tool_settings.use_proportional_edit or not can_edit(context, domain):
            self.report({'WARNING'}, _text(context, 'Select vertices or edges and turn off proportional editing',
                                          '请选择点或边，并关闭比例编辑'))
            return {'CANCELLED'}
        try:
            relative, extend = _settings(context, domain)
            _capture(context, domain, extend)
            op = bpy.ops.transform.vert_crease if domain == 'POINT' else bpy.ops.transform.edge_crease
            result = op('INVOKE_DEFAULT', True,
                        axismeld_crease_mode='RELATIVE' if relative else 'ABSOLUTE',
                        axismeld_extend_selection=extend, release_confirm=True)
        except _ERRORS:
            return {'CANCELLED'}
        # The native transform owns the modal handler and undo step.
        return {'FINISHED'} if result & {'RUNNING_MODAL', 'FINISHED'} else {'CANCELLED'}


class MESH_OT_axismeld_crease_components(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_crease_components'
    bl_label = 'Selected Component Creases'
    bl_options = {'INTERNAL', 'UNDO'}

    domain: EnumProperty(items=(('POINT', 'Vertices', ''), ('EDGE', 'Edges', '')),
                         options={'SKIP_SAVE', 'HIDDEN'})
    from_tool: BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})
    relative: BoolProperty(options={'SKIP_SAVE'})
    weight: FloatProperty(min=0, max=1, default=0.5, precision=4, options={'SKIP_SAVE'})
    delta: FloatProperty(min=-1, max=1, precision=4, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(context.mode == 'EDIT_MESH' and context.edit_object and _domain(context))

    def _reject(self, context):
        self.report({'WARNING'}, _text(context, 'Check mesh, selection and crease layer',
                                      '请检查网格、选区和折痕层'))
        return {'CANCELLED'}

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        source = menubar_runtime._from_token(context, self._token, True)
        toolkit = getattr(context, 'axismeld_toolkit_crease_source', None)
        if not source or (toolkit is not None and (toolkit != self._token or source.area != context.area)):
            return self._reject(context)
        try:
            with menubar_runtime._override(source):
                self._tool_state = _settings(context, self.domain) if self.from_tool else None
                self._extend = False
                if self._tool_state is not None:
                    self.relative, self._extend = self._tool_state
                self._state = _capture(context, self.domain, self._extend)
        except _ERRORS:
            return self._reject(context)
        values = self._state[2]
        self._range = min(values), max(values)
        if self._range[0] == self._range[1]:
            self.weight = values[0]
        title = (_text(context, 'Vertex Crease', '点折痕') if self.domain == 'POINT' else
                 _text(context, 'Edge Crease', '边折痕'))
        return context.window_manager.invoke_props_dialog(
            self, width=360, title=title, confirm_text=_text(context, 'Apply', '应用'), translate=False)

    def draw(self, context):
        ui = self.layout
        lo, hi = self._range
        label = (_text(context, 'Edges including connected creases', '影响边数（含相连折痕边）')
                 if self._extend else _text(context, 'Selected / current weights', '选中数量 / 当前权重'))
        ui.label(text=label + f'   {len(self._state[2])}   {lo:.4g} – {hi:.4g}', translate=False)
        ui.prop(self, 'relative', text=_text(context, 'Adjust each value', '逐项增减'), translate=False)
        if self.relative:
            ui.prop(self, 'delta', text=_text(context, 'Delta', '增量'), translate=False)
            ui.label(text=_text(context, 'Clamp results to 0–1', '结果限制在 0 到 1'), translate=False)
        else:
            ui.prop(self, 'weight', text=_text(context, 'Replace with', '替换为'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source or not isfinite(self.weight) or not isfinite(self.delta):
            return self._reject(context)
        try:
            with menubar_runtime._override(source):
                if self._tool_state is not None and _settings(context, self.domain) != self._tool_state:
                    return self._reject(context)
                current = _capture(context, self.domain, self._extend)
                if current != self._state:
                    return self._reject(context)
                _, items, values = current
                result = (array('f', (min(1, max(0, v + self.delta)) for v in values))
                          if self.relative else array('f', [self.weight]) * len(values))
                if result == values:
                    self.report({'INFO'}, _text(context, 'Weights unchanged', '权重未改变'))
                    return {'CANCELLED'}
                if not _write(context.edit_object.data, self.domain, items, values, result):
                    self.report({'WARNING'}, _text(context, 'Incomplete crease edit. Undo to restore',
                                                  '折痕修改未完成，请撤销恢复'))
                return {'FINISHED'}
        except _ERRORS:
            return self._reject(context)


classes = (MESH_OT_axismeld_crease_drag, MESH_OT_axismeld_crease_components)
