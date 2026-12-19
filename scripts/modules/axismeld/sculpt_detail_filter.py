# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One confirmed Sculpt mesh filter pass. No brush or stroke setting changes."""

from array import array
from hashlib import blake2b
from math import isfinite

import bpy
from bpy.props import BoolProperty, BoolVectorProperty, FloatProperty

from . import menubar_runtime
from .custom_axis import text


_AUTO = ('topology', 'face_sets', 'boundary_edges', 'boundary_face_sets',
         'cavity', 'cavity_inverted', 'start_normal', 'view_normal')


def _locked(sculpt):
    return sculpt.lock_x, sculpt.lock_y, sculpt.lock_z


def undo_ready(context):
    # A mode entered by a script without undo can leave the previous scene
    # snapshot without this object. Do not cross that boundary on filter undo.
    stack = context.window_manager.undo_stack
    return bool(stack and stack.active_index >= 0 and stack.steps[stack.active_index].type == 'SCULPT')


def _target(context):
    obj, view = context.active_object, context.space_data
    if (context.mode != 'SCULPT' or getattr(view, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW' or not context.region_data or
            context.region_data.use_clip_planes or view.local_view or view.use_local_collections or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps or
            not undo_ready(context) or
            not obj or obj.type != 'MESH' or obj != context.sculpt_object or
            obj != context.view_layer.objects.active or tuple(context.selected_objects) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            obj.hide_select or obj.modifiers or obj.use_dynamic_topology_sculpting or
            obj.data.shape_keys or obj.data.users != 1 or obj.data.is_editmode or
            obj.animation_data or obj.data.animation_data or
            any(not item.is_editable or item.library or item.override_library
                for item in (context.scene, obj, obj.data)) or
            not 3 <= len(obj.data.vertices) <= 1_000_000 or not obj.data.polygons or
            len(obj.data.loops) > 6_000_000 or len(obj.data.edges) > 3_000_000):
        return None
    sculpt = context.tool_settings.sculpt
    if not sculpt or all(_locked(sculpt)):
        return None
    settings = sculpt.mesh_automasking_settings
    if any(getattr(settings, 'use_automasking_' + key) for key in _AUTO):
        return None
    return obj if bpy.ops.sculpt.mesh_filter.poll() else None


def _snapshot(context):
    obj = _target(context)
    if (not obj or obj.users_scene != (context.scene,) or
            any(op.bl_idname not in {'VIEW3D_OT_axismeld_hotbox', 'AXISMELD_OT_detail_filter'}
                for window in context.window_manager.windows for op in window.modal_operators)):
        return None
    mesh = obj.data
    matrix = tuple(map(tuple, obj.matrix_world))
    if not all(isfinite(x) for row in matrix for x in row) or not abs(obj.matrix_world.determinant()) > 1e-10:
        return None
    digest = blake2b(digest_size=24)

    def read(items, prop, kind, width=1):
        buffer = array(kind, [0]) * (len(items) * width)
        items.foreach_get(prop, buffer)
        digest.update(len(buffer).to_bytes(8, 'little'))
        digest.update(buffer)
        return buffer

    mask = mesh.attributes.get('.sculpt_mask')
    count = len(mesh.vertices)
    if mask is not None:
        if mask.domain != 'POINT' or mask.data_type != 'FLOAT' or len(mask.data) != count:
            return None
        weights = read(mask.data, 'value', 'f')
        if not all(0 <= value <= 1 for value in weights):
            return None
    else:
        weights = None
    hidden = read(mesh.vertices, 'hide', 'b')
    affected = sum(not hide and (weights is None or weights[i] < 1.0) for i, hide in enumerate(hidden))
    if not affected or not all(map(isfinite, read(mesh.vertices, 'co', 'f', 3))):
        return None
    read(mesh.edges, 'vertices', 'i', 2)
    read(mesh.polygons, 'loop_start', 'i')
    read(mesh.polygons, 'hide', 'b')
    read(mesh.loops, 'vertex_index', 'i')
    return (obj.name, affected, count, _locked(context.tool_settings.sculpt), obj.session_uid,
            mesh.session_uid, context.workspace.session_uid, context.view_layer.as_pointer(),
            matrix, digest.digest())


class AXISMELD_OT_detail_filter(bpy.types.Operator):
    bl_idname = 'axismeld.detail_filter'
    bl_label = 'Enhance Details (Mesh Filter)'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    strength: FloatProperty(name='Strength', min=0.01, max=0.5, default=0.1,
                            subtype='FACTOR', options={'SKIP_SAVE'})
    axes: BoolVectorProperty(size=3, default=(True, True, True), options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _target(context) is not None

    def invoke(self, context, _event):
        self._token = menubar_runtime.source_token(context)
        self._state = _snapshot(context)
        self._options = self.show_options
        if not self._token or not self._state:
            self.report({'WARNING'}, text(context, 'Check the sculpt mesh, visibility and mask.',
                                          '请检查雕刻网格、隐藏状态和遮罩。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=text(context, self.bl_label, '增强细节（网格滤镜）'),
            confirm_text=text(context, 'Apply Once', '应用一次'), translate=False)

    def draw(self, context):
        layout = self.layout
        name, count, total, locked = self._state[:4]
        layout.label(text=name, icon='MESH_DATA', translate=False)
        layout.label(text=text(context, 'Non-hidden points below full mask', '未隐藏且未完全遮罩的点') +
                     f'  {count} / {total}', translate=False)
        layout.label(text=text(context, 'Includes back faces and occluded areas. No brush radius.',
                               '包含背面和被遮挡区域，不受笔刷半径限制。'), icon='INFO', translate=False)
        row = layout.row()
        row.enabled = self._options
        row.prop(self, 'strength', text=text(context, 'Strength', '强度'), translate=False)
        row = layout.row(align=True)
        row.label(text=text(context, 'Local Axes', '局部轴'), translate=False)
        for i, axis in enumerate('XYZ'):
            cell = row.row(align=True)
            cell.enabled = self._options and not locked[i]
            if locked[i]:
                cell.label(text=axis, icon='LOCKED')
            else:
                cell.prop(self, 'axes', index=i, text=axis, toggle=True)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source or not getattr(self, '_state', None) or self.show_options != self._options:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            if _snapshot(ctx) != self._state:
                self.report({'WARNING'}, text(ctx, 'Sculpt target or mask changed. Reopen the filter.',
                                              '雕刻目标或遮罩已变化，请重新打开滤镜。'))
                return {'CANCELLED'}
            axes = {axis for i, axis in enumerate('XYZ') if not self._state[3][i] and
                    (not self._options or self.axes[i])}
            strength = self.strength if self._options else 0.1
            if not axes or not 0.01 <= strength <= 0.5:
                self.report({'WARNING'}, text(ctx, 'Choose an unlocked axis.', '请选择未锁定的轴。'))
                return {'CANCELLED'}
            return bpy.ops.sculpt.mesh_filter('EXEC_DEFAULT', False, type='ENHANCE_DETAILS',
                                              strength=strength, iteration_count=1,
                                              orientation='LOCAL', deform_axis=axes)


classes = (AXISMELD_OT_detail_filter,)
