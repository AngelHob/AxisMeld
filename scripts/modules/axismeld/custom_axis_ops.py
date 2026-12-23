# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicit naming for per-tool custom orientations. The native child owns undo."""
import unicodedata

import bmesh
import bpy

from . import custom_axis as axis
from .menubar_runtime import source_token


def _snapshot(context, command):
    if command not in axis.COMMANDS or command.endswith(('.custom', '.reset')):
        return None
    if not axis.available(context, command)[0]:
        return None
    _, tool, action = command.split('.')
    token = source_token(context)
    if not token:
        return None
    ob = context.active_object
    slot = context.scene.transform_orientation_slots[axis.SLOTS[tool]]
    stamp = (command, token, context.scene.session_uid, ob.session_uid,
             ob.data.session_uid if ob.data else 0, tuple(map(tuple, ob.matrix_world)),
             slot.use, slot.type)
    if action == 'live':
        target = axis._source(context, action)
        if target is None:
            return None
        return stamp + (target.session_uid, target.data.session_uid, target.name,
                        tuple(map(tuple, target.matrix_world)))
    if action == 'object':
        return stamp
    if action == 'point':
        pair = axis.ordered_pair(ob)
        return stamp + tuple((hash(v), tuple(v.co)) for v in pair) if pair else None
    mesh = bmesh.from_edit_mesh(ob.data)
    elements = {'component': mesh.verts, 'edge': mesh.edges, 'face': mesh.faces}[action]
    item = next((element for element in elements if element.select), None)
    if item is None or item.hide:
        return None
    if action == 'component':
        if not item.link_faces or item.normal.length < 1e-7:
            return None
        verts = (item,)
    else:
        verts = item.verts
        if action == 'edge' and not item.calc_length():
            return None
        if action == 'face' and (not item.calc_area() or len(verts) != ob.data.total_vert_sel or
                                 len(verts) != ob.data.total_edge_sel or
                                 any(edge.hide or not edge.select for edge in item.edges)):
            return None
    if any(v.hide or not v.select for v in verts):
        return None
    return stamp + (hash(item), tuple(item.normal) if action == 'face' else (),
                    tuple((hash(v), tuple(v.co), tuple(v.normal)) for v in verts))


class TRANSFORM_OT_axismeld_custom_axis_name(bpy.types.Operator):
    bl_idname = "transform.axismeld_custom_axis_name"
    bl_label = "Create Custom Orientation"
    bl_options = {'INTERNAL'}

    command: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    name: bpy.props.StringProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._stamp = _snapshot(context, self.command)
        if self._stamp is None:
            self.report({'WARNING'}, axis.text(context, 'Select a valid orientation source',
                                                '请选择有效的方向来源'))
            return {'CANCELLED'}
        self.name = ''
        return context.window_manager.invoke_props_dialog(
            self, width=350, title=axis.label(context, self.command), translate=False)

    def draw(self, context):
        self.layout.label(text=axis.hint(context, self.command), translate=False)
        self.layout.prop(self, 'name', text=axis.text(context, 'New Name', '新名称'), translate=False)

    def execute(self, context):
        if not getattr(self, '_stamp', None) or self._stamp != _snapshot(context, self.command):
            self.report({'WARNING'}, axis.text(context, 'Orientation source or tool slot changed',
                                                '方向来源或工具槽已改变'))
            return {'CANCELLED'}
        name = self.name
        if (not name or name.strip() != name or len(name.encode('utf-8')) > 63 or
                any(unicodedata.category(c).startswith('C') for c in name)):
            self.report({'WARNING'}, axis.text(context, 'Enter a new name up to 63 UTF-8 bytes',
                                                '请输入新名称，最多 63 个 UTF-8 字节'))
            return {'CANCELLED'}
        try:
            return bpy.ops.transform.axismeld_create_orientation(
                'EXEC_DEFAULT', True, slot=axis.SLOTS[self.command.split('.')[1]], name=name,
                toward_point=self.command.endswith('.point'), from_live_object=self.command.endswith('.live'))
        except RuntimeError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}


classes = (TRANSFORM_OT_axismeld_custom_axis_name,)
