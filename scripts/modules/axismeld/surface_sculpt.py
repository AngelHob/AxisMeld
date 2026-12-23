# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Sculpt an independent tessellation, never the original surface."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty

from . import surface_seams

# Blender tracks exactly one AxisMeld paint owner. No references to removed IDs.
_return = None
_ERRORS = (AttributeError, ArithmeticError, MemoryError, ReferenceError, RuntimeError, TypeError, ValueError)


def forget():
    global _return
    _return = None


def _identity(context, obj):
    return (context.window.as_pointer(), context.screen.session_uid, context.workspace.session_uid,
            context.scene.session_uid, context.view_layer.as_pointer(), context.space_data.as_pointer(),
            obj.session_uid, obj.data.session_uid)


def _only(context, obj):
    layer = context.view_layer
    return (layer.objects.active == obj and context.active_object == obj and
            all(item.select_get(view_layer=layer) == (item == obj) for item in layer.objects))


def restore(context, obj):
    # Called only on successful exit via paint_return.switch after its native owner check.
    target = _return
    forget()
    if not target:
        return
    try:
        if (context.mode != 'OBJECT' or context.space_data.local_view or
                target[0] != _identity(context, obj) or not _only(context, obj)):
            return
        source = next((item for item in context.selectable_objects
                       if item.session_uid == target[1] and item.type == 'SURFACE' and
                       item.data.session_uid == target[2]), None)
        layer = context.view_layer
        if (not source or source.mode != 'OBJECT' or
                not source.visible_get(view_layer=layer, viewport=context.space_data)):
            return
        source.select_set(True, view_layer=layer)
        if source.select_get(view_layer=layer):
            layer.objects.active = source
            obj.select_set(False, view_layer=layer)
    except _ERRORS:
        # Selection restoration must never restart a completed sculpt session.
        return


def _allowed(context):
    from .commands import PRESET_NAME
    objects = surface_seams._targets(context, 'OFFSET')
    if (not objects or context.screen.is_animation_playing or context.window_manager.is_interface_locked or
            context.window_manager.keyconfigs.active.name != PRESET_NAME or
            not context.preferences.edit.use_global_undo or context.collection.library or
            context.collection.override_library):
        return False
    obj = objects[0]
    return (obj.instance_type == 'NONE' and obj.matrix_world.to_3x3().determinant() > 1e-12 and
            not obj.data.bevel_depth and not obj.data.extrude and
            all(slot.link == 'DATA' for slot in obj.material_slots))


def _input(context):
    if not _allowed(context):
        raise ValueError
    (obj,), stamp = surface_seams._read(context, 'OFFSET')
    if not _only(context, obj) or obj not in set(context.selectable_objects):
        raise ValueError
    materials = tuple(mat.session_uid if mat else 0 for mat in obj.data.materials)
    return obj, (stamp, materials, obj.data.splines[0].material_index, context.space_data.as_pointer())


def _position(mesh, source, gap):
    if (not 4 <= len(mesh.vertices) <= 262144 or not 1 <= len(mesh.polygons) <= 262144 or
            tuple(mesh.materials) != tuple(source.data.materials)):
        raise ValueError
    matrix = source.matrix_world
    mesh.transform(matrix.to_3x3().to_4x4())
    mesh.update()
    material = source.data.splines[0].material_index
    if any(face.material_index != material or not isfinite(face.area) or face.area <= 0
           for face in mesh.polygons):
        raise ValueError
    low = [float('inf')] * 3
    high = [-float('inf')] * 3
    for vert in mesh.vertices:
        for i, value in enumerate(vert.co):
            if not isfinite(value):
                raise ValueError
            low[i] = min(low[i], value)
            high[i] = max(high[i], value)
    span = [b - a for a, b in zip(low, high)]
    position = matrix.translation.copy()
    position.x += span[0] + max(span) * gap
    if not all(map(isfinite, position)) or position.x - matrix.translation.x <= span[0]:
        raise ValueError
    return position


