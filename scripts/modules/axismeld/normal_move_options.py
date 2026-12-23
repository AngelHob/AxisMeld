# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed numeric Shrink/Fatten for a single mesh selection."""

from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, FloatProperty

from .custom_axis import text
from .transform_components import _eligible

_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)


def _allowed(context):
    try:
        return (_eligible(context) and not context.tool_settings.use_transform_correct_face_attributes
                and not context.screen.is_animation_playing and not context.edit_object.hide_select
                and context.edit_object.visible_get(viewport=context.space_data)
                and bpy.ops.transform.shrink_fatten.poll())
    except _ERRORS:
        return False


def _capture(context):
    from .menubar_runtime import source_token

    token = source_token(context)
    if not token or not _allowed(context):
        raise ValueError
    obj = context.edit_object
    mesh = obj.data
    bm = bmesh.from_edit_mesh(mesh)
    domain = tuple(context.tool_settings.mesh_select_mode).index(True)
    elements = tuple(item for item in (bm.verts, bm.edges, bm.faces)[domain] if item.select)
    if not elements or any(item.hide for item in elements):
        raise ValueError
    verts = set(elements) if not domain else {v for item in elements for v in item.verts}
    if len(verts) != mesh.total_vert_sel:
        raise ValueError
    points = {}
    for v in verts:
        if (v.hide or not v.select or not v.link_faces or
                any(e.hide for e in v.link_edges) or any(f.hide for f in v.link_faces) or
                not 1e-20 < v.normal.length_squared < float('inf') or not all(map(isfinite, v.co))):
            raise ValueError
        points[v] = (tuple(v.co), tuple(v.normal))
    return (token, context.workspace.session_uid, obj.session_uid, mesh.session_uid,
            len(bm.verts), len(bm.edges), len(bm.faces), domain, elements, points)


class MESH_OT_axismeld_normal_move_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_normal_move_options'
    bl_label = 'Move Along Normals Options'
    bl_options = {'INTERNAL', 'UNDO'}

    distance: FloatProperty(name='Local Offset', subtype='DISTANCE', unit='LENGTH',
                            default=0.01, precision=4, options={'SKIP_SAVE'})
    even: BoolProperty(name='Even Thickness', default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp = _capture(context)
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Select visible mesh components with valid normals.',
                                          '请选择法线有效且邻接可见的网格组件。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=350, title=text(context, self.bl_label, '沿法线移动选项'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'distance', text=text(context, 'Local Offset', '局部偏移'), translate=False)
        layout.prop(self, 'even', text=text(context, 'Even Thickness', '均匀厚度'), translate=False)
        layout.label(text=text(context, 'Positive follows normals. Shared vertices affect adjacent faces.',
                               '正值顺法线。共用顶点会影响相邻面。'), icon='INFO', translate=False)

    def execute(self, context):
        from . import menubar_runtime

        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not self.distance or not isfinite(self.distance):
            self.report({'WARNING'}, text(context, 'Enter a finite nonzero offset.', '请输入有限的非零偏移。'))
            return {'CANCELLED'}
        source = stamp and menubar_runtime._from_token(context, stamp[0], True)
        if source:
            with menubar_runtime._override(source):
                try:
                    valid = _capture(bpy.context) == stamp
                except _ERRORS:
                    valid = False
                if valid:
                    return bpy.ops.transform.shrink_fatten(
                        'EXEC_DEFAULT', value=self.distance, use_even_offset=self.even,
                        mirror=False, use_proportional_edit=False, snap=False)
        self.report({'WARNING'}, text(context, 'View or mesh selection changed. Confirm again.',
                                      '视图或网格选区已改变，请重新确认。'))
        return {'CANCELLED'}


COMMAND_POLLS = {'transform.shrink_fatten.options': _allowed}
classes = (MESH_OT_axismeld_normal_move_options,)
