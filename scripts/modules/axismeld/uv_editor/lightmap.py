# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run Blender's lightmap packer on complete UV faces, without switching modes."""
from math import isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty
from bpy.types import Operator

from . import can_edit, translate as t
from .geometry import edit_source, maps
from .sets import _copy, _write


def _packed(context, op):
    from bl_operators.uvcalc_lightmap import lightmap_uvpack

    # The stock operator switches to Object Mode, reads the 3D selection and
    # may pack the old active UVs after adding a map. Give its actual packing
    # function only the requested faces. The meshes are never linked to a scene.
    temporary = []
    targets = []
    try:
        for m in maps(context):
            faces = [f for f in m.faces if m.face(f)]
            if not faces:
                continue
            if op.new_set and len(m.obj.data.uv_layers) >= 8:
                raise ValueError(t(context, 'A mesh already has eight UV sets', '有网格已达到八个 UV 集上限'))
            if any(f.calc_area() <= 0 for f in faces):
                raise ValueError(t(context, 'Remove zero-area faces first', '请先排除零面积面'))
            tmp = bpy.data.meshes.new('UV Lightmap')
            temporary.append(tmp)
            vertices = dict.fromkeys(l.vert for f in faces for l in f.loops)
            indices = {v: i for i, v in enumerate(vertices)}
            tmp.from_pydata([v.co for v in vertices], [], [[indices[l.vert] for l in f.loops] for f in faces])
            targets.append((m, set(faces)))
        if not targets:
            raise ValueError(t(context, 'Select complete UV faces', '请选择完整的 UV 面'))
        lightmap_uvpack(temporary, PREF_SEL_ONLY=False, PREF_PACK_IN_ONE=op.share_space,
                        PREF_BOX_DIV=op.quality, PREF_MARGIN_DIV=int(100 / op.margin))
        plans = []
        for (m, faces), tmp in zip(targets, temporary, strict=True):
            data = m.obj.data
            src = _copy(data, data.uv_layers.active_index)
            result = list(src)
            packed = tmp.uv_layers.active.uv
            selected = (i for i, l in enumerate(l for f in m.bm.faces for l in f.loops) if l.face in faces)
            for i, point in zip(selected, packed, strict=True):
                co = point.vector.copy()
                if not all(isfinite(x) and 0 <= x <= 1 for x in co):
                    raise ValueError(t(context, 'Invalid lightmap coordinates', '光照贴图坐标无效'))
                result[i] = (co, src[i][1])
            plans.append((data, data.uv_layers.active_index, src, result))
        return plans
    finally:
        for tmp in temporary:
            bpy.data.meshes.remove(tmp)


class UV_OT_axismeld_uv_lightmap(Operator):
    bl_idname = 'uv.axismeld_uv_lightmap'
    bl_label = 'Lightmap Pack'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'UNDO'}

    new_set: BoolProperty(default=True, options={'SKIP_SAVE'})
    share_space: BoolProperty(default=True)
    quality: IntProperty(min=1, max=48, default=12)
    margin: FloatProperty(min=.001, max=1., default=.1, precision=3)

    @classmethod
    def poll(cls, context):
        if context.area and context.area.type == 'VIEW_3D':
            from .viewport import _active, ready
            return _active(context) and ready(context, 'lightmap')
        return can_edit(context)

    @classmethod
    def description(cls, context, properties):
        return t(context, 'Pack each selected UV face separately for a lightmap', '将选中的完整 UV 面逐面打包到光照贴图')

    def invoke(self, context, event):
        self._source = edit_source(context)
        return context.window_manager.invoke_props_dialog(self, width=300)

    def draw(self, context):
        layout = self.layout
        layout.label(text=t(context, 'Selected UV faces only', '仅处理选中的完整 UV 面'), icon='UV_FACESEL', translate=False)
        layout.prop(self, 'new_set', text=t(context, 'Create a new UV set', '新建 UV 集'), translate=False)
        if not self.new_set:
            layout.label(text=t(context, 'Replaces selected UVs in place', '将覆盖当前 UV 集中的选区'), icon='ERROR', translate=False)
        layout.prop(self, 'share_space', text=t(context, 'Share texture space', '共享纹理空间'), translate=False)
        layout.prop(self, 'quality', text=t(context, 'Pack quality', '打包质量'), translate=False)
        layout.prop(self, 'margin', text=t(context, 'Margin (%)', '间距 (%)'), translate=False)

    def execute(self, context):
        if hasattr(self, '_source') and self._source != edit_source(context):
            return {'CANCELLED'}
        backups = []
        try:
            for data, index, src, result in _packed(context, self):
                layers = data.uv_layers
                if self.new_set:
                    count = len(layers)
                    # In Edit Mode new() can return None even on success.
                    layers.new(name='Lightmap', do_init=False)
                    if len(layers) != count + 1:
                        raise ValueError(t(context, 'Could not add UV set', '无法添加 UV 集'))
                    layers.active_index = count
                backups.append((data, index, src))
                _write(data, layers.active_index, result)
        except (ValueError, RuntimeError, ArithmeticError) as error:
            for data, index, src in reversed(backups):
                if self.new_set:
                    data.uv_layers.remove(data.uv_layers[-1])
                    data.uv_layers.active_index = index
                else:
                    _write(data, index, src)
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}
