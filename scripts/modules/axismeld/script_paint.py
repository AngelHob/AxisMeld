# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed sphere paint preset. Native weights drive a separate instance preview."""

from math import isfinite
from uuid import uuid4

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty
from mathutils import Vector

from . import context_colors, context_view, distribution_copy, menubar_runtime
from . import paint_reduce_weights as paint
from . import paint_return
from .context_history import _text
from .translations import iface


KEY = 'modify.paint_spheres'
OPTIONS = KEY + '.options'
COMMANDS = (KEY, OPTIONS)
_MARK = '_axismeld_sphere_paint'
_GROUP = 'Sphere Size'
_LIMIT = 8192
_SELECT = 'Select one static local mesh with faces or a sphere paint canvas in Object Mode'
_SIZE = 'Use a fully visible mesh with up to 8192 vertices and 65536 face corners'
_RESTRICT = 'Disable Multi-Paint, Lock Relative and Restrict to Group before painting spheres'
_BROKEN = 'Select the original paint canvas with its unlocked Sphere Size group and visible preview'
_STALE = 'The source, view or paint setup changed. Reopen the command.'
_ERRORS = distribution_copy._ERRORS


def _canvas_group(obj):
    group = obj.vertex_groups.get(_GROUP)
    mesh = obj.data
    if (not group or group.lock_weight or len(obj.vertex_groups) != 1 or not obj.vertex_groups.active or
            mesh.attributes.get(_GROUP) or mesh.use_paint_mask or mesh.use_paint_mask_vertex or
            mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z):
        raise ValueError(_BROKEN)
    return group


def _source(ctx, command, cache):
    ok, reason = context_colors.weight_target(ctx, cache=cache)
    if not ok:
        raise ValueError(reason)
    view, obj, prefs = ctx.space_data, ctx.active_object, ctx.preferences.edit
    mesh = obj.data
    if (command not in COMMANDS or not paint_return._maya(ctx) or not ctx.region_data or
            ctx.screen.is_animation_playing or ctx.window_manager.is_interface_locked or
            not prefs.use_global_undo or not prefs.undo_steps or view.local_view or
            view.use_local_collections or not view.show_object_viewport_mesh or
            not view.show_object_select_mesh or context_view.camera_hidden(ctx, obj) or
            obj.parent or obj.modifiers or obj.constraints or obj.animation_data or
            obj.instance_type != 'NONE' or obj.rigid_body or mesh.shape_keys or mesh.animation_data):
        raise ValueError(_SELECT)
    if not 3 <= len(mesh.vertices) <= _LIMIT or max(len(mesh.edges), len(mesh.loops)) > 65536:
        raise ValueError(_SIZE)
    ts = ctx.tool_settings
    if ts.use_multipaint or ts.use_lock_relative or (ts.weight_paint and ts.weight_paint.use_group_restrict):
        raise ValueError(_RESTRICT)
    if _MARK in obj:
        tag = obj[_MARK]
        if not isinstance(tag, str) or len(tag) != 32:
            raise ValueError(_BROKEN)
        _canvas_group(obj)
    if command == OPTIONS and not paint._panel(ctx, False):
        raise ValueError('Tool Settings are unavailable in this viewport')
    return obj


def available(context, command=KEY, *, cache=None):
    try:
        _source(context, command, cache)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _SELECT


def _signature(ctx, obj):
    return (menubar_runtime.source_token(ctx), ctx.workspace.session_uid, ctx.scene.frame_current_final,
            obj.session_uid, obj.data.session_uid, obj.name, obj.get(_MARK, ''),
            tuple(x for row in obj.matrix_world for x in row), tuple(ctx.region_data.view_rotation))


def target(context, command=KEY):
    try:
        return _signature(context, _source(context, command, {}))
    except _ERRORS:
        return None


