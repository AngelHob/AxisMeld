# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Direct curve inputs to evaluated Grease Pencil geometry."""

from math import isfinite

import bpy
from bpy.props import StringProperty

from . import context_view, ink_curves, ink_modifier, layer_cleanup, menubar_runtime, set_management
from .construction_visibility import _LayerVisibility, _reachable, _snapshot, _text


_BIND = 'curve_utilities.set_stroke_control_curves'
SUPPORTED = frozenset({_BIND})
_DISPLAY = {f'display.{verb}_stroke_{role}_curves': (verb == 'show', role)
            for verb in ('hide', 'show') for role in ('control', 'path')}
_BIND_HINT = 'Select one plain open curve and an active single-stroke Grease Pencil with a solid line material'
_VIEW_HINT = 'Use Object Mode outside isolation with curves visible and Global Undo enabled'
_ERRORS = ink_modifier._ERRORS


def _inputs(context):
    inputs = ink_curves._inputs(context, ink_curves._ATTACH)
    if not inputs or len(inputs[1]) != 1:
        raise ValueError
    obj = context.active_object
    curve = inputs[1][0]
    data = obj.data
    if (not all(ink_modifier._plain(o) for o in (obj, curve)) or
            len(curve.data.splines) != 1 or curve.data.dimensions != '3D' or
            curve.material_slots or curve.data.users != 1 or
            obj.shader_effects or data.users != 1 or data.animation_data or
            len(data.layers) != 1 or data.layer_groups or not context.space_data.show_object_select_curve):
        raise ValueError
    layer = data.layers.active
    if (not layer or layer.lock or layer.hide or layer.opacity <= 0 or layer.lock_frame or
            layer.viewlayer_render or layer.parent or layer.mask_layers or
            not layer.matrix_local.is_identity or len(layer.frames) != 1):
        raise ValueError
    frame = layer.current_frame()
    drawing = frame.drawing if frame else None
    if (not drawing or drawing.user_count != 1 or frame.frame_number != context.scene.frame_current or
            len(drawing.strokes) != 1):
        raise ValueError
    stroke = drawing.strokes[0]
    if (stroke.curve_type != 1 or stroke.cyclic or stroke.hide_stroke or
            stroke.material_index != obj.active_material_index or
            not 2 <= len(stroke.points) <= ink_curves._LIMIT):
        raise ValueError
    return obj, curve, layer, drawing, stroke


def available(context, command, *, cache=None):
    key = command.removeprefix('generate.')
    try:
        if (key != _BIND and key not in _DISPLAY or
                layer_cleanup._reason(context, layer_cleanup.PATHS) or
                not context.space_data.show_object_viewport_curve):
            return False, _VIEW_HINT
        if key == _BIND:
            _inputs(context)
        return True, ''
    except _ERRORS:
        return False, _BIND_HINT if key == _BIND else _VIEW_HINT


def target(context, command, *, cache=None):
    if not available(context, command)[0]:
        return None
    try:
        key = command.removeprefix('generate.')
        stamp = (key, menubar_runtime.source_token(context), context.workspace.session_uid,
                 context.scene.session_uid, context.view_layer.as_pointer(), context.space_data.as_pointer())
        if key in _DISPLAY:
            return stamp
        obj, curve, layer, drawing, stroke = _inputs(context)
        return stamp + (context.scene.frame_current_final, ink_curves._id(obj), ink_curves._id(curve),
                        obj.active_material.session_uid, layer.as_pointer(), drawing.as_pointer(),
                        len(stroke.points))
    except _ERRORS:
        return None


def _capture(context):
    stamp = target(context, _BIND)
    obj, curve, layer, drawing, stroke = _inputs(context)
    selected = {obj, curve}
    if (not stamp or not selected.issubset(context_view.selectable(context)) or
            {o for o in context.view_layer.objects if o.select_get(view_layer=context.view_layer)} != selected or
            layer_cleanup._shared(context, selected)):
        raise ValueError
    points = tuple((tuple(p.position), p.radius) for p in stroke.points)
    if (not all(isfinite(r) and r >= 0 and all(map(isfinite, co)) for co, r in points) or
            not any(r for _, r in points) or not any(co != points[0][0] for co, _ in points)):
        raise ValueError
    paths = ink_curves._sample(context, (curve,))
    if len(paths) != 1:
        raise ValueError
    path = tuple(tuple(v) for v in paths[0])
    if len(path) < 2 or not any(v != path[0] for v in path):
        raise ValueError
    return stamp, points, path


