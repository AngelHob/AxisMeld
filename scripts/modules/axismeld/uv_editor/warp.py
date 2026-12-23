# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resample a still texture through two native UV sets of one mesh.

Use the same loop triangles in the source and destination, including on
concave faces. Rasterize directly into a private float image buffer
and track coverage with one bit per texel. No baking, material edits or file IO.
"""
import bmesh
import bpy
from bpy.props import BoolProperty, FloatVectorProperty, IntProperty, StringProperty

from . import image_view, in_editor, translate as t
from .geometry import mesh_busy


def _uv_pairs(np, obj, first, second, selected, context):
    """Pair source and destination UVs using Blender's native triangulation."""
    mesh = obj.data
    if mesh.is_editmode:
        from .geometry import UVMap
        bm = bmesh.from_edit_mesh(mesh)
        a, b = bm.loops.layers.uv[first], bm.loops.layers.uv[second]
        if selected:
            mapping = UVMap(obj, context.tool_settings)
            visible = {face for face in mapping.faces if mapping.face(face)}
        triangles = bm.calc_loop_triangles()
        pairs = np.empty((len(triangles), 2, 3, 2), dtype=np.float32)
        count = 0
        for tri in triangles:
            if selected and tri[0].face not in visible:
                continue
            for index, loop in enumerate(tri):
                pairs[count, 0, index] = loop[a].uv
                pairs[count, 1, index] = loop[b].uv
            count += 1
        return pairs[:count]

    indices = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int32)
    mesh.loop_triangles.foreach_get('loops', indices)
    pairs = np.empty((len(mesh.loop_triangles), 2, 3, 2), dtype=np.float32)
    coords = np.empty(len(mesh.loops) * 2, dtype=np.float32)
    for index, name in enumerate((first, second)):
        mesh.uv_layers[name].uv.foreach_get('vector', coords)
        pairs[:, index] = coords.reshape(-1, 2)[indices.reshape(-1, 3)]
    return pairs


def warp(context, image, obj, options):
    import numpy as np
    w, h = image.size
    if image.source not in {'FILE', 'GENERATED'} or w <= 0 or h <= 0 or image.channels != 4 or image.is_runtime_data:
        raise ValueError(t(context, 'Choose a still texture with RGBA pixels', '请选择具有 RGBA 像素的静态纹理'))
    source = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(source)
    source = source.reshape(h, w, 4)
    result = np.empty((options.height, options.width, 4), dtype=np.float32)
    result[:] = (*options.background, options.background_alpha)
    pairs = _uv_pairs(np, obj, options.from_set, options.to_set, options.only_selected, context)
    if not bmesh.axismeld_uv_warp(source, result, pairs, options.tile, options.tiled, options.bilinear,
                                  options.padding):
        raise ValueError(t(context, 'No mapped pixels in this tile. Check UVs, selection and output size',
                           '此图块没有映射像素，请检查 UV、选择和输出尺寸'))
    if not options.alpha:
        result[:, :, 3] = 1.
    return result