def _preview(ctx, canvas):
    children = [child for child in canvas.children if child.get(_MARK) == canvas[_MARK]]
    if len(children) != 1:
        raise ValueError(_BROKEN)
    output = children[0]
    if (output.type != 'MESH' or len(output.modifiers) != 1 or output.library or
            output.override_library or not output.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data)
            or context_view.camera_hidden(ctx, output)):
        raise ValueError(_BROKEN)
    mod = output.modifiers[0]
    tree = mod.node_group if mod.type == 'NODES' else None
    if (not tree or tree.get(_MARK) != canvas[_MARK] or not mod.show_viewport or
            tree.users != 1 or tree.library or tree.override_library):
        raise ValueError(_BROKEN)
    source = tree.nodes.get('Canvas')
    attr = tree.nodes.get('Weight')
    if (not source or source.bl_idname != 'GeometryNodeObjectInfo' or
            source.inputs['Object'].default_value != canvas or source.inputs['Object'].is_linked or
            not attr or attr.bl_idname != 'GeometryNodeInputNamedAttribute' or
            attr.inputs['Name'].default_value != _GROUP or attr.inputs['Name'].is_linked):
        raise ValueError(_BROKEN)
    return output.session_uid, output.name, tree.session_uid, mod.persistent_uid, paint._group_id(_canvas_group(canvas))


def _capture(ctx, command):
    obj = _source(ctx, command, {})
    if any(any(paint._read(obj.data, name, domain) or ()) for name, domain in paint._HIDE):
        raise ValueError(_SIZE)
    geometry = distribution_copy._geometry(obj.data)
    bounds = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    size = (bounds[6] - bounds[0]).length
    if not isfinite(size) or not 0.0001 < size < 1e7 or not obj.matrix_world.to_3x3().determinant():
        raise ValueError(_SELECT)
    return _signature(ctx, obj), geometry, size, _preview(ctx, obj) if _MARK in obj else ()


