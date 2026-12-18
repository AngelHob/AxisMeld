# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV sets, linked meshes and material texture discovery."""
from array import array

import bmesh
import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Operator

from axismeld.workflows import uv
from . import can_edit, in_editor, translate as t
from .geometry import apply, maps, mesh_busy

ACTIONS = {'new_set', 'remove_set', 'active_set', 'duplicate_set', 'copy_to_set', 'unmap',
           'propagate', 'instance', 'select_instances', 'active_mesh', 'show_link', 'auto_load',
           'rename_set', 'move_set_up', 'move_set_down'}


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
    if not context.space_data or context.space_data.type != 'IMAGE_EDITOR':
        return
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


def _taken(data, name):
    return name in data.attributes or name in data.uv_layers or '.pn.' + name in data.attributes


def _fresh(targets, src=''):
    base = 'map' if not src else src + '_copy'
    for i in range(1, 10000):
        candidate = base + (str(i) if not src or i > 1 else '')
        if not any(_taken(mesh, candidate) for mesh in targets):
            return candidate
    raise ValueError('No available UV set name')


def _validate(context, name, targets):
    if not name or name.startswith('.') or any(ord(c) < 32 for c in name):
        raise ValueError(t(context, 'Use a visible, non-empty name', '请输入有效的非隐藏名称'))
    for mesh in targets:
        if not mesh.is_editable or _taken(mesh, name):
            raise ValueError(t(context, 'Read-only mesh or duplicate attribute', '网格只读或属性重名') + ' · ' + mesh.name)


def _targets(context, batch):
    active = context.active_object.data
    return tuple(dict.fromkeys((active, *(o.data for o in objects(context))))) if batch else (active,)


def _new(context, name, batch, duplicate):
    targets = _targets(context, batch and not duplicate)
    src = targets[0].uv_layers.active
    if duplicate and not src:
        raise ValueError(t(context, 'Select a UV set to duplicate', '请选择要复制的 UV 集'))
    if not name:
        name = _fresh(targets, src.name if duplicate else '')
    _validate(context, name, targets)
    if any(len(mesh.uv_layers) >= 8 for mesh in targets):
        raise ValueError(t(context, 'A mesh already has eight UV sets', '有网格已达到八个 UV 集上限'))
    if batch and len(targets) > 1:
        selected = set(objects(context))
        if any(o.type == 'MESH' and o.data in targets and o not in selected for o in bpy.data.objects):
            raise ValueError(t(context, 'Include all linked instances in the selection', '请同时选中共享网格的全部实例'))
    copies = _copy(targets[0], targets[0].uv_layers.active_index) if duplicate else None
    undo = []
    try:
        for data in targets:
            layers = data.uv_layers
            count = len(layers)
            index = layers.active_index
            # RNA may return None after successfully adding an edit-mode map.
            layers.new(name=name, do_init=False)
            if len(layers) != count + 1:
                raise ValueError(t(context, 'Could not add UV set', '无法添加 UV 集'))
            undo.append((data, index))
            if layers[count].name != name:
                raise ValueError(t(context, 'Use a shorter unique name', '请使用较短的唯一名称'))
            layers.active_index = count
            _write(data, count, copies)
    except Exception:
        for data, previous in reversed(undo):
            layers = data.uv_layers
            layers.remove(layers[-1])
            if layers:
                layers.active_index = previous
        raise


def _roles(data):
    layers = data.uv_layers
    return (layers.active_index, layers.active_render_index, data.uv_layer_clone_index,
            data.uv_layer_stencil_index, data.attributes.active_index)


def _restore_roles(data, roles):
    layers = data.uv_layers
    layers.active_index, layers.active_render_index = roles[:2]
    data.uv_layer_clone_index, data.uv_layer_stencil_index = roles[2:4]
    if data.attributes.active_index != roles[4]:
        data.attributes.active_index = roles[4]


def _rename(context, data, name):
    layer = data.uv_layers.active
    if name == layer.name:
        return
    _validate(context, name, [data])
    original, roles = layer.name, _roles(data)
    layer.name = name
    if data.uv_layers[roles[0]].name != name:
        data.uv_layers[roles[0]].name = original
        _restore_roles(data, roles)
        raise ValueError(t(context, 'Use a shorter unique name', '请使用较短的唯一名称'))
    _restore_roles(data, roles)


