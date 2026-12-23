# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only UV link snapshot for the active mesh's object context menu."""

import bpy
from bpy.props import IntProperty

from .context_attributes import _target
from .uv_editor import translate as _t


COMMANDS = frozenset({'context.uv_links'})
_PAGE = 5
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _source(context):
    obj = _target(context)
    if (not obj or obj.type != 'MESH' or obj.data.is_editmode or
            context.window.screen != context.screen or context.area.spaces.active != context.space_data):
        return None
    return (context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
            context.area.as_pointer(), context.space_data.as_pointer(), context.scene.session_uid,
            context.view_layer.as_pointer(), obj.session_uid, obj.data.session_uid)


def available(context, command, *, cache=None):
    try:
        if command in COMMANDS and context.region.type == 'WINDOW' and _source(context):
            return True, ''
    except _ERRORS:
        pass
    return False, 'Right-click the selected active mesh in Object Mode'


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.uv.axismeld_inspect_uv_links('INVOKE_DEFAULT', False)


def _coordinates(context, layers, name, node, source):
    vector = node.inputs.get('Vector')
    if node.mute or not vector or not vector.enabled:
        return _t(context, 'Muted node or unavailable vector input', '节点已静音或向量输入不可用')
    if vector.is_linked:
        links = vector.links
        if len(links) != 1 or not links[0].is_valid or links[0].is_muted or links[0].from_node.mute:
            return _t(context, 'Muted or unresolved vector link', '向量链接已静音或无法判定')
        origin = links[0].from_node
        # records() can trace through intermediate nodes. Only a direct connection
        # establishes that the texture receives the unmodified UV coordinates.
        if not (origin == source or
                (origin.type == 'TEX_COORD' and links[0].from_socket.identifier == 'UV')):
            return _t(context, 'Other vector network', '其他向量网络')
        if origin.from_instancer:
            return _t(context, 'UV from instancer', '来自实例化器的 UV')
        if source and source.uv_map:
            label = (_t(context, 'Explicit UV', '指定 UV 集') if name in layers else
                     _t(context, 'Missing UV set', '缺少指定 UV 集'))
            return f'{label} · {name}'
    if not name:
        return _t(context, 'No render UV set', '无渲染 UV 集')
    return _t(context, 'Default · Render UV', '默认 · 渲染 UV 集') + ' · ' + name


class UV_OT_axismeld_inspect_uv_links(bpy.types.Operator):
    bl_idname = 'uv.axismeld_inspect_uv_links'
    bl_label = 'Inspect UV Links'
    bl_options = {'INTERNAL'}

    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        from .uv_editor.texture_links import records

        try:
            self._owner = _source(context)
            if not self._owner:
                return {'CANCELLED'}
            obj = context.active_object
            layers = frozenset(obj.data.uv_layers.keys())
            self._mesh = obj.name
            self._count = len(layers)
            self._rows = tuple((mat.name_full, node.name, node.image.name_full,
                                _coordinates(context, layers, name, node, source))
                               for name, mat, node, source in records(obj))
        except _ERRORS:
            self.report({'WARNING'}, _t(context, 'Cannot read UV links', '无法读取 UV 链接'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=560, title=_t(context, 'UV Links · Read-only Snapshot', 'UV 链接 · 只读快照'),
            confirm_text=_t(context, 'Close', '关闭'), translate=False)

    def draw(self, context):
        layout = self.layout
        try:
            current = self._owner == _source(context)
        except _ERRORS:
            current = False
        if not current:
            layout.label(text=_t(context, 'Target changed. Reopen the menu', '目标已变化，请重新打开菜单'),
                         icon='INFO', translate=False)
            return
        count = len(self._rows)
        layout.label(text=self._mesh + _t(context,
                     f' · UV sets {self._count} · Top-level image textures {count}',
                     f' · UV 集 {self._count} · 顶层图像纹理 {count}'), icon='MESH_DATA', translate=False)
        if not count:
            layout.label(text=_t(context, 'No top-level image textures with an image assigned',
                                 '材质顶层没有已指定图像的图像纹理节点'), translate=False)
        pages = (count + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=_t(context, 'Page', '页码') + f' (1–{pages})', translate=False)
        start = (min(self.page, pages) - 1) * _PAGE if pages else 0
        for i, (material, node, image, coordinates) in enumerate(self._rows[start:start + _PAGE], start + 1):
            col = layout.column(align=True)
            col.label(text=f'{i}. {material}  /  {node}', icon='MATERIAL_DATA', translate=False)
            col.label(text=image, icon='IMAGE_DATA', translate=False)
            col.label(text=coordinates, icon='UV_DATA', translate=False)
        layout.label(text=_t(context, 'UV Editor → UV Sets → UV Links by Texture',
                             'UV 编辑器 → UV 集 → 按纹理查看链接'), icon='INFO', translate=False)

    def execute(self, context):
        return {'FINISHED'}


classes = (UV_OT_axismeld_inspect_uv_links,)
