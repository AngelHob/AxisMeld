# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Window-local status line for native command search. Never evaluate input."""
from dataclasses import dataclass, field
from itertools import count

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Operator

from axismeld import menubar_runtime as runtime


_ids = count(1)
_windows = {}
_recent = {}
_MAX_RECENT = 12
_FIELD = 'axismeld_command_query'
_MIN_WIDTH = 1100


@dataclass
class _Draft:
    binding: tuple
    token: str = field(default_factory=lambda: str(next(_ids)))
    text: str = ''
    compact_token: str = ''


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
    _recent.clear()


def _scope(context):
    return context.workspace.session_uid, context.scene.session_uid


def _history(context):
    window = context.window.as_pointer()
    scope, entries = _recent.get(window, (None, ()))
    if scope != _scope(context):
        _recent.pop(window, None)
        return ()
    return entries


def _remember(context, query):
    if query:
        entries = (query, *(previous for previous in _history(context) if previous != query))
        _recent[context.window.as_pointer()] = _scope(context), entries[:_MAX_RECENT]


def dismiss(context, *, clear_history=True):
    if context.window:
        window = context.window.as_pointer()
        _windows.pop(window, None)
        if clear_history:
            _recent.pop(window, None)


def register_props():
    setattr(bpy.types.WindowManager, _FIELD, StringProperty(
        name='Search Commands', get=_get, set=_set, options={'SKIP_SAVE'}))


def unregister_props():
    reset()
    delattr(bpy.types.WindowManager, _FIELD)


def _bind(context):
    return (runtime.source_token(context), context.workspace.session_uid, context.mode)


class WM_OT_axismeld_status_query(Operator):
    bl_idname = 'wm.axismeld_status_query'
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
        from .space_axismeld_layout import _BAR_BITS, _hidden_bars, is_maya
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
            dismiss(context, clear_history=False)
            return {'FINISHED'}
        return _search(self, context, draft, self.text if self.field else draft.text)


def _search(op, context, draft, query):
    from .space_axismeld_layout import _t
    source_key = draft.binding[0]
    if not runtime._from_token(context, source_key, False):
        return {'CANCELLED'}
    source = runtime._from_token(context, source_key, True)
    if (len(query.encode('utf-8')) > 255 or (query and not query.isprintable())):
        op.report({'WARNING'}, _t(context, 'Use one line, up to 255 UTF-8 bytes',
                                    '请输入单行可显示文字，UTF-8 最多 255 字节'))
        return {'CANCELLED'}
    args = {'initial_query': query.strip()}
    if source:
        with runtime._override(source):
            result = bpy.ops.wm.search_menu('INVOKE_DEFAULT', False, **args)
    else:
        result = bpy.ops.wm.search_menu('INVOKE_DEFAULT', False, **args)
    if result & {'INTERFACE', 'RUNNING_MODAL', 'FINISHED'}:
        _remember(context, args['initial_query'])
        if draft.compact_token:
            draft.compact_token = str(next(_ids))
        else:
            dismiss(context, clear_history=False)
        return {'FINISHED'}
    return result


class WM_OT_axismeld_status_recall(Operator):
    bl_idname = 'wm.axismeld_status_recall'
    bl_label = 'Recall Command Search'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    index: IntProperty(default=-1, min=-2, max=_MAX_RECENT - 1, options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        from .space_axismeld_layout import _BAR_BITS, _hidden_bars, is_maya
        draft = _state(context)
        if (not draft or not self.token or self.token != (draft.token or draft.compact_token) or
                not is_maya(context) or
                not context.screen.show_statusbar or _hidden_bars(context) & _BAR_BITS['COMMAND'] or
                draft.binding != _bind(context)):
            return {'CANCELLED'}
        compact = bool(draft.compact_token)
        if compact != (context.window.width / context.preferences.system.ui_scale < _MIN_WIDTH):
            return {'CANCELLED'}
        if self.index == -2:
            if not compact or not draft.text:
                return {'CANCELLED'}
            return _search(self, context, draft, draft.text)
        entries = _history(context)
        if not entries or self.index >= len(entries):
            return {'CANCELLED'}
        if self.index < 0:
            _recent.pop(context.window.as_pointer(), None)
        elif compact:
            return _search(self, context, draft, entries[self.index])
        else:
            draft.text = entries[self.index]
        if compact:
            draft.compact_token = str(next(_ids))
        else:
            draft.token = str(next(_ids))
        if context.area:
            context.area.tag_redraw()
        return {'FINISHED'}


def draw_history(layout, context):
    from .space_axismeld_layout import _t
    marker = getattr(context, 'axismeld_search_history_token', '')
    draft = _state(context)
    if not marker or not draft or marker != (draft.token or draft.compact_token):
        return
    if draft.compact_token and draft.text:
        layout.separator()
        op = layout.operator('wm.axismeld_status_recall', icon='VIEWZOOM',
                             text=_t(context, 'Continue Last Query', '继续上次输入'), translate=False)
        op.token, op.index = marker, -2
    entries = _history(context)
    if not entries:
        return
    layout.separator()
    layout.label(text=_t(context, 'Recent Searches', '最近搜索'), translate=False, icon='TIME')
    group = layout.column()
    group.operator_context = 'EXEC_DEFAULT'
    for i, query in enumerate(entries):
        op = group.operator('wm.axismeld_status_recall', text=query, translate=False)
        op.token, op.index = marker, i
    layout.separator()
    op = layout.operator('wm.axismeld_status_recall', icon='TRASH',
                         text=_t(context, 'Clear Search History', '清空搜索历史'), translate=False)
    op.token, op.index = marker, -1


def draw(row, context):
    from .space_axismeld_layout import _t
    title = _t(context, 'Search Commands', '搜索命令')
    width = context.region.width / context.preferences.system.ui_scale
    draft = _state(context)
    entries = _history(context)
    binding = _bind(context)
    if draft is None or draft.binding != binding:
        window = context.window.as_pointer()
        if window not in _windows:
            live = {win.as_pointer() for win in context.window_manager.windows}
            for old in (_windows.keys() | _recent.keys()) - live:
                _windows.pop(old, None)
                _recent.pop(old, None)
        draft = _windows[window] = _Draft(binding)
    if width < _MIN_WIDTH:
        # Invalidate stale field callbacks. A plain click still opens an empty search.
        if not draft.compact_token:
            draft.token = ''
            draft.compact_token = str(next(_ids))
        cell = row.row(align=True)
        if entries or draft.text:
            cell.context_string_set('axismeld_search_history_token', draft.compact_token)
        cell.operator('wm.axismeld_status_search', icon='VIEWZOOM', text=title, translate=False)
        return
    if not draft.token:
        draft.compact_token = ''
        draft.token = str(next(_ids))
    cell = row.row(align=True)
    cell.ui_units_x = 10.0 if width >= 1500 else 7.5
    cell.context_string_set('axismeld_quick_token', draft.token)
    if entries:
        cell.context_string_set('axismeld_search_history_token', draft.token)
        cell.context_string_set('axismeld_search_history', '\n'.join(entries))
    cell.context_string_set('axismeld_help', _t(
        context, 'Up/Down history · Enter to search · Ctrl+Shift+click result for shelf · Esc clears draft',
        '↑↓ 历史 · 回车搜索 · Ctrl+Shift 单击固定命令添加到工具架 · Esc 清草稿'))
    cell.prop(context.window_manager, _FIELD, text='', placeholder=title, translate=False)
    row.operator('wm.axismeld_status_query', icon='VIEWZOOM', text='').token = draft.token


classes = (WM_OT_axismeld_status_query, WM_OT_axismeld_status_recall)
