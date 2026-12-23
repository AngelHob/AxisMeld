# SPDX-License-Identifier: GPL-2.0-or-later
"""Manual level selection in the current scene; no camera or visibility changes."""

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from . import lod_members as groups
from .model_lods import _text, _triangles
from .set_management import writable
from .translations import iface


def _ready(context):
    return (context.mode == 'OBJECT' and getattr(context.space_data, 'type', '') == 'VIEW_3D'
            and not context.space_data.local_view and writable(context.scene))


def _levels(context):
    objects = tuple(context.selected_objects)
    if not 2 <= len(objects) <= 10 or context.active_object not in objects:
        return ()
    for obj in objects:
        if (obj.type != 'MESH' or not writable(obj) or not writable(obj.data)
                or obj.parent or obj.constraints or obj.modifiers or obj.animation_data
                or obj.data.shape_keys or obj.data.animation_data or obj.rigid_body
                or obj.rigid_body_constraint or obj.instance_type != 'NONE'
                or not obj.data.polygons or getattr(obj, groups.MEMBER)
                or obj.matrix_world != context.active_object.matrix_world):
            return ()
    if len({_triangles(obj.data) for obj in objects}) != len(objects):
        return ()
    return tuple(sorted(objects, key=lambda obj: -_triangles(obj.data)))


def can_create(context):
    return _ready(context) and bool(_levels(context))


def has_groups(context):
    # Editing and dissolving the group do not require the original creation selection.
    return _ready(context) and getattr(context.scene, groups.DIRECTORY, '').startswith(groups.PREFIX)


def _identity(objects):
    return tuple((o.session_uid, o.data.session_uid, o.name, _triangles(o.data)) for o in objects)


def _select(context, obj):
    layer = context.view_layer
    if (obj not in context.selectable_objects or
            not obj.visible_get(view_layer=layer, viewport=context.space_data)):
        raise ValueError(_text(context, 'Enable the level and its collection in the Outliner first.',
                               '请先在大纲视图中启用该层级和所在集合的视口显示及选择。'))
    old, active = tuple(context.selected_objects), layer.objects.active
    if old == (obj,) and active == obj:
        return {'CANCELLED'}
    try:
        obj.select_set(True, view_layer=layer)
        layer.objects.active = obj
        for item in old:
            if item != obj:
                item.select_set(False, view_layer=layer)
        if layer.objects.active != obj or tuple(context.selected_objects) != (obj,):
            raise RuntimeError('Could not select the requested LOD')
    except Exception:
        if obj not in old:
            obj.select_set(False, view_layer=layer)
        for item in old:
            item.select_set(True, view_layer=layer)
        layer.objects.active = active
        raise
    return {'FINISHED'}


