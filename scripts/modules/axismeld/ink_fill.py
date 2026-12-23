# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Grease Pencil points follow the nearest sample in a closed mesh's fog volume."""

from math import isfinite

import bpy
from bpy.props import FloatProperty
from mathutils import Vector

from . import (context_view, distribution_copy, distribution_dynamics, ink_modifier, ink_tubes,
               layer_cleanup, menubar_runtime, muscle_displace, parent_options, set_management,
               stroke_convert)
from .custom_axis import text


KEY = 'set_modifier_fill_object'
SUPPORTED = frozenset({KEY})
_NAME = 'Stroke Interior Grid Attraction'
_TAG = '_axismeld_ink_fill_v1'
_PICK = 'Select an active single-layer Grease Pencil and a closed mesh, or just the connected drawing'
_STACK = 'Use an unmodified drawing or its original interior grid modifier'
_SOURCE = 'Use visible unlocked local strokes on a single layer and frame'
_CAGE = 'Choose a closed outward-facing static mesh with no modifiers'
_ERRORS = ink_modifier._ERRORS + (MemoryError,)


def _build(tree, layer):
    tree.is_modifier = True
    socket = tree.interface.new_socket
    for side in ('INPUT', 'OUTPUT'):
        socket(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    socket(name='Fill Mesh', in_out='INPUT', socket_type='NodeSocketObject')
    strength = socket(name='Attraction', in_out='INPUT', socket_type='NodeSocketFloat')
    strength.structure_type = 'SINGLE'
    strength.min_value, strength.max_value, strength.default_value = 0, 1, 0.25

    def node(kind, x, y, **settings):
        n = tree.nodes.new(kind)
        n.location = x * 220, y
        for key, value in settings.items():
            setattr(n, key, value)
        return n

    link = tree.links.new
    group = node('NodeGroupInput', 0, 380).outputs
    info = node('GeometryNodeObjectInfo', 1, 60, transform_space='RELATIVE')
    info.inputs['As Instance'].default_value = False
    link(group['Fill Mesh'], info.inputs['Object'])
    geometry = info.outputs['Geometry']
    volume = node('GeometryNodeMeshToVolume', 2, 60)
    volume.inputs['Resolution Mode'].default_value = 'Amount'
    volume.inputs['Voxel Amount'].default_value = 48.0
    volume.inputs['Interior Band Width'].default_value = 0.0001
    link(geometry, volume.inputs['Mesh'])

    # Both voxel resolution and grid spacing follow the same local bounding diagonal.
    bounds = node('GeometryNodeBoundBox', 2, -330)
    link(geometry, bounds.inputs['Geometry'])
    diagonal = node('ShaderNodeVectorMath', 3, -330, operation='DISTANCE')
    link(bounds.outputs['Min'], diagonal.inputs[0])
    link(bounds.outputs['Max'], diagonal.inputs[1])
    spacing = node('ShaderNodeMath', 4, -330, operation='DIVIDE')
    link(diagonal.outputs['Value'], spacing.inputs[0])
    spacing.inputs[1].default_value = 16.0
    floor = node('ShaderNodeMath', 5, -330, operation='MAXIMUM')
    link(spacing.outputs[0], floor.inputs[0])
    floor.inputs[1].default_value = 0.0001
    grid = node('GeometryNodeDistributePointsInVolume', 6, 60)
    grid.inputs['Mode'].default_value = 'Grid'
    grid.inputs['Threshold'].default_value = 0.95
    link(volume.outputs['Volume'], grid.inputs['Volume'])
    link(floor.outputs[0], grid.inputs['Spacing'])

    near = node('GeometryNodeProximity', 7, 60, target_element='POINTS')
    link(grid.outputs['Points'], near.inputs[0])
    named = node('GeometryNodeInputNamedLayerSelection', 7, 340)
    named.inputs['Name'].default_value = layer
    eligible = node('FunctionNodeBooleanMath', 8, 340, operation='AND')
    link(named.outputs[0], eligible.inputs[0])
    link(near.outputs['Is Valid'], eligible.inputs[1])
    position = node('GeometryNodeInputPosition', 7, -280)
    delta = node('ShaderNodeVectorMath', 8, 60, operation='SUBTRACT')
    link(near.outputs['Position'], delta.inputs[0])
    link(position.outputs[0], delta.inputs[1])
    amount = node('ShaderNodeVectorMath', 9, 60, operation='SCALE')
    link(delta.outputs[0], amount.inputs[0])
    link(group['Attraction'], amount.inputs['Scale'])
    move = node('GeometryNodeSetPosition', 10, 380)
    link(group['Geometry'], move.inputs['Geometry'])
    link(eligible.outputs[0], move.inputs['Selection'])
    link(amount.outputs[0], move.inputs['Offset'])
    link(move.outputs[0], node('NodeGroupOutput', 11, 380).inputs[0])
    if (grid.inputs['Mode'].default_value != 'Grid' or
            volume.inputs['Resolution Mode'].default_value != 'Amount' or
            any(not link_item.is_valid for link_item in tree.links)):
        raise ValueError(_STACK)
    tree[_TAG] = muscle_displace._structure(tree)


def _inputs(mod, layer, full):
    tree = mod.node_group if mod.type == 'NODES' else None
    if (not tree or not tree.get(_TAG) or tree.users != 1 or not set_management.writable(tree)
            or tree.animation_data or tree.asset_data or tree.use_fake_user or len(tree.nodes) > 24
            or mod.show_render or mod.show_in_editmode or not mod.show_viewport):
        raise ValueError(_STACK)
    if full and (tree[_TAG] != muscle_displace._structure(tree) or
                 not any(n.bl_idname == 'GeometryNodeInputNamedLayerSelection' and
                         n.inputs['Name'].default_value == layer for n in tree.nodes)):
        raise ValueError(_STACK)
    inputs = {s.name: getattr(mod.properties.inputs, s.identifier) for s in tree.interface.items_tree
              if s.item_type == 'SOCKET' and s.in_out == 'INPUT' and s.bl_socket_idname != 'NodeSocketGeometry'}
    fields = inputs['Fill Mesh'], inputs['Attraction']
    if any(field.is_property_readonly('value') for field in fields):
        raise ValueError(_STACK)
    return fields


def _source(ctx, command, full=False):
    from .hotbox_generate import _view

    if (command.removeprefix('generate.') != KEY or not _view(ctx) or
            layer_cleanup._reason(ctx, layer_cleanup.PATHS)):
        raise ValueError(_PICK)
    selected = tuple(ctx.selected_objects)
    obj = ctx.active_object
    if (not obj or obj.type != 'GREASEPENCIL' or obj not in selected or len(selected) not in (1, 2) or
            not ctx.space_data.show_object_select_grease_pencil or
            not ctx.space_data.show_object_viewport_grease_pencil or
            any(o.hide_select or not o.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data)
                or context_view.camera_hidden(ctx, o) for o in selected)):
        raise ValueError(_PICK)
    cage = next((o for o in selected if o != obj), None)
    data = obj.data
    layer = data.layers.active
    if (not set_management.writable(obj) or not set_management.writable(data) or obj.animation_data or
            obj.parent or obj.constraints or obj.is_instancer or obj.asset_data or obj.shader_effects or
            data.animation_data or data.users != 1 or not layer or len(data.layers) != 1 or
            len(layer.frames) != 1 or layer.parent_group or layer.parent or not layer.name or
            layer.hide or layer.lock or layer.lock_frame or layer.viewlayer_render or layer.opacity <= 0 or
            layer.mask_layers or not layer.matrix_local.is_identity or
            not parent_options._representable(obj.matrix_world) or obj.matrix_world.determinant() <= 1e-10):
        raise ValueError(_SOURCE)
    frame = layer.current_frame()
    drawing = frame.drawing if frame else None
    if not drawing or drawing.user_count != 1 or not 2 <= len(drawing.curve_offsets) <= 4097:
        raise ValueError(_SOURCE)
    if len(obj.modifiers) > 1:
        raise ValueError(_STACK)
    mod = obj.modifiers[0] if obj.modifiers else None
    fields = _inputs(mod, layer.name, full) if mod else ()
    previous = fields[0].value if fields else None
    if bool(cage) == bool(previous):
        raise ValueError('Select only the connected drawing to disconnect first' if previous else _PICK)
    if cage:
        if not getattr(bpy.app.build_options, 'openvdb', False):
            raise ValueError('OpenVDB is required for interior grid attraction')
        if (cage.type != 'MESH' or not ink_modifier._plain(cage) or
                not ctx.space_data.show_object_select_mesh or not ctx.space_data.show_object_viewport_mesh or
                not set_management.writable(cage.data) or cage.data.animation_data or cage.data.shape_keys or
                not 4 <= len(cage.data.polygons) <= 100000 or len(cage.data.loops) > 400000 or
                len(cage.data.vertices) > 200000 or len(cage.data.edges) > 400000 or
                cage.display_type == 'BOUNDS' or not cage.matrix_world.determinant() > 1e-10):
            raise ValueError(_CAGE)
    stamp = (menubar_runtime.source_token(ctx), ctx.workspace.session_uid, ctx.scene.session_uid,
             ctx.view_layer.as_pointer(), ctx.space_data.as_pointer(), ctx.scene.frame_current_final,
             ink_tubes._identity(obj), ink_tubes._identity(cage) if cage else (), layer.as_pointer(),
             layer.name, frame.frame_number, drawing.as_pointer(), len(drawing.curve_offsets),
             (mod.as_pointer(), mod.name, mod.node_group.session_uid, layer_cleanup._id(previous),
              fields[1].value) if mod else ())
    if full:
        if (not stamp[0] or layer_cleanup._shared(ctx, set(selected)) or
                not set(selected).issubset(context_view.selectable(ctx)) or
                {o for o in ctx.view_layer.objects if o.select_get(view_layer=ctx.view_layer)} != set(selected)):
            raise ValueError(_PICK)
        if cage:
            distribution_dynamics._closed(cage.data)
            relative = obj.matrix_world.inverted() @ cage.matrix_world
            bounds = [relative @ Vector(corner) for corner in cage.bound_box]
            diagonal = (bounds[6] - bounds[0]).length
            if (not 0.01 <= diagonal <= 1e6 or
                    any(not abs(x) <= diagonal * 10000 for point in bounds for x in point)):
                raise ValueError(_CAGE)
            strokes = []
            count = 0
            for stroke in drawing.strokes:
                count += len(stroke.points)
                if (count > 32768 or stroke.curve_type != 1 or not stroke_convert._visible_style(obj, stroke)):
                    raise ValueError(_SOURCE)
                mat = obj.material_slots[stroke.material_index].material if obj.material_slots else None
                if mat and mat.grease_pencil.lock:
                    raise ValueError(_SOURCE)
                points = tuple(tuple(p.position) for p in stroke.points)
                if not all(isfinite(x) for point in points for x in point):
                    raise ValueError(_SOURCE)
                strokes.append((layer_cleanup._id(mat), points))
            stamp += (distribution_copy._geometry(cage.data), tuple(strokes))
    return stamp, obj, cage, fields