def _build(group, curve):
    for io in ('INPUT', 'OUTPUT'):
        group.interface.new_socket(name='Geometry', in_out=io, socket_type='NodeSocketGeometry')

    def node(kind, x, y):
        item = group.nodes.new(kind)
        item.location = x, y
        return item

    src = node('NodeGroupInput', -240, 220)
    ref = node('GeometryNodeObjectInfo', -520, -30)
    ref.transform_space = 'RELATIVE'
    ref.inputs['Object'].default_value = curve
    ref.inputs['As Instance'].default_value = False
    param = node('GeometryNodeSplineParameter', -520, -350)
    sample = node('GeometryNodeSampleCurve', -240, -30)
    pos = node('GeometryNodeSetPosition', 40, 220)
    dst = node('NodeGroupOutput', 300, 220)
    link = group.links.new
    link(ref.outputs['Geometry'], sample.inputs['Curves'])
    link(param.outputs['Factor'], sample.inputs['Factor'])
    link(src.outputs[0], pos.inputs['Geometry'])
    link(sample.outputs['Position'], pos.inputs['Position'])
    link(pos.outputs['Geometry'], dst.inputs[0])


def _link(socket, kind, output):
    if not socket or not socket.is_linked:
        return None
    links = socket.links
    if len(links) != 1:
        return None
    link = links[0]
    node = link.from_node
    if (not link.is_valid or link.is_muted or node.mute or node.bl_idname != kind or
            link.from_socket.identifier != output):
        return None
    return node


def _relation(group):
    """Match only connected, direct inputs. Avoid guessing from node or object labels."""
    if not group or group.animation_data:
        return None
    out = next((n for n in group.nodes if n.bl_idname == 'NodeGroupOutput' and n.is_active_output), None)
    if not out or not out.inputs or out.inputs[0].type != 'GEOMETRY':
        return None
    node = _link(out.inputs[0], 'GeometryNodeCurvesToGreasePencil', 'Grease Pencil')
    if node:
        role = 'path'
        flag = node.inputs['Instances as Layers']
        if flag.is_linked:
            return None
        instance = flag.default_value
        curves = node.inputs['Curves']
    else:
        node = _link(out.inputs[0], 'GeometryNodeSetPosition', 'Geometry')
        if not node:
            return None
        role, instance = 'control', False
        sample = _link(node.inputs['Position'], 'GeometryNodeSampleCurve', 'Position')
        if (not sample or not sample.inputs['Factor'].enabled or
                not _link(sample.inputs['Factor'], 'GeometryNodeSplineParameter', 'Factor')):
            return None
        curves = sample.inputs['Curves']
    selection = node.inputs['Selection']
    ref = _link(curves, 'GeometryNodeObjectInfo', 'Geometry')
    if (selection.is_linked or not selection.default_value or not ref or
            ref.inputs['As Instance'].is_linked or ref.inputs['As Instance'].default_value != instance or
            ref.inputs['Object'].is_linked):
        return None
    curve = ref.inputs['Object'].default_value
    if curve and curve.type == 'CURVE' and not curve.modifiers and not curve.data.bevel_object and not (
            curve.data.bevel_depth or curve.data.extrude or curve.data.taper_object):
        return role, curve
    return None


def _bind(op, context):
    obj, curve, _, _, _ = _inputs(context)
    group = mod = None
    try:
        group = bpy.data.node_groups.new('Stroke Control Curve', 'GeometryNodeTree')
        _build(group, curve)
        mod = obj.modifiers.new('Stroke Control Curve', 'NODES')
        mod.node_group = group
        if mod.node_group != group or _relation(group) != ('control', curve):
            raise ValueError
    except Exception:
        try:
            if mod is not None:
                obj.modifiers.remove(mod)
            if group is not None:
                bpy.data.node_groups.remove(group)
        except Exception:
            op.report({'WARNING'}, _text(context, 'Incomplete cleanup. Undo now.', '清理不完整，请立即撤销。'))
            return {'FINISHED'}
        raise
    return {'FINISHED'}


def _batch(context, key):
    show, role = _DISPLAY[key]
    layer, view = context.view_layer, context.space_data
    relations = {}
    for owner in layer.objects:
        if owner.type != 'GREASEPENCIL':
            continue
        for mod in owner.modifiers:
            if mod.type != 'NODES' or not mod.show_viewport:
                continue
            match = _relation(mod.node_group)
            if match and match[0] == role:
                relations.setdefault(match[1], []).append((owner.session_uid, mod.as_pointer(),
                                                          mod.node_group.session_uid))
    targets = [ob for ob in layer.objects if ob in relations and ob.mode == 'OBJECT' and
               set_management.writable(ob) and not ob.hide_viewport and not context_view.camera_hidden(context, ob)
               and ob.hide_get(view_layer=layer) == show and
               (show or ob.visible_get(view_layer=layer, viewport=view))]
    if show:
        targets = _reachable(layer, targets)
    links = tuple(sorted((ob.session_uid, tuple(sorted(relations[ob]))) for ob in targets))
    return targets, (target(context, key), links, _snapshot(context, targets))


