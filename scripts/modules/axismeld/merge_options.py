# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use the same native local distance and centroid policy for PolyMerge and its option box."""

from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, FloatProperty

from . import component_options_preview as preview, edit_session
from .custom_axis import text
from .modeling_schema import NativeCall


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
    return preview.snapshot(context, COMMAND)


def _merge_plan(context, threshold, use_centroid):
    """Native find/weld on detached points in edit iteration order, never on the live mesh."""
    if not isfinite(threshold):
        return preview.Preview(text(context, 'Choose a finite merge distance.', '请输入有效的合并距离。'))
    if sum(obj.data.total_vert_sel for obj in context.objects_in_mode_unique_data) > preview.LIMIT:
        return preview.unavailable(context)
    points, targets = [], []
    meshes = removed = 0
    for obj in context.objects_in_mode_unique_data:
        if obj.data.total_vert_sel < 2:
            continue
        bm = bmesh.from_edit_mesh(obj.data)
        selected = [v for v in bm.verts if v.select]
        if any(v.hide or not all(map(isfinite, v.co)) for v in selected):
            return preview.Preview(text(context, 'Check for hidden or invalid selected vertices.',
                                        '请检查选区内的隐藏点或无效坐标。'))
        probe = bmesh.new()
        try:
            verts = [probe.verts.new(v.co) for v in selected]
            mapping = bmesh.ops.find_doubles(probe, verts=verts, dist=threshold)['targetmap']
            if not mapping:
                continue
            meshes += 1
            removed += len(mapping)
            survivors = set(mapping.values())
            affected = [v for v, copy in zip(selected, verts) if copy in mapping or copy in survivors]
            if reason := edit_session.protection(context, target=obj.data, affected=affected):
                return preview.Preview(reason)
            world = obj.matrix_world
            points.extend(world @ v.co for v in affected)
            for v in survivors:
                v.select = True
            bmesh.ops.weld_verts(probe, targetmap=mapping, use_centroid=use_centroid)
            targets.extend(world @ v.co for v in probe.verts if v.select)
        finally:
            probe.free()
    if not removed:
        return preview.Preview(text(context, 'No matches at this distance.', '此距离内没有可合并的选点。'))
    count = len(points)
    if count != len(targets) + removed:
        return preview.unavailable(context)
    return preview.Preview(text(context, f'Meshes {meshes}    Affected {count} → {len(targets)}    Remove {removed}',
                                f'网格 {meshes}    涉及顶点 {count} → {len(targets)}    移除 {removed}'),
                           points=tuple(points), targets=tuple(targets))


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
        mapping = bmesh.ops.find_doubles(bm, verts=verts, dist=threshold)['targetmap']
        if mapping:
            found = True
            affected = set(mapping).union(mapping.values())
            if reason := edit_session.protection(context, target=obj.data, affected=affected):
                return reason
    if not found:
        return text(context, 'No selected vertices within the merge distance on the same mesh.',
                    '同一网格的选中顶点之间没有满足合并距离的点对。')
    return ''


class MESH_OT_axismeld_merge_options(preview.Dialog, bpy.types.Operator):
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
        return self.open_preview(context, width=440)

    def _settings(self):
        return _settings

    def _snapshot(self, context):
        return _snapshot(context) if self.poll(context) else None

    def _plan(self, context):
        return _merge_plan(context, self.threshold, self.use_centroid)

    def draw(self, context):
        if edit_session.draw_actions(context, self.layout, self):
            return
        self.layout.prop(self, 'threshold')
        self.layout.prop(self, 'use_centroid')
        self.layout.label(text=text(context, 'Distance is measured in each mesh’s local space.',
                                    '按每个网格的局部坐标计算距离。'), translate=False)
        self.draw_summary()

    def _submit(self, ctx, settings):
        if not isfinite(self.threshold):
            self.report({'WARNING'}, text(ctx, 'Choose a finite merge distance.', '请输入有效的合并距离。'))
            return {'CANCELLED'}
        values = dict(threshold=self.threshold, use_centroid=self.use_centroid)
        if self.operation == 'SAVE':
            settings.remember(**values)
            return {'FINISHED'}
        if reason := problem(ctx, self.threshold):
            self.report({'INFO'}, reason)
            return {'CANCELLED'}
        if not edit_session.safe_indices(ctx, merge=True):
            return {'CANCELLED'}
        before = sum(len(bmesh.from_edit_mesh(obj.data).verts) for obj in ctx.objects_in_mode_unique_data)
        result = bpy.ops.mesh.remove_doubles('EXEC_DEFAULT', True, **values)
        if result == {'FINISHED'} and settings.current(self):
            after = sum(len(bmesh.from_edit_mesh(obj.data).verts) for obj in ctx.objects_in_mode_unique_data)
            if after >= before:
                return {'CANCELLED'}
            settings.remember(**values)
        return result
