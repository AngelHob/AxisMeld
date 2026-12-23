# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One rigid group, following translation only on an independent Simple Deform copy."""

from array import array
from hashlib import blake2b
from math import fsum, isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty

from . import menubar_runtime
from .cleanup_selection import _text


_FIELDS = ('deform_method', 'deform_axis', 'factor', 'lock_x', 'lock_y', 'lock_z',
           'vertex_group', 'invert_vertex_group')
_REST = 'rest_position'


def _target(context):
    obj, view = context.active_object, context.space_data
    undo = context.preferences.edit
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            context.screen.is_animation_playing or not undo.use_global_undo or not undo.undo_steps or
            not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.is_evaluated or
            tuple(context.selected_objects) != (obj,) or obj != context.view_layer.objects.active or
            obj.hide_select or not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            not context.scene.is_editable or context.scene.library or context.scene.override_library or
            obj.parent or obj.constraints or obj.rigid_body or obj.instance_type != 'NONE' or
            len(obj.modifiers) != 1 or obj.add_rest_position_attribute):
        return None
    mesh, group, modifier = obj.data, obj.vertex_groups.active, obj.modifiers[0]
    if (modifier.type != 'SIMPLE_DEFORM' or not modifier.show_viewport or modifier.origin or
            (modifier.vertex_group and not obj.vertex_groups.get(modifier.vertex_group)) or
            not group or not group.name.isprintable() or group.name.startswith('.') or
            group.name in {_REST, 'position', 'id', 'normal', 'material_index', 'sharp_face', 'sharp_edge'} or
            mesh.is_editmode or mesh.shape_keys or not mesh.polygons or
            not 4 <= len(mesh.vertices) <= 100_000 or len(mesh.loops) > 600_000 or len(mesh.edges) > 400_000 or
            any(mesh.attributes.get(n) is not None for n in (
                _REST, group.name, '.hide_vert', '.hide_edge', '.hide_poly')) or
            any(d.users != 1 or not d.is_editable or d.library or d.override_library or d.animation_data
                for d in (obj, mesh))):
        return None
    return obj


def _array(items, prop='co', kind='f', width=3):
    data = array(kind, [0]) * (len(items) * width)
    items.foreach_get(prop, data)
    if kind == 'f' and not all(map(isfinite, data)):
        raise ValueError
    return data


def _capture(context):
    obj = _target(context)
    if (not obj or tuple(obj.users_scene) != (context.scene,) or obj.children or
            any(o.instance_collection and obj.name in o.instance_collection.all_objects for o in bpy.data.objects)):
        raise ValueError
    mesh, group, modifier = obj.data, obj.vertex_groups.active, obj.modifiers[0]
    matrix = tuple(v for row in obj.matrix_world for v in row)
    if not all(map(isfinite, matrix)) or abs(obj.matrix_world.to_3x3().determinant()) < 1e-10:
        raise ValueError
    mask = bytearray()
    index = group.index
    for vertex in mesh.vertices:
        weight = next((w.weight for w in vertex.groups if w.group == index), 0.0)
        if weight not in (0.0, 1.0):
            raise ValueError
        mask.append(int(weight))
    if not 3 <= sum(mask) < len(mask):
        raise ValueError
    rest = _array(mesh.vertices)
    moved = _array(obj.evaluated_get(context.evaluated_depsgraph_get()).data.vertices)
    if len(rest) != len(moved):
        raise ValueError
    digest = blake2b(digest_size=32)
    for data in (mask, rest, moved, _array(mesh.edges, 'vertices', 'i', 2),
                 _array(mesh.polygons, 'loop_start', 'i', 1), _array(mesh.loops, 'vertex_index', 'i', 1)):
        digest.update(len(data).to_bytes(4, 'little'))
        digest.update(data)
    stamp = (obj.session_uid, mesh.session_uid, obj.name, matrix, group.name, group.as_pointer(),
             modifier.as_pointer(), tuple(getattr(modifier, key) for key in _FIELDS),
             tuple(modifier.limits), digest.digest())
    return obj, stamp, mask, rest, moved


