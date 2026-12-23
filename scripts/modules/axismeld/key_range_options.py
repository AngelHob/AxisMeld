# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Restrict Graph Editor clipboard/delete operations to a subset of selected key centers."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, StringProperty
from bpy_extras.anim_utils import action_get_channelbag_for_slot

from . import edit_keys, menubar_runtime
from .edit_keys import RANGE_OPTIONS as OPTIONS
from .translations import iface

_COMMAND = edit_keys.RANGE_BODIES
_TITLE = {edit_keys.COPY: 'Copy Keys', edit_keys.CUT: 'Cut Keys', edit_keys.DELETE: 'Delete Keys'}
_STALE = 'Source or selection changed. Reopen the command.'
_ERRORS = (AttributeError, KeyError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError)


def available(context, command):
    base = _COMMAND.get(command)
    if not base:
        return False, _STALE
    target, reason = edit_keys.targets(context, base, snapshot=False, range_filter=True)
    return bool(target), reason


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    if command == OPTIONS[edit_keys.COPY]:
        return bpy.ops.anim.axismeld_copy_key_range('INVOKE_DEFAULT', False, command=command)
    return bpy.ops.anim.axismeld_remove_key_range('INVOKE_DEFAULT', True, command=command)


def _curves(context, signature):
    obj = context.active_object
    data = obj.animation_data
    if (obj.session_uid, data.action.session_uid, data.action_slot.as_pointer()) != signature[-6:-3]:
        raise ValueError(_STALE)
    bag = action_get_channelbag_for_slot(data.action, data.action_slot)
    wanted = {row[2] for row in signature[-1]}
    return {fc.as_pointer(): fc for fc in bag.fcurves if fc.as_pointer() in wanted}


def _snapshot(context, base):
    target, reason = edit_keys.targets(context, base, range_filter=True)
    if not target:
        return None, reason
    signature, area, region = target
    curves = _curves(context, signature)
    channels = []
    for path, index, pointer, size, points in signature[-1]:
        keys = curves[pointer].keyframe_points
        # Selection on handles alone never makes a key a candidate.
        times = tuple(key.co[0] for key in keys)
        if (not all(-1048574 <= t <= 1048574 for t in times) or
                any(b <= a for a, b in zip(times, times[1:]))):
            return None, 'Use ordered keys within the supported frame range'
        handles = tuple((key.select_left_handle, key.select_right_handle) for key in keys)
        channels.append((times, handles))
    frame = edit_keys._float32(context.scene.frame_current + context.scene.frame_subframe)
    return ((signature, frame, tuple(channels)), area, region), ''


def _plan(op, snapshot):
    signature, frame, channels = snapshot
    lo, hi = -float('inf'), float('inf')
    inclusive = True
    if op.scope == 'CURRENT':
        lo = hi = frame
    elif op.scope == 'RANGE':
        lo, hi, inclusive = op.start, op.end, op.include_upper
        if not isfinite(lo) or not isfinite(hi) or hi < lo:
            return (), 'End frame must be at or after start frame'
    rows = []
    for (path, index, pointer, size, points), (times, _) in zip(signature[-1], channels):
        hits = set()
        excluded = []
        for i, *_ in points:
            t = times[i]
            if lo <= t and (t < hi or (inclusive and t == hi)):
                hits.add(i)
            else:
                excluded.append(i)
        # All selected channels take part in native copy, all visible editable ones in delete.
        # Even a channel with zero hits must be temporarily masked.
        rows.append((pointer, hits, excluded))
    if not any(hits for _, hits, _ in rows):
        return (), 'No selected keys in this time range'
    if signature[0] != edit_keys.COPY and any(
            len(hits) == len(channel[0]) for (_, hits, _), channel in zip(rows, channels)):
        return (), 'Keep at least one key per channel'
    return rows, ''


def _mask(context, signature, rows):
    curves = _curves(context, signature)
    for pointer, _, excluded in rows:
        keys = curves[pointer].keyframe_points
        if excluded and keys[excluded[0]].is_property_readonly('select_control_point'):
            raise ValueError(_STALE)
    for pointer, _, excluded in rows:
        keys = curves[pointer].keyframe_points
        for i in excluded:
            keys[i].select_control_point = False


def _restore(context, snapshot, rows):
    # BKE_fcurve_delete_keys_selected moves BezTriples in place. No cached RNA key
    # references may survive an operator call, even when its result was CANCELLED.
    signature, _, channels = snapshot
    curves = _curves(context, signature)
    restored = True
    for (pointer, hits, excluded), (times, _) in zip(rows, channels):
        if not excluded:
            continue
        try:
            keys = curves[pointer].keyframe_points
            if len(keys) == len(times):
                removed = ()
            elif signature[0] != edit_keys.COPY and len(keys) == len(times) - len(hits):
                removed = hits
            else:
                raise ValueError(_STALE)
            remaining = [i for i in range(len(times)) if i not in removed]
            if any(key.co[0] != times[i] for key, i in zip(keys, remaining)):
                raise ValueError(_STALE)
            wanted = set(excluded)
            for j, i in enumerate(remaining):
                if i in wanted and not keys[j].select_control_point:
                    keys[j].select_control_point = True
        except _ERRORS:
            restored = False
    return restored


