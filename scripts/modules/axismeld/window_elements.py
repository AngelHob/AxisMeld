# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session-local restoration for Maya's three UI Elements group actions."""
from typing import NamedTuple

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator
from .modeling_common import WORKSPACE_BARS
from .translations import iface


_BARS = sum(row[1] for row in WORKSPACE_BARS.values())
_history = {}
_compact = {}


class _Visibility(NamedTuple):
    hidden: int
    timeline: bool | None
    toolbox: bool | None


def _key(context):
    # A second window may display a different screen of the same workspace.
    return context.workspace.session_uid, context.screen.session_uid


def can_restore(context):
    key = _key(context)
    return key in _compact or key in _history


def _snapshot(context):
    mask = context.workspace.get('axismeld_hidden_bars', 0)
    win = context.window
    return _Visibility(mask & _BARS if type(mask) is int else 0,
                       win.axismeld_time_slider_visible if bpy.ops.screen.axismeld_time_slider.poll() else None,
                       win.axismeld_toolbox_visible if bpy.ops.workspace.axismeld_toolbox.poll() else None)


def _hidden(state):
    return state.hidden == _BARS and not state.timeline and not state.toolbox


def compact_choice(context):
    key = _key(context)
    current = _snapshot(context)
    history = _history.get(key)
    stamp = repr((context.window.as_pointer(), key, current, history, _compact.get(key)))
    if key in _compact:
        return 'RESTORE', stamp
    if _hidden(current):
        return ('RESTORE' if history and not _hidden(history[0]) else 'SHOW'), stamp
    return 'HIDE', stamp


def _set_bars(hidden):
    return bpy.ops.screen.axismeld_bar('EXEC_DEFAULT', False, hidden_bars=hidden)


def _set_timeline(_visible):
    return bpy.ops.screen.axismeld_time_slider('EXEC_DEFAULT', False)


def _set_toolbox(_visible):
    return bpy.ops.workspace.axismeld_toolbox('EXEC_DEFAULT', False)


def _apply(current, target):
    # Collapse before removing bars. Restore in reverse order so the timeline
    # uses the final screen size. A missing dock has no substitute target.
    steps = (('timeline', _set_timeline), ('toolbox', _set_toolbox), ('hidden', _set_bars))
    if target.timeline and current.timeline is False:
        steps = reversed(steps)
    completed = []
    try:
        for key, set_value in steps:
            before, after = getattr(current, key), getattr(target, key)
            if before is None or after is None or before == after:
                continue
            if set_value(after) != {'FINISHED'}:
                raise RuntimeError('The layout is busy or no longer has room for this change')
            completed.append((set_value, before))
    except Exception as error:
        failures = []
        for set_value, before in reversed(completed):
            try:
                if set_value(before) != {'FINISHED'}:
                    failures.append(set_value.__name__)
            except Exception:
                failures.append(set_value.__name__)
        if failures:
            raise RuntimeError('Could not restore all controls after a layout change') from error
        raise


class SCREEN_OT_axismeld_ui_elements(Operator):
    bl_idname = 'screen.axismeld_ui_elements'
    bl_label = 'UI Elements'
    bl_options = {'INTERNAL'}

    action: EnumProperty(items=(('HIDE', 'Hide All UI Elements', ''),
                                ('SHOW', 'Show All UI Elements', ''),
                                ('RESTORE', 'Restore UI Elements', '')), options={'SKIP_SAVE'})
    compact_source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        from .modeling_common_ops import _workspace_bars_editable
        return _workspace_bars_editable(context)

    def execute(self, context):
        if not self.properties.is_property_set('action') or not self.poll(context):
            return {'CANCELLED'}
        if self.compact_source and (self.action, self.compact_source) != compact_choice(context):
            return {'CANCELLED'}
        key = _key(context)
        history = _history.get(key)
        current = _snapshot(context)
        if self.action == 'RESTORE':
            if key in _compact:
                target = _compact[key]
                # As for regular Restore, never recreate a removed dock or block the other bars.
            elif history is not None:
                target = history[0]
            else:
                return {'CANCELLED'}
        else:
            show = self.action == 'SHOW'
            target = _Visibility(0 if show else _BARS, show, show)
        try:
            _apply(current, target)
        except RuntimeError as error:
            self.report({'WARNING'}, iface(str(error)))
            return {'CANCELLED'}
        if self.action == 'RESTORE':
            if key in _compact:
                _compact.pop(key)
            else:
                _history.pop(key, None)
        else:
            if self.compact_source and self.action == 'HIDE':
                # Keep any pre-existing Show/Hide restore point underneath the temporary layout.
                _compact[key] = current
            else:
                previous = _compact.pop(key, current)
                saved = history[0] if history and previous == history[1] else previous
                _history[key] = saved, _snapshot(context)
            # Retain only live screens, without keeping any RNA objects across file loads.
            screens = {s.session_uid for s in bpy.data.screens}
            for records in (_history, _compact):
                for old in tuple(records):
                    if old[1] not in screens:
                        del records[old]
        return {'FINISHED'}