def _graph(tree, name, strength=None):
    def node(kind, x, y):
        item = tree.nodes.new(kind)
        item.location = x, y
        return item

    for direction in ('OUTPUT', 'INPUT'):
        tree.interface.new_socket(name='Geometry', in_out=direction, socket_type='NodeSocketGeometry')
    link = tree.links.new
    geometry = node('NodeGroupInput', -820, 300).outputs[0]
    group = node('GeometryNodeInputNamedAttribute', -820, 60)
    group.data_type = 'FLOAT'
    group.inputs['Name'].default_value = name
    rest = node('GeometryNodeInputNamedAttribute', -820, -150)
    rest.data_type = 'FLOAT_VECTOR'
    rest.inputs['Name'].default_value = _REST
    valid = node('FunctionNodeBooleanMath', -570, 40)
    valid.operation = 'AND'
    link(group.outputs['Attribute'], valid.inputs[0])
    link(rest.outputs['Exists'], valid.inputs[1])
    delta = node('ShaderNodeVectorMath', -570, -160)
    delta.operation = 'SUBTRACT'
    link(node('GeometryNodeInputPosition', -820, -365).outputs[0], delta.inputs[0])
    link(rest.outputs['Attribute'], delta.inputs[1])
    mean = node('GeometryNodeAttributeStatistic', -320, 125)
    mean.data_type = 'FLOAT_VECTOR'
    mean.domain = 'POINT'
    link(geometry, mean.inputs['Geometry'])
    link(valid.outputs[0], mean.inputs['Selection'])
    link(delta.outputs[0], mean.inputs['Attribute'])
    x = 420 if strength is not None else 0
    adjust = node('GeometryNodeSetPosition', x, 300)
    link(geometry, adjust.inputs['Geometry'])
    link(valid.outputs[0], adjust.inputs['Selection'])
    if strength is None:
        link(rest.outputs['Attribute'], adjust.inputs['Position'])
        link(mean.outputs['Mean'], adjust.inputs['Offset'])
    else:
        # Offset the evaluated position by a fraction of the correction to mean translation.
        correction = node('ShaderNodeVectorMath', -70, 0)
        correction.operation = 'SUBTRACT'
        link(mean.outputs['Mean'], correction.inputs[0])
        link(delta.outputs[0], correction.inputs[1])
        blend = node('ShaderNodeVectorMath', 160, 0)
        blend.operation = 'SCALE'
        blend.inputs['Scale'].default_value = strength
        link(correction.outputs[0], blend.inputs[0])
        link(blend.outputs[0], adjust.inputs['Offset'])
    link(adjust.outputs[0], node('NodeGroupOutput', x + 240, 300).inputs[0])


