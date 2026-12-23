# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV and texture views over native shader links. Do not replace a vector network."""
import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import in_editor, translate as t
from .geometry import mesh_busy


def records(obj):
    from .sets import _texture_source
    default = next((layer.name for layer in obj.data.uv_layers if layer.active_render), '')
    seen = set()
    for slot in obj.material_slots:
        mat = slot.material
        if not mat or not mat.node_tree or mat in seen:
            continue
        seen.add(mat)
        for node in mat.node_tree.nodes:
            if node.type != 'TEX_IMAGE' or not node.image:
                continue
            source = _texture_source(node)
            vector = node.inputs.get('Vector')
            if source:
                name = source.uv_map or default
            elif not vector or not vector.is_linked:
                name = default
            else:
                output = vector.links[0].from_socket
                name = default if output.node.type == 'TEX_COORD' and output.identifier == 'UV' else ''
            yield name, mat, node, source


def _editable(obj, mat, node, source):
    if not (obj.is_editable and mat.is_editable and mat.node_tree.is_editable and mat.users == 1):
        return False
    if obj.data.users > 1 and any(slot.link == 'DATA' and slot.material == mat for slot in obj.material_slots):
        return False
    vector = node.inputs.get('Vector')
    if not vector:
        return False
    if not vector.is_linked:
        return True
    return bool(source and len(source.outputs[0].links) == 1 and vector.links[0].from_node == source)


def _lookup(context, operator):
    obj = context.active_object
    if not obj or obj.type != 'MESH' or operator.owner != obj.session_uid:
        return None
    for name, mat, node, source in records(obj):
        if (mat.session_uid == operator.material and node.name == operator.node
                and node.image.session_uid == operator.image and _editable(obj, mat, node, source)):
            return obj, mat, node, source
    return None


def _stamp(record):
    obj, mat, node, source = record
    return repr((obj.data.session_uid, tuple(obj.data.uv_layers.keys()), mat.session_uid, node.as_pointer(),
                 source.as_pointer() if source else 0, source.uv_map if source else ''))


class UV_OT_axismeld_uv_link_texture(bpy.types.Operator):
    bl_idname = 'uv.axismeld_uv_link_texture'
    bl_label = 'Link Texture to UV Set'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'UNDO'}

    owner: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})
    material: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})
    image: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})
    node: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    layer: StringProperty(options={'SKIP_SAVE'})
    use_render: BoolProperty(default=False, options={'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return in_editor(context) and context.mode in {'EDIT_MESH', 'OBJECT'} and not mesh_busy(context)

    def invoke(self, context, event):
        record = _lookup(context, self)
        if not record:
            return {'CANCELLED'}
        obj, _, _, _ = record
        if not obj.data.uv_layers.active:
            return {'CANCELLED'}
        self.layer = obj.data.uv_layers.active.name
        self.stamp = _stamp(record)
        return context.window_manager.invoke_props_dialog(self, width=340, title=t(
            context, 'Link Texture to UV Set', '将纹理链接到 UV 集'), translate=False)

    def draw(self, context):
        record = _lookup(context, self)
        if not record:
            return
        obj, mat, node, source = record
        layout = self.layout
        layout.label(text=f'{mat.name}   ·   {node.image.name}', icon='TEXTURE', translate=False)
        layout.prop(self, 'use_render', text=t(context, 'Follow Render UV Set', '跟随渲染 UV 集'), translate=False)
        row = layout.row()
        row.enabled = not self.use_render
        row.prop_search(self, 'layer', obj.data, 'uv_layers', text=t(context, 'UV Set', 'UV 集'), translate=False)
        if not source and not self.use_render:
            layout.label(text=t(context, 'Adds a UV Map node to this material', '在当前材质中添加 UV 贴图节点'),
                         icon='INFO', translate=False)

    def execute(self, context):
        record = _lookup(context, self)
        if not record or (self.stamp and _stamp(record) != self.stamp):
            self.report({'WARNING'}, t(context, 'This link changed or is shared', '链接已有变化或处于共享状态'))
            return {'CANCELLED'}
        obj, mat, node, source = record
        if not self.use_render and self.layer not in obj.data.uv_layers:
            return {'CANCELLED'}
        if source:
            source.uv_map = '' if self.use_render else self.layer
        elif not self.use_render:
            tree = mat.node_tree
            active = tree.nodes.active
            new = tree.nodes.new('ShaderNodeUVMap')
            try:
                new.parent = node.parent
                new.location = (node.location.x - new.width - 45, node.location.y)
                new.select = False
                new.uv_map = self.layer
                tree.links.new(new.outputs[0], node.inputs['Vector'])
            except (RuntimeError, ValueError, TypeError):
                tree.nodes.remove(new)
                return {'CANCELLED'}
            finally:
                tree.nodes.active = active
        context.area.tag_redraw()
        return {'FINISHED'}


def draw(layout, context, *, textures=False):
    from .buttons import button
    obj = context.active_object
    entries = list(enumerate(records(obj))) if obj and obj.type == 'MESH' else []
    if not entries:
        layout.label(text=t(context, 'No texture nodes', '无图像纹理节点'), icon='INFO', translate=False)
        return
    entries.sort(key=lambda item: item[1][2].image.name if textures else item[1][0])
    heading = None
    for index, (name, mat, node, source) in entries:
        group = node.image.name if textures else name
        if group != heading:
            heading = group
            layout.separator()
            layout.label(text=group or t(context, 'Other coordinates', '其他坐标来源'),
                         icon='TEXTURE' if textures else 'UV_DATA', translate=False)
        row = layout.row(align=True)
        button(row, context, 'show_link', value=index, text=f'{mat.name}   ·   {name if textures else node.image.name}')
        if _editable(obj, mat, node, source) and obj.data.uv_layers.active:
            row.operator_context = 'INVOKE_REGION_WIN'
            props = row.operator(UV_OT_axismeld_uv_link_texture.bl_idname, text='', icon='LINKED')
            props.owner, props.material = obj.session_uid, mat.session_uid
            props.image, props.node = node.image.session_uid, node.name
        else:
            row.label(text='', icon='LOCKED')
