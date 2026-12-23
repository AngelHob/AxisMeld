# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Name a Blender collection or add a new disjoint set to a local object partition."""
import bpy
from bpy.props import EnumProperty, StringProperty

from . import menubar_runtime, object_partitions, quick_sets, set_management as sets
from .custom_axis import text


def allowed(context):
    return (context.mode == 'OBJECT' and getattr(context.area, 'type', '') == 'VIEW_3D' and
            getattr(context.region, 'type', '') == 'WINDOW' and not context.window_manager.is_interface_locked
            and sets.writable(context.scene) and bpy.ops.collection.create.poll())


def _selected(context):
    active = context.view_layer.objects.active
    return (context.workspace.session_uid, active.session_uid if active else 0,
            tuple(sorted((ob.session_uid, ob.name) for ob in context.selected_objects)))


def _choices(operator, context):
    return getattr(operator, '_choices', ())


class OBJECT_OT_axismeld_create_set_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_create_set_options'
    bl_label = 'Set Options'
    bl_options = {'INTERNAL', 'UNDO'}

    name: StringProperty(default='set1', maxlen=80, options={'SKIP_SAVE'})
    destination: EnumProperty(items=_choices, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def invoke(self, context, event):
        from bl_ui import space_axismeld_partitions as ui

        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        self._selection = _selected(context)
        self._stamp = ui._stamp(context.scene)
        self._choices = [('COLLECTION', text(context, 'Blender Collection', 'Blender 集合'), '', 0)]
        self._problem = ''
        try:
            for token, label, _ in object_partitions.rows(context.scene):
                prefix = text(context, 'Partition · ', '互斥分区 · ')
                self._choices.append(('P_' + token, prefix + label, '', len(self._choices)))
        except sets.SetError:
            self._problem = text(context, 'Cannot read the partitions', '无法读取互斥分区')
        self.destination = 'COLLECTION'
        self.name = next(f'set{i}' for i in range(1, len(bpy.data.collections) + 2)
                         if bpy.data.collections.get(f'set{i}') is None)
        return context.window_manager.invoke_props_dialog(
            self, width=430, title=text(context, 'Create Set', '创建集'), translate=False,
            confirm_text=text(context, 'Create', '创建'))

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        row = layout.row()
        row.activate_init = True
        row.prop(self, 'name', text=text(context, 'Name', '名称'), translate=False)
        layout.prop(self, 'destination', text=text(context, 'Destination', '存入'), translate=False)
        count = len(self._selection[2])
        layout.label(text=text(context, f'{count} selected objects', f'已选 {count} 个对象'), translate=False)
        if self.destination == 'COLLECTION':
            layout.label(text=text(context, 'Standalone collection in Outliner → Blender File.',
                                   '独立集合可在大纲视图的“Blender 文件”中找到。'), icon='INFO', translate=False)
            if self._problem:
                layout.label(text=self._problem, icon='ERROR', translate=False)
            elif len(self._choices) == 1:
                layout.label(text=text(context, 'No local object partition yet.', '当前场景还没有本地对象互斥分区。'),
                             translate=False)
        else:
            layout.label(text=text(context, 'Create a quick set only if all members are exclusive.',
                                   '仅在所有成员与分区内已有集互斥时创建快速选择集。'), icon='INFO', translate=False)
            if not count:
                layout.label(text=text(context, 'Select objects first.', '请先选择对象。'), icon='ERROR', translate=False)

    def execute(self, context):
        from bl_ui import space_axismeld_partitions as ui, space_axismeld_sets
        from bl_ui.space_axismeld_menubar import _QUICK_ERRORS

        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not owner:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(owner):
                ctx = bpy.context
                if (not allowed(ctx) or _selected(ctx) != self._selection or
                        self.destination not in {item[0] for item in self._choices}):
                    raise sets.SetError('MISSING')
                name = sets.validate_name(self.name)
                if self.destination == 'COLLECTION':
                    if len(name.encode('utf-8')) > 255:
                        raise sets.SetError('NAME')
                    if bpy.data.collections.get(name) is not None:
                        raise sets.SetError('DUPLICATE')
                    return bpy.ops.collection.create('EXEC_DEFAULT', False, name=name)
                if ui._stamp(ctx.scene) != self._stamp:
                    raise sets.SetError('MISSING')
                members = quick_sets.selected(ctx)
                if len(members) != len(self._selection[2]):
                    raise sets.SetError('UNAVAILABLE')
                token = quick_sets.edit(bpy.data, ctx.scene, 'CREATE', name=name, members=members,
                                        partition=self.destination[2:])
                try:
                    space_axismeld_sets.changed(ctx, 'CREATE', '', token)
                except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
                    self.report({'WARNING'}, text(ctx, 'Set saved. Refresh the member list.',
                                                  '选择集已保存，请刷新成员列表。'))
        except sets.SetError as error:
            self.report({'WARNING'}, text(context, *_QUICK_ERRORS.get(str(error), _QUICK_ERRORS['DATA'])))
            return {'CANCELLED'}
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {'object.create_collection.options': allowed}
classes = (OBJECT_OT_axismeld_create_set_options,)