def _matches(obj, graph, mask, rest, moved, strength=None):
    result = _array(obj.evaluated_get(graph).data.vertices)
    if len(result) != len(rest):
        return False
    count = sum(mask)
    shift = [fsum(moved[i * 3 + axis] - rest[i * 3 + axis]
                  for i, inside in enumerate(mask) if inside) / count for axis in range(3)]
    for i, value in enumerate(result):
        expected = rest[i] + shift[i % 3] if mask[i // 3] else moved[i]
        if strength is not None and mask[i // 3]:
            expected = moved[i] + strength * (expected - moved[i])
        if abs(value - expected) > 2e-5 * max(1.0, abs(expected), abs(rest[i])):
            return False
    return True


def _create(context, obj, mask, rest, moved, offset, strength=None):
    label = _text(context, 'Rigid Translation Copy', '单组保形平移副本')
    mesh = copy = tree = None
    try:
        mesh = obj.data.copy()
        copy = bpy.data.objects.new(label, mesh)
        copy.hide_render = True
        matrix = obj.matrix_world.copy()
        matrix[0][3] += offset
        copy.matrix_world = matrix
        copy.add_rest_position_attribute = True
        original = obj.modifiers[0]
        deform = copy.modifiers.new(original.name, 'SIMPLE_DEFORM')
        for field in _FIELDS:
            setattr(deform, field, getattr(original, field))
        deform.limits = original.limits[:]
        name = obj.vertex_groups.active.name
        if copy.vertex_groups.get(name) is None:
            raise ValueError
        tree = bpy.data.node_groups.new(label, 'GeometryNodeTree')
        _graph(tree, name, strength)
        nodes = copy.modifiers.new(label, 'NODES')
        nodes.node_group = tree
        nodes.show_in_editmode = False
        context.scene.collection.objects.link(copy)
        context.view_layer.update()
        if (not copy.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                not _matches(copy, context.evaluated_depsgraph_get(), mask, rest, moved, strength)):
            raise ValueError
    except Exception:
        if copy is not None:
            bpy.data.objects.remove(copy, do_unlink=True)
        if tree is not None and not tree.users:
            bpy.data.node_groups.remove(tree)
        if mesh is not None and not mesh.users:
            bpy.data.meshes.remove(mesh)
        raise


class OBJECT_OT_axismeld_rigid_translation_copy(bpy.types.Operator):
    bl_idname = 'object.axismeld_rigid_translation_copy'
    bl_label = 'Rigid Group Copy (Translation Only, No Rotation)'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    strength: FloatProperty(name='Strength', subtype='FACTOR', default=1.0, min=0.0, max=1.0,
                            options={'SKIP_SAVE'})
    offset: FloatProperty(subtype='DISTANCE', unit='LENGTH', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _target(context) is not None

    def invoke(self, context, event):
        try:
            self._token = menubar_runtime.source_token(context)
            obj, self._stamp, mask, _, _ = _capture(context)
            self._count = sum(mask)
            self.offset = max(0.001, obj.dimensions.x * 1.25)
        except (AttributeError, ReferenceError, ValueError, RuntimeError, ArithmeticError, MemoryError):
            self.report({'WARNING'}, _text(context, 'Use one static Simple Deform mesh and a binary group '
                                           'of at least three vertices, with some vertices outside.',
                                           '请选择仅有简单形变的静态网格，活动组权重限 0 或 1，至少三个成员并留有组外顶点。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=430, title=_text(context, 'Rigid Group Copy (No Rotation)', '单组保形副本（不跟随旋转）'),
            confirm_text=_text(context, 'Create Copy', '创建副本'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._stamp[2], translate=False, icon='MESH_DATA')
        layout.label(text=f'{self._stamp[4]}  ({self._count})', translate=False, icon='GROUP_VERTEX')
        if self.show_options:
            layout.prop(self, 'strength', slider=True, translate=False,
                        text=_text(context, 'Rigid Strength', '保形强度'))
            layout.label(text=_text(context, '0 keeps deformation. 1 follows mean translation only.',
                                    '0 保留原变形，1 仅跟随组内平均平移。'), translate=False)
        else:
            layout.label(text=_text(context, 'All members follow one mean displacement. No rotation or scaling.',
                                    '整个组跟随同一平均位移，不跟随旋转和缩放。'), translate=False)
        layout.label(text=_text(context, 'Independent copy in the scene root. Hidden from rendering.',
                                '独立副本位于场景根集合，不参与渲染。'), translate=False)
        layout.prop(self, 'offset', text=_text(context, 'World X Offset', '世界 X 偏移'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        strength = self.strength if self.show_options else None
        if not source or not isfinite(self.offset) or (strength is not None and not 0 <= strength <= 1):
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            try:
                obj, current, mask, rest, moved = _capture(context)
                if current != self._stamp:
                    raise ValueError
                _create(context, obj, mask, rest, moved, self.offset, strength)
            except Exception:
                self.report({'WARNING'}, _text(context, 'The target changed or rigid translation could not be evaluated.',
                                               '目标已变动，或无法求得可靠的单组保形平移结果。'))
                return {'CANCELLED'}
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_rigid_translation_copy,)
