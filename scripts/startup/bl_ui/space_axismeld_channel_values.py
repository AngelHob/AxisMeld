# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selection on the value side of the Channel Box, separate from channel names."""

from typing import NamedTuple

from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Operator

from axismeld import channel_actions


class _Pick(NamedTuple):
    source: str
    targets: str
    mask: int
    anchor: int


_picks = {}


def reset():
    _picks.clear()


def _key(context):
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer())


def forget(context):
    if _picks and context.area and context.window:
        _picks.pop(_key(context), None)


def _editable(context, shown):
    from . import space_axismeld_dock as dock
    obj = context.active_object
    if not obj or not obj.is_editable:
        return 0
    rows = channel_actions.rows(obj)
    unlocked = dock._shown(obj, rows, 'UNLOCKED', 0)
    return sum(1 << i for i, (path, index) in enumerate(rows)
               if (shown & unlocked & (1 << i)) and not channel_actions._readonly(obj, path, index))


def snapshot(context, token, view):
    """Look up once for all rows. An inactive panel never enumerates the selection."""
    from . import space_axismeld_dock as dock
    if not token or context.mode != 'OBJECT':
        forget(context)
        if (token and context.mode in channel_actions.COMPONENT_MODES and
                token not in dock._scrub_preview and view[2].bit_count() > 1):
            return 0, -1, repr((token, view))
        return 0, -1, ''
    if token in dock._scrub_preview:
        # Suppress editing during preview. On cancel, revalidate the original pick below.
        return 0, -1, ''
    key = _key(context)
    source = repr((token, view[0], view[1]))
    previous = _picks.get(key)
    if previous and (previous.source != source or previous.mask & ~_editable(context, view[1]) or
                     previous.targets != dock._channel_targets(context)):
        forget(context)
        previous = None
    current = previous or _Pick(source, '', 0, -1)
    return current.mask, current.anchor, repr(tuple(current))


def mark(layout, number, mask, stamp, labels=0, *, selectable=True):
    if not stamp:
        return
    # A picked value group takes precedence. Keep the native value selection
    # independent so Shift-click always starts from its own anchor.
    if not mask and labels.bit_count() > 1:
        layout.context_string_set('axismeld_label_mask', str(labels))
    layout.context_string_set('axismeld_value_row', str(number))
    layout.context_string_set('axismeld_value_mask', str(mask))
    layout.context_string_set('axismeld_value_stamp', stamp)
    # Only object mode supports a second, independent Shift selection of cells.
    if selectable:
        layout.context_string_set('axismeld_value_selected', '1' if mask & (1 << number) else '0')


def heading(layout, mask, stamp):
    if not mask:
        return
    row = layout.row(align=True)
    row.alignment = 'RIGHT'
    row.operator_context = 'EXEC_DEFAULT'
    op = row.operator('view3d.axismeld_value_pick', text=str(mask.bit_count()), translate=False, icon='X')
    op.stamp, op.row = stamp, -1


def _pick(mask, anchor, shown, first, last, ctrl):
    if ctrl:
        bits, _ = channel_actions.select(0, first, last if last >= 0 else first, shift=True)
        bits &= shown
        if mask & (1 << first):
            return channel_actions.deselect_rows(mask, anchor, bits)
        return mask | bits, first
    if last >= 0:
        bits, _ = channel_actions.select(0, first, last, shift=True)
        return bits & shown, first
    if mask == 1 << first:
        return 0, -1
    bits, origin = channel_actions.select(mask, anchor, first, shift=True)
    return bits & shown, origin


class VIEW3D_OT_axismeld_value_pick(Operator):
    bl_idname = 'view3d.axismeld_value_pick'
    bl_label = 'Select Channel Values'
    bl_options = {'INTERNAL'}
    row: IntProperty(default=-1, min=-1, max=9, options={'SKIP_SAVE', 'HIDDEN'})
    range_end: IntProperty(default=-1, min=-1, max=9, options={'SKIP_SAVE', 'HIDDEN'})
    stamp: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    ctrl: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})
    shift: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context, 'Clear the value selection. Channel names and values stay unchanged',
                  '清除数值框选区，保留通道名高亮和原数值')

    def execute(self, context):
        from . import space_axismeld_dock as dock

        token = dock._channel_token(context)
        if (not token or context.mode != 'OBJECT' or not self.stamp or
                token in dock._scrub_preview or context.window_manager.is_interface_locked):
            return {'CANCELLED'}
        view = dock._channel_view(context, token)
        mask, anchor, stamp = snapshot(context, token, view)
        if stamp != self.stamp:
            return {'CANCELLED'}
        if self.row == -1:
            if not mask or self.range_end >= 0:
                return {'CANCELLED'}
            mask = 0
        else:
            shown = _editable(context, view[1])
            if (not self.shift or not shown & (1 << self.row) or
                    (self.range_end >= 0 and not shown & (1 << self.range_end))):
                return {'CANCELLED'}
            mask, anchor = _pick(mask, anchor, shown, self.row, self.range_end, self.ctrl)

        forget(context)
        if mask:
            if len(_picks) >= 64:
                _picks.pop(next(iter(_picks)))
            source = repr((token, view[0], view[1]))
            _picks[_key(context)] = _Pick(source, dock._channel_targets(context), mask, anchor)
        context.area.tag_redraw()
        return {'FINISHED'}


classes = (VIEW3D_OT_axismeld_value_pick,)
