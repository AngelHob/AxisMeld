# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent font outlines, evaluated displacement and live geometry references."""
from array import array
from functools import partial
from hashlib import blake2s
from math import isfinite

import bpy
from bpy.props import EnumProperty
from mathutils import Vector

from . import menubar_runtime, set_management
from .cleanup_selection import _text


_ACTIONS = {
    'TEXT': ('object.type_to_curves', 'Text to Outline Curve', '文字转轮廓曲线'),
    'STATIC': ('object.displacement_to_polygons', 'Displace Modifier to Mesh', '置换修改器转网格'),
    'LIVE': ('object.displacement_to_polygons_with_history', 'Live Displaced Mesh', '实时置换网格'),
}
_ERRORS = (AttributeError, RuntimeError, ReferenceError, TypeError, ValueError, OverflowError, MemoryError)


def _target(context, action):
    view, layer = context.space_data, context.view_layer.active_layer_collection
    obj, collection = context.active_object, context.collection
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or view.use_local_collections or context.screen.is_animation_playing or
            context.window_manager.is_interface_locked or not context.preferences.edit.use_global_undo or
            not context.preferences.edit.undo_steps or not layer or not layer.visible_get() or
            not collection or layer.collection != collection or collection.hide_select or
            not obj or obj.type != ('FONT' if action == 'TEXT' else 'MESH') or obj.mode != 'OBJECT' or
            tuple(context.selected_objects) != (obj,) or obj.hide_select or obj.is_instancer or
            obj.parent or obj.constraints or obj.rigid_body or obj.data.shape_keys or obj.data.is_editmode or
            not all(set_management.writable(item) for item in (context.scene, collection, obj, obj.data)) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    if action == 'TEXT':
        if (not view.show_object_viewport_curve or not view.show_object_select_curve or obj.modifiers or
                not 0 < len(obj.data.body) <= 4096 or not obj.data.body.strip()):
            return None
    else:
        mesh = obj.data
        if (not view.show_object_viewport_mesh or not view.show_object_select_mesh or
                len(obj.modifiers) != 1 or not 0 < len(mesh.polygons) <= 1_000_000 or
                len(mesh.vertices) > 1_500_000 or len(mesh.loops) > 6_000_000 or
                any(slot.link != 'DATA' for slot in obj.material_slots)):
            return None
        mod = obj.modifiers[0]
        if mod.type != 'DISPLACE' or not mod.show_viewport or not mod.strength:
            return None
    return obj


def _outlines(obj, graph):
    # Native font conversion builds one spline for each glyph contour and counter.
    # Neither the temporary curve nor its material/font references enter Main.
    evaluated = obj.evaluated_get(graph)
    temp = evaluated.to_curve(graph, apply_modifiers=False)
    try:
        rows = []
        total = 0
        for spline in temp.splines:
            points = spline.bezier_points
            total += len(points)
            if (spline.type != 'BEZIER' or not spline.use_cyclic_u or
                    len(points) < 2 or total > 250_000):
                raise ValueError
            row = tuple((tuple(p.co), tuple(p.handle_left), tuple(p.handle_right)) for p in points)
            if not all(isfinite(x) for point in row for vec in point for x in vec):
                raise ValueError
            rows.append(row)
        if not rows:
            raise ValueError
        return tuple(rows)
    finally:
        evaluated.to_curve_clear()


def _write_outlines(data, rows):
    data.dimensions = '2D'
    data.fill_mode = 'NONE'
    for row in rows:
        spline = data.splines.new('BEZIER')
        spline.bezier_points.add(len(row) - 1)
        spline.use_cyclic_u = True
        for point, (co, left, right) in zip(spline.bezier_points, row):
            point.handle_left_type = point.handle_right_type = 'FREE'
            point.co = co
            point.handle_left = left
            point.handle_right = right


def _geometry(mesh):
    digest = blake2s()
    for items, field, width, code in (
            (mesh.vertices, 'co', 3, 'f'), (mesh.edges, 'vertices', 2, 'i'),
            (mesh.polygons, 'loop_start', 1, 'i'), (mesh.loops, 'vertex_index', 1, 'i')):
        values = array(code, [0]) * (width * len(items))
        items.foreach_get(field, values)
        if code == 'f' and not all(map(isfinite, values)):
            raise ValueError
        digest.update(len(items).to_bytes(8, 'little'))
        digest.update(values)
    return digest.digest()


