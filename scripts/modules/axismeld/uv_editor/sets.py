# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV sets, linked meshes and material texture discovery."""
from array import array

import bmesh
import bpy
from bpy.props import IntProperty, StringProperty
from bpy.types import Operator

from axismeld.workflows import uv
from . import can_edit, in_editor, translate as t
from .geometry import apply, maps, mesh_busy

ACTIONS = {'new_set', 'remove_set', 'active_set', 'duplicate_set', 'copy_to_set', 'unmap',
           'propagate', 'instance', 'select_instances', 'active_mesh', 'show_link', 'auto_load'}


def objects(context):
    items = context.objects_in_mode if context.mode == 'EDIT_MESH' else context.selected_objects
    return [obj for obj in items if obj.type == 'MESH']


def _texture_source(node):
    seen = set()
    while node and node not in seen:
        seen.add(node)
        if node.type == 'UVMAP':
            return node
        socket = node.inputs.get('Vector')
        if not socket or not socket.is_linked:
            return None
        node = socket.links[0].from_node
    return None


def texture_links(obj):
    default = next((layer.name for layer in obj.data.uv_layers if layer.active_render), '')
    for slot in obj.material_slots:
        mat = slot.material
        if mat and mat.node_tree:
            for node in mat.node_tree.nodes:
                if node.type == 'TEX_IMAGE' and node.image:
                    source = _texture_source(node)
                    name = source.uv_map if source and source.uv_map else default
                    yield name, mat, node.image, source


def _auto_load(context):
    obj = context.active_object
    layer = obj.data.uv_layers.active
    if context.window_manager.axismeld_uv_fields.auto_load and layer:
        for name, _, image, _ in texture_links(obj):
            if name == layer.name:
                context.space_data.image = image
                return


def _copy(mesh, index):
    if mesh.is_editmode:
        bm = bmesh.from_edit_mesh(mesh)
        layer = bm.loops.layers.uv[mesh.uv_layers[index].name]
        return [(l[layer].uv.copy(), l[layer].pin_uv) for f in bm.faces for l in f.loops]
    data = mesh.uv_layers[index]
    coords = array('f', [0.]) * (2 * len(mesh.loops))
    data.uv.foreach_get('vector', coords)
    return coords, bytes(l.pin_uv for l in data.data)


def _write(mesh, index, content):
    if mesh.is_editmode:
        bm = bmesh.from_edit_mesh(mesh)
        layer = bm.loops.layers.uv[mesh.uv_layers[index].name]
        for i, loop in enumerate(l for f in bm.faces for l in f.loops):
            point, pin = content[i] if content is not None else ((0., 0.), False)
            loop[layer].uv = point
            loop[layer].pin_uv = pin
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    else:
        if content is None:
            content = array('f', [0.]) * (2 * len(mesh.loops)), bytes(len(mesh.loops))
        coords, pins = content
        layer = mesh.uv_layers[index]
        layer.uv.foreach_set('vector', coords)
        for i, pin in enumerate(pins):
            if pin or layer.data[i].pin_uv:
                layer.data[i].pin_uv = bool(pin)
        mesh.update()


def _topology(mesh):
    return (len(mesh.vertices), len(mesh.edges),
            tuple(tuple(f.vertices) for f in mesh.polygons))


def _propagate(context):
    source = context.active_object.data
    layers = source.uv_layers
    name = layers.active.name
    selected = set(objects(context))
    targets = {obj.data for obj in selected} - {source}
    if not targets:
        raise ValueError(t(context, 'Select destination meshes too', '请同时选择目标网格'))
    topology = _topology(source)
    for mesh in targets:
        if not mesh.is_editable:
            raise ValueError(t(context, 'A target is read-only', '目标中有只读网格'))
        if name in mesh.uv_layers:
            continue
        if (_topology(mesh) != topology or name in mesh.attributes or len(mesh.uv_layers) >= 8 or
                any(obj.data == mesh and obj not in selected for obj in bpy.data.objects if obj.type == 'MESH')):
            raise ValueError(t(context, 'Check topology, shared mesh users and UV set names',
                               '请检查拓扑、共享网格的对象和 UV 集名称'))
    # Validate the entire group before creating anything. A matching layer
    # is only made active, never overwritten by propagation.
    content = _copy(source, layers.active_index)
    previous = {mesh: mesh.uv_layers.active_index for mesh in targets}
    created = []
    try:
        for mesh in targets:
            local = mesh.uv_layers
            if name not in local:
                layer = local.new(name=name, do_init=False)
                if not layer:
                    raise ValueError(t(context, 'Could not add UV set', '无法添加 UV 集'))
                created.append((mesh, layer.name))
                _write(mesh, local.find(layer.name), content)
            local.active_index = local.find(name)
    except Exception:
        for mesh, added in reversed(created):
            mesh.uv_layers.remove(mesh.uv_layers[added])
        for mesh, index in previous.items():
            if mesh.uv_layers:
                mesh.uv_layers.active_index = index
        raise


def _confirm(context, action, layers):
    if action == 'remove_set' and layers.active:
        return t(context, 'Remove the entire active UV set?', '移除整个活动 UV 集？')
    if action == 'unmap' and layers.active:
        return t(context, 'Set UVs of selected faces to (0, 0)?', '将选中面的 UV 归零？')
    if action == 'copy_to_set':
        return t(context, 'Replace destination UV coordinates and pins?', '覆盖目标 UV 坐标和固定点？')
    if action == 'instance':
        return t(context, 'Create a linked copy sharing all mesh data?', '创建共享全部网格数据的关联副本？')
    return None