class OBJECT_OT_axismeld_manual_lods(bpy.types.Operator):
    bl_idname = 'object.axismeld_manual_lods'
    bl_label = 'Manual LOD Levels'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('CREATE', 'Create', ''), ('SELECT', 'Select', ''),
                                ('DELETE', 'Dissolve', '')), options={'SKIP_SAVE', 'HIDDEN'})
    group_number: IntProperty(name='Group', min=1, max=4096, default=1, options={'SKIP_SAVE'})
    level: IntProperty(name='LOD', min=0, max=9, default=0, options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        setattr(bpy.types.Scene, groups.DIRECTORY, StringProperty(options={'HIDDEN'}))
        setattr(bpy.types.Object, groups.MEMBER, StringProperty(options={'HIDDEN'}))

    @classmethod
    def unregister(cls):
        delattr(bpy.types.Object, groups.MEMBER)
        delattr(bpy.types.Scene, groups.DIRECTORY)

    @classmethod
    def poll(cls, context):
        return _ready(context)

    def invoke(self, context, _event):
        from .menubar_runtime import source_token
        self._origin = source_token(context)
        self._raw = getattr(context.scene, groups.DIRECTORY)
        self._selection = (getattr(context.active_object, 'session_uid', None),
                           frozenset(o.session_uid for o in context.selected_objects))
        self._action = self.action
        if not self._origin:
            return {'CANCELLED'}
        try:
            self._records = groups.rows(context.scene)
        except ValueError as error:
            self.report({'WARNING'}, iface(str(error)))
            return {'CANCELLED'}
        if self.action == 'CREATE':
            members = _levels(context)
            if not members or any(o.users_scene != (context.scene,) for o in members):
                self.report({'WARNING'}, _text(context, 'Select 2–10 static local meshes with matching transforms and different triangle counts. Enable generated copies in the Outliner first.',
                                               '请选择变换一致、三角面数不同的 2 至 10 个本地静态网格。生成副本请先在大纲视图开启视口显示。'))
                return {'CANCELLED'}
            self._initial = _identity(members)
        else:
            if not self._records:
                self.report({'WARNING'}, _text(context, 'Create a manual LOD group first.', '请先创建手动 LOD 组。'))
                return {'CANCELLED'}
            token, index = groups.tag(context.active_object)
            for i, (key, labels) in enumerate(self._records):
                if key == token:
                    self.group_number = i + 1
                    if 0 <= index < len(labels):
                        self.level = index
                    break
            self._shown = {}
        return context.window_manager.invoke_props_dialog(self, width=430)

    def draw(self, context):
        layout = self.layout
        if self.action == 'CREATE':
            layout.label(text=_text(context, 'Group selected levels without automatic switching',
                                    '创建手动层级组，不随相机自动切换'), translate=False)
            values = self._initial
        else:
            if len(self._records) > 1:
                layout.prop(self, 'group_number', text=_text(context, 'Group', '组') + f' (1–{len(self._records)})',
                            translate=False)
            if self.group_number > len(self._records):
                layout.label(text=_text(context, 'Invalid group number', '组编号超出范围'), icon='ERROR', translate=False)
                return
            row = self._records[self.group_number - 1]
            if row[0] not in self._shown:
                members = groups.members(context.scene, row)
                self._shown[row[0]] = _identity(members) if members else ()
            values = self._shown[row[0]]
            if self.action == 'DELETE':
                layout.label(text=_text(context, 'Dissolve only this manual group. Keep all objects.',
                                        '仅解散此手动组，保留全部物体与集合。'), icon='INFO', translate=False)
            else:
                layout.prop(self, 'level', text=f'LOD (0–{len(row[1]) - 1})')
                layout.label(text=_text(context, 'Select only. Visibility stays unchanged.',
                                        '仅选择指定层级，不改显隐。'), translate=False)
            if not values:
                layout.label(text=_text(context, 'Missing or ambiguous members. Original labels:',
                                        '成员缺失或身份冲突。以下为创建时的名称。'), icon='ERROR', translate=False)
                for i, name in enumerate(row[1]):
                    layout.label(text=f'LOD {i}   {name}', translate=False)
                return
        for i, (_, _, name, triangles) in enumerate(values):
            layout.label(text=f'LOD {i}   {name}   ({triangles:,} △)', translate=False)

    def execute(self, context):
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            if (not _ready(context) or self.action != self._action or
                    self._raw != getattr(context.scene, groups.DIRECTORY) or
                    self._selection != (getattr(context.active_object, 'session_uid', None),
                                        frozenset(o.session_uid for o in context.selected_objects))):
                return {'CANCELLED'}
            try:
                if self.action == 'CREATE':
                    objects = _levels(context)
                    if _identity(objects) != self._initial or any(o.users_scene != (context.scene,) for o in objects):
                        return {'CANCELLED'}
                    groups.create(context.scene, objects)
                else:
                    if self.group_number > len(self._records):
                        return {'CANCELLED'}
                    row = self._records[self.group_number - 1]
                    objects = groups.members(context.scene, row) or ()
                    if self._shown.get(row[0]) != _identity(objects):
                        return {'CANCELLED'}
                    if self.action == 'DELETE':
                        groups.dissolve(bpy.data, context.scene, row[0])
                    elif self.level < len(objects):
                        return _select(context, objects[self.level])
                    else:
                        raise ValueError(_text(context, 'Invalid or unavailable LOD level.', '层级超出范围或成员不可用。'))
            except (RuntimeError, ValueError, TypeError, ReferenceError) as error:
                self.report({'WARNING'}, iface(str(error)))
                return {'FINISHED'} if getattr(error, 'rollback_incomplete', False) else {'CANCELLED'}
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_manual_lods,)