def _read(context, action):
    context.view_layer.update()
    obj = _target(context, action)
    if not obj or tuple(obj.users_scene) != (context.scene,):
        raise ValueError
    matrix = tuple(tuple(row) for row in obj.matrix_world)
    if (not all(isfinite(v) for row in matrix for v in row) or
            not abs(obj.matrix_world.to_3x3().determinant()) > 1e-12):
        raise ValueError
    graph = context.evaluated_depsgraph_get()
    if action == 'TEXT':
        result = _outlines(obj, graph)
        source = obj.data.body, obj.data.resolution_u
    else:
        mod = obj.modifiers[0]
        source = (mod.as_pointer(), mod.persistent_uid, mod.name, mod.direction, mod.strength,
                  mod.mid_level, mod.texture.session_uid if mod.texture else None,
                  tuple(m.session_uid if m else 0 for m in obj.data.materials), _geometry(obj.data))
        evaluated = obj.evaluated_get(graph).data
        if (len(evaluated.vertices) != len(obj.data.vertices) or
                len(evaluated.polygons) != len(obj.data.polygons)):
            raise ValueError
        result = _geometry(evaluated)
        if result == source[-1]:
            raise ValueError(_text(context, 'No mesh displacement at this frame.',
                                   '当前帧的网格没有实际置换。'))
    return obj, (action, context.workspace.session_uid, context.collection.session_uid,
                 context.scene.frame_current_final, obj.session_uid, obj.data.session_uid,
                 obj.name, matrix, source, result)


def _connect(tree, obj, source):
    tree.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    info = tree.nodes.new('GeometryNodeObjectInfo')
    info.transform_space = 'ORIGINAL'
    info.inputs['Object'].default_value = source
    info.inputs['As Instance'].default_value = False
    output = tree.nodes.new('NodeGroupOutput')
    output.location.x = 280
    tree.links.new(info.outputs['Geometry'], output.inputs[0])
    modifier = obj.modifiers.new('Live Displacement', 'NODES')
    modifier.show_render = False
    modifier.node_group = tree


