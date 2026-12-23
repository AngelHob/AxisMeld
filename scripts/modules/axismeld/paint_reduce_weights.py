# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Enter native Weight Paint for one existing Collapse modifier's exact group."""

from math import isfinite

import bpy
from bpy.props import BoolProperty

from .cleanup_selection import _text
from .object_shading import _read


_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)
_HIDE = (('.hide_vert', 'POINT'), ('.hide_edge', 'EDGE'), ('.hide_poly', 'FACE'))


def _panel(context, show):
    from bl_ui.space_axismeld_dock import menu_panel
    return menu_panel(context, 'TOOL', show=show)[0]


def _single_group(obj, group, ts):
    # Native multipaint requires multiple selected pose bones, auto-normalize
    # a deform bone. Neither applies to a single non-armature modifier with
    # no parenting. Keep both Blender defaults untouched.
    return bool(group and not group.lock_weight and obj.vertex_groups.active and
                not obj.parent and len(obj.modifiers) == 1 and
                obj.modifiers[0].type in {'DECIMATE', 'DATA_TRANSFER'} and
                not ts.use_lock_relative and
                not (ts.weight_paint and ts.weight_paint.use_group_restrict))


def _target(context, options):
    obj = context.active_object
    view = context.space_data
    if (context.mode != 'OBJECT' or not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or
            not view or view.type != 'VIEW_3D' or view.local_view or obj.hide_select or
            tuple(context.selected_objects) != (obj,) or not obj.visible_get(
                view_layer=context.view_layer, viewport=view) or
            obj.display_type not in {'SOLID', 'TEXTURED'} or obj.instance_type != 'NONE' or
            obj.parent or obj.constraints or len(obj.modifiers) != 1):
        return None
    mesh = obj.data
    if (any(not item.is_editable or item.library or item.override_library
            for item in (context.scene, obj, mesh)) or
            obj.animation_data or mesh.animation_data or mesh.users != 1 or mesh.shape_keys or
            mesh.is_editmode or len(mesh.polygons) <= 3 or mesh.use_paint_mask or
            mesh.use_paint_mask_vertex or mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z):
        return None
    mod = obj.modifiers[0]
    if (mod.type != 'DECIMATE' or not mod.show_viewport or mod.decimate_type != 'COLLAPSE' or
            not 0 <= mod.ratio < 1 or not isfinite(mod.vertex_group_factor) or
            mod.vertex_group_factor <= 0 or not mod.vertex_group):
        return None
    group = obj.vertex_groups.get(mod.vertex_group)
    if (not _single_group(obj, group, context.tool_settings) or
            (options and not _panel(context, False))):
        return None
    return obj, mod, group


def allowed(context, options=False):
    try:
        return _target(context, options) is not None
    except _ERRORS:
        return False


def _group_id(group):
    return group.as_pointer(), group.index, group.name


def _snapshot(context, options):
    target = _target(context, options)
    if not target:
        return None
    obj, mod, group = target
    mesh = obj.data
    if (obj.users_scene != (context.scene,) or
            any(any(_read(mesh, name, domain) or ()) for name, domain in _HIDE) or
            not bpy.ops.paint.weight_paint_toggle.poll()):
        return None
    return (obj.name, mod.name, group.name, mod.invert_vertex_group, mod.vertex_group_factor,
            context.workspace.session_uid, obj.session_uid, mesh.session_uid, mod.persistent_uid,
            mod.as_pointer(), mod.ratio, _group_id(group), _group_id(obj.vertex_groups.active), options)


def _enter(context, operator, snapshot):
    obj = context.active_object
    desired, previous, options = snapshot[-3:]
    toggle = bpy.ops.paint.weight_paint_toggle
    try:
        if previous != desired:
            obj.vertex_groups.active_index = desired[1]
        if (_group_id(obj.vertex_groups.active) != desired or context.active_object != obj or
                obj.mode != 'OBJECT' or not toggle.poll() or
                'FINISHED' not in toggle('EXEC_DEFAULT', False)):
            raise RuntimeError
        if (obj.mode != 'WEIGHT_PAINT' or context.weight_paint_object != obj or
                _group_id(obj.vertex_groups.active) != desired or obj.vertex_groups.active.lock_weight or
                not bpy.ops.paint.weight_paint.poll() or (options and not _panel(context, True))):
            raise RuntimeError
    except _ERRORS:
        try:
            if obj.mode == 'WEIGHT_PAINT' and context.active_object == obj and toggle.poll():
                toggle('EXEC_DEFAULT', False)
            if (obj.mode != 'OBJECT' or not obj.vertex_groups.get(previous[2]) or
                    _group_id(obj.vertex_groups[previous[2]]) != previous):
                raise RuntimeError
            if obj.vertex_groups.active != obj.vertex_groups[previous[2]]:
                obj.vertex_groups.active_index = previous[1]
            if _group_id(obj.vertex_groups.active) != previous:
                raise RuntimeError
        except _ERRORS:
            operator.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.',
                                             '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        operator.report({'WARNING'}, _text(context, 'Weight Paint brush or Tool Settings unavailable',
                                           '无法启用权重绘制笔刷或打开工具设置'))
        return {'CANCELLED'}
    from . import paint_return
    paint_return.remember(context)
    return {'FINISHED'}


class OBJECT_OT_axismeld_paint_reduce_weights(bpy.types.Operator):
    bl_idname = 'object.axismeld_paint_reduce_weights'
    bl_label = 'Paint Reduce Weights'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        try:
            self._target = _snapshot(context, self.show_options)
        except _ERRORS:
            self._target = None
        if not self._target or not self._source:
            self.report({'WARNING'}, _text(context, 'Need a fully visible local mesh with one active '
                                           'Collapse modifier and an unlocked weight group',
                                           '需要完全可见的本地网格、单个已启用的折叠减面修改器和未锁定的权重组'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=_text(context, 'Paint Reduce Weights', '绘制减面权重'),
            confirm_text=_text(context, 'Enter Weight Paint', '进入权重绘制'), translate=False)

    def draw(self, context):
        obj, modifier, group, inverted, factor = self._target[:5]
        layout = self.layout
        for en, zh, name in (('Object', '物体', obj), ('Modifier', '修改器', modifier),
                             ('Vertex Group', '顶点组', group)):
            layout.label(text=f"{_text(context, en, zh)} · {name}", translate=False)
        direction = (_text(context, 'Lower weights favor collapse (inverted)', '权重越低越易折叠（反相）')
                     if inverted else _text(context, 'Higher weights favor collapse', '权重越高越易折叠'))
        layout.label(text=f"{direction} × {factor:g}", translate=False)
        layout.label(text=_text(context, 'Paint on the original mesh. See reduction in Object Mode.',
                                '在原网格上绘制，返回物体模式查看减面结果。'), translate=False)
        layout.label(text=_text(context, 'Brush strokes affect all uses of this group.',
                                '笔触会影响其他使用该组的功能。'), icon='INFO', translate=False)

    def execute(self, context):
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if source:
            try:
                with menubar_runtime._override(source):
                    snapshot = _snapshot(bpy.context, self.show_options)
                    if snapshot and snapshot == self._target:
                        return _enter(bpy.context, self, snapshot)
            except _ERRORS:
                pass
        self.report({'WARNING'}, _text(context, 'View, target or paint settings changed',
                                       '来源视图、减面目标或绘制设置已改变'))
        return {'CANCELLED'}


COMMAND_POLLS = {
    'mesh.paint_reduce_weights': allowed,
    'mesh.paint_reduce_weights.options': lambda context: allowed(context, True),
}

classes = (OBJECT_OT_axismeld_paint_reduce_weights,)