def _move(context, data, step):
    # MeshUVLoopLayers has no move() operation. Swap two layers in place,
    # retaining names referenced by shaders, pin flags, render and paint roles.
    layers = data.uv_layers
    a = layers.active_index
    b = a + step
    if not 0 <= b < len(layers):
        return {'CANCELLED'}
    old_names = (layers[a].name, layers[b].name)
    temp = _fresh((data,), 'UV')
    old_roles = _roles(data)
    other = {a: b, b: a}
    attr = data.attributes.active
    attr_name = attr.name if attr else None
    payload = _copy(data, a), _copy(data, b)

    def put(names, values):
        layers[a].name = temp
        layers[b].name = names[1]
        layers[a].name = names[0]
        if (layers[a].name, layers[b].name) != names:
            raise ValueError(t(context, 'Failed to reorder UV sets', '无法调整 UV 集顺序'))
        _write(data, a, values[0])
        _write(data, b, values[1])

    try:
        put(old_names[::-1], payload[::-1])
        attr_index = data.attributes.find(attr_name) if attr_name else old_roles[4]
        _restore_roles(data, (*[other.get(i, i) for i in old_roles[:4]], attr_index))
    except Exception:
        put(old_names, payload)
        _restore_roles(data, old_roles)
        raise
    return {'FINISHED'}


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
    set_name: StringProperty(options={'SKIP_SAVE'})
    all_selected: BoolProperty(default=True, options={'SKIP_SAVE'})

    @staticmethod
    def _source(context):
        obj = context.active_object
        layers = obj.data.uv_layers
        return repr((context.window.as_pointer(), context.area.as_pointer(), context.mode,
                     obj.session_uid, obj.data.session_uid, layers.active_index, tuple(layers.keys()),
                     tuple((o.session_uid, o.data.session_uid) for o in objects(context))))

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        from .viewport import _active
        view = bool(context.space_data and context.space_data.type == 'VIEW_3D' and _active(context))
        return bool((view or in_editor(context)) and obj and obj.type == 'MESH' and
                    context.mode in {'OBJECT', 'EDIT_MESH'} and not mesh_busy(context))

    @classmethod
    def description(cls, context, properties):
        entry = uv.TOOLKIT_ACTIONS.get(properties.action)
        return t(context, *entry[:2]) if entry else ''

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'set_name', text=t(context, 'Name', '名称'), translate=False)
        if self.action == 'new_set' and len(_targets(context, True)) > 1:
            layout.prop(self, 'all_selected', text=t(context, 'Create on all selected meshes', '在全部选中网格上创建'),
                        translate=False)
        if self.action == 'rename_set':
            layout.label(text=t(context, 'Check named shader links after renaming', '重命名后请检查材质中的 UV 引用'),
                         translate=False, icon='INFO')
        if context.active_object.data.users > 1:
            layout.label(text=t(context, 'Linked instances share UV sets', '关联实例共用 UV 集'),
                         translate=False, icon='LINKED')

    def invoke(self, context, event):
        layers = context.active_object.data.uv_layers
        if self.action in {'new_set', 'duplicate_set', 'rename_set'}:
            if self.action != 'new_set' and not layers.active:
                return {'CANCELLED'}
            self.stamp = self._source(context)
            if self.action == 'rename_set':
                self.set_name = layers.active.name
            else:
                src = layers.active.name if self.action == 'duplicate_set' else ''
                self.set_name = _fresh(_targets(context, self.action == 'new_set'), src)
            title = t(context, *uv.TOOLKIT_ACTIONS[self.action][:2])
            return context.window_manager.invoke_props_dialog(self, width=320, title=title, translate=False)
        if self.action == 'remove_set' and layers.active_index <= 0:
            return {'CANCELLED'}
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
        if key in {'show_link', 'auto_load'} and not in_editor(context):
            return {'CANCELLED'}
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
        if not data.is_editable:
            raise ValueError(t(context, 'Choose a writable mesh', '请选择可写网格'))
        if key in {'new_set', 'duplicate_set'}:
            if self.stamp and not self.set_name.strip():
                raise ValueError(t(context, 'Enter a UV set name', '请输入 UV 集名称'))
            _new(context, self.set_name.strip(), self.all_selected, key == 'duplicate_set')
            _auto_load(context)
            return {'FINISHED'}
        if not layers.active:
            return {'CANCELLED'}
        if key == 'rename_set':
            _rename(context, data, self.set_name.strip())
            _auto_load(context)
            return {'FINISHED'}
        if key in {'move_set_up', 'move_set_down'}:
            return _move(context, data, -1 if key == 'move_set_up' else 1)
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
            if layers.active_index <= 0 or (data.is_editmode and len(context.objects_in_mode_unique_data) > 1):
                raise ValueError(t(context, 'Keep the first UV set. Remove other sets one mesh at a time',
                                   '保留首个 UV 集，请单独编辑网格并移除其他集'))
            result = bpy.ops.mesh.uv_texture_remove('EXEC_REGION_WIN', False)
            _auto_load(context)
            return result
        if key == 'unmap' and can_edit(context):
            meshes = maps(context)
            changes = [(m, l, (0., 0.)) for m in meshes for f in m.faces if m.face(f) for l in f.loops]
            if changes:
                return apply(context, changes)
            self.report({'WARNING'}, t(context, 'Select complete UV faces', '请选择完整的 UV 面'))
        return {'CANCELLED'}