def available(context, command, *, cache=None):
    try:
        _source(context, command)
        return True, ''
    except ValueError as error:
        return False, str(error) or _PICK
    except _ERRORS:
        return False, _PICK


def target(context, command, *, cache=None):
    try:
        return _source(context, command)[0]
    except _ERRORS:
        return None


def _connect(ctx, obj, cage, strength):
    tree = mod = None
    try:
        tree = bpy.data.node_groups.new(_NAME, 'GeometryNodeTree')
        layer = obj.data.layers.active.name
        _build(tree, layer)
        mod = obj.modifiers.new(_NAME, 'NODES')
        mod.show_render = False
        mod.show_in_editmode = False
        mod.node_group = tree
        fields = _inputs(mod, layer, True)
        muscle_displace._write(obj, fields, (cage, strength))
        ctx.view_layer.update()
    except Exception:
        try:
            if mod is not None:
                obj.modifiers.remove(mod)
            if tree is not None:
                if tree.users:
                    raise ValueError
                bpy.data.node_groups.remove(tree)
        except Exception:
            raise muscle_displace._Incomplete
        raise


class GREASE_PENCIL_OT_axismeld_ink_fill(bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_ink_fill'
    bl_label = 'Grease Pencil Interior Grid Attraction'
    bl_options = {'INTERNAL', 'UNDO'}

    strength: FloatProperty(default=0.25, min=0, max=1, subtype='FACTOR', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, obj, cage, fields = _source(context, KEY, True)
            self._name = obj.name + ' · ' + obj.data.layers.active.name
            self._disconnect = cage is None
            self._target = (cage or fields[0].value).name
            if fields:
                self.strength = fields[1].value
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Use a closed outward mesh and editable poly strokes.',
                                          '请选择闭合且法线朝外的网格与可编辑的折线笔画。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=text(context, self.bl_label, '蜡笔内部点阵吸引'),
            confirm_text=text(context, 'Disconnect', '断开') if self._disconnect else
            text(context, 'Connect', '连接'), translate=False)

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._name, translate=False)
        ui.label(text=self._target, icon='OBJECT_DATA', translate=False)
        if self._disconnect:
            ui.label(text=text(context, 'Clear the mesh link. Keep the modifier and strength.',
                               '清空网格引用，保留修改器和吸引强度。'), translate=False)
            return
        ui.prop(self, 'strength', text=text(context, 'Attraction', '吸引强度'), translate=False)
        ui.label(text=text(context, 'Move stroke points toward nearby interior grid points.',
                           '将笔画点拉向网格内最近的体素采样点。'), translate=False)
        ui.label(text=text(context, 'Viewport only. Affects future strokes on the named layer.',
                           '仅视口生效，影响该名称图层后续新增笔画。'), translate=False)
        ui.label(text=text(context, 'Thin meshes may give no points. No collision simulation.',
                           '薄网格可能采不到内部点。此功能不模拟碰撞。'), icon='INFO', translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        source = menubar_runtime._from_token(context, stamp[0], True) if stamp else None
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                current, obj, cage, fields = _source(ctx, KEY, True)
                if current != stamp or self._disconnect != (cage is None):
                    raise ValueError
                if not cage:
                    muscle_displace._write(obj, fields[:1], (None,))
                elif not 0 < self.strength <= 1:
                    self.report({'WARNING'}, text(ctx, 'Use positive attraction', '请设置大于零的吸引强度'))
                    return {'CANCELLED'}
                elif fields:
                    muscle_displace._write(obj, fields, (cage, self.strength))
                else:
                    _connect(ctx, obj, cage, self.strength)
        except muscle_displace._Incomplete:
            return ink_tubes._incomplete(self, context)
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Source changed or interior grid setup failed.',
                                          '来源已变化或内部点阵设置失败。'))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    stamp = target(context, command)
    if not stamp:
        return {'CANCELLED'}

    def open_dialog(ctx, _token):
        if target(ctx, command) != stamp:
            return {'CANCELLED'}
        return bpy.ops.grease_pencil.axismeld_ink_fill('INVOKE_DEFAULT')

    return _after_hotbox_release(context, open_dialog, defer=True)


classes = (GREASE_PENCIL_OT_axismeld_ink_fill,)