class UV_OT_axismeld_uv_warp(bpy.types.Operator):
    bl_idname = 'uv.axismeld_uv_warp'
    bl_label = 'Warp Image'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'UNDO'}

    source: StringProperty(options={'SKIP_SAVE'})
    output: StringProperty(options={'SKIP_SAVE'})
    from_set: StringProperty(options={'SKIP_SAVE'})
    to_set: StringProperty(options={'SKIP_SAVE'})
    width: IntProperty(default=256, min=1, max=16384)
    height: IntProperty(default=256, min=1, max=16384)
    tile: IntProperty(default=1001, min=1001, max=2000)
    tiled: BoolProperty(default=True)
    bilinear: BoolProperty(default=True)
    alpha: BoolProperty(default=True)
    background: FloatVectorProperty(size=3, min=0, max=1, subtype='COLOR_GAMMA')
    background_alpha: bpy.props.FloatProperty(default=0., min=0, max=1, subtype='FACTOR')
    padding: IntProperty(default=2, min=0, max=128)
    only_selected: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(in_editor(context) and obj and obj.type == 'MESH' and len(obj.data.uv_layers) > 1
                    and context.mode in {'OBJECT', 'EDIT_MESH'} and not mesh_busy(context))

    def invoke(self, context, event):
        obj = context.active_object
        layers = obj.data.uv_layers
        self._source = obj.session_uid, obj.data.session_uid, tuple(layers.keys())
        self.to_set = layers.active.name
        self.from_set = next(layer.name for layer in layers if layer.name != self.to_set)
        image = image_view.source_image(context.space_data)
        if image:
            self.source = image.name
            if all(image.size):
                self.width, self.height = image.size
        self.output = (self.source or obj.name) + ' · ' + self.to_set
        return context.window_manager.invoke_props_dialog(self, width=390, title=t(
            context, 'Warp Image', '变形图像'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        obj = context.active_object
        if not obj or obj.type != 'MESH' or self._source != (
                obj.session_uid, obj.data.session_uid, tuple(obj.data.uv_layers.keys())):
            layout.label(text=t(context, 'Active mesh or UV sets changed', '当前网格或 UV 集已变化'),
                         icon='ERROR', translate=False)
            return
        data = obj.data
        layout.prop_search(self, 'source', bpy.data, 'images', text=t(context, 'Source', '源图像'), translate=False)
        for key, en, zh in (('from_set', 'Source UV Set', '源 UV 集'), ('to_set', 'Target UV Set', '目标 UV 集')):
            layout.prop_search(self, key, data, 'uv_layers', text=t(context, en, zh), translate=False)
        for key, en, zh in (('output', 'New Image', '新图像'), ('width', 'Width', '宽度'), ('height', 'Height', '高度'),
                            ('tile', 'Target UDIM', '目标 UDIM'), ('tiled', 'Repeat Source', '重复源图像'),
                            ('bilinear', 'Bilinear Filtering', '双线性过滤'), ('alpha', 'Include Alpha', '保留透明度'),
                            ('background', 'Background', '背景色'), ('background_alpha', 'Background Alpha', '背景透明度'),
                            ('padding', 'Extend Edges (px)', '扩边像素')):
            layout.prop(self, key, text=t(context, en, zh), translate=False)
        if data.is_editmode:
            layout.prop(self, 'only_selected', text=t(context, 'Selected Faces Only', '仅选中面'), translate=False)
        layout.label(text=t(context, 'Creates a packed image. Use Save Image As to export.',
                            '创建内嵌图像，使用图像另存为导出。'), icon='INFO', translate=False)

    def execute(self, context):
        obj = context.active_object
        if not self.poll(context):
            return {'CANCELLED'}
        layers = obj.data.uv_layers
        if hasattr(self, '_source') and self._source != (obj.session_uid, obj.data.session_uid, tuple(layers.keys())):
            return {'CANCELLED'}
        image = bpy.data.images.get(self.source)
        if not image or not self.output.strip() or self.from_set == self.to_set or not (
                self.from_set in layers and self.to_set in layers):
            self.report({'WARNING'}, t(context, 'Choose an image, two different sets and an output name',
                                       '请选择图像、两套不同的 UV 和输出名称'))
            return {'CANCELLED'}
        target = None
        try:
            pixels = warp(context, image, obj, self)
            target = bpy.data.images.new(self.output.strip(), width=self.width, height=self.height,
                                         alpha=self.alpha, float_buffer=image.is_float,
                                         is_data=image.colorspace_settings.is_data)
            target.colorspace_settings.name = image.colorspace_settings.name
            target.alpha_mode = image.alpha_mode if self.alpha else 'NONE'
            target.pixels.foreach_set(pixels.reshape(-1))
            target.pack()
            target.use_fake_user = True
            image_view.assign(context.space_data, target)
        except (RuntimeError, MemoryError, ValueError, TypeError) as exc:
            if target:
                bpy.data.images.remove(target)
            self.report({'WARNING'}, str(exc) or t(context, 'Not enough memory for this size', '当前尺寸内存不足'))
            return {'CANCELLED'}
        return {'FINISHED'}
