# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirm the selected object membership before creating native Blender assets."""

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import asset_collection, asset_root
from .custom_axis import text


def _backend(transform):
    return asset_root if transform else asset_collection


def _default_name(transform):
    taken = {collection.name for collection in bpy.data.collections}
    if transform:
        taken.update(obj.name for obj in bpy.data.objects)
    number = 1
    while f'asset{number}' in taken:
        number += 1
    return f'asset{number}'


def _pages(count, size):
    return max(1, (count + size - 1) // size)


def _message(context, exc):
    if len(exc.args) == 2:
        return text(context, exc.args[1], exc.args[0])
    return text(context, 'Unable to create this asset', '无法创建此资产')


class OBJECT_OT_axismeld_create_asset(bpy.types.Operator):
    bl_idname = 'object.axismeld_create_asset'
    bl_label = 'Create Asset'
    bl_options = {'INTERNAL', 'UNDO'}

    transform: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    advanced: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    asset_name: StringProperty(maxlen=256, options={'SKIP_SAVE', 'TEXTEDIT_UPDATE'})
    author: StringProperty(options={'SKIP_SAVE'})
    description: StringProperty(options={'SKIP_SAVE'})
    centered: BoolProperty(default=True, options={'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (context.mode == 'OBJECT' and getattr(context.area, 'type', None) == 'VIEW_3D' and
                getattr(context.region, 'type', None) == 'WINDOW' and
                not context.window_manager.is_interface_locked)

    def invoke(self, context, _event):
        self._backend = backend = _backend(self.transform)
        self._root = self.transform
        self._options = self.advanced
        try:
            self._start = backend.capture(context)
        except ValueError as exc:
            self.report({'WARNING'}, _message(context, exc))
            return {'CANCELLED'}

        self.asset_name = _default_name(self.transform)
        self._members = sorted(self._start.names, key=str.casefold)
        scale = max(context.preferences.system.ui_scale, .5)
        self._rows = max(1, min(8, (int(context.window.height / scale) - (461 if self.advanced else 350)) // 25))
        self.page = 1
        title = (text(context, 'Create Asset with Transform', '创建带变换的资产') if self.transform else
                 text(context, 'Create Asset', '创建资产'))
        if self.advanced:
            title += text(context, ' Options', '选项')
        return context.window_manager.invoke_props_dialog(
            self, title=title, width=max(270, min(480, int(context.window.width / scale) - 48)),
            confirm_text=text(context, 'Create', '创建'))

    def check(self, _context):
        self.page = min(self.page, _pages(len(self._members), self._rows))
        return True

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        layout.prop(self, 'asset_name', text=text(context, 'Name', '名称'), translate=False)
        if self._root:
            layout.label(text=text(context, 'Parent selected roots to a new asset Empty',
                                   '新建空物体资产，作为所选层级的父级'), icon='EMPTY_AXIS', translate=False)
            layout.label(text=text(context, 'Use the matching collection asset to reuse the whole model',
                                   '复用整个模型时请使用同名集合资产'), icon='OUTLINER_COLLECTION', translate=False)
        else:
            layout.label(text=text(context, 'Store in a separate collection without changing the scene hierarchy',
                                   '另建集合资产，保持场景层级不变'), icon='OUTLINER_COLLECTION', translate=False)
        layout.label(text=text(context, 'Members share the original objects in this file',
                               '成员与当前文件中的原物体共享数据'), icon='INFO', translate=False)
        if self._options:
            box = layout.box()
            box.prop(self, 'author', text=text(context, 'Author', '作者'), translate=False)
            box.prop(self, 'description', text=text(context, 'Description', '描述'), translate=False)
            pivot = (text(context, 'Center on Top-Level Objects', '使用顶层物体的平均原点') if self._root else
                     text(context, 'Center on Selected Objects', '使用所选物体的平均原点'))
            box.prop(self, 'centered', text=pivot, translate=False)
            if not self.centered:
                box.label(text=text(context, 'Use the world origin', '使用世界原点'), icon='WORLD', translate=False)
        box = layout.box()
        count = len(self._members)
        row = box.row(align=True)
        row.label(text=text(context, f'Selected Members  {count}', f'所选成员  {count}'), translate=False)
        pages = _pages(count, self._rows)
        if pages > 1:
            row.prop(self, 'page', text='')
            row.label(text=f'/ {pages}', translate=False)
        start = (self.page - 1) * self._rows
        col = box.column(align=True)
        for name in self._members[start:start + self._rows]:
            col.label(text=name, icon='OBJECT_DATA', translate=False)

    def execute(self, context):
        if (not hasattr(self, '_start') or self._root != self.transform or self._options != self.advanced or
                not self.poll(context)):
            return {'CANCELLED'}
        try:
            name = self._backend.create(
                context, self._start, self.asset_name, self.description if self._options else '',
                self.author if self._options else '', self.centered if self._options else True)
        except self._backend.RollbackError as exc:
            self.report({'ERROR'}, _message(context, exc))
            return {'FINISHED'}  # Retain the undo step if any changes remain.
        except ValueError as exc:
            self.report({'WARNING'}, _message(context, exc))
            return {'CANCELLED'}
        self.report({'INFO'}, text(context, 'Created asset  ', '已创建资产  ') + name)
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_create_asset,)
COMMAND_POLLS = {
    'object.create_asset': asset_collection.allowed,
    'object.create_asset.options': asset_collection.allowed,
    'object.create_asset_with_transform': asset_root.allowed,
    'object.create_asset_with_transform.options': asset_root.allowed,
}
