# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Viewport-only segment previews for open Grease Pencil strokes."""

from math import isfinite

import bpy
from bpy.props import IntProperty, StringProperty

from . import context_view, layer_cleanup, menubar_runtime, set_management
from .construction_visibility import _text


PREFIX = 'display.stroke_display_quality.'
COMMANDS = {PREFIX + str(n): n for n in (0, 25, 50, 75, 100)}
COMMANDS[PREFIX + 'custom'] = None
_TAG = '_axismeld_stroke_segments_v1'
_PICK = 'Select one local Grease Pencil object in Object Mode with Global Undo enabled'
_STACK = 'Use an unmodified Grease Pencil object or its unedited viewport segment preview'
_RESTORE = 'No enabled stroke segment preview to turn off'
_ERRORS = (ValueError, TypeError, ArithmeticError, LookupError, ReferenceError, RuntimeError, AttributeError)


def _graph(tree, create=False):
    """Build and recognize the same small, private graph. Never infer ownership by name."""
    if create:
        for io in ('INPUT', 'OUTPUT'):
            tree.interface.new_socket(name='Geometry', in_out=io, socket_type='NodeSocketGeometry')
        tree.is_modifier = True
        tree[_TAG] = True
    if (tree.get(_TAG) is not True or not tree.is_modifier or len(tree.interface.items_tree) != 2 or
            any(s.socket_type != 'NodeSocketGeometry' for s in tree.interface.items_tree)):
        raise ValueError(_STACK)
    nodes = tree.nodes
    expected = set()
    links = set()

    def node(name, kind, x, y, operation=None):
        if create:
            n = nodes.new(kind)
            n.name = name
            n.location = (x, y)
            if operation:
                n.operation = operation
        else:
            n = nodes.get(name)
        if (not n or n.bl_idname != kind or n.mute or operation and n.operation != operation or
                getattr(n, 'use_clamp', False)):
            raise ValueError(_STACK)
        expected.add(name)
        return n

    def connect(src, dst):
        if create:
            tree.links.new(src, dst)
        links.add((src.as_pointer(), dst.as_pointer()))

    def math_node(name, op, x, src, number=None):
        n = node(name, 'ShaderNodeMath', x, -80, op)
        connect(src, n.inputs[0])
        if number is not None:
            if create:
                n.inputs[1].default_value = number
            if n.inputs[1].default_value != number:
                raise ValueError(_STACK)
        return n

    src = node('Source', 'NodeGroupInput', 400, 430)
    count = node('Original', 'GeometryNodeSplineLength', -1000, 160).outputs['Point Count']
    segments = math_node('Segments', 'SUBTRACT', -810, count, 1)
    scale = math_node('Ratio', 'MULTIPLY', -620, segments.outputs[0])
    rounded = math_node('Round', 'ROUND', -430, scale.outputs[0])
    minimum = math_node('At least one', 'MAXIMUM', -240, rounded.outputs[0], 1)
    points = math_node('Point count', 'ADD', -50, minimum.outputs[0], 1)
    reduced = math_node('Fewer points', 'LESS_THAN', 140, points.outputs[0])
    connect(count, reduced.inputs[1])
    cyclic = node('Cyclic', 'GeometryNodeInputSplineCyclic', -50, 230)
    opened = node('Open', 'FunctionNodeBooleanMath', 140, 230, 'NOT')
    connect(cyclic.outputs[0], opened.inputs[0])
    eligible = node('Eligible', 'FunctionNodeBooleanMath', 400, 210, 'AND')
    connect(opened.outputs[0], eligible.inputs[0])
    connect(reduced.outputs[0], eligible.inputs[1])
    resample = node('Preview', 'GeometryNodeResampleCurve', 620, 400)
    out = node('Result', 'NodeGroupOutput', 850, 400)
    if create:
        resample.inputs['Mode'].default_value = 'Count'
    if resample.inputs['Mode'].default_value != 'Count':
        raise ValueError(_STACK)
    connect(src.outputs[0], resample.inputs['Curve'])
    connect(eligible.outputs[0], resample.inputs['Selection'])
    connect(points.outputs[0], resample.inputs['Count'])
    connect(resample.outputs['Curve'], out.inputs[0])
    if (len(nodes) != len(expected) or len(tree.links) != len(links) or
            any(link.is_muted or not link.is_valid or
                (link.from_socket.as_pointer(), link.to_socket.as_pointer()) not in links
                for link in tree.links)):
        raise ValueError(_STACK)
    return scale.inputs[1]