def _apply(op, context, snapshot, rows):
    signature = snapshot[0]
    base = signature[0]
    result = {'CANCELLED'}
    masked = any(excluded for _, _, excluded in rows)
    try:
        if masked:
            _mask(context, signature, rows)
        if base != edit_keys.DELETE:
            result = bpy.ops.graph.copy('EXEC_DEFAULT', False)
            if 'FINISHED' not in result or base == edit_keys.COPY:
                return result
        result = bpy.ops.graph.delete('EXEC_DEFAULT', False, confirm=False)
    except _ERRORS:
        op.report({'WARNING'}, iface('Could not complete the selected key operation'))
        return {'CANCELLED'}
    finally:
        if masked:
            try:
                restored = _restore(context, snapshot, rows)
            except _ERRORS:
                restored = False
            if not restored:
                op.report({'WARNING'}, iface('Could not fully restore key selection'))
    return result


class _RangeDialog:
    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    scope: EnumProperty(items=(('ALL', 'All Selected', ''),
                               ('CURRENT', 'Current Frame', ''),
                               ('RANGE', 'Start / End', '')),
                        default='ALL', options={'SKIP_SAVE'})
    start: FloatProperty(name='Start', min=-1048574, max=1048574, precision=4, options={'SKIP_SAVE'})
    end: FloatProperty(name='End', min=-1048574, max=1048574, precision=4, options={'SKIP_SAVE'})
    include_upper: BoolProperty(name='Include Upper Bound', default=True, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        base = _COMMAND.get(self.command)
        if base not in self.allowed:
            return {'CANCELLED'}
        self._source = menubar_runtime.source_token(context)
        if not menubar_runtime._from_token(context, self._source, True):
            return {'CANCELLED'}
        target, reason = _snapshot(context, base)
        if not target:
            self.report({'WARNING'}, iface(reason))
            return {'CANCELLED'}
        self._snapshot = target[0]
        times = [point[1][0] for row in self._snapshot[0][-1] for point in row[-1]]
        self.start, self.end = min(times), max(times)
        title = iface(_TITLE[base])
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=title, confirm_text=title, translate=False)

    def draw(self, context):
        layout = self.layout
        signature, frame, _ = self._snapshot
        obj, action, channels = signature[-3:]
        layout.label(text=obj, icon='OBJECT_DATA', translate=False)
        layout.label(text=action, icon='ACTION', translate=False)
        layout.row().prop(self, 'scope', expand=True)
        if self.scope == 'RANGE':
            line = layout.row(align=True)
            line.prop(self, 'start')
            line.prop(self, 'end')
            layout.prop(self, 'include_upper')
        elif self.scope == 'CURRENT':
            layout.label(text=iface('Current Frame') + f'  {frame:.9g}', translate=False)
        rows, reason = _plan(self, self._snapshot)
        if reason:
            layout.label(text=iface(reason), icon='ERROR', translate=False)
            return
        matches = [(channel, len(hits)) for channel, (_, hits, _) in zip(channels, rows) if hits]
        layout.label(text=iface('Selected keys in range') + f'  {sum(n for _, n in matches)}',
                     translate=False)
        for (path, index, *_), count in matches[:12]:
            layout.label(text=f'{path}[{index}]  × {count}', translate=False)
        if len(matches) > 12:
            layout.label(text=f'… +{len(matches) - 12}', translate=False)
        if signature[0] == edit_keys.CUT:
            layout.label(text='Undo restores keys but not the previous keyframe clipboard.')

    def execute(self, context):
        expected = getattr(self, '_snapshot', None)
        if not expected:
            return {'CANCELLED'}
        self._snapshot = None
        base = _COMMAND.get(self.command)
        source = menubar_runtime._from_token(context, self._source, True)
        if source and base in self.allowed and base == expected[0][0]:
            with menubar_runtime._override(source):
                target, _ = _snapshot(bpy.context, base)
                if target and target[0] == expected:
                    rows, reason = _plan(self, expected)
                    if reason:
                        self.report({'WARNING'}, iface(reason))
                        return {'CANCELLED'}
                    with bpy.context.temp_override(area=target[1], region=target[2]):
                        return _apply(self, bpy.context, expected, rows)
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


class ANIM_OT_axismeld_copy_key_range(_RangeDialog, bpy.types.Operator):
    bl_idname = 'anim.axismeld_copy_key_range'
    bl_label = 'Copy Keys'
    bl_options = {'INTERNAL'}
    allowed = {edit_keys.COPY}


class ANIM_OT_axismeld_remove_key_range(_RangeDialog, bpy.types.Operator):
    bl_idname = 'anim.axismeld_remove_key_range'
    bl_label = 'Edit Selected Keyframes'
    bl_options = {'INTERNAL', 'UNDO'}
    allowed = {edit_keys.CUT, edit_keys.DELETE}


classes = (ANIM_OT_axismeld_copy_key_range, ANIM_OT_axismeld_remove_key_range)
