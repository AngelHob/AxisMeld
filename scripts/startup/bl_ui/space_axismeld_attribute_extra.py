# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object scalar fields and Attribute Editor access to the standard property dialogs."""

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty
from rna_prop_ui import rna_idprop_quote_path

from . import space_axismeld_attribute_pin as pins
from . import space_axismeld_channel_attributes as attributes
from .space_axismeld_layout import _t, is_maya_panel


_SIZE = attributes._PAGE_SIZE
_pages = {}
_ACTIONS = (
    ('ADD', 'Add Attribute...', '添加属性…', 'ADD'),
    ('EDIT', 'Edit Attribute...', '编辑属性…', 'GREASEPENCIL'),
    ('DELETE', 'Delete Attribute...', '删除属性…', 'TRASH'),
)


def clear():
    _pages.clear()


def _editable(context, obj, pinned):
    return (context.mode == 'OBJECT' and obj.mode == 'OBJECT' and
            obj.is_editable and not obj.library and not obj.override_library and not obj.is_evaluated and
            not context.window_manager.is_interface_locked and not context.screen.is_animation_playing and
            (pinned or (context.active_object == obj == context.view_layer.objects.active and
                        tuple(context.selected_objects) == (obj,))))


def _owner(context, obj, pinned):
    return pins._view(context), obj.session_uid, pinned


def _source(context, obj, keys, pinned):
    return repr((_owner(context, obj, pinned), context.area.as_pointer(), context.view_layer.as_pointer(),
                 context.mode, hash(tuple((key, type(obj[key])) for key in keys))))


def _current(context):
    from . import space_axismeld_attribute_focus as focus
    from . import space_axismeld_dock as dock

    if (not context.area or context.area.type != 'VIEW_3D' or not is_maya_panel(context) or
            dock._current(context.area) != dock._ATTRIBUTE):
        return None, False
    pin = focus.preview(context) or pins.current(context)
    if pin and pin.active:
        return (pins._resolve(context, pin) if pin.page == 'OBJECT' else None), True
    if dock._attribute_page(context, dock._attribute_pages(context)) != 'OBJECT':
        return None, False
    return context.active_object, False


def _menu_allowed(context, obj, pinned):
    return bool(obj and not pinned and _editable(context, obj, False) and
                context.scene.is_editable and bpy.ops.object.axismeld_m3_custom_property.poll())


class UI_OT_axismeld_attribute_extra(bpy.types.Operator):
    bl_idname = 'ui.axismeld_attribute_extra'
    bl_label = 'Extra Attributes'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: EnumProperty(items=[(key, en, '') for key, en, _, _ in _ACTIONS] + [('PAGE', 'Page', '')],
                         options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(min=0, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        if props.action == 'PAGE':
            return _t(context, 'Change page of custom attributes', '切换自定义属性页')
        return _t(context, 'Manage a custom attribute on the single selected object',
                  '管理当前单选物体的自定义属性')

    def execute(self, context):
        obj, pinned = _current(context)
        if not obj or not self.source:
            return {'CANCELLED'}
        keys = attributes._properties(obj)
        if self.source != _source(context, obj, keys, pinned):
            return {'CANCELLED'}
        if self.action == 'PAGE':
            if self.page * _SIZE >= len(keys):
                return {'CANCELLED'}
            owner = _owner(context, obj, pinned)
            if len(_pages) >= 64 and owner not in _pages:
                del _pages[next(iter(_pages))]
            _pages[owner] = self.page
            context.area.tag_redraw()
            return {'FINISHED'}
        if not _menu_allowed(context, obj, pinned) or (not keys and self.action != 'ADD'):
            return {'CANCELLED'}
        # The actual dialog owns its source snapshot, confirmation and undo step.
        result = bpy.ops.object.axismeld_m3_custom_property('INVOKE_DEFAULT', True, action=self.action, extra_only=True)
        return {'FINISHED'} if result & {'RUNNING_MODAL', 'FINISHED'} else {'CANCELLED'}


def draw_menu(layout, context):
    obj, pinned = _current(context)
    allowed = _menu_allowed(context, obj, pinned)
    keys = attributes._properties(obj) if allowed else ()
    source = _source(context, obj, keys, False) if allowed else ''
    column = layout.column()
    column.operator_context = 'EXEC_DEFAULT'
    for action, en, zh, icon in _ACTIONS:
        row = column.row()
        row.enabled = allowed and (action == 'ADD' or bool(keys))
        op = row.operator('ui.axismeld_attribute_extra', text=_t(context, en, zh), translate=False, icon=icon)
        op.source, op.action = source, action


def draw(layout, context, obj, *, pinned=False):
    header, body = layout.panel('AXISMELD_PT_attribute_extra', default_closed=True)
    header.label(text=_t(context, 'Extra Attributes', '额外属性'), translate=False)
    if not body:
        return
    keys = attributes._properties(obj)
    if not keys:
        body.label(text=_t(context, 'No custom scalar attributes', '无自定义标量属性'), translate=False)
        return

    total = (len(keys) + _SIZE - 1) // _SIZE
    page = min(_pages.get(_owner(context, obj, pinned), 0), total - 1)
    if total > 1:
        source = _source(context, obj, keys, pinned)
        nav = body.row(align=True)
        nav.operator_context = 'EXEC_DEFAULT'
        nav.label(text=f'{page + 1}/{total}', translate=False)
        for pos, icon in ((page - 1, 'TRIA_LEFT'), (page + 1, 'TRIA_RIGHT')):
            button = nav.row(align=True)
            button.enabled = 0 <= pos < total
            op = button.operator('ui.axismeld_attribute_extra', text='', icon=icon, emboss=False)
            op.source, op.action, op.page = source, 'PAGE', max(0, pos)

    fields = body.column(align=True)
    fields.enabled = _editable(context, obj, pinned)
    fields.use_property_split = False
    fields.use_property_decorate = False
    if pinned:
        fields.context_string_set('axismeld_pinned_attribute', '1')
    for key in keys[page * _SIZE:(page + 1) * _SIZE]:
        row = fields.split(factor=0.4, align=True)
        row.label(text=key, translate=False)
        path = rna_idprop_quote_path(key)
        cell = row.row(align=True)
        cell.prop(obj, path, text='')
        if not pinned and not isinstance(obj[key], str):
            cell.prop_decorator(obj, path)


classes = (UI_OT_axismeld_attribute_extra,)