def _create(context, operator, source):
    global _return
    from bl_ui.space_axismeld_layout import _t
    from . import object_sculpt
    layer = context.view_layer
    mesh = copy = None
    try:
        graph = context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(source.evaluated_get(graph), depsgraph=graph)
        position = _position(mesh, source, operator.gap)
        mesh.name = source.name + ' Sculpt'
        copy = bpy.data.objects.new(mesh.name, mesh)
        copy.location = position
        copy.hide_render = True
        context.collection.objects.link(copy)
        layer.update()
        if not copy.visible_get(view_layer=layer, viewport=context.space_data):
            raise ValueError
        copy.select_set(True, view_layer=layer)
        layer.objects.active = copy
        source.select_set(False, view_layer=layer)
        target = (_identity(context, copy), source.session_uid, source.data.session_uid)
        if ('FINISHED' not in object_sculpt.run(context, copy, operator, options=operator.show_options) or
                context.mode != 'SCULPT' or context.sculpt_object != copy or
                not context.window.axismeld_paint_session(action='CHECK')):
            raise RuntimeError
        _return = target
        return {'FINISHED'}
    except _ERRORS:
        try:
            if copy is not None:
                if copy.mode == 'SCULPT' and context.active_object == copy:
                    bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT', toggle=False)
                if copy.mode != 'OBJECT':
                    raise RuntimeError
                bpy.data.objects.remove(copy, do_unlink=True)
            if mesh is not None and not mesh.users:
                bpy.data.meshes.remove(mesh)
            if not source.select_get(view_layer=layer):
                source.select_set(True, view_layer=layer)
            if layer.objects.active != source:
                layer.objects.active = source
        except _ERRORS:
            operator.report({'ERROR'}, _t(context, 'Incomplete rollback. Undo this operation.',
                                          '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        operator.report({'WARNING'}, _t(context, 'Check the surface, materials, brush and active collection',
                                        '请检查曲面、材质、雕刻笔刷和活动集合'))
        return {'CANCELLED'}


class CURVE_OT_axismeld_surface_sculpt_copy(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_sculpt_copy'
    bl_label = 'Sculpt on a Mesh Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    gap: FloatProperty(default=0.1, min=0.01, max=2, subtype='FACTOR', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.space_data, 'type', '') == 'VIEW_3D'

    def invoke(self, context, event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime, paint_return
        self._token = menubar_runtime.source_token(context)
        if not self._token or not paint_return._maya(context):
            return {'CANCELLED'}
        try:
            obj, self._stamp = _input(context)
            self._name = obj.name
        except _ERRORS:
            self.report({'WARNING'}, _t(context, 'Select only one static open NURBS surface',
                                        '请只选择一张静态开放 NURBS 曲面'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=_t(context, self.bl_label, '在网格副本上雕刻'), translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.label(text=self._name, icon='SURFACE_DATA', translate=False)
        layout.label(text=_t(context, 'Viewport resolution. Materials shared. Render disabled.',
                             '按视图分辨率生成，共用材质，不参与渲染。'), translate=False)
        layout.label(text=_t(context, 'Move the copy along world +X by its width plus a gap.',
                             '副本沿世界 +X 移动自身宽度再加间隔。'), translate=False)
        if self.show_options:
            layout.prop(self, 'gap', text=_t(context, 'Gap / Longest Dimension', '间隔 / 最长尺寸'), translate=False)
            layout.label(text=_t(context, 'Enter Sculpt Mode and show Tool Settings',
                                 '进入雕刻模式并打开工具设置'), translate=False)
        else:
            layout.label(text=_t(context, 'Gap: 10% of the longest dimension. Enter Sculpt Mode.',
                                 '间隔为最长尺寸的 10%，确认后进入雕刻模式。'), translate=False)
        layout.label(text=_t(context, 'No write-back. Q returns to the original surface.',
                             '雕刻不写回，按 Q 返回原曲面。'), translate=False)

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime, paint_return
        view = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not view:
            return {'CANCELLED'}
        with menubar_runtime._override(view):
            try:
                obj, stamp = _input(bpy.context)
                if stamp != self._stamp or not paint_return._maya(bpy.context):
                    raise ValueError
            except _ERRORS:
                self.report({'WARNING'}, _t(context, 'Inputs changed. Reopen the command',
                                            '输入已变化，请重新打开命令'))
                return {'CANCELLED'}
            return _create(bpy.context, self, obj)


COMMAND_POLLS = {'surface.sculpt_mesh_copy': _allowed, 'surface.sculpt_mesh_copy.options': _allowed}
classes = (CURVE_OT_axismeld_surface_sculpt_copy,)