def _build(tree, canvas, radius, detail):
    tree[_MARK] = canvas[_MARK]
    tree.is_modifier = True
    interface = tree.interface
    for side in ('INPUT', 'OUTPUT'):
        interface.new_socket(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    for name, kind, low, high, value in (
            ('Radius', 'NodeSocketFloat', 0.000001, 1e6, radius),
            ('Subdivisions', 'NodeSocketInt', 1, 2, detail)):
        socket = interface.new_socket(name=name, in_out='INPUT', socket_type=kind)
        socket.structure_type = 'SINGLE'
        socket.min_value, socket.max_value, socket.default_value = low, high, value

    def node(kind, x, y):
        item = tree.nodes.new(kind)
        item.location = x, y
        return item

    link = tree.links.new
    group = node('NodeGroupInput', -740, -410)
    info = node('GeometryNodeObjectInfo', -740, 360)
    info.name = 'Canvas'
    info.transform_space = 'ORIGINAL'
    info.inputs['Object'].default_value = canvas
    info.inputs['As Instance'].default_value = False
    weight = node('GeometryNodeInputNamedAttribute', -740, 50)
    weight.name = 'Weight'
    weight.data_type = 'FLOAT'
    weight.inputs['Name'].default_value = _GROUP
    positive = node('ShaderNodeMath', -495, 120)
    positive.operation = 'GREATER_THAN'
    positive.inputs[1].default_value = 0.0
    link(weight.outputs['Attribute'], positive.inputs[0])
    # Bound the live graph as well, even if more vertices are added later.
    cap = node('ShaderNodeMath', -495, -95)
    cap.operation = 'LESS_THAN'
    cap.inputs[1].default_value = _LIMIT
    link(node('GeometryNodeInputIndex', -740, -220).outputs[0], cap.inputs[0])
    both = node('FunctionNodeBooleanMath', -265, 150)
    both.operation = 'AND'
    link(positive.outputs[0], both.inputs[0])
    link(cap.outputs[0], both.inputs[1])
    detail_cap = node('ShaderNodeMath', -495, -430)
    detail_cap.operation = 'MINIMUM'
    detail_cap.inputs[1].default_value = 2.0
    link(group.outputs['Subdivisions'], detail_cap.inputs[0])
    sphere = node('GeometryNodeMeshIcoSphere', -255, -220)
    link(group.outputs['Radius'], sphere.inputs['Radius'])
    link(detail_cap.outputs[0], sphere.inputs['Subdivisions'])
    scatter = node('GeometryNodeInstanceOnPoints', 0, 300)
    link(info.outputs['Geometry'], scatter.inputs['Points'])
    link(both.outputs[0], scatter.inputs['Selection'])
    link(sphere.outputs['Mesh'], scatter.inputs['Instance'])
    link(weight.outputs['Attribute'], scatter.inputs['Scale'])
    link(scatter.outputs['Instances'], node('NodeGroupOutput', 250, 300).inputs['Geometry'])


def _enter(ctx, op, obj):
    group = _canvas_group(obj)
    desired = paint._group_id(group)
    previous = paint._group_id(obj.vertex_groups.active)
    return paint._enter(ctx, op, (desired, previous, op.show_options))


def _create(ctx, op, source, size):
    canvas = output = mesh = empty = tree = None
    layer = ctx.view_layer
    try:
        # Bake the source linear transform into the blank canvas. The preview
        # uses its local geometry, so non-uniform source scales do not squash balls.
        matrix = source.matrix_world.copy()
        linear = matrix.to_3x3()
        right = ctx.region_data.view_rotation @ Vector((1, 0, 0))
        margin = size * 1.15 + op.radius
        mesh = bpy.data.meshes.new('Sphere Paint')
        reflected = linear.determinant() < 0
        mesh.from_pydata([linear @ v.co for v in source.data.vertices], [],
                         [tuple(face.vertices)[::-1] if reflected else tuple(face.vertices)
                          for face in source.data.polygons])
        mesh.update()
        mesh.use_mirror_x = mesh.use_mirror_y = mesh.use_mirror_z = False
        canvas = bpy.data.objects.new(source.name + ' Paint', mesh)
        canvas.location = matrix.translation + right * margin
        canvas.hide_render = True
        canvas[_MARK] = uuid4().hex
        canvas.vertex_groups.new(name=_GROUP)
        canvas.vertex_groups.active_index = 0
        empty = bpy.data.meshes.new('Sphere Preview')
        output = bpy.data.objects.new(source.name + ' Spheres', empty)
        output.parent = canvas
        output.location = right * margin
        output.hide_render = output.hide_select = True
        output[_MARK] = canvas[_MARK]
        tree = bpy.data.node_groups.new('Sphere Paint', 'GeometryNodeTree')
        _build(tree, canvas, op.radius, op.detail)
        output.modifiers.new('Sphere Paint', 'NODES').node_group = tree
        ctx.scene.collection.objects.link(canvas)
        ctx.scene.collection.objects.link(output)
        layer.update()
        _preview(ctx, canvas)
        if not canvas.visible_get(view_layer=layer, viewport=ctx.space_data):
            raise ValueError(_BROKEN)
        canvas.select_set(True, view_layer=layer)
        layer.objects.active = canvas
        source.select_set(False, view_layer=layer)
        if not canvas.select_get(view_layer=layer) or ctx.active_object != canvas:
            raise RuntimeError
        status = _enter(ctx, op, canvas)
        if 'FINISHED' in status and canvas.mode == 'WEIGHT_PAINT':
            return status
        raise RuntimeError
    except Exception:
        try:
            if canvas is not None and canvas.mode != 'OBJECT':
                if ctx.active_object != canvas or canvas.mode != 'WEIGHT_PAINT':
                    raise RuntimeError
                bpy.ops.paint.weight_paint_toggle('EXEC_DEFAULT', False)
                if canvas.mode != 'OBJECT':
                    raise RuntimeError
            for owner, item in ((bpy.data.objects, output), (bpy.data.node_groups, tree),
                                (bpy.data.meshes, empty), (bpy.data.objects, canvas), (bpy.data.meshes, mesh)):
                if item is not None:
                    owner.remove(item, do_unlink=True)
            source.select_set(True, view_layer=layer)
            layer.objects.active = source
        except Exception:
            op.report({'ERROR'}, _text(ctx, 'Incomplete rollback. Undo this operation.', '回滚未完成，请撤销。'))
            return {'FINISHED'}
        op.report({'WARNING'}, _text(ctx, 'Could not start sphere painting', '无法启动球体绘制'))
        return {'CANCELLED'}


class PAINT_OT_axismeld_paint_spheres(bpy.types.Operator):
    bl_idname = 'paint.axismeld_paint_spheres'
    bl_label = 'Sphere Paint Preset on a Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    radius: FloatProperty(default=0.1, min=0.000001, max=1e6, subtype='DISTANCE',
                          precision=6, options={'SKIP_SAVE'})
    detail: IntProperty(min=1, max=2, default=2, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._key = OPTIONS if self.show_options else KEY
        try:
            self._before = _capture(context, self._key)
            self.radius = self._before[2] * 0.025
            if not self._before[0][0]:
                raise ValueError(_STALE)
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _SELECT))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=530, title=_text(context, self.bl_label, '球体绘制预设（副本）'), translate=False)

    def draw(self, context):
        layout = self.layout
        def line(en, zh):
            layout.label(text=_text(context, en, zh), translate=False)
        layout.label(text=self._before[0][5], icon='OUTLINER_OB_MESH', translate=False)
        if self._before[3]:
            line('Resume weight painting on this canvas.', '继续绘制此画布的球体权重。')
            layout.label(text=self._before[3][1], icon='MOD_NODES', translate=False)
            line('After painting, unlock preview selection in the Outliner.',
                 '退出绘制后，可在大纲中解除预览物体的禁选。')
            line('Adjust size and detail on the preview modifier.', '在预览物体的修改器中调整半径和细分。')
        else:
            line('On the right, create a blank canvas and an unselectable preview.',
                 '沿当前视图右向新增空白网格副本和禁选预览。')
            line('Both are excluded from rendering. Frame All to see them.',
                 '两者均不渲染。如未入镜，可框显全部。')
            settings = layout.column()
            settings.enabled = self.show_options
            settings.prop(self, 'radius', text=_text(context, 'Radius at Full Weight', '满权重半径'), translate=False)
            settings.prop(self, 'detail', text=_text(context, 'Subdivisions', '球体细分'), translate=False)
        line('Paint Sphere Size. Zero weight removes a sphere. No scripts run.',
             '绘制 Sphere Size 顶点组，权重为零时球体消失。不运行脚本。')
        if self.show_options:
            line('Show native Tool Settings.', '同时显示原生工具设置。')

    def execute(self, context):
        before = getattr(self, '_before', None)
        source = menubar_runtime._from_token(context, before[0][0], True) if before else None
        if not source or self._key != (OPTIONS if self.show_options else KEY):
            return {'CANCELLED'}
        self._before = None
        with menubar_runtime._override(source):
            ctx = bpy.context
            try:
                if not isfinite(self.radius) or _capture(ctx, self._key) != before:
                    raise ValueError
                if before[3]:
                    return _enter(ctx, self, ctx.active_object)
                return _create(ctx, self, ctx.active_object, before[2])
            except _ERRORS:
                self.report({'WARNING'}, iface(_STALE))
                return {'CANCELLED'}


def run(context, command=KEY):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.paint.axismeld_paint_spheres('INVOKE_DEFAULT', True, show_options=command == OPTIONS)


COMMAND_POLLS = {cmd: (lambda context, key=cmd: available(context, key)[0]) for cmd in COMMANDS}
classes = (PAINT_OT_axismeld_paint_spheres,)
