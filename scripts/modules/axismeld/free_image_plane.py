# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create an independent, viewport-only reference from one local still image."""

import math
import os
from pathlib import Path, PureWindowsPath
import stat

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, StringProperty
from mathutils import Matrix

from .custom_axis import text


_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.bmp', '.tga', '.tif', '.tiff', '.exr', '.hdr')
_ERRORS = (AttributeError, OSError, OverflowError, ReferenceError, RuntimeError, TypeError, ValueError)


def _local_still(filepath):
    return local_input_stamp(filepath, _EXTENSIONS)


def local_input_stamp(filepath, extensions):
    import ctypes
    path = Path(filepath)
    reserved = getattr(os.path, 'isreserved', lambda part: PureWindowsPath(part).is_reserved())
    if (os.name != 'nt' or not path.is_absolute() or len(path.drive) != 2 or
            not path.drive.endswith(':') or path.suffix.lower() not in extensions or
            any(part == '..' or ':' in part or reserved(part) for part in path.parts[1:]) or
            ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in {2, 3, 5, 6}):
        raise ValueError
    for item in (*reversed(path.parents), path):
        info = item.lstat()
        if (info.st_file_attributes & (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_OFFLINE) or
                not (stat.S_ISREG if item == path else stat.S_ISDIR)(info.st_mode)):
            raise ValueError
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def allowed(context):
    view, collection = context.space_data, context.collection
    layer = context.view_layer.active_layer_collection
    return bool(
        os.name == 'nt' and context.mode == 'OBJECT' and context.area and context.area.type == 'VIEW_3D' and
        context.region and context.region.type == 'WINDOW' and context.region_data and
        view and not view.local_view and not view.region_quadviews and
        view.show_object_viewport_empty and view.show_object_select_empty and
        context.scene.is_editable and not context.scene.library and not context.scene.override_library and
        collection and collection.is_editable and not collection.library and not collection.override_library and
        not collection.hide_viewport and not collection.hide_select and
        layer and layer.collection == collection and layer.visible_get())


def _origin(context):
    from . import menubar_runtime

    if not allowed(context):
        return None
    collection = context.collection
    if collection != context.scene.collection:
        if any(collection in scene.collection.children_recursive for scene in bpy.data.scenes
               if scene != context.scene):
            return None
        if any(obj.instance_collection and (obj.instance_collection == collection or
               collection in obj.instance_collection.children_recursive) for obj in bpy.data.objects):
            return None
    token = menubar_runtime.source_token(context)
    if not token:
        return None
    return (token, context.workspace.session_uid, context.space_data.as_pointer(),
            context.view_layer.active_layer_collection.as_pointer(), collection.session_uid,
            tuple(context.region_data.view_rotation),
            tuple(tuple(row) for row in context.scene.cursor.matrix))


class OBJECT_OT_axismeld_free_image_plane_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_free_image_plane_options'
    bl_label = 'Free Image Plane Options'
    bl_options = {'INTERNAL', 'UNDO'}

    filepath: StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_folder: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(default=';'.join('*' + ext for ext in _EXTENSIONS),
                                options={'HIDDEN', 'SKIP_SAVE'})
    align: EnumProperty(items=(('VIEW', 'View', ''), ('WORLD', 'World', ''), ('CURSOR', '3D Cursor', '')),
                        default='VIEW', options={'SKIP_SAVE'})
    size: FloatProperty(name='Display Size', subtype='DISTANCE', min=0.0001, max=1000.0, default=5.0,
                        options={'SKIP_SAVE'})
    opacity: FloatProperty(name='Opacity', subtype='FACTOR', min=0.0, max=1.0, default=1.0,
                           options={'SKIP_SAVE'})
    depth: EnumProperty(items=(('DEFAULT', 'Default', ''), ('FRONT', 'Front', ''), ('BACK', 'Back', '')),
                        default='DEFAULT', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        for key, en, zh in (('align', 'Align', '对齐'), ('size', 'Display Size', '显示尺寸'),
                            ('opacity', 'Opacity', '不透明度'), ('depth', 'Depth', '显示深度')):
            layout.prop(self, key, text=text(context, en, zh), translate=False)
        layout.label(text=text(context, 'At cursor · Keep aspect ratio', '位于游标 · 保持宽高比'), translate=False)

    def invoke(self, context, event):
        self._stamp = _origin(context)
        if not self._stamp:
            self.report({'WARNING'}, text(context, 'Choose an independent writable collection',
                                         '请选择独立可写的集合'))
            return {'CANCELLED'}
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        from . import menubar_runtime

        stamp = getattr(self, '_stamp', None)
        source = menubar_runtime._from_token(context, stamp[0], True) if stamp else None
        if source:
            with menubar_runtime._override(source):
                if _origin(bpy.context) == stamp:
                    return self._create(bpy.context)
        self.report({'WARNING'}, text(context, 'View, cursor or collection changed. Import cancelled.',
                                     '视图、游标或集合已变化，已取消导入。'))
        return {'CANCELLED'}

    def _create(self, context):
        obj = image = None
        try:
            before = _local_still(self.filepath)
            cursor = context.scene.cursor
            matrix = Matrix.Translation(cursor.location)
            if self.align == 'VIEW':
                matrix = matrix @ context.region_data.view_rotation.to_matrix().to_4x4()
            elif self.align == 'CURSOR':
                matrix = cursor.matrix.copy()
            if (not math.isfinite(self.size) or not math.isfinite(self.opacity) or
                    not all(math.isfinite(v) for row in matrix for v in row)):
                raise ValueError

            image = bpy.data.images.load(self.filepath, check_existing=False)
            if (image.source != 'FILE' or min(image.size) <= 0 or not image.has_data or
                    before != _local_still(self.filepath) or self._stamp != _origin(context)):
                raise ValueError
            obj = bpy.data.objects.new(image.name, None)
            obj.empty_display_type = 'IMAGE'
            obj.data = image
            obj.empty_display_size = self.size
            obj.empty_image_depth = self.depth
            obj.use_empty_image_alpha = True
            obj.color[3] = self.opacity
            obj.matrix_world = matrix
            if obj.data != image or obj.empty_display_type != 'IMAGE':
                raise ValueError
            context.collection.objects.link(obj)
        except _ERRORS:
            try:
                if obj is not None:
                    bpy.data.objects.remove(obj, do_unlink=True)
                if image is not None and not image.users:
                    bpy.data.images.remove(image, do_unlink=False)
            except _ERRORS:
                self.report({'ERROR'}, text(context, 'Incomplete cleanup. Undo this import.',
                                           '清理未完成，请撤销本次导入。'))
                return {'FINISHED'}
            self.report({'WARNING'}, text(context, 'Cannot add this local still image to the source collection',
                                         '无法将这张本地静态图像添加到原集合'))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {'object.create_reference_image.options': allowed}
classes = (OBJECT_OT_axismeld_free_image_plane_options,)
