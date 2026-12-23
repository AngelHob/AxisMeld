# SPDX-FileCopyrightText: 2026 AxisMeld Contributors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Modify > Convert > Texture to Geometry. Use the editor's native image tracer and CDT."""

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

from .custom_axis import text
from .free_image_plane import _local_still


_ERRORS = (AttributeError, OSError, OverflowError, ReferenceError, RuntimeError, TypeError, ValueError)
_ARGS = ('foreground', 'threshold', 'filter_size', 'samples', 'fit', 'offset', 'size', 'levels', 'materials')


def _available():
    if not getattr(bpy.app.build_options, 'potrace', False):
        return False
    try:
        bpy.ops.mesh.axismeld_texture_mask_mesh.get_rna_type()
    except (AttributeError, KeyError, RuntimeError):
        return False
    return True


def _allowed(context):
    area, space, collection = context.area, context.space_data, context.collection
    layer = context.view_layer.active_layer_collection
    return bool(context.mode == 'OBJECT' and area and area.type == 'VIEW_3D' and
                space and space.show_object_viewport_mesh and space.show_object_select_mesh and
                collection and not collection.library and not collection.override_library and
                not collection.hide_viewport and not collection.hide_select and
                layer and layer.collection == collection and layer.visible_get() and _available())


def _single(context):
    selected = context.selected_objects
    return selected[0] if len(selected) == 1 and selected[0] == context.active_object else None


def _target(context):
    obj = _single(context)
    return obj if obj and obj.type == 'MESH' else None


def _still(image):
    return bool(image and image.type == 'IMAGE' and image.source in {'FILE', 'GENERATED'})


def _suggest(context):
    obj = _single(context)
    if not obj:
        return None
    if obj.type == 'EMPTY' and obj.empty_display_type == 'IMAGE':
        return obj.data if _still(obj.data) else None
    if obj.type != 'MESH':
        return None
    found = {}
    for slot in obj.material_slots:
        tree = slot.material.node_tree if slot.material else None
        if tree:
            for node in tree.nodes:
                if node.type == 'TEX_IMAGE' and _still(node.image):
                    found[node.image.session_uid] = node.image
                    if len(found) > 1:
                        return None
    return next(iter(found.values()), None)


def _stamp(context):
    from . import menubar_runtime
    if not _allowed(context):
        return None
    token = menubar_runtime.source_token(context)
    if not token:
        return None
    target = _target(context)
    return (token, context.workspace.session_uid, context.collection.session_uid,
            context.view_layer.active_layer_collection.as_pointer(), context.space_data.as_pointer(),
            (target.session_uid, target.data.session_uid, target.data.uv_layers.active_index) if target else None)


def _convert(op, context, image):
    if not _still(image):
        op.report({'WARNING'}, text(context, 'Choose a single still image', '请选择一张静态图像'))
        return {'CANCELLED'}
    target = _target(context) if op.fit else None
    if op.fit and not target:
        op.report({'WARNING'}, text(context, 'Select one mesh for surface fitting', '请选择一个要贴合的网格'))
        return {'CANCELLED'}
    # The editor commits one new object only after the mask has been meshed successfully.
    try:
        return bpy.ops.mesh.axismeld_texture_mask_mesh(
            'EXEC_DEFAULT', True, image_uid=image.session_uid, target_uid=target.session_uid if target else 0,
            foreground=op.foreground, threshold=op.threshold, filter_size=op.filter_size,
            samples=op.samples, size=op.size, offset=op.offset,
            levels=op.levels, materials=op.materials)
    except RuntimeError as exc:
        op.report({'WARNING'}, str(exc))
        return {'CANCELLED'}


def _changed(op, context):
    op.report({'WARNING'}, text(context, 'View, collection or target changed. Reopen Texture to Geometry.',
                                '视图、集合或目标已改变，请重新打开纹理到几何体'))
    return {'CANCELLED'}


class _MaskOptions:
    foreground: EnumProperty(items=(
        ('AUTO', 'Automatic', 'Use transparency when present, otherwise dark pixels'),
        ('ALPHA', 'Alpha', ''), ('DARK', 'Dark Pixels', ''), ('LIGHT', 'Light Pixels', ''),
        ('PALETTE', 'Flat Colors', 'Group pixels by RGB and use alpha for the background')),
        default='AUTO', options={'SKIP_SAVE'})
    threshold: FloatProperty(min=0.0, max=1.0, default=0.5, subtype='FACTOR', options={'SKIP_SAVE'})
    filter_size: IntProperty(min=0, max=4096, soft_max=128, default=2, options={'SKIP_SAVE'})
    levels: IntProperty(min=2, max=256, soft_max=32, default=8, options={'SKIP_SAVE'})
    materials: BoolProperty(default=True, options={'SKIP_SAVE'})
    samples: IntProperty(min=1, max=24, default=4, options={'SKIP_SAVE'})
    fit: BoolProperty(options={'SKIP_SAVE'})
    offset: FloatProperty(subtype='DISTANCE', min=-1.0e6, max=1.0e6, default=0.001, options={'SKIP_SAVE'})
    size: FloatProperty(subtype='DISTANCE', min=1.0e-6, max=1.0e6, default=2.0, options={'SKIP_SAVE'})

    def draw_mask(self, context):
        layout = self.layout
        layout.use_property_split = True
        colors = self.foreground == 'PALETTE'
        layout.prop(self, 'foreground', text=text(context, 'Segmentation', '分段方式'), translate=False)
        if colors:
            layout.prop(self, 'threshold', text=text(context, 'Alpha Threshold', '透明度阈值'), translate=False)
            layout.prop(self, 'levels', text=text(context, 'Levels per Channel', '每通道色阶'), translate=False)
            layout.prop(self, 'materials', text=text(context, 'Assign Materials', '分配材质'), translate=False)
        else:
            layout.prop(self, 'threshold', text=text(context, 'Threshold', '阈值'), translate=False)
            layout.prop(self, 'filter_size', text=text(context, 'Ignore Islands Up To (px²)', '忽略小块上限（像素²）'),
                        translate=False)
            layout.prop(self, 'samples', text=text(context, 'Curve Resolution', '曲线分辨率'), translate=False)
        row = layout.row()
        row.enabled = bool(self._stamp[-1])
        row.prop(self, 'fit', text=text(context, 'Fit to Selection', '贴合选中物体'), translate=False)
        if self.fit:
            layout.prop(self, 'offset', text=text(context, 'Surface Offset', '表面偏移'), translate=False)
        else:
            layout.prop(self, 'size', text=text(context, 'Longest Side', '长边尺寸'), translate=False)
        note = (text(context, 'Up to 64 groups. Colors are stored on face corners.', '最多 64 组，颜色保存在面角上。')
                if colors else text(context, 'One mask, with holes. No color materials.',
                                    '按前景轮廓生成网格，保留孔洞，不生成分色材质。'))
        layout.label(text=note, translate=False, icon='INFO')


