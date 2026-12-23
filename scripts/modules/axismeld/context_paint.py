# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose an existing color or, from Modify, a writable weight group."""

import bpy
from bpy.props import StringProperty

from . import context_colors, menubar_runtime


def _weights(context, cache):
    ok, reason = context_colors.weight_target(context, cache=cache)
    if not ok:
        return False, reason
    obj = context.active_object
    mesh = obj.data
    if (context.screen.is_animation_playing or context.window_manager.is_interface_locked or
            obj.instance_type != 'NONE' or not obj.vertex_groups.active or
            not any(not group.lock_weight for group in obj.vertex_groups)):
        return False, 'Select an idle mesh with an active group and an unlocked vertex group'
    if mesh.use_mirror_x and mesh.use_mirror_vertex_groups:
        return False, 'Disable X vertex group mirroring to avoid creating a mirror group'
    if context.tool_settings.use_multipaint:
        return False, 'Disable Multi-Paint to paint one vertex group'
    # Blender syncs the active group from the pose bone on entry. Exiting paint
    # can also take a bound armature out of Pose Mode, even if not selected.
    rigs = [mod.object for mod in obj.modifiers if mod.type == 'ARMATURE']
    if obj.parent and obj.parent.type == 'ARMATURE':
        rigs.append(obj.parent)
    if any(rig and rig.mode != 'OBJECT' for rig in rigs):
        return False, 'Return the bound armature to Object Mode first'
    return True, ''


def available(context, *, cache=None):
    cache = {} if cache is None else cache
    color = context_colors.available(context, context_colors.PAINT, cache=cache)
    if color[0]:
        return color
    obj = context.active_object
    if obj and obj.type == 'MESH' and obj.vertex_groups:
        return _weights(context, cache)
    return color


def _weight_stamp(context):
    from .paint_reduce_weights import _group_id
    groups = context.active_object.vertex_groups
    return (_group_id(groups.active), tuple((_group_id(g), g.lock_weight) for g in groups),
            context.tool_settings.use_auto_normalize)


def _groups(self, context, _text):
    return [identity[2] for identity, locked in self._groups_before[1] if not locked]


def _search(_self, context, _text):
    obj = context.active_object
    if obj and obj.type == 'MESH':
        return [layer.name for layer in obj.data.color_attributes if context_colors.paintable(layer)]
    return []


def _stamp(context):
    obj = context.active_object
    mesh = obj.data
    colors = mesh.color_attributes
    return (context.screen.session_uid, context.workspace.session_uid, context.scene.session_uid,
            context.space_data.as_pointer(), obj.session_uid, mesh.session_uid,
            colors.active_color_name, colors.default_color_name,
            tuple((layer.name, layer.domain, layer.data_type, layer.as_pointer()) for layer in colors))


def _active(colors):
    layer = colors.active_color
    return layer.name if layer is not None else ''


