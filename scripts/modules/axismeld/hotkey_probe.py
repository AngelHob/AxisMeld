# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One opt-in dispatch result for the exact chord selected on the visual keyboard."""

from dataclasses import dataclass
from typing import NamedTuple

import bpy

from . import hotkey_assign, hotkey_diagnostics as diagnostics, hotkey_keyboard as keys
from .custom_axis import text
from .translations import iface


class Dispatch(NamedTuple):
    editor: str
    outcome: str
    operator: str
    keymap: str
    action: str
    item_id: int
    modal: int
    snap_hint: int

    @property
    def idname(self):
        prefix, divider, name = self.operator.partition('_OT_')
        return prefix.lower() + '.' + name if divider else self.operator


@dataclass
class _Trial:
    owner: tuple
    seconds: int
    rows: dict
    result: Dispatch | str | None = None
    matched: int | None = None
    title: str = ''


_trial = None
_OUTCOMES = {
    'FINISHED': ('Finished', '已完成'),
    'RUNNING': ('Running', '运行中'),
    'HANDLED': ('Handled', '已处理'),
    'CANCELLED': ('Cancelled', '已取消'),
    'PASS': ('Passed on', '已放行'),
    'NONE': ('No operator observed', '未观察到操作'),
}


def _row_key(row):
    (name, _space, _region, modal, item_id), _, _, declaration = row.token
    return name, item_id, modal, declaration[5 if modal else 4]


def _candidates(context, key, modifiers):
    # A numeric row ID can be recycled on a keymap rebuild. Retain neither RNA objects nor
    # property strings. Ambiguous maps are deliberately excluded from automatic selection.
    result = {}
    for row in diagnostics.inspect(context, key, modifiers):
        if row.group != 'OFF':
            identity = _row_key(row)
            result[identity] = None if identity in result else (hash(row.token), row.title)
    return result


def _current(context):
    if _trial is not None and _trial.owner == keys._source(
            context.window, context.area, keys._active(context)):
        return _trial
    return None


def _owner_area(context, owner):
    prefs = keys._active(context)
    if (not prefs or context.preferences.view.use_axismeld_blender_ui or
            context.preferences.active_section != 'KEYMAP'):
        return None
    for window in context.window_manager.windows:
        if window.as_pointer() == owner[0]:
            for area in window.screen.areas:
                if area.type == 'PREFERENCES' and keys._source(window, area, prefs) == owner:
                    return area
    return None


def reset(*_args):
    global _trial
    if _trial is not None:
        if bpy.app.timers.is_registered(_poll):
            bpy.app.timers.unregister(_poll)
        if _trial.result is None and bpy.context.window_manager:
            from _bpy import axismeld_hotkey_probe
            axismeld_hotkey_probe(None)
        _trial = None


def _poll():
    global _trial
    from _bpy import axismeld_hotkey_probe
    if _trial is None:
        return None
    area = _owner_area(bpy.context, _trial.owner)
    if area is None:
        axismeld_hotkey_probe(None)
        _trial = None
        return None
    result = axismeld_hotkey_probe()
    if result is False:
        return 0.15
    if result is None:
        _trial = None
    elif result == 'EXPIRED':
        _trial.result = result
    else:
        event = _trial.result = Dispatch(*result)
        row = _trial.rows.get((event.keymap, event.item_id, bool(event.modal),
                               event.action if event.modal else event.idname))
        if row:
            _trial.matched, _trial.title = row
    if _trial:
        _trial.rows.clear()
    area.tag_redraw()
    return None


def has_dispatch(context):
    trial = _current(context)
    return bool(trial and isinstance(trial.result, Dispatch))


def matching_index(context, rows):
    trial = _current(context)
    if trial and trial.matched is not None:
        return next((i for i, row in enumerate(rows) if hash(row.token) == trial.matched), None)
    return None


def _keyboard(context):
    key, modifiers = keys.selected(context.space_data)
    return (not context.preferences.view.use_axismeld_blender_ui and
            key and 'MOUSE' not in key and modifiers is not None and
            not hotkey_assign.current(context))


class WM_OT_axismeld_hotkey_probe(bpy.types.Operator):
    bl_idname = 'wm.axismeld_hotkey_probe'
    bl_label = 'Test Key Once'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return (keys.WM_OT_axismeld_hotkey_lookup.poll(context) and
                context.preferences.active_section == 'KEYMAP' and keys._active(context).hotkey_keyboard and
                bool(_keyboard(context)))

    @classmethod
    def description(cls, context, properties):
        return text(context, 'Test one press in 3D or UV. The shortcut still runs. Click again to stop waiting.',
                    '在 3D 或 UV 视窗试按一次，快捷键会照常执行。再次点击停止等待。')

    def execute(self, context):
        global _trial
        from _bpy import axismeld_hotkey_probe
        current = _current(context)
        reset()
        if current and current.result is None:
            context.area.tag_redraw()
            return {'FINISHED'}
        key, modifiers = keys.selected(context.space_data)
        owner = keys._source(context.window, context.area, keys._active(context))
        rows = _candidates(context, key, modifiers)
        seconds = axismeld_hotkey_probe(key, *modifiers)
        _trial = _Trial(owner, seconds, rows)
        bpy.app.timers.register(_poll, first_interval=0.15)
        context.area.tag_redraw()
        return {'FINISHED'}


def button(context, slot):
    if _keyboard(context):
        trial = _current(context)
        waiting = bool(trial and trial.result is None)
        label = text(context, 'Cancel Test', '取消试按') if waiting else text(context, 'Test Once', '试按一次')
        slot.operator('wm.axismeld_hotkey_probe', text=label, translate=False,
                      icon='CANCEL' if waiting else 'PLAY', depress=waiting)


def draw_result(context, layout):
    trial = _current(context)
    if trial is None:
        return
    result = trial.result
    if result is None:
        msg = text(context, 'Press once in 3D or UV within %d s. The command will run.',
                   '请在 %d 秒内到 3D 或 UV 视窗试按，命令会照常执行。')
        layout.label(text=msg % trial.seconds, translate=False, icon='INFO')
    elif result == 'EXPIRED':
        layout.label(text=text(context, 'Timed out. No matching press in 3D or UV.',
                               '试按超时。没有在 3D 或 UV 视窗按下该组合键。'), translate=False, icon='TIME')
    else:
        parts = [result.editor, text(context, *_OUTCOMES[result.outcome])]
        if result.modal:
            parts.append(text(context, 'Modal', '模态工具'))
        if result.snap_hint:
            parts.append(text(context, 'Snap indicator', '吸附提示'))
        layout.label(text=' · '.join(parts), icon='KEYINGSET', translate=False)
        if result.operator:
            detail = [iface(result.keymap, 'WindowManager'), trial.title or result.action, result.idname]
            layout.label(text=' · '.join(dict.fromkeys(filter(None, detail))), translate=False)