class AXISMELD_OT_uv_sets(Operator):
    bl_idname = 'axismeld.uv_sets'
    bl_label = 'UV Sets'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'UNDO'}

    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    value: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @staticmethod
    def _source(context):
        obj = context.active_object
        layers = obj.data.uv_layers
        return repr((context.window.as_pointer(), context.area.as_pointer(), context.mode,
                     obj.session_uid, obj.data.session_uid, layers.active_index, tuple(layers.keys())))

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(in_editor(context) and obj and obj.type == 'MESH' and
                    context.mode in {'OBJECT', 'EDIT_MESH'} and not mesh_busy(context))

    @classmethod
    def description(cls, context, properties):
        entry = uv.TOOLKIT_ACTIONS.get(properties.action)
        return t(context, *entry[:2]) if entry else ''

    def invoke(self, context, event):
        layers = context.active_object.data.uv_layers
        title = _confirm(context, self.action, layers)
        if title:
            self.stamp = self._source(context)
            if self.action == 'copy_to_set' and 0 <= self.value < len(layers):
                name = layers[self.value].name
            elif self.action == 'instance':
                name = context.active_object.name
            else:
                name = layers.active.name if layers.active else ''
            return context.window_manager.invoke_confirm(self, event, title=title, message=name,
                                                         confirm_text=t(context, 'Confirm', '确认'), translate=False)
        return self.execute(context)

    def execute(self, context):
        if not self.poll(context) or (self.stamp and self.stamp != self._source(context)):
            return {'CANCELLED'}
        try:
            return self._run(context)
        except (ValueError, RuntimeError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}

    def _run(self, context):
        obj = context.active_object
        data = obj.data
        layers = data.uv_layers
        key, i = self.action, self.value
        if key == 'active_mesh':
            options = objects(context)
            if 0 <= i < len(options):
                context.view_layer.objects.active = options[i]
                _auto_load(context)
                return {'FINISHED'}
            return {'CANCELLED'}
        if key == 'show_link':
            entries = list(texture_links(obj))
            if 0 <= i < len(entries):
                name, _, image, _ = entries[i]
                if name in layers:
                    layers.active_index = layers.find(name)
                context.space_data.image = image
                return {'FINISHED'}
            return {'CANCELLED'}
        if key == 'auto_load':
            fields = context.window_manager.axismeld_uv_fields
            fields.auto_load = not fields.auto_load
            _auto_load(context)
            return {'FINISHED'}
        if key in {'instance', 'select_instances', 'propagate'}:
            if context.mode != 'OBJECT':
                raise ValueError(t(context, 'Switch to Object Mode', '请切换至物体模式'))
            if key == 'select_instances':
                for other in context.visible_objects:
                    if other.type == 'MESH' and other.data == data and not other.hide_select:
                        other.select_set(True)
                return {'FINISHED'}
            if key == 'instance':
                if len(context.selected_objects) != 1 or not obj.select_get():
                    raise ValueError(t(context, 'Select a single mesh', '请只选择一个网格'))
                return bpy.ops.object.duplicate('EXEC_REGION_WIN', False, linked=True)
            if not layers.active:
                return {'CANCELLED'}
            _propagate(context)
            return {'FINISHED'}
        if not data.is_editable or (data.is_editmode and len(context.objects_in_mode_unique_data) != 1):
            raise ValueError(t(context, 'Edit one writable mesh at a time', '请单独编辑一个可写网格'))
        if key in {'new_set', 'duplicate_set'}:
            if key == 'duplicate_set' and not layers.active:
                return {'CANCELLED'}
            content = _copy(data, layers.active_index) if key == 'duplicate_set' else None
            old_index, count = layers.active_index, len(layers)
            result = bpy.ops.mesh.uv_texture_add('EXEC_REGION_WIN', False)
            if result != {'FINISHED'} or len(layers) != count + 1:
                return {'CANCELLED'}
            try:
                _write(data, layers.active_index, content)
            except Exception:
                bpy.ops.mesh.uv_texture_remove('EXEC_REGION_WIN', False)
                if count:
                    layers.active_index = old_index
                raise
            return {'FINISHED'}
        if not layers.active:
            return {'CANCELLED'}
        if key == 'active_set' and 0 <= i < len(layers):
            layers.active_index = i
            _auto_load(context)
            return {'FINISHED'}
        if key == 'copy_to_set' and 0 <= i < len(layers) and layers.active_index != i:
            backup = _copy(data, i)
            try:
                _write(data, i, _copy(data, layers.active_index))
            except Exception:
                _write(data, i, backup)
                raise
            return {'FINISHED'}
        if key == 'remove_set':
            return bpy.ops.mesh.uv_texture_remove('EXEC_REGION_WIN', False)
        if key == 'unmap' and can_edit(context):
            meshes = maps(context)
            changes = [(m, l, (0., 0.)) for m in meshes for f in m.faces if m.face(f) for l in f.loops]
            if changes:
                return apply(context, changes)
            self.report({'WARNING'}, t(context, 'Select complete UV faces', '请选择完整的 UV 面'))
        return {'CANCELLED'}