class MESH_OT_axismeld_paint_color_attribute(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_paint_color_attribute'
    bl_label = 'Vertex Paint Color Attribute'
    bl_options = {'INTERNAL', 'UNDO'}

    attribute: StringProperty(search=_search, options={'SKIP_SAVE'})
    allow_weights: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    weights: bpy.props.BoolProperty(options={'SKIP_SAVE'})
    group: StringProperty(search=_groups, options={'SKIP_SAVE'})
    show_settings: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def invoke(self, context, event):
        from bl_ui.space_axismeld_layout import _t
        if self.show_settings:
            from .mesh_display_tools import _panel
            if not _panel(context):
                return {'CANCELLED'}
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        cache = {}
        self._color = context_colors.available(context, context_colors.PAINT, cache=cache)[0]
        groups = self.allow_weights and _weights(context, cache)[0]
        if not self._color and not groups:
            return {'CANCELLED'}
        self._groups_before = _weight_stamp(context) if groups else None
        self.weights = not self._color
        if groups:
            active = context.active_object.vertex_groups.active
            self.group = active.name if not active.lock_weight else ''
        self._before = _stamp(context)
        self._object_name = context.active_object.name
        colors = context.active_object.data.color_attributes
        self.attribute = _active(colors) if context_colors.paintable(colors.active_color) else ''
        title = _t(context, 'Vertex Paint Color Attribute', '顶点绘制颜色属性')
        if groups:
            title = (_t(context, 'Paint Color or Vertex Group Weights', '绘制颜色或顶点组权重')
                     if self._color else _t(context, 'Paint Vertex Group Weights', '绘制顶点组权重'))
        return context.window_manager.invoke_props_dialog(self, width=410 if groups else 380,
                                                         title=title, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.label(text=self._object_name, icon='MESH_DATA', translate=False)
        if self._groups_before and self._color:
            layout.prop(self, 'weights', text=_t(context, 'Paint Vertex Group Weights', '绘制顶点组权重'),
                        translate=False)
        if self.weights:
            layout.prop(self, 'group', text=_t(context, 'Vertex Group', '顶点组'), translate=False)
            layout.label(text=_t(context, 'Enter Weight Paint. Strokes affect all uses of this group.',
                                 '确认后进入权重绘制，笔触会影响所有使用该组的功能。'), translate=False)
            if self._groups_before[-1]:
                layout.label(text=_t(context, 'Auto Normalize can change other unlocked weights.',
                                     '自动归一化可能联动其他未锁定组的权重。'), icon='INFO', translate=False)
        else:
            layout.prop(self, 'attribute', text=_t(context, 'Color Attribute', '颜色属性'), translate=False)
        if self.show_settings:
            layout.label(text=_t(context, 'Show Tool Settings after confirmation', '确认后显示工具设置'),
                         translate=False)
        if self.weights:
            return
        for name, domain, storage, _pointer in self._before[-1]:
            if name != self.attribute:
                continue
            where = _t(context, 'Vertex', '顶点') if domain == 'POINT' else _t(context, 'Face Corner', '面角')
            kind = _t(context, 'Byte Color', '字节颜色') if storage == 'BYTE_COLOR' else _t(context, 'Float Color', '浮点颜色')
            layout.label(text=f'{where} · {kind}', translate=False)
            break

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            if self.weights:
                ok = (self.allow_weights and getattr(self, '_groups_before', None) and
                      _weights(bpy.context, {})[0] and _weight_stamp(bpy.context) == self._groups_before)
            else:
                ok = getattr(self, '_color', False) and context_colors.available(bpy.context, context_colors.PAINT)[0]
            if not ok or _stamp(bpy.context) != getattr(self, '_before', None):
                self.report({'WARNING'}, _t(context, 'Object or paint targets changed. Reopen the menu.',
                                           '物体或绘制目标已变更，请重新打开菜单。'))
                return {'CANCELLED'}
            if self.show_settings:
                from .mesh_display_tools import _panel
                if not _panel(bpy.context):
                    return {'CANCELLED'}
            obj = bpy.context.active_object
            if self.weights:
                from . import paint_reduce_weights as paint
                group = obj.vertex_groups.get(self.group)
                if not group or group.lock_weight or group.name != self.group:
                    self.report({'WARNING'}, _t(context, 'Choose an existing unlocked vertex group.',
                                               '请选择已有且未锁定的顶点组。'))
                    return {'CANCELLED'}
                return paint._enter(bpy.context, self, (paint._group_id(group),
                                                        self._groups_before[0], self.show_settings))
            mesh = obj.data
            colors = mesh.color_attributes
            target = colors.get(self.attribute)
            if not context_colors.paintable(target):
                self.report({'WARNING'}, _t(context, 'Choose an existing color attribute.',
                                           '请选择已有的颜色属性。'))
                return {'CANCELLED'}

            # ED_mesh_color_ensure creates a new default layer when the active color is missing.
            old = _active(colors)
            toggle = bpy.ops.paint.vertex_paint_toggle
            try:
                if self.attribute != old:
                    colors.active_color = target
                if _active(colors) != self.attribute or not toggle.poll():
                    raise RuntimeError
                if ('FINISHED' not in toggle('EXEC_DEFAULT', False) or obj.mode != 'VERTEX_PAINT' or
                        _active(colors) != self.attribute):
                    raise RuntimeError
                if self.show_settings:
                    ctx = bpy.context
                    tool = ctx.workspace.tools.from_space_view3d_mode('PAINT_VERTEX', create=False)
                    if (ctx.vertex_paint_object != obj or not tool or not tool.use_brushes or
                            not ctx.tool_settings.vertex_paint.brush or not _panel(ctx, show=True)):
                        raise RuntimeError
            except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
                try:
                    if obj.mode == 'VERTEX_PAINT' and bpy.context.active_object == obj and toggle.poll():
                        toggle('EXEC_DEFAULT', False)
                    if _active(colors) != old:
                        colors.active_color = colors[old] if old else None
                    if obj.mode != 'OBJECT' or _active(colors) != old:
                        raise RuntimeError
                except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError):
                    self.report({'ERROR'}, _t(context, 'Incomplete rollback. Undo this operation.',
                                              '回滚未完成，请撤销本次操作。'))
                    return {'FINISHED'}
                self.report({'WARNING'}, _t(context, 'Could not enter Vertex Paint.', '无法进入顶点绘制模式。'))
                return {'CANCELLED'}
            from . import paint_return
            paint_return.remember(bpy.context)
            return {'FINISHED'}


classes = (MESH_OT_axismeld_paint_color_attribute,)
