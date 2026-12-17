# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya scene import/export through local mayapy and Blender's FBX operators."""

import os
from pathlib import Path
import shutil
import tempfile

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from axismeld import exchange


def _t(context, english, chinese):
    view = context.preferences.view
    return chinese if view.use_translate_interface and view.language.startswith('zh') else english


def _path(filepath, context):
    path = Path(bpy.path.abspath(filepath))
    if (not filepath or not path.is_absolute() or path.suffix.lower() not in {'.ma', '.mb'} or
            ':' in path.name or not path.parent.is_dir()):
        raise ValueError(_t(context, 'Choose a .ma or .mb file in an existing folder',
                            '请在已有文件夹中选择 .ma 或 .mb 文件'))
    return path


def _poll(cls, context):
    if not context.scene or context.mode != 'OBJECT':
        cls.poll_message_set(_t(context, 'Switch to Object Mode first', '请先切换到对象模式'))
        return False
    if not exchange.find_program('.ma'):
        cls.poll_message_set(_t(context, 'Install Maya or configure AXISMELD_MAYAPY',
                                '请安装 Maya 或设置 AXISMELD_MAYAPY'))
        return False
    return True


def _animated(objects):
    # An unrelated animated object must not cause a static selection to be baked.
    pending, visited = list(objects), set()
    while pending:
        obj = pending.pop()
        if obj in visited:
            continue
        visited.add(obj)
        data = obj.data
        if (obj.animation_data or obj.constraints or getattr(data, 'animation_data', None) or
                getattr(getattr(data, 'shape_keys', None), 'animation_data', None)):
            return True
        if obj.pose and any(bone.constraints for bone in obj.pose.bones):
            return True
        if obj.parent:
            pending.append(obj.parent)
    return False


def _export(context, destination, selected):
    if os.path.lexists(destination):
        raise FileExistsError(_t(context, 'File already exists. Choose a new name.', '文件已存在，请换一个文件名'))
    objects = context.selected_objects if selected else context.view_layer.objects
    if not objects:
        raise ValueError(_t(context, 'No objects to export', '没有可导出的对象'))
    scene = context.scene
    frame = scene.frame_current, scene.frame_subframe
    # Keep transfer names independent of the output folder. Maya interprets
    # semicolons in project directories as path-list separators on Windows.
    with tempfile.TemporaryDirectory(prefix='axm-', ignore_cleanup_errors=True) as temp:
        work = Path(temp)
        fbx = work / 'transfer.fbx'
        try:
            status = bpy.ops.export_scene.fbx(
                'EXEC_DEFAULT', False, filepath=str(fbx), use_selection=selected, use_visible=False,
                add_leaf_bones=False, apply_unit_scale=True, axis_forward='-Z', axis_up='Y',
                path_mode='ABSOLUTE', bake_anim=_animated(objects),
                bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False, bake_anim_simplify_factor=0.0,
            )
        finally:
            if frame != (scene.frame_current, scene.frame_subframe):
                scene.frame_set(frame[0], subframe=frame[1])
        if 'FINISHED' not in status:
            raise RuntimeError(_t(context, 'FBX export failed', 'FBX 导出失败'))
        staged = work / ('converted' + destination.suffix.lower())
        summary = exchange.convert(fbx, staged, work)
        # The complete, verified copy and final rename must be on one volume.
        with tempfile.TemporaryDirectory(dir=destination.parent, prefix='axm-', ignore_cleanup_errors=True) as publish:
            copy = Path(publish) / staged.name
            shutil.copyfile(staged, copy)
            if os.name == 'nt':
                copy.rename(destination)  # Windows refuses to replace an existing destination.
            else:
                os.link(copy, destination)
    return summary


def _retime(actions, ratio):
    # An FBX action is keyed in the source timeline. Preserve elapsed time when
    # merging it into an existing project with another frame rate.
    if abs(ratio - 1.0) < 1e-7:
        return
    for action in actions:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        for key in curve.keyframe_points:
                            key.handle_left.x *= ratio
                            key.handle_right.x *= ratio
                            key.co.x *= ratio
                        curve.update()


def _import_fbx(context, fbx):
    scene = context.scene
    render = scene.render
    original_fps = render.fps, render.fps_base
    keep_timing = bool(scene.objects)
    selected, active = list(context.selected_objects), context.view_layer.objects.active
    collections = ('objects', 'meshes', 'curves', 'armatures', 'cameras', 'lights',
                   'actions', 'materials', 'images', 'collections')
    before = {key: set(getattr(bpy.data, key)) for key in collections}
    try:
        status = bpy.ops.import_scene.fbx('EXEC_DEFAULT', False, filepath=str(fbx),
                                          use_anim=True, anim_offset=0.0, ignore_leaf_bones=False,
                                          use_image_search=False)
        if 'FINISHED' not in status or not set(bpy.data.objects).difference(before['objects']):
            raise RuntimeError(_t(context, 'No objects were imported', '没有导入任何对象'))
        actions = set(bpy.data.actions).difference(before['actions'])
        if keep_timing or not actions:
            _retime(actions, (original_fps[0] / original_fps[1]) / (render.fps / render.fps_base))
            render.fps, render.fps_base = original_fps
    except Exception:
        # The native importer may already have allocated data when it reports a failure.
        added = [data for key in collections for data in getattr(bpy.data, key) if data not in before[key]]
        if added:
            bpy.data.batch_remove(ids=added)
        render.fps, render.fps_base = original_fps
        for obj in selected:
            obj.select_set(True)
        context.view_layer.objects.active = active
        raise


