# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Edit the exclusivity of existing object sets, never scene collections."""
from hashlib import sha256

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import Operator, PropertyGroup, UIList

from axismeld import menubar_runtime, object_partitions as parts, quick_sets, set_management, set_origins


ERRORS = {
    'PARTITION_LOCAL': ('Choose local object sets only', '仅可使用本地对象快速选择集'),
    'PARTITION_PICK': ('Check sets for this operation', '请勾选适用于此操作的选择集'),
    'PARTITION_BOUND': ('Remove the set from its partition first', '请先从互斥分区移出该集或解散分区'),
    'PARTITION_OVERLAP': ('Sets share an object. Check hidden members too', '选择集有共同对象，请同时检查隐藏成员'),
    'PARTITION_SIZE': ('Keep at least two sets or dissolve the partition', '请保留至少两个选择集，或解散分区'),
}


def _stamp(scene):
    digest = sha256()
    for field in (quick_sets.SETS, parts.FIELD, set_origins.OBJECT_LINKS):
        digest.update(getattr(scene, field).encode('utf-8'))
        digest.update(b'\0')
    return digest.hexdigest()


class AXISMELD_PG_partition_row(PropertyGroup):
    token: StringProperty()
    owner: StringProperty()
    checked: BoolProperty()


class AXISMELD_UL_partition_rows(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        if active_propname == 'partition_index':
            layout.label(text=item.name, translate=False)
            return
        row = layout.row(align=True)
        if data.action == 'REMOVE':
            row.enabled = (0 <= data.partition_index < len(data.partitions) and
                           item.owner == data.partitions[data.partition_index].token)
        else:
            row.enabled = not item.owner
        row.prop(item, 'checked', text=item.name, translate=False)
        if item.owner:
            owner = next((p.name for p in data.partitions if p.token == item.owner), '')
            layout.label(text=owner, icon='LINKED', translate=False)


def _reset(self, context):
    for row in self.groups:
        row.checked = False


class OBJECT_OT_axismeld_object_partition(Operator):
    bl_idname = 'object.axismeld_object_partition'
    bl_label = 'Object Set Partitions'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    name: StringProperty(options={'SKIP_SAVE'})
    action: EnumProperty(items=[(key, key, '') for key in ('CREATE', 'ADD', 'REMOVE', 'DISSOLVE')],
                         options={'SKIP_SAVE'}, update=_reset)
    partitions: CollectionProperty(type=AXISMELD_PG_partition_row, options={'SKIP_SAVE'})
    groups: CollectionProperty(type=AXISMELD_PG_partition_row, options={'SKIP_SAVE'})
    partition_index: IntProperty(options={'SKIP_SAVE'}, update=_reset)
    group_index: IntProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if context.mode != 'OBJECT' or not set_management.writable(context.scene):
            return False
        try:
            if parts.rows(context.scene):
                return True
            linked = set_origins.object_links(context.scene)
            return sum(token not in linked for token, _, _ in quick_sets.rows(context.scene)) >= 2
        except (AttributeError, ReferenceError, ValueError, TypeError):
            return False

    def _error(self, context, error):
        from .space_axismeld_layout import _t
        from .space_axismeld_menubar import _QUICK_ERRORS
        self.report({'WARNING'}, _t(context, *_QUICK_ERRORS.get(str(error), _QUICK_ERRORS['DATA'])))
        return {'CANCELLED'}

    def invoke(self, context, event):
        from .space_axismeld_layout import _t
        if not self.source:
            self.source = menubar_runtime.source_token(context)
        source = menubar_runtime._from_token(context, self.source, True)
        if not source:
            return self._error(context, 'MISSING')
        scene = source.scene
        try:
            self.stamp = _stamp(scene)
            owners = {}
            for key, name, tokens in parts.rows(scene):
                row = self.partitions.add()
                row.token, row.name = key, name
                owners.update(dict.fromkeys(tokens, key))
            linked = set_origins.object_links(scene)
            for token, name, _ in quick_sets.rows(scene):
                if token in linked and token not in owners:
                    continue
                row = self.groups.add()
                row.token, row.name, row.owner = token, name, owners.get(token, '')
            if len(self.groups) < 2 and not self.partitions:
                return self._error(context, 'PARTITION_SIZE')
            names = {p.name for p in self.partitions}
            self.name = next(f'partition{i}' for i in range(1, len(names) + 2) if f'partition{i}' not in names)
            if self.partitions and sum(not row.owner for row in self.groups) < 2:
                self.action = 'ADD' if any(not row.owner for row in self.groups) else 'REMOVE'
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError) as exc:
            return self._error(context, exc)
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, 'Object Set Partitions', '对象选择集互斥分区'), translate=False, width=430)

    def draw(self, context):
        from .space_axismeld_layout import _t
        layout = self.layout
        if self.partitions:
            row = layout.row(align=True)
            for key, en, zh in (('CREATE', 'Create', '创建'), ('ADD', 'Add Sets', '加入选择集'),
                                ('REMOVE', 'Remove Sets', '移出选择集'), ('DISSOLVE', 'Dissolve', '解散分区')):
                row.prop_enum(self, 'action', key, text=_t(context, en, zh), translate=False)
        if self.action == 'CREATE':
            layout.prop(self, 'name', text=_t(context, 'Name', '名称'), translate=False)
        else:
            layout.template_list('AXISMELD_UL_partition_rows', 'parts', self, 'partitions',
                                 self, 'partition_index', rows=3)
        if self.action == 'DISSOLVE':
            layout.label(text=_t(context, 'Keep all sets and members', '保留全部选择集和成员'), translate=False)
        else:
            layout.label(text=_t(context, 'Local sets must not share objects, even hidden ones',
                                  '同一分区的本地选择集不能共享对象，包括隐藏对象'), translate=False)
            layout.template_list('AXISMELD_UL_partition_rows', 'sets', self, 'groups',
                                 self, 'group_index', rows=6)

    def execute(self, context):
        source = menubar_runtime._from_token(context, self.source, True)
        if not source:
            return self._error(context, 'MISSING')
        try:
            with menubar_runtime._override(source):
                if not self.poll(bpy.context) or self.stamp != _stamp(source.scene):
                    raise set_management.SetError('MISSING')
                key = ''
                if self.action != 'CREATE':
                    if not 0 <= self.partition_index < len(self.partitions):
                        raise set_management.SetError('MISSING')
                    key = self.partitions[self.partition_index].token
                parts.edit(source.scene, self.action, key=key, name=self.name,
                           tokens=[row.token for row in self.groups if row.checked])
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError) as exc:
            return self._error(context, exc)
        return {'FINISHED'}


classes = (AXISMELD_PG_partition_row, AXISMELD_UL_partition_rows, OBJECT_OT_axismeld_object_partition)