def _state(ctx, key):
    obj, view = ctx.active_object, ctx.space_data
    if (key not in COMMANDS or layer_cleanup._reason(ctx, layer_cleanup.PATHS) or
            not obj or obj.type != 'GREASEPENCIL' or not obj.data or obj.mode != 'OBJECT' or
            obj != ctx.view_layer.objects.active or tuple(ctx.selected_objects) != (obj,) or
            not view.show_object_viewport_grease_pencil or obj.hide_select or obj.is_instancer or
            obj.is_evaluated or obj.animation_data or obj.data.animation_data or
            not set_management.writable(obj) or not set_management.writable(obj.data) or
            obj.data.users - int(obj.data.use_fake_user) != 1 or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=view) or context_view.camera_hidden(ctx, obj)):
        raise ValueError(_PICK)
    mod = obj.modifiers[0] if obj.modifiers else None
    if mod:
        group = mod.node_group if mod.type == 'NODES' else None
        if (len(obj.modifiers) != 1 or not group or group.get(_TAG) is not True or
                mod.show_render or mod.show_in_editmode or mod.is_property_readonly('show_viewport') or
                not set_management.writable(group) or group.users != 1 or group.animation_data or
                group.asset_data or group.use_fake_user):
            raise ValueError(_STACK)
    if COMMANDS[key] == 100 and not (mod and mod.show_viewport):
        raise ValueError(_RESTORE)
    return obj, mod


def available(context, command, *, cache=None):
    try:
        _state(context, command)
        return True, ''
    except ValueError as error:
        return False, str(error) or _PICK
    except _ERRORS:
        return False, _PICK


def target(context, command, *, cache=None):
    try:
        obj, mod = _state(context, command)
        return (command, menubar_runtime.source_token(context), context.workspace.session_uid,
                context.scene.session_uid, context.view_layer.as_pointer(), context.space_data.as_pointer(),
                context.scene.frame_current_final, obj.session_uid, obj.name, obj.data.session_uid,
                (mod.as_pointer(), mod.name, mod.node_group.session_uid, mod.show_viewport,
                 _graph(mod.node_group).default_value) if mod else ())
    except _ERRORS:
        return None


def _capture(ctx, key):
    stamp = target(ctx, key)
    obj, mod = _state(ctx, key)
    if (not stamp or layer_cleanup._shared(ctx, {obj}) or obj not in context_view.selectable(ctx)):
        raise ValueError
    old = stamp[-1][-1] if mod else 1.0
    if not isfinite(old) or not 0 <= old <= 1:
        raise ValueError
    rows = []
    for layer in obj.data.layers:
        frame = layer.current_frame()
        drawing = frame.drawing if frame else None
        rows.append((layer.as_pointer(), layer.name, drawing.as_pointer() if drawing else 0,
                     len(drawing.curve_offsets) if drawing else 0))
    if not mod and not any(row[-1] > 1 for row in rows):
        raise ValueError
    return stamp, tuple(rows)


def _apply(op, ctx, key, percent):
    obj, mod = _state(ctx, key)
    if percent == 100 and not (mod and mod.show_viewport):
        return {'CANCELLED'}
    created = mod is None
    group = None
    if mod:
        ratio = _graph(mod.node_group)
        previous = (ratio.default_value, mod.show_viewport)
    try:
        if created:
            group = bpy.data.node_groups.new('Stroke Segment Preview', 'GeometryNodeTree')
            ratio = _graph(group, True)
            ratio.default_value = percent / 100
            mod = obj.modifiers.new('Stroke Segment Preview', 'NODES')
            mod.show_render = False
            mod.show_in_editmode = False
            mod.node_group = group
            if mod.node_group != group or mod.show_render or mod.show_in_editmode:
                raise ValueError
        elif percent != 100:
            ratio.default_value = percent / 100
        mod.show_viewport = percent != 100
        if (mod.show_viewport != (percent != 100) or
                (percent != 100 and abs(ratio.default_value * 100 - percent) > 0.0001)):
            raise ValueError
    except Exception:
        try:
            if not created:
                ratio.default_value, mod.show_viewport = previous
            else:
                if mod is not None:
                    obj.modifiers.remove(mod)
                if group is not None:
                    bpy.data.node_groups.remove(group)
        except Exception:
            op.report({'WARNING'}, _text(ctx, 'Incomplete rollback. Undo now.', '回退不完整，请立即撤销。'))
            return {'FINISHED'}
        raise
    return {'FINISHED'}