def _publish(context, obj, stamp, right):
    action, result = stamp[0], stamp[-1]
    layer = context.view_layer
    output = data = tree = None
    done = False
    name = obj.name + {'TEXT': ' Outlines', 'STATIC': ' Displaced', 'LIVE': ' Live Displacement'}[action]
    try:
        if action == 'TEXT':
            data = bpy.data.curves.new(name, 'CURVE')
            data.resolution_u = obj.data.resolution_u
            _write_outlines(data, result)
        elif action == 'STATIC':
            graph = context.evaluated_depsgraph_get()
            data = bpy.data.meshes.new_from_object(
                obj.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
            data.name = name
            # Component membership belongs only to the original object.
            for key in [a.name for a in data.attributes if a.name.startswith('.axm_')]:
                data.attributes.remove(data.attributes[key])
        else:
            data = bpy.data.meshes.new(name)
        output = bpy.data.objects.new(name, data)
        output.hide_render = True
        matrix = obj.matrix_world.copy()
        output.matrix_world = matrix
        if action == 'LIVE':
            tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
            _connect(tree, output, obj)
        context.collection.objects.link(output)
        layer.update()
        if right:
            graph = context.evaluated_depsgraph_get()
            a = [matrix @ Vector(p) for p in obj.evaluated_get(graph).bound_box]
            b = [matrix @ Vector(p) for p in output.evaluated_get(graph).bound_box]
            size = max(max(axis) - min(axis) for axis in zip(*a))
            delta = max(p.x for p in a) - min(p.x for p in b) + max(size * 0.1, 1e-5)
            if not isfinite(delta):
                raise ValueError
            matrix.translation.x += delta
            output.matrix_world = matrix
            layer.update()
        if (tuple(output.users_scene) != (context.scene,) or output not in context.selectable_objects or
                not output.visible_get(view_layer=layer, viewport=context.space_data) or
                any(not abs(a - b) <= 1e-5 * max(1, abs(b))
                    for x, y in zip(output.matrix_world, matrix) for a, b in zip(x, y))):
            raise ValueError
        if action != 'TEXT':
            evaluated = output.evaluated_get(context.evaluated_depsgraph_get())
            if _geometry(evaluated.data) != result:
                raise ValueError
        output.select_set(True, view_layer=layer)
        obj.select_set(False, view_layer=layer)
        layer.objects.active = output
        if layer.objects.active != output or tuple(context.selected_objects) != (output,):
            raise ValueError
        done = True
    finally:
        if not done:
            if output is not None:
                bpy.data.objects.remove(output, do_unlink=True)
            if data is not None and not data.users:
                (bpy.data.curves if action == 'TEXT' else bpy.data.meshes).remove(data)
            if tree is not None and not tree.users:
                bpy.data.node_groups.remove(tree)
            if layer.objects.get(obj.name) == obj:
                obj.select_set(True, view_layer=layer)
                layer.objects.active = obj


class OBJECT_OT_axismeld_convert_type_displace(bpy.types.Operator):
    bl_idname = 'object.axismeld_convert_type_displace'
    bl_label = 'Convert to Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((key, row[1], '') for key, row in _ACTIONS.items()),
                         options={'HIDDEN', 'SKIP_SAVE'})
    placement: EnumProperty(items=(('RIGHT', 'To the Right (+X)', ''), ('SOURCE', 'At Source', '')),
                            options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _target(context, 'TEXT') is not None or _target(context, 'STATIC') is not None

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            _, self._stamp = _read(context, self.action)
        except _ERRORS as error:
            self.report({'WARNING'}, str(error) or _text(
                context, 'Select one supported text or displaced mesh.', '请单选支持的文字或置换网格。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=500, title=_text(context, *_ACTIONS[self.action][1:]),
            confirm_text=_text(context, 'Create Copy', '创建副本'), translate=False)

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._stamp[6], translate=False)
        if self.action == 'TEXT':
            ui.label(text=_text(context, 'Closed text outlines only. No fill, extrusion or bevel.',
                                '只复制闭合文字轮廓，不含填充、挤出和倒角。'), translate=False)
        else:
            ui.label(text=_text(context, 'Viewport Displace modifier only. No shader displacement.',
                                '仅使用视窗中的置换修改器，不计算着色器置换。'), translate=False)
            if self.action == 'LIVE':
                ui.label(text=_text(context, 'Follows source geometry, including future modifiers.',
                                    '实时引用源几何，包括以后添加的修改器。'), translate=False)
                ui.label(text=_text(context, 'Independent transform. Removing the source removes the output.',
                                    '变换独立。删除源物体会使输出几何消失。'), translate=False)
            else:
                ui.label(text=_text(context, 'Static mesh at the current frame.', '当前帧的静态网格。'),
                         translate=False)
        row = ui.row(align=True)
        row.prop_enum(self, 'placement', 'RIGHT', text=_text(context, 'Right (+X)', '右侧（世界 +X）'), translate=False)
        row.prop_enum(self, 'placement', 'SOURCE', text=_text(context, 'At Source', '原位'), translate=False)
        ui.label(text=_text(context, 'Keep the source. The copy is excluded from renders.',
                            '保留原件，副本不参与渲染。'), icon='INFO', translate=False)
        if self.placement == 'SOURCE':
            ui.label(text=_text(context, 'The copy may overlap the source.', '副本可能与原件重叠。'),
                     icon='ERROR', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                obj, current = _read(ctx, self.action)
                if current != self._stamp:
                    raise ValueError(_text(ctx, 'Source changed. Reopen the dialog.', '来源已变化，请重新打开。'))
                _publish(ctx, obj, current, self.placement == 'RIGHT')
        except _ERRORS as error:
            self.report({'WARNING'}, str(error) or _text(
                context, 'Cannot create a visible matching copy.', '无法创建可见且匹配的副本。'))
            return {'CANCELLED'}
        return {'FINISHED'}


def _allowed(context, *, action):
    return _target(context, action) is not None


COMMAND_POLLS = {row[0]: partial(_allowed, action=action) for action, row in _ACTIONS.items()}
classes = (OBJECT_OT_axismeld_convert_type_displace,)