class GREASE_PENCIL_OT_axismeld_stroke_path(_LayerVisibility, bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_stroke_path'
    bl_label = 'Grease Pencil Curve Inputs'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.area, 'type', '') == 'VIEW_3D'

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        self._key = self.command
        if not self._origin or not available(context, self._key)[0]:
            return {'CANCELLED'}
        try:
            if self._key == _BIND:
                self._stamp = _capture(context)
                self._names = (context.active_object.name, _inputs(context)[1].name)
                title = _text(context, 'Set Stroke Control Curve', '设置笔画控制曲线')
                confirm = _text(context, 'Add Modifier', '添加修改器')
            else:
                self.show, role = _DISPLAY[self._key]
                targets, self._stamp = _batch(context, self._key)
                if not targets:
                    self.report({'INFO'}, _text(context, 'No matching direct curve inputs in this view layer.',
                                               '当前视图层没有符合条件的直连曲线。'))
                    return {'CANCELLED'}
                self._source = self._stamp[-1]
                title = (_text(context, 'Grease Pencil Path Curves', '蜡笔路径曲线') if role == 'path'
                         else _text(context, 'Grease Pencil Control Curves', '蜡笔控制曲线'))
                confirm = (_text(context, 'Show Listed', '显示所列曲线') if self.show
                           else _text(context, 'Hide Listed', '隐藏所列曲线'))
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Check curve inputs, visibility and scene ownership.',
                                           '请检查曲线输入、可见性和场景归属。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=490, title=title, confirm_text=confirm, translate=False)

    def check(self, context):
        return False if self._key == _BIND else super().check(context)

    def draw(self, context):
        if self._key == _BIND:
            self.layout.label(text=self._names[0], icon='OBJECT_DATA', translate=False)
            self.layout.label(text=self._names[1], icon='CURVE_DATA', translate=False)
            self.layout.label(text=_text(context, 'Follow the curve by arc length. Keep stroke radii and material.',
                                         '按相对弧长跟随曲线，保留笔画半径和材质。'), translate=False)
            self.layout.label(text=_text(context, 'The modifier affects all strokes, including future strokes.',
                                         '修改器作用于全部笔画，包括后续新增的笔画。'), icon='INFO', translate=False)
            return
        self.layout.label(text=_text(context, 'Curve objects in this view layer, including shared guides.',
                                     '仅当前视图层的曲线物体，含多个笔画共用的参考曲线。'), translate=False)
        self._draw_list(context, _text(context, 'Includes manually hidden curves.', '包括手动隐藏的曲线。')
                        if self.show else _text(context, 'Hidden curves leave the selection.', '隐藏后曲线会退出选择。'))

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not source or self.command != getattr(self, '_key', None):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if not available(ctx, self._key)[0]:
                    raise ValueError
                if self._key == _BIND:
                    if _capture(ctx) != self._stamp:
                        raise ValueError
                    return _bind(self, ctx)
                targets, stamp = _batch(ctx, self._key)
                if not targets or stamp != self._stamp or self.show != _DISPLAY[self._key][0]:
                    raise ValueError
                return self._apply(ctx, targets, _text(ctx, 'Curve visibility changed.', '曲线可见性已变化。'))
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Curve inputs changed or the operation failed.',
                                           '曲线输入已变化或操作失败。'))
            return {'CANCELLED'}


def run(context, command, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    key = command.removeprefix('generate.')
    stamp = target(context, key)
    if not stamp:
        return {'CANCELLED'}

    def open_dialog(ctx, _token):
        if target(ctx, key) != stamp:
            return {'CANCELLED'}
        return bpy.ops.grease_pencil.axismeld_stroke_path('INVOKE_DEFAULT', True, command=key)

    return _after_hotbox_release(context, open_dialog, defer=True)


COMMAND_POLLS = {key: (lambda context, k=key: available(context, k)[0])
                 for key in (*_DISPLAY, 'generate.' + _BIND)}
classes = (GREASE_PENCIL_OT_axismeld_stroke_path,)