class GREASE_PENCIL_OT_axismeld_stroke_preview(bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_stroke_preview'
    bl_label = 'Stroke Segment Preview'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    percent: IntProperty(min=0, max=100, default=50, subtype='PERCENTAGE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.area, 'type', '') == 'VIEW_3D'

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin or self.command not in COMMANDS:
            return {'CANCELLED'}
        try:
            self._stamp = _capture(context, self.command)
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Check current strokes, scene ownership and preview modifier.',
                                           '请检查当前帧笔画、场景归属和预览修改器。'))
            return {'CANCELLED'}
        prior = self._stamp[0][-1]
        preset = COMMANDS[self.command]
        self.percent = preset if preset is not None else round(prior[-1] * 100) if prior else 50
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=_text(context, self.bl_label, '笔画分段预览'),
            confirm_text=_text(context, 'Apply Preview', '应用预览'), translate=False)

    def draw(self, context):
        layout = self.layout
        stamp = self._stamp[0]
        layout.label(text=stamp[8], icon='OBJECT_DATA', translate=False)
        if COMMANDS[stamp[0]] is None:
            layout.prop(self, 'percent', text=_text(context, 'Segments', '分段比例'), slider=True, translate=False)
        percent = self.percent
        if percent == 100:
            layout.label(text=_text(context, '100% · Disable the preview modifier', '100% · 关闭预览修改器'),
                         translate=False)
            if not stamp[-1] or not stamp[-1][-2]:
                layout.label(text=_text(context, 'Already at full quality.', '已使用原始精度。'), translate=False)
            return
        layout.label(text=_text(context, 'Add a viewport modifier' if not stamp[-1] else 'Update viewport modifier',
                                '新增视窗修改器' if not stamp[-1] else '更新视窗修改器'), translate=False)
        layout.label(text=_text(context, f'{percent}% of segments, rounded · Minimum one segment' if percent
                                else '0% · Endpoints only',
                                f'原分段数的 {percent}%，取整后至少一段' if percent else '0% · 仅保留两端'),
                     translate=False)
        layout.label(text=_text(context, 'Open strokes in all viewports and frames. Final render unchanged.',
                                '所有视窗和帧的开放笔画。最终渲染不变。'), translate=False)
        layout.label(text=_text(context, 'Resampling may soften corners and pressure changes.',
                                '重采样可能简化尖角和压力变化。'), icon='INFO', translate=False)
        layout.label(text=_text(context, 'Fewer points may not improve performance. 100% turns preview off.',
                                '减少点数未必提速。设为 100% 可关闭预览。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not source or self.command != self._stamp[0][0]:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if _capture(ctx, self.command) != self._stamp:
                    raise ValueError
                preset = COMMANDS[self.command]
                return _apply(self, ctx, self.command, self.percent if preset is None else preset)
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'The source changed or preview failed.',
                                           '来源已变或预览失败。'))
            return {'CANCELLED'}


def run(context, command, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    stamp = target(context, command)
    if not stamp:
        return {'CANCELLED'}

    def open_preview(ctx, _token):
        if target(ctx, command) != stamp:
            return {'CANCELLED'}
        return bpy.ops.grease_pencil.axismeld_stroke_preview('INVOKE_DEFAULT', True, command=command)

    return _after_hotbox_release(context, open_preview, defer=True)


COMMAND_POLLS = {key: (lambda context, k=key: available(context, k)[0]) for key in COMMANDS}
classes = (GREASE_PENCIL_OT_axismeld_stroke_preview,)
