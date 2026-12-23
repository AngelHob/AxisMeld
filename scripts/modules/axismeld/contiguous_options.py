# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-shot settings for the native contiguous edge selector."""

from hashlib import sha256
from math import radians
from struct import Struct

import bmesh
import bpy
from bpy.props import FloatProperty, IntProperty
from bpy.types import Operator

from .cleanup_selection import _text


def _source(context):
    obj = context.edit_object
    view = context.space_data
    if (context.mode != 'EDIT_MESH' or getattr(view, 'type', '') != 'VIEW_3D' or
            not obj or context.active_object != obj or tuple(context.objects_in_mode) != (obj,) or
            tuple(context.tool_settings.mesh_select_mode) != (False, True, False) or
            not bpy.ops.mesh.axismeld_contiguous_edges.poll()):
        return None
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            view.as_pointer(), context.scene.session_uid, context.view_layer.as_pointer(),
            obj.session_uid, obj.data.session_uid, getattr(view, 'axismeld_isolate_session', 0))


def _snapshot(context):
    source = _source(context)
    if not source:
        return None
    bm = bmesh.from_edit_mesh(context.edit_object.data)
    if bm.select_mode != {'EDGE'} or any(item.hide for seq in (bm.verts, bm.edges, bm.faces) for item in seq):
        return None
    # No persistent BMesh references or writable element indices.
    selected = sha256()
    pack = Struct('<I6f').pack
    for i, edge in enumerate(bm.edges):
        if edge.select:
            a, b = edge.verts
            selected.update(pack(i, *a.co, *b.co))
    return source, len(bm.verts), len(bm.edges), len(bm.faces), selected.digest()


class MESH_OT_axismeld_contiguous_options(Operator):
    bl_idname = 'mesh.axismeld_contiguous_options'
    bl_label = 'Contiguous Edges Options'
    bl_options = {'INTERNAL', 'UNDO'}

    tangent: FloatProperty(default=30, min=0, max=180, options={'SKIP_SAVE'})
    spatial: FloatProperty(default=90, min=0, max=180, options={'SKIP_SAVE'})
    distance: IntProperty(default=0, min=0, max=100000, soft_max=50, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _source(context) is not None

    def invoke(self, context, event):
        self._original = _snapshot(context)
        if self._original is None:
            self.report({'WARNING'}, _text(context, 'Select one edge chain on a fully visible mesh',
                                           '请在完全显示的网格中选择一条开放边链'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=410, title=_text(context, 'Contiguous Edges Options', '连续边选项'),
            confirm_text=_text(context, 'Select', '选择'), translate=False)

    def draw(self, context):
        layout = self.layout
        for key, en, zh in (
                ('tangent', 'Max Tangent Plane Angle (°)', '切平面最大转角 (°)'),
                ('spatial', 'Max Local 3D Angle (°)', '局部空间最大转角 (°)'),
                ('distance', 'Edges per End', '每端边数')):
            layout.prop(self, key, text=_text(context, en, zh), translate=False)
        layout.label(text=_text(context, 'For this selection only. Zero edges means unlimited',
                                '仅本次选择生效，边数为 0 表示不限制距离'), translate=False)

    def execute(self, context):
        if not getattr(self, '_original', None) or _snapshot(context) != self._original:
            self.report({'WARNING'}, _text(context, 'Mesh or edge selection changed', '网格或边选择已变化'))
            return {'CANCELLED'}
        return bpy.ops.mesh.axismeld_contiguous_edges(
            'EXEC_DEFAULT', False, max_2d_angle=radians(self.tangent),
            max_3d_angle=radians(self.spatial), edge_distance=self.distance)


classes = (MESH_OT_axismeld_contiguous_options,)
