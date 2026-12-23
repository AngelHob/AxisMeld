# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transfer one existing matching color attribute on identical indexed topology."""

from hashlib import sha256

import bpy
from bpy.props import BoolProperty
from bpy.types import Operator


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _pair(context):
    view = context.space_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view is not None or not context.scene.is_editable):
        return None
    src = context.active_object
    selected = context.selected_objects
    if (len(selected) != 2 or src not in selected or context.object != src or
            set(context.selected_editable_objects) != set(selected)):
        return None
    for obj in selected:
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.modifiers or
                not obj.visible_get(view_layer=context.view_layer, viewport=view) or
                obj.data.users != 1 or obj.data.shape_keys or not obj.data.polygons or
                any(not item.is_editable or item.library or item.override_library
                    for item in (obj, obj.data))):
            return None
    dst = next(obj for obj in selected if obj != src)
    colors = src.data.color_attributes
    layer = colors.get(colors.active_color_name or '')
    if (not layer or layer.name.startswith('.') or layer.domain not in {'POINT', 'CORNER'} or
            layer.data_type not in {'FLOAT_COLOR', 'BYTE_COLOR'}):
        return None
    # Native ACTIVE searches the active name separately in each storage-type bucket.
    if any(a.domain == layer.domain and a.data_type in {'FLOAT_COLOR', 'BYTE_COLOR'} and
           a.data_type != layer.data_type for a in src.data.attributes):
        return None
    colors = dst.data.color_attributes
    other = colors.get(layer.name)
    if (not other or other.domain != layer.domain or other.data_type != layer.data_type or
            not colors.get(colors.active_color_name or '') or not colors.get(colors.default_color_name or '')):
        return None
    return src, dst, layer, other


def _topology(mesh):
    import numpy as np

    for key in ('.hide_vert', '.hide_edge', '.hide_poly'):
        attr = mesh.attributes.get(key)
        if attr is not None:
            hidden = np.empty(len(attr.data), dtype=np.bool_)
            attr.data.foreach_get('value', hidden)
            if hidden.any():
                return None
    digest = sha256()
    digest.update(len(mesh.vertices).to_bytes(8, 'little'))
    for items, prop, width in ((mesh.edges, 'vertices', 2), (mesh.polygons, 'loop_start', 1),
                               (mesh.loops, 'vertex_index', 1), (mesh.loops, 'edge_index', 1)):
        values = np.empty(len(items) * width, dtype=np.int32)
        items.foreach_get(prop, values)
        digest.update(len(items).to_bytes(8, 'little'))
        digest.update(values)
    return digest.digest()


def _read(layer, prop):
    import numpy as np

    values = np.empty(4 * len(layer.data), dtype=np.float32)
    layer.data.foreach_get(prop, values)
    return values


def _plan(context):
    import numpy as np

    pair = _pair(context)
    if not pair:
        raise ValueError(_text(context, 'Select two eligible meshes with matching colors',
                               '请选择两个有同名、同域、同类型颜色属性的可编辑网格'))
    src, dst, layer, other = pair
    topology = _topology(src.data)
    if not topology or topology != _topology(dst.data):
        raise ValueError(_text(context, 'Reveal all components and match indexed topology',
                               '请显示全部组件，并确保两端拓扑和索引顺序一致'))
    byte = layer.data_type == 'BYTE_COLOR'
    prop = 'color_srgb' if byte else 'color'
    values = _read(layer, prop)
    saved = _read(other, prop)
    if byte and (values[3::4] == 0).any():
        raise ValueError(_text(context, 'Zero-alpha byte colors cannot be copied reliably',
                               '无法可靠传递含全透明样本的字节颜色'))
    if not np.isfinite(values).all() or not np.isfinite(saved).all():
        raise ValueError(_text(context, 'Invalid color values', '存在无效颜色值'))
    if np.array_equal(values, saved):
        raise ValueError(_text(context, 'Colors already match', '颜色已相同，无需传递'))
    identity = tuple((obj.session_uid, obj.data.session_uid, obj.name) for obj in (src, dst))
    stamp = (identity, topology, layer.name, layer.domain, layer.data_type,
             sha256(values).digest(), sha256(saved).digest())
    return stamp, dst.data, prop, saved


class MESH_OT_axismeld_transfer_attributes(Operator):
    bl_idname = 'mesh.axismeld_transfer_attributes'
    bl_label = 'Transfer Attributes'
    bl_options = {'UNDO'}

    confirm_color: BoolProperty(name='Replace Matching Colors', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _pair(context) is not None and bpy.ops.object.data_transfer.poll()

    def invoke(self, context, _event):
        try:
            self._plan = _plan(context)[0]
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        self.confirm_color = False
        return context.window_manager.invoke_props_dialog(
            self, width=400, title=_text(context, 'Transfer Attributes', '传递属性'), translate=False)

    def draw(self, context):
        pair, _, name, domain, kind, *_ = self._plan
        layout = self.layout
        layout.label(text=_text(context, 'Source (active)    ', '源（活动物体）  ') + pair[0][2], translate=False)
        layout.label(text=_text(context, 'Destination    ', '目标  ') + pair[1][2], translate=False)
        layout.label(text=_text(context, 'Matching color only    ', '仅传递同名颜色  ') + name, translate=False)
        label = _text(context, 'Point', '点') if domain == 'POINT' else _text(context, 'Corner', '面角')
        storage = _text(context, 'Byte', '字节') if kind == 'BYTE_COLOR' else _text(context, 'Float', '浮点')
        layout.prop(self, 'confirm_color', translate=False,
                    text=_text(context, f'Replace {label} Colors ({storage})', f'覆盖目标{label}颜色（{storage}）'))

    def execute(self, context):
        if not self.confirm_color or not hasattr(self, '_plan'):
            self.report({'WARNING'}, _text(context, 'Confirm the matching color transfer', '请勾选要覆盖的颜色类型'))
            return {'CANCELLED'}
        try:
            stamp, mesh, prop, saved = _plan(context)
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        if stamp != self._plan:
            self.report({'WARNING'}, _text(context, 'Transfer inputs changed', '传递对象或数据已改变，请重新确认'))
            return {'CANCELLED'}
        data_type = 'COLOR_VERTEX' if stamp[3] == 'POINT' else 'COLOR_CORNER'
        try:
            result = bpy.ops.object.data_transfer(
                'EXEC_DEFAULT', False, data_type=data_type, use_reverse_transfer=False,
                use_create=False, use_freeze=False, use_auto_transform=False,
                use_object_transform=False, use_max_distance=False,
                vert_mapping='TOPOLOGY', loop_mapping='TOPOLOGY',
                layers_select_src='ACTIVE', layers_select_dst='NAME', mix_mode='REPLACE', mix_factor=1.0)
            actual = sha256(_read(mesh.color_attributes[stamp[2]], prop)).digest()
            if 'FINISHED' in result and actual == stamp[-2]:
                return {'FINISHED'}
        except (RuntimeError, ValueError, TypeError):
            actual = None
        if actual != stamp[-1]:
            mesh.color_attributes[stamp[2]].data.foreach_set(prop, saved)
        self.report({'ERROR'}, _text(context, 'Color transfer could not be verified', '未能核实颜色传递结果'))
        return {'CANCELLED'}


classes = (MESH_OT_axismeld_transfer_attributes,)
