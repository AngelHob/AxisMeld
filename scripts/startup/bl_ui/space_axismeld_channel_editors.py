# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Channel Box routes to the existing editor operators and the local Attribute Editor."""

import bpy
from bpy.props import StringProperty
from bpy.types import Operator

from axismeld import channel_actions, connection_editor, menubar_actions, menubar_runtime
from axismeld.translations import tip
from .space_axismeld_channel_host import is_common, source_area, source_view
from .space_axismeld_layout import _t


_ATTRIBUTE = 'properties.attribute'
_MATERIAL = 'window.shading_group'
_LABELS = {
    'window.drivers': ('Expressions (Drivers)', '表达式（驱动）'),
    'editor.graph': ('Graph Editor (New Window)', '曲线图编辑器（新窗口）'),
    'window.channel_control': ('Channel Control', '通道控制'),
    connection_editor.KEY: ('Connection Editor…', '连接编辑器…'),
    _ATTRIBUTE: ('Attribute Editor', '属性编辑器'),
    _MATERIAL: ('Material Attributes', '材质属性'),
}


def _page(context, key):
    from . import space_axismeld_dock as dock
    if key not in {_ATTRIBUTE, _MATERIAL}:
        return ''
    area = source_area(context)
    if (not area or dock._current(context.area) != dock._CHANNEL or
            area.axismeld_channel_detached or area.axismeld_attribute_detached):
        return ''
    if not is_common(context.area):
        sidebar = dock._sidebar(area)
        if not sidebar or sidebar.is_property_readonly('active_panel_category'):
            return ''
    pages = dock._attribute_pages(context)
    if key == _MATERIAL:
        return 'MATERIAL' if 'MATERIAL' in pages else ''
    return 'BONE' if 'BONE' in pages else 'OBJECT'


def _subject(context, key, source):
    if key == _MATERIAL:
        obj = context.active_object
        material = obj.active_material
        return repr((obj.session_uid, obj.active_material_index, material.session_uid if material else None))
    return menubar_runtime.editor_stamp(context, key, source)


class UI_OT_axismeld_channel_editor(Operator):
    bl_idname = 'ui.axismeld_channel_editor'
    bl_label = 'Channel Box Editor'
    bl_options = {'INTERNAL'}

    key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    display: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    subject: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    reason: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.page:
            return _t(context, 'Go to this page of the docked Attribute Editor',
                      '切换到当前视区属性编辑器中的对应页面')
        return tip(properties.reason, 'Operator')

    def execute(self, context):
        from . import space_axismeld_dock as dock
        if self.key not in _LABELS or not self.token or not self.source:
            return {'CANCELLED'}
        if (self.token != dock._channel_token(context) or
                self.display != dock._channel_stamp(context, self.token) or self.page != _page(context, self.key)):
            return {'CANCELLED'}
        if self.key == connection_editor.KEY:
            mask = dock._channel_view(context, self.token)[2]
            fields = channel_actions.fields(context.active_object, mask)
            axis = fields[0] if len(fields) == 1 and fields[0][0] in {'location', 'rotation_euler', 'scale'} else None
        with source_view(context) as area:
            source = menubar_runtime._from_token(context, self.source, True) if area else None
            if (not source or source.area != area or
                    self.subject != _subject(context, self.key, self.source)):
                return {'CANCELLED'}
            if self.key == connection_editor.KEY:
                with menubar_runtime._override(source):
                    result = connection_editor.run(bpy.context, target_axis=axis)
            elif not self.page:
                result = menubar_runtime.run(context, 'action', self.key, self.source)
        if self.page:
            # The native Properties page belongs to the host, even in a child window.
            result = bpy.ops.ui.axismeld_attribute_tab('EXEC_DEFAULT', False, page=self.page,
                                                     token=dock._attribute_token(context), channel_source=self.token)
        # The editor owns its own modal handler and data undo step.
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result


def draw(layout, context, token, view):
    pages = {key: _page(context, key) for key in _LABELS
             if context.mode != 'POSE' or key not in {'window.channel_control', connection_editor.KEY, _MATERIAL}}
    # Resolve the parent window's token there, then create buttons back in the host.
    rows = []
    with source_view(context) as area:
        source = menubar_runtime.source_token(context) if area else ''
        origin = menubar_runtime._from_token(context, source, True) if source else None
        if not origin or origin.area != area:
            return
        for key, page in pages.items():
            enabled, reason = (True, '') if page else menubar_runtime.available(context, 'action', key, source)
            rows.append((key, page, enabled, reason, _subject(context, key, source) if enabled else ''))
    layout.separator()
    for key, page, enabled, reason, subject in rows:
        row = layout.row()
        row.operator_context = 'INVOKE_REGION_WIN'
        action = menubar_actions.ACTIONS[key]
        row.enabled = enabled
        op = row.operator('ui.axismeld_channel_editor', text=_t(context, *_LABELS[key]), translate=False, icon=action['icon'])
        op.key, op.source, op.token, op.display = key, source, token, repr(view)
        op.subject = subject
        op.page, op.reason = page, reason or action['reason']


classes = (UI_OT_axismeld_channel_editor,)