class MESH_OT_axismeld_texture_to_geometry_file(_MaskOptions, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_texture_to_geometry_file'
    bl_label = 'Texture to Geometry'
    bl_options = {'INTERNAL', 'UNDO'}

    filepath: StringProperty(subtype='FILE_PATH', options={'SKIP_SAVE', 'HIDDEN'})
    filter_glob: StringProperty(default='*.png;*.jpg;*.jpeg;*.bmp;*.tga;*.tif;*.tiff;*.exr;*.hdr',
                                options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._stamp = _stamp(context)
        if not self._stamp:
            return _changed(self, context)
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        self.draw_mask(context)

    def execute(self, context):
        from . import menubar_runtime
        stamp = getattr(self, '_stamp', None)
        source = menubar_runtime._from_token(context, stamp[0], True) if stamp else None
        if source:
            with menubar_runtime._override(source):
                if _stamp(bpy.context) == stamp:
                    return self._load(bpy.context)
        return _changed(self, context)

    def _load(self, context):
        image = None
        try:
            before = _local_still(self.filepath)
            image = bpy.data.images.load(self.filepath, check_existing=False)
            if not _still(image) or min(image.size) <= 0 or not image.has_data or before != _local_still(self.filepath):
                raise ValueError
            if self._stamp != _stamp(context):
                return _changed(self, context)
            return _convert(self, context, image)
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Choose a readable local still image', '请选择可读取的本地静态图像'))
            return {'CANCELLED'}
        finally:
            if image and not image.users:
                bpy.data.images.remove(image)


class MESH_OT_axismeld_texture_to_geometry(_MaskOptions, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_texture_to_geometry'
    bl_label = 'Texture to Geometry'
    bl_options = {'INTERNAL'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    use_file: BoolProperty(options={'SKIP_SAVE'})
    image_name: StringProperty(options={'SKIP_SAVE'}, maxlen=256)

    @classmethod
    def poll(cls, context):
        if not _available():
            cls.poll_message_set('This build does not include native texture tracing')
            return False
        return _allowed(context)

    def invoke(self, context, event):
        self._stamp = _stamp(context)
        if not self._stamp:
            return _changed(self, context)
        image = _suggest(context)
        target = _target(context)
        self.fit = bool(target and target.data.uv_layers.active)
        self._images = {item.name: item.session_uid for item in bpy.data.images if _still(item)}
        if image:
            self.image_name = image.name
            if not self.show_options and self._images.get(image.name) == image.session_uid:
                return _convert(self, context, image)
        self.use_file = not self._images
        if self.use_file and not self.show_options:
            return self.execute(context)
        return context.window_manager.invoke_props_dialog(
            self, width=395, title=text(context, 'Texture to Geometry Options', '纹理到几何体选项'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'use_file', text=text(context, 'Choose Image File…', '选择图像文件…'), translate=False)
        if not self.use_file:
            layout.prop_search(self, 'image_name', bpy.data, 'images',
                               text=text(context, 'Input Image', '输入图像'), translate=False)
        self.draw_mask(context)

    def execute(self, context):
        if not getattr(self, '_stamp', None) or _stamp(context) != self._stamp:
            return _changed(self, context)
        if self.use_file:
            result = bpy.ops.mesh.axismeld_texture_to_geometry_file(
                'INVOKE_DEFAULT', **{key: getattr(self, key) for key in _ARGS})
            return {'FINISHED'} if 'RUNNING_MODAL' in result else result
        image = bpy.data.images.get(self.image_name)
        if not image or self._images.get(image.name) != image.session_uid:
            self.report({'WARNING'}, text(context, 'Choose a single still image', '请选择一张静态图像'))
            return {'CANCELLED'}
        return _convert(self, context, image)


COMMAND_POLLS = {key: _allowed for key in ('object.texture_to_geometry', 'object.texture_to_geometry.options')}
classes = (MESH_OT_axismeld_texture_to_geometry_file, MESH_OT_axismeld_texture_to_geometry)
