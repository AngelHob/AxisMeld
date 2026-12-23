# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Custom UV ranges with Blender's existing UV layout writer and line shaders."""
from os.path import splitext
from pathlib import Path

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatVectorProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ExportHelper

from . import can_edit, translate as t
from .geometry import maps


def _segments(context, selected, u, v):
    points = []
    for m in maps(context):
        for sides in m.edges.values():
            if selected and not any(m.edge(l) for l in sides):
                continue
            for l in (sides[0], sides[0].link_loop_next):
                x, y = m.co(l)
                points.append(((x - u[0]) / (u[1] - u[0]), (y - v[0]) / (v[1] - v[0])))
    return points


def _save(path, points, width, height, color, smooth):
    import gpu
    from gpu_extras.batch import batch_for_shader
    from io_mesh_uv_layout import export_uv_png as writer
    from mathutils import Matrix

    buffer = gpu.types.GPUOffScreen(width, height)
    blend = gpu.state.blend_get()
    try:
        with buffer.bind():
            frame = gpu.state.active_framebuffer_get()
            frame.clear(color=(0., 0., 0., 0.))
            gpu.state.blend_set('ALPHA')
            with gpu.matrix.push_pop(), gpu.matrix.push_pop_projection():
                gpu.matrix.load_matrix(writer.get_normalize_uvs_matrix((0, 0)))
                gpu.matrix.load_projection_matrix(Matrix.Identity(4))
                shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR' if smooth else 'UNIFORM_COLOR')
                batch = batch_for_shader(shader, 'LINES', {'pos': points})
                shader.bind()
                if smooth:
                    shader.uniform_float('viewportSize', (width, height))
                    shader.uniform_float('lineWidth', 1.25)
                shader.uniform_float('color', (*color, 1.))
                batch.draw(shader)
            pixels = frame.read_color(0, 0, width, height, 4, 0, 'UBYTE')
            pixels.dimensions = width * height * 4
            writer.save_pixels(str(path), pixels, width, height)
    finally:
        gpu.state.blend_set(blend)
        buffer.free()


class UV_OT_axismeld_uv_snapshot(bpy.types.Operator, ExportHelper):
    bl_idname = 'uv.axismeld_uv_snapshot'
    bl_label = 'UV Snapshot'
    bl_translation_context = 'AxisMeldUV'
    filename_ext = '.tga'

    filter_glob: StringProperty(default='*.tga;*.png;*.tif', options={'HIDDEN'})
    format: EnumProperty(items=(('tga', 'TGA', ''), ('png', 'PNG', ''), ('tif', 'TIFF', '')), default='tga')
    width: IntProperty(default=1024, min=1, max=16384)
    height: IntProperty(default=1024, min=1, max=16384)
    lock_ratio: BoolProperty(default=False)
    smooth: BoolProperty(default=True)
    color: FloatVectorProperty(size=3, min=0., max=1., subtype='COLOR_GAMMA', default=(1., 1., 1.))
    selected: BoolProperty(default=False)
    custom: BoolProperty(default=False)
    tiles_u: IntProperty(default=1, min=1, max=100)
    tiles_v: IntProperty(default=1, min=1, max=100)
    u: FloatVectorProperty(size=2, default=(0, 1), precision=4)
    v: FloatVectorProperty(size=2, default=(0, 1), precision=4)

    @classmethod
    def poll(cls, context):
        return not bpy.app.background and can_edit(context)

    def invoke(self, context, event):
        self._size = (self.width, self.height)
        self._ratio = self.width / self.height
        self._mesh = context.edit_object.data.session_uid
        self.filepath = bpy.path.clean_name(context.edit_object.name) + '_UV.' + self.format
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def check(self, context):
        size = self.width, self.height
        if size != self._size:
            if self.lock_ratio:
                if size[0] != self._size[0]:
                    self.height = round(self.width / self._ratio)
                else:
                    self.width = round(self.height * self._ratio)
            else:
                self._ratio = self.width / self.height
            self._size = self.width, self.height
        path = bpy.path.ensure_ext(splitext(self.filepath)[0], '.' + self.format)
        changed = self.filepath != path or size != self._size
        self.filepath = path
        return changed

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        items = (('format', 'Image Format', '图像格式'), ('width', 'Width', '宽度'), ('height', 'Height', '高度'),
                 ('lock_ratio', 'Lock Aspect Ratio', '锁定宽高比'), ('smooth', 'Anti-alias Lines', '线条抗锯齿'),
                 ('color', 'Edge Color', '边颜色'), ('selected', 'Selected Edges Only', '仅选中边'),
                 ('custom', 'Custom Range', '自定义范围'))
        extent = (('u', 'U Range', 'U 范围'), ('v', 'V Range', 'V 范围')) if self.custom else (
            ('tiles_u', 'U Tiles', 'U 图块数'), ('tiles_v', 'V Tiles', 'V 图块数'))
        for name, en, zh in (*items, *extent):
            layout.prop(self, name, text=t(context, en, zh), translate=False)

    def execute(self, context):
        if not self.poll(context) or (hasattr(self, '_mesh') and context.edit_object.data.session_uid != self._mesh):
            return {'CANCELLED'}
        u, v = (self.u, self.v) if self.custom else ((0, self.tiles_u), (0, self.tiles_v))
        if u[1] <= u[0] or v[1] <= v[0]:
            self.report({'WARNING'}, t(context, 'Check the UV range', '请检查 UV 范围'))
            return {'CANCELLED'}
        path = Path(bpy.path.abspath(self.filepath))
        if path.suffix.lower() != '.' + self.format or not path.parent.is_dir():
            self.report({'WARNING'}, t(context, 'Choose a valid output path and extension', '请选择有效的路径和扩展名'))
            return {'CANCELLED'}
        points = _segments(context, self.selected, u, v)
        if not points:
            self.report({'WARNING'}, t(context, 'No visible UV edges to export', '无可导出的可见 UV 边'))
            return {'CANCELLED'}
        try:
            _save(path, points, self.width, self.height, self.color, self.smooth)
        except (ImportError, RuntimeError, ValueError, OSError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}
