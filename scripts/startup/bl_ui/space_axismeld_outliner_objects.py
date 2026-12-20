# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-object Outliner flags. Never substitute the View Layer selection for the tree."""

from hashlib import sha256

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatVectorProperty, StringProperty
from bpy.types import Menu, Operator

def _t(context, en, zh):
    from .space_axismeld_layout import _t as translate
    return translate(context, en, zh)


_HIDE = 'axismeld_hide_in_outliner'
_USE = 'axismeld_use_outliner_color'
_RGB = 'axismeld_outliner_color'
_ACTIONS = (
    ('HIDE', 'Hide in Outliner Only', '仅在大纲隐藏'),
    ('SHOW', 'Unhide in Outliner', '在大纲取消隐藏'),
    ('COLOR', 'Name Color...', '名称颜色…'),
)
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)


def _supported(context):
    from .space_outliner import _maya_outliner
    return bool(context.area and context.area.type == 'OUTLINER' and _maya_outliner(context))


def _targets(context):
    if not _supported(context) or context.window_manager.is_interface_locked:
        return (), ''
    objects = {obj.session_uid: obj for obj in getattr(context, 'selected_ids', ()) or ()
               if isinstance(obj, bpy.types.Object)}
    if not objects:
        return (), ''
    source = (context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
              context.area.as_pointer(), context.space_data.as_pointer(), context.scene.session_uid,
              context.view_layer.as_pointer(), context.space_data.use_sync_select)
    digest = sha256(repr(source).encode())
    for uid in sorted(objects):
        obj = objects[uid]
        digest.update(repr((uid, getattr(obj, _HIDE), getattr(obj, _USE), tuple(getattr(obj, _RGB)))).encode())
    return tuple(objects.values()), digest.hexdigest()


def _allowed(objects, action):
    fields = (_USE, _RGB) if action == 'COLOR' else (_HIDE,)
    return bool(objects) and all(obj.axismeld_outliner_editable and
                                 not any(obj.is_property_readonly(field) for field in fields)
                                 for obj in objects)


class OUTLINER_OT_axismeld_object_flags(Operator):
    bl_idname = 'outliner.axismeld_object_flags'
    bl_label = 'Object Display in Outliner'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((key, label, '') for key, label, _ in _ACTIONS),
                         options={'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    use_color: BoolProperty(default=True, options={'SKIP_SAVE'})
    color: FloatVectorProperty(size=3, min=0.0, max=1.0, subtype='COLOR_GAMMA', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _supported(context)

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Change only the selected object rows across Outliners, not viewport or render visibility',
                  '仅更改所选对象在各大纲中的显示，视区和渲染可见性保持不变')

    def _objects(self, context):
        objects, source = _targets(context)
        return objects if self.source and self.source == source and _allowed(objects, self.action) else ()

    def invoke(self, context, event):
        if self.action != 'COLOR':
            return self.execute(context)
        objects = self._objects(context)
        if not objects:
            return {'CANCELLED'}
        active = getattr(context, 'id', None)
        seed = active if active in objects else objects[0]
        self.color = getattr(seed, _RGB)
        self._count = len(objects)
        return context.window_manager.invoke_props_dialog(
            self, width=300, title=_t(context, 'Outliner Name Color', '大纲名称颜色'))

    def draw(self, context):
        layout = self.layout
        layout.label(text=_t(context, 'Selected objects', '所选对象') + ' · ' + str(self._count),
                     translate=False)
        layout.prop(self, 'use_color', text=_t(context, 'Use Name Color', '使用名称颜色'), translate=False)
        if self.use_color:
            layout.template_color_picker(self, 'color', value_slider=True)
            layout.prop(self, 'color', text='')
        else:
            layout.label(text=_t(context, 'Keep individual colors', '保留各对象原色值'), translate=False)

    def execute(self, context):
        if self.action == 'COLOR' and not hasattr(self, '_count'):
            return {'CANCELLED'}
        objects = self._objects(context)
        if not objects:
            return {'CANCELLED'}
        if self.action == 'COLOR':
            values = ((_RGB, tuple(self.color)), (_USE, True)) if self.use_color else ((_USE, False),)
        else:
            values = ((_HIDE, self.action == 'HIDE'),)
        undo = []
        try:
            for obj in objects:
                for prop, value in values:
                    old = tuple(getattr(obj, prop)) if prop == _RGB else getattr(obj, prop)
                    if old == value:
                        continue
                    undo.append((obj, prop, old))
                    setattr(obj, prop, value)
        except _ERRORS:
            failed = False
            for obj, prop, old in reversed(undo):
                try:
                    setattr(obj, prop, old)
                except _ERRORS:
                    failed = True
            if failed:
                self.report({'WARNING'}, _t(context, 'Use Undo to restore Outliner display',
                                            '请撤销以恢复大纲显示'))
                return {'FINISHED'}
            return {'CANCELLED'}
        return {'FINISHED'} if undo else {'CANCELLED'}


class OUTLINER_MT_axismeld_object_flags(Menu):
    bl_label = 'Object Display in Outliner'

    @classmethod
    def poll(cls, context):
        return _supported(context)

    def draw(self, context):
        objects, source = _targets(context)
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        for action, label, chinese in _ACTIONS:
            row = layout.row()
            row.enabled = _allowed(objects, action) and (
                action == 'COLOR' or any(getattr(obj, _HIDE) != (action == 'HIDE') for obj in objects))
            op = row.operator('outliner.axismeld_object_flags', text=_t(context, label, chinese),
                              translate=False)
            op.action = action
            op.source = source


def draw_context(layout, context):
    if _supported(context):
        layout.menu('OUTLINER_MT_axismeld_object_flags',
                    text=_t(context, 'Object Display in Outliner', '对象的大纲显示'), translate=False)


classes = (OUTLINER_OT_axismeld_object_flags, OUTLINER_MT_axismeld_object_flags)
