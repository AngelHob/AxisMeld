# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resample a still texture through two native UV sets of one mesh.

Use the same loop triangles in the source and destination, including on
concave faces. Work in bounded stripes instead of creating a second dense
array of UVs for the entire image. No baking, material edits or file IO.
"""
from math import ceil, floor, isfinite

import bpy
from bpy.props import BoolProperty, FloatVectorProperty, IntProperty, StringProperty

from . import image_view, in_editor, translate as t
from .geometry import mesh_busy


def _triangles(obj, first, second, selected, context):
    data = obj.data
    if data.is_editmode:
        import bmesh
        from .geometry import UVMap
        bm = bmesh.from_edit_mesh(data)
        m = UVMap(obj, context.tool_settings)
        visible = {f for f in m.faces if m.face(f)} if selected else None
        a = bm.loops.layers.uv[first]
        b = bm.loops.layers.uv[second]
        for tri in bm.calc_loop_triangles():
            if visible is None or tri[0].face in visible:
                yield tuple(tuple(l[a].uv) for l in tri), tuple(tuple(l[b].uv) for l in tri)
    else:
        a, b = data.uv_layers[first].uv, data.uv_layers[second].uv
        for tri in data.loop_triangles:
            yield tuple(tuple(a[i].vector) for i in tri.loops), tuple(tuple(b[i].vector) for i in tri.loops)


def _sample(np, image, u, v, repeat, linear):
    h, w = image.shape[:2]
    x, y = u * w - .5, v * h - .5

    def pixels(col, row):
        if repeat:
            return image[row % h, col % w]
        return image[row.clip(0, h - 1), col.clip(0, w - 1)]

    if not linear:
        return pixels(np.floor(x + .5).astype(np.int64), np.floor(y + .5).astype(np.int64))
    i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = (x - i)[:, None], (y - j)[:, None]
    a = pixels(i, j) * (1 - fx) + pixels(i + 1, j) * fx
    b = pixels(i, j + 1) * (1 - fx) + pixels(i + 1, j + 1) * fx
    return a * (1 - fy) + b * fy


def _draw(np, source, result, covered, orig, dest, offset, options):
    height, width = covered.shape
    if any(not isfinite(n) for corners in (orig, dest) for p in corners for n in p):
        return
    tri = [((u - offset[0]) * width, (v - offset[1]) * height) for u, v in dest]
    x, y = zip(*tri)
    start, end = max(0, floor(min(x))), min(width, ceil(max(x)))
    bottom, top = max(0, floor(min(y))), min(height, ceil(max(y)))
    if start >= end or bottom >= top:
        return
    ux, uy = x[1] - x[0], y[1] - y[0]
    vx, vy = x[2] - x[0], y[2] - y[0]
    determinant = ux * vy - vx * uy
    if abs(determinant) < 1.e-12:
        return
    xx = np.arange(start, end, dtype=np.float64) + (.5 - x[0])
    step = max(1, 65536 // (end - start))
    for low in range(bottom, top, step):
        high = min(top, low + step)
        yy = np.arange(low, high, dtype=np.float64)[:, None] + (.5 - y[0])
        a = (xx * vy - yy * vx) / determinant
        b = (yy * ux - xx * uy) / determinant
        mask = covered[low:high, start:end]
        # First native loop triangle wins at shared endpoints and overlaps.
        inside = (a >= -1.e-9) & (b >= -1.e-9) & (a + b <= 1. + 1.e-9) & ~mask
        row, col = np.nonzero(inside)
        if not row.size:
            continue
        a, b = a[inside], b[inside]
        u, v = (orig[0][i] + a * (orig[1][i] - orig[0][i]) + b * (orig[2][i] - orig[0][i])
                for i in range(2))
        if options.tiled:
            u, v = u % 1., v % 1.
        else:
            valid = (u >= 0) & (u <= 1.) & (v >= 0) & (v <= 1.)
            u, v, row, col = u[valid], v[valid], row[valid], col[valid]
        result[row + low, col + start] = _sample(np, source, u, v, options.tiled, options.bilinear)
        mask[row, col] = True


def _extend(np, pixels, mask, count):
    # Flood only the frontier of covered texels. Never wrap padding from
    # the opposite side of the image or overwrite a previously mapped texel.
    h, w = mask.shape
    interior = mask.copy()
    interior[1:] &= mask[:-1]
    interior[:-1] &= mask[1:]
    interior[:, 1:] &= mask[:, :-1]
    interior[:, :-1] &= mask[:, 1:]
    y, x = np.nonzero(mask & ~interior)
    for _ in range(count):
        if not len(y):
            break
        rows, cols = [], []
        for dy, dx in ((0, -1), (0, 1), (1, 0), (-1, 0)):
            a, b = y + dy, x + dx
            valid = (a >= 0) & (a < h) & (b >= 0) & (b < w)
            a, b = a[valid], b[valid]
            free = ~mask[a, b]
            a, b = a[free], b[free]
            pixels[a, b] = pixels[a - dy, b - dx]
            mask[a, b] = True
            rows.append(a)
            cols.append(b)
        y, x = np.concatenate(rows), np.concatenate(cols)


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
    covered = np.zeros(result.shape[:2], dtype=np.bool_)
    offset = ((options.tile - 1001) % 10, (options.tile - 1001) // 10)
    for origin, destination in _triangles(obj, options.from_set, options.to_set, options.only_selected, context):
        _draw(np, source, result, covered, origin, destination, offset, options)
    if not covered.any():
        raise ValueError(t(context, 'No mapped pixels in this tile. Check UVs, selection and output size',
                           '此图块没有映射像素，请检查 UV、选择和输出尺寸'))
    if options.padding:
        _extend(np, result, covered, options.padding)
    if not options.alpha:
        result[:, :, 3] = 1.
    return result


class AXISMELD_OT_uv_warp(bpy.types.Operator):
    bl_idname = 'axismeld.uv_warp'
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
