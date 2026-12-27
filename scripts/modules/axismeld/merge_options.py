# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use the same native local distance and centroid policy for PolyMerge and its option box."""

from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, FloatProperty

from . import edit_session, menubar_runtime
from .custom_axis import text
from .modeling_schema import NativeCall
from .normal_options import selection_signature


COMMAND = 'mesh.merge_distance'
_settings = edit_session.Settings()


def saved_call():
    values = _settings.values
    if values is not None:
        return NativeCall('mesh.remove_doubles', ('EDIT_MESH',), tuple(values.items()))
    return None


def _snapshot(context):
    from . import modeling_adapter

    if not modeling_adapter.available(context, COMMAND)[0]:
        return None
    selection = selection_signature(context, COMMAND)
    if not selection:
        return None
    # Reopening with the same selection flags after moving a vertex can yield
    # a different set of welds. Retain only a fingerprint of those coordinates.
    positions = []
    for obj in context.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        stamp = hash(bm)
        for vert in bm.verts:
            if vert.select:
                stamp = hash((stamp, hash(vert), tuple(vert.co)))
        positions.append((obj.data.session_uid, stamp))
    return selection, tuple(sorted(positions))


def problem(context, threshold):
    """Probe only on execution. Blender returns FINISHED even for zero welds."""
    if not isfinite(threshold):
        return text(context, 'Choose a finite merge distance.', '请输入有效的合并距离。')
    found = False
    for obj in context.objects_in_mode_unique_data:
        if obj.data.total_vert_sel < 2:
            continue
        bm = bmesh.from_edit_mesh(obj.data)
        verts = [v for v in bm.verts if v.select]
        if any(v.hide or not all(map(isfinite, v.co)) for v in verts):
            return text(context, 'Check for hidden or invalid selected vertices.', '请检查选区内的隐藏点或无效坐标。')
        if not found and len(verts) > 1:
            found = bool(bmesh.ops.find_doubles(bm, verts=verts, dist=threshold)['targetmap'])
    if not found:
        return text(context, 'No selected vertices within the merge distance on the same mesh.',
                    '同一网格的选中顶点之间没有满足合并距离的点对。')
    return ''


class MESH_OT_axismeld_merge_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_merge_options'
    bl_label = 'Merge by Distance Options'
    bl_options = {'INTERNAL'}

    operation: edit_session.operation_property()
    # Match MESH_OT_remove_doubles, including its single-precision lower bound.
    threshold: FloatProperty(name='Merge Distance', default=0.0001, min=0.000001, max=50.0,
                             precision=6, subtype='DISTANCE', options={'SKIP_SAVE'})
    use_centroid: BoolProperty(name='Use Centroid', default=True, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        view = context.space_data
        return (context.mode == 'EDIT_MESH' and getattr(view, 'type', None) == 'VIEW_3D' and
                not (view.local_view is not None and view.axismeld_isolate_counts()) and
                bpy.ops.mesh.remove_doubles.poll())

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        self._stamp = _snapshot(context)
        if not self._source or not self._stamp:
            return {'CANCELLED'}
        _settings.begin(self)
        return context.window_manager.invoke_props_dialog(self, width=440)

    def draw(self, context):
        if edit_session.draw_actions(context, self.layout, self):
            return
        self.layout.prop(self, 'threshold')
        self.layout.prop(self, 'use_centroid')
        self.layout.label(text=text(context, 'Distance is measured in each mesh’s local space.',
                                    '按每个网格的局部坐标计算距离。'), translate=False)

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner:
            return {'CANCELLED'}
        self._source = ''
        with menubar_runtime._override(owner):
            ctx = bpy.context
            if not _settings.current(self) or not self.poll(ctx) or _snapshot(ctx) != self._stamp:
                self.report({'WARNING'}, text(ctx, 'Selection or settings changed. Reopen the options.',
                                              '选区或设置已变化，请重新打开选项。'))
                return {'CANCELLED'}
            if self.operation == 'RESET':
                _settings.reset()
                return {'FINISHED'}
            if not isfinite(self.threshold):
                self.report({'WARNING'}, text(ctx, 'Choose a finite merge distance.', '请输入有效的合并距离。'))
                return {'CANCELLED'}
            values = dict(threshold=self.threshold, use_centroid=self.use_centroid)
            if self.operation == 'SAVE':
                _settings.remember(**values)
                return {'FINISHED'}
            if reason := problem(ctx, self.threshold):
                self.report({'INFO'}, reason)
                return {'CANCELLED'}
            if not edit_session.safe_indices(ctx):
                return {'CANCELLED'}
            result = bpy.ops.mesh.remove_doubles('EXEC_DEFAULT', True, **values)
            if result == {'FINISHED'} and _settings.current(self):
                _settings.remember(**values)
            return result
