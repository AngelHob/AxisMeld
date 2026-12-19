# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-only menu-set links for the factory workspace picker."""
import bpy
from bpy.props import EnumProperty, StringProperty
from axismeld.workflows import SET_LABELS, SETS_ZH
from axismeld.workflows.workspaces import PRESETS
from .space_axismeld_layout import _t


TARGETS = frozenset({'GENERAL', 'MODELING', 'MODELING_EXPERT', 'SCULPTING', 'RIGGING', 'ANIMATION',
                     'RENDERING', 'RENDERING_EXPERT'})
_links = {}


def clear():
    _links.clear()


def _owner(window):
    return window.as_pointer(), window.stereo_3d_display.as_pointer()


def linked(window, target):
    return _links.get((_owner(window), target), '') if target in TARGETS else ''


def _stamp(context, target):
    window = context.window
    return repr((_owner(window), window.screen.session_uid, window.workspace.session_uid,
                 target, linked(window, target)))


def _title(context):
    return _t(context, 'Menu Set (This Session)', '菜单集（本次会话）')


def draw_option(cell, context, target):
    from . import space_axismeld_workspaces as ws
    if target not in TARGETS:
        return False
    cell.enabled = ws._route_allowed(context, 'PRESET')
    cell.operator_context = 'INVOKE_DEFAULT'
    op = cell.operator('axismeld.workspace_menu_link', text='', icon='PREFERENCES')
    op.target, op.source = target, _stamp(context, target)
    return True


class AXISMELD_OT_workspace_menu_link(bpy.types.Operator):
    bl_idname = 'axismeld.workspace_menu_link'
    bl_label = 'Menu Set (This Session)'
    bl_options = {'INTERNAL'}

    target: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    menu_set: EnumProperty(items=[('NONE', 'No Link', '')] +
                           [(key, label, '') for key, label in SET_LABELS.items()],
                           options={'SKIP_SAVE'}, default='NONE')

    @classmethod
    def description(cls, context, properties):
        return _title(context) + ' · ' + _t(context, *PRESETS.get(properties.target, ('Workspace', '工作区')))

    def _valid(self, context):
        from . import space_axismeld_workspaces as ws
        return (self.target in TARGETS and context.window and not context.window.parent and
                ws._route_allowed(context, 'PRESET') and self.source == _stamp(context, self.target))

    def draw(self, context):
        column = self.layout.column(align=True)
        column.label(text=_t(context, *PRESETS[self.target]), icon='WORKSPACE', translate=False)
        column.label(text=_t(context, 'Apply on the next switch to this preset in this window.',
                             '下次在此主窗口切到该预设时生效。'), translate=False)
        column.label(text=_t(context, 'Menu sets are shared by all windows. F2–F6 still work.',
                             '菜单集由各窗口共用，仍可用 F2–F6 切换。'), translate=False)
        column.separator()
        column.prop_enum(self, 'menu_set', 'NONE', text=_t(
            context, 'No Link · Keep Workspace Behavior', '不关联，沿用原切换规则'), translate=False)
        for key, label in SET_LABELS.items():
            column.prop_enum(self, 'menu_set', key, text=_t(context, label, SETS_ZH[key]), translate=False)

    def invoke(self, context, event):
        if not self._valid(context):
            return {'CANCELLED'}
        if not self.properties.is_property_set('menu_set'):
            self.menu_set = linked(context.window, self.target) or 'NONE'
        return context.window_manager.invoke_props_dialog(self, title=_title(context), width=380, translate=False)

    def execute(self, context):
        if not self._valid(context):
            return {'CANCELLED'}
        live = {_owner(w) for w in context.window_manager.windows if not w.parent}
        for key in tuple(_links):
            if key[0] not in live:
                del _links[key]
        key = _owner(context.window), self.target
        if self.menu_set == 'NONE':
            _links.pop(key, None)
        else:
            _links[key] = self.menu_set
        return {'FINISHED'}


classes = (AXISMELD_OT_workspace_menu_link,)
