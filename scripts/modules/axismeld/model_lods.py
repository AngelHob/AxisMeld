# SPDX-License-Identifier: GPL-2.0-or-later
"""Build static reduced meshes without changing the selected source or attaching drivers."""
from math import isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty

from .set_management import writable


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _triangles(mesh):
    return len(mesh.loops) - 2 * len(mesh.polygons)


def _source(context):
    obj = context.active_object
    view = context.space_data
    if (context.mode != 'OBJECT' or not view or view.type != 'VIEW_3D' or view.local_view or
            not obj or obj.type != 'MESH' or obj != context.view_layer.objects.active or
            tuple(context.selected_objects) != (obj,) or obj.hide_select or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            obj.parent or obj.constraints or obj.modifiers or obj.vertex_groups or obj.animation_data or
            obj.rigid_body or obj.rigid_body_constraint or obj.instance_type != 'NONE' or
            not writable(context.scene) or not writable(obj) or not writable(obj.data)):
        return None
    mesh = obj.data
    if (mesh.users != 1 or mesh.shape_keys or mesh.animation_data or len(mesh.polygons) < 4 or
            _triangles(mesh) > 300_000 or len(mesh.vertices) > 400_000 or len(mesh.edges) > 800_000 or
            getattr(obj, 'axismeld_component_sets', '') or getattr(obj, 'axismeld_face_bookmarks', '') or
            getattr(mesh, 'axismeld_merge_proof', '') or any(slot.link != 'DATA' for slot in obj.material_slots) or
            any(attr.name.startswith('.axm_') for attr in mesh.attributes) or
            any(key.startswith(('axismeld_', '_axismeld_')) for key in mesh.keys())):
        return None
    determinant = obj.matrix_world.to_3x3().determinant()
    if determinant and isfinite(determinant) and all(isfinite(x) for row in obj.matrix_world for x in row):
        return obj


def _identity(obj):
    return (obj.session_uid, obj.data.session_uid, obj.as_pointer(), obj.data.as_pointer(),
            obj.name, obj.matrix_world.copy(), len(obj.data.vertices), len(obj.data.edges),
            len(obj.data.polygons), len(obj.data.loops))


def _generate(operator, context, source, targets):
    layer = context.view_layer
    stage = working = group = None
    meshes, objects, counts = [], [], []
    previous = _triangles(source.data)
    try:
        group = bpy.data.collections.new(source.name + ' LOD')
        group.hide_render = True
        group.hide_viewport = True
        working = source.data.copy()
        stage = bpy.data.objects.new('LOD Evaluation', working)
        stage.hide_render = True
        context.scene.collection.objects.link(stage)
        modifier = stage.modifiers.new('LOD', 'DECIMATE')
        modifier.decimate_type = 'COLLAPSE'
        modifier.use_collapse_triangulate = True
        for level, percent in enumerate(targets, 1):
            modifier.ratio = percent / 100.0
            layer.update()
            graph = context.evaluated_depsgraph_get()
            mesh = bpy.data.meshes.new_from_object(
                stage.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
            if not mesh:
                raise RuntimeError(_text(context, 'No reduced mesh was produced', '未生成减面网格'))
            meshes.append(mesh)
            actual = _triangles(mesh)
            if not 0 < actual < previous:
                raise ValueError(_text(context, 'No distinct lower level. Use fewer levels or a different ratio.',
                                       '未得到更低的独立层级，请减少层数或调整保留率。'))
            if tuple(mesh.materials) != tuple(source.data.materials):
                raise ValueError(_text(context, 'Material slots changed during reduction', '减面后材质槽发生变化'))
            previous = actual
            counts.append(actual)
            mesh.name = f'{source.name}_LOD{level}'
            result = bpy.data.objects.new(mesh.name, mesh)
            objects.append(result)
            group.objects.link(result)
            result.matrix_world = source.matrix_world.copy()

        bpy.data.objects.remove(stage, do_unlink=True)
        stage = None
        bpy.data.meshes.remove(working)
        working = None
        # Publish just the complete batch. Do not change the active layer collection or selection.
        context.scene.collection.children.link(group)
    except Exception as error:
        try:
            if stage is not None:
                bpy.data.objects.remove(stage, do_unlink=True)
            for obj in objects:
                bpy.data.objects.remove(obj, do_unlink=True)
            if group is not None:
                bpy.data.collections.remove(group, do_unlink=True)
            if working is not None:
                meshes.append(working)
            for mesh in meshes:
                if not mesh.users:
                    bpy.data.meshes.remove(mesh)
        except Exception as cleanup:
            operator.report({'WARNING'}, _text(context, 'LOD cleanup incomplete. Undo required.',
                                               'LOD 清理未完成，请撤销。') + ' ' + str(cleanup))
            return {'FINISHED'}
        operator.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    message = _text(context, 'For manual LOD grouping, enable copies in Outliner → {name} (render off). Triangles: {counts}',
                    '手动分组前请在大纲视图 → {name} 启用副本视口显示，渲染已关闭。三角面数 {counts}')
    operator.report({'INFO'}, message.format(name=group.name, counts=' / '.join(map(str, counts))))
    return {'FINISHED'}


class OBJECT_OT_axismeld_m3_generate_lods(bpy.types.Operator):
    bl_idname = 'object.axismeld_m3_generate_lods'
    bl_label = 'Generate Static LOD Copies'
    bl_description = 'Create independent reduced meshes in a hidden collection without automatic switching'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})
    levels: IntProperty(name='Levels', default=1, min=1, max=3, options={'SKIP_SAVE'})
    first: FloatProperty(name='LOD 1', subtype='PERCENTAGE', min=1, max=99, default=50, options={'SKIP_SAVE'})
    second: FloatProperty(name='LOD 2', subtype='PERCENTAGE', min=1, max=99, default=25, options={'SKIP_SAVE'})
    third: FloatProperty(name='LOD 3', subtype='PERCENTAGE', min=1, max=99, default=12.5, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _source(context) is not None

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime
        self._source_token = menubar_runtime.source_token(context)
        self._target = _identity(context.active_object)
        return context.window_manager.invoke_props_dialog(self, width=400)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._target[4], icon='MESH_DATA', translate=False)
        layout.prop(self, 'levels', text=_text(context, 'Levels', '层数'), translate=False)
        layout.label(text=_text(context, 'Target percentage of original triangles to keep',
                                '目标保留率（各级均相对原件三角面数）'), translate=False)
        for prop in ('first', 'second', 'third')[:self.levels]:
            layout.prop(self, prop)
        layout.label(text=_text(context, 'Hidden collection, render off. No automatic switching.',
                                '新集合默认隐藏、不渲染，不随相机距离自动切换。'), icon='INFO', translate=False)

    def execute(self, context):
        source = _source(context)
        if not source:
            return {'CANCELLED'}
        if self.show_options:
            from . import menubar_runtime
            if (getattr(self, '_target', None) != _identity(source) or not self._source_token or
                    self._source_token != menubar_runtime.source_token(context)):
                self.report({'WARNING'}, _text(context, 'Source changed. Reopen LOD options.',
                                               '来源已变化，请重新打开 LOD 选项。'))
                return {'CANCELLED'}
            targets = (self.first, self.second, self.third)[:self.levels]
            if not all(0 < value < prior for prior, value in zip((100,) + targets, targets)):
                self.report({'WARNING'}, _text(context, 'Keep percentages must decrease at every level',
                                               '请逐级降低保留率'))
                return {'CANCELLED'}
        else:
            targets = (50.0,)
        return _generate(self, context, source, targets)


classes = (OBJECT_OT_axismeld_m3_generate_lods,)
