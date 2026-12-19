# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Window-local status line for native command search. Never evaluate input."""
from dataclasses import dataclass, field
from itertools import count

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator

from axismeld import menubar_runtime as runtime


_ids = count(1)
_windows = {}
_FIELD = 'axismeld_command_query'
_MIN_WIDTH = 1100


@dataclass
class _Draft:
    binding: tuple
    token: str = field(default_factory=lambda: str(next(_ids)))
    text: str = ''


def _state(context):
    return _windows.get(context.window.as_pointer()) if context.window else None


def _get(_manager):
    draft = _state(bpy.context)
    return draft.text if draft and draft.token else ''


def _set(_manager, value):
    # Losing focus stores a draft only. Never run a search from an RNA setter.
    draft = _state(bpy.context)
    if draft and draft.token:
        draft.text = value


def reset():
    _windows.clear()


def dismiss(context):
    if context.window:
        _windows.pop(context.window.as_pointer(), None)


def register_props():
    setattr(bpy.types.WindowManager, _FIELD, StringProperty(
        name='Search Commands', get=_get, set=_set, options={'SKIP_SAVE'}))


def unregister_props():
    reset()
    delattr(bpy.types.WindowManager, _FIELD)


def _bind(context):
    return (runtime.source_token(context), context.workspace.session_uid, context.mode)


class AXISMELD_OT_status_query(Operator):
    bl_idname = 'axismeld.status_query'
    bl_label = 'Search Commands'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'SKIP_SAVE'})
    field: StringProperty(options={'SKIP_SAVE'})
    text: StringProperty(options={'SKIP_SAVE'})
    discard: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context, 'Search commands, then choose a result', '搜索命令后从列表中选择要执行的操作')

    def execute(self, context):
        from .space_axismeld_layout import _BAR_BITS, _hidden_bars, _t, is_maya
        draft = _state(context)
        if not draft or not self.token or draft.token != self.token or self.field not in {'', _FIELD}:
            return {'CANCELLED'}
        if (not is_maya(context) or not context.screen.show_statusbar or
                _hidden_bars(context) & _BAR_BITS['COMMAND'] or draft.binding != _bind(context)):
            dismiss(context)
            return {'CANCELLED'}
        if context.window.width / context.preferences.system.ui_scale < _MIN_WIDTH:
            draft.token = ''
            return {'CANCELLED'}
        if self.discard:
            dismiss(context)
            return {'FINISHED'}
        source_key = draft.binding[0]
        if not runtime._from_token(context, source_key, False):
            return {'CANCELLED'}
        source = runtime._from_token(context, source_key, True)
        query = self.text if self.field else draft.text
        if (len(query.encode('utf-8')) > 255 or (query and not query.isprintable())):
            self.report({'WARNING'}, _t(context, 'Use one line, up to 255 UTF-8 bytes',
                                        '请输入单行可显示文字，UTF-8 最多 255 字节'))
            return {'CANCELLED'}
        args = {'initial_query': query.strip()}
        if source:
            with runtime._override(source):
                result = bpy.ops.wm.search_menu('INVOKE_DEFAULT', False, **args)
        else:
            result = bpy.ops.wm.search_menu('INVOKE_DEFAULT', False, **args)
        if result & {'INTERFACE', 'RUNNING_MODAL', 'FINISHED'}:
            dismiss(context)
            return {'FINISHED'}
        return result


def draw(row, context):
    from .space_axismeld_layout import _t
    title = _t(context, 'Search Commands', '搜索命令')
    width = context.region.width / context.preferences.system.ui_scale
    draft = _state(context)
    if width < _MIN_WIDTH:
        # Suspend an already committed draft, never submit it from the compact search button.
        if draft:
            if not draft.text or draft.binding != _bind(context):
                dismiss(context)
            else:
                draft.token = ''
        row.operator('axismeld.status_search', icon='VIEWZOOM', text=title, translate=False)
        return
    binding = _bind(context)
    if draft is None or draft.binding != binding:
        window = context.window.as_pointer()
        if window not in _windows:
            live = {win.as_pointer() for win in context.window_manager.windows}
            for old in _windows.keys() - live:
                del _windows[old]
        draft = _windows[window] = _Draft(binding)
    elif not draft.token:
        draft.token = str(next(_ids))
    cell = row.row(align=True)
    cell.ui_units_x = 10.0 if width >= 1500 else 7.5
    cell.context_string_set('axismeld_quick_token', draft.token)
    cell.context_string_set('axismeld_help', _t(
        context, 'Enter to search · Ctrl+Shift+click a fixed result to add to shelf · Esc to clear',
        '回车搜索 · Ctrl+Shift 单击固定命令添加到工具架 · Esc 清空'))
    cell.prop(context.window_manager, _FIELD, text='', placeholder=title, translate=False)
    row.operator('axismeld.status_query', icon='VIEWZOOM', text='').token = draft.token


classes = (AXISMELD_OT_status_query,)