class AXISMELD_OT_export_maya(bpy.types.Operator):
    bl_idname = 'axismeld.export_maya'
    bl_label = 'Export Maya Scene'
    bl_description = 'Export through the local Maya installation without replacing existing files'

    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options={'SKIP_SAVE'})
    filter_glob: StringProperty(default='*.ma;*.mb', options={'HIDDEN'})
    format: EnumProperty(items=(('MA', 'Maya ASCII', ''), ('MB', 'Maya Binary', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})
    use_selection: BoolProperty(name='Selected Objects', default=False)

    poll = classmethod(_poll)

    def invoke(self, context, event):
        if not self.filepath:
            self.filepath = str(Path(bpy.data.filepath or 'Untitled').with_suffix('.' + self.format.lower()))
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        self.layout.prop(self, 'use_selection', text=_t(context, 'Selected Objects Only', '仅选中对象'))
        self.layout.label(text=_t(context, 'Existing files are kept', '不会覆盖已有文件'), icon='INFO')

    def execute(self, context):
        try:
            path = self.filepath
            if path and not Path(path).suffix:
                path += '.' + self.format.lower()
            summary = _export(context, _path(path, context), self.use_selection)
        except (OSError, ValueError, RuntimeError, AttributeError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        self.report({'INFO'}, _t(context, 'Maya objects exported', '已导出 Maya 对象') + f"  {summary['objects']}")
        return {'FINISHED'}


class AXISMELD_OT_import_maya(bpy.types.Operator):
    bl_idname = 'axismeld.import_maya'
    bl_label = 'Import Maya Scene'
    bl_description = 'Import only trusted Maya scenes. External references may be loaded'
    bl_options = {'UNDO'}

    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options={'SKIP_SAVE'})
    filter_glob: StringProperty(default='*.ma;*.mb', options={'HIDDEN'})
    trusted: BoolProperty(name='I trust this scene', options={'SKIP_SAVE'}, default=False)

    poll = classmethod(_poll)

    def invoke(self, context, event):
        self.trusted = False
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        self.layout.label(text=_t(context, 'External files may load', '场景可能引用外部文件'), icon='ERROR')
        self.layout.prop(self, 'trusted', text=_t(context, 'I trust this scene', '我信任此场景'))

    def execute(self, context):
        if not self.trusted:
            self.report({'WARNING'}, _t(context, 'Only import trusted Maya scenes', '仅导入可信的 Maya 场景，请先确认来源'))
            return {'CANCELLED'}
        try:
            source = _path(self.filepath, context)
            with tempfile.TemporaryDirectory(prefix='axm-', ignore_cleanup_errors=True) as temp:
                work = Path(temp)
                fbx = work / 'converted.fbx'
                summary = exchange.convert(source, fbx, work)
                _import_fbx(context, fbx)
                if summary.get('unresolved_images'):
                    self.report({'WARNING'}, _t(context, 'Check unresolved relative texture links',
                                                '请检查未解析的相对贴图路径'))
        except (OSError, ValueError, RuntimeError, AttributeError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


def _import_menu(self, context):
    self.layout.operator('axismeld.import_maya', text=_t(context, 'Maya Scene (.ma, .mb)', 'Maya 场景 (.ma, .mb)'),
                         translate=False)


def _export_menu(self, context):
    for kind, label in (('MA', 'Maya ASCII (.ma)'), ('MB', 'Maya Binary (.mb)')):
        self.layout.operator('axismeld.export_maya', text=label, translate=False).format = kind


def register_props():
    operator = bpy.app.translations.contexts.operator_default
    bpy.app.translations.register(__name__, {'zh_HANS': {
        (operator, 'Export Maya Scene'): '导出 Maya 场景',
        (operator, 'Import Maya Scene'): '导入 Maya 场景',
        ('*', AXISMELD_OT_export_maya.bl_description): '通过本机 Maya 导出，不覆盖已有文件',
        ('*', AXISMELD_OT_import_maya.bl_description): '只导入可信的 Maya 场景，可能加载外部引用',
    }})
    bpy.types.TOPBAR_MT_file_import.append(_import_menu)
    bpy.types.TOPBAR_MT_file_export.append(_export_menu)


def unregister_props():
    bpy.types.TOPBAR_MT_file_import.remove(_import_menu)
    bpy.types.TOPBAR_MT_file_export.remove(_export_menu)
    bpy.app.translations.unregister(__name__)


classes = (AXISMELD_OT_import_maya, AXISMELD_OT_export_maya)
