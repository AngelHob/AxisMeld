# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Time-only scaling of selected Graph Editor key centers. No clipboard or transform state."""

from math import isfinite
from typing import NamedTuple

_UNSAFE = 'Select editable keys without modifiers, drivers or isolated handles'
_RANGE = 'Use keys within the supported frame range'
_COLLISION = 'Scaling would merge or reorder keys, or keys are too close'
_NO_CHANGE = 'Choose a factor and pivot that move at least one key'


class Channel(NamedTuple):
    path: str
    index: int
    pointer: int
    smoothing: str
    points: tuple


def channel(fc, data, flags, snapshot):
    if (fc.hide or fc.mute or fc.lock or not fc.is_valid or fc.modifiers or
            (fc.group and (fc.group.mute or fc.group.lock)) or
            any(d.data_path == fc.data_path and d.array_index == fc.array_index for d in data.drivers)):
        return None, _UNSAFE
    if len(flags) > 4096:
        return None, 'Isolate editable curves of this object with 1 to 4096 keys per channel'
    points = ()
    if snapshot:
        points = tuple((tuple(p.co), tuple(p.handle_left), tuple(p.handle_right),
                        p.select_control_point, p.select_left_handle, p.select_right_handle,
                        p.interpolation, p.handle_left_type, p.handle_right_type, p.type)
                       for p in fc.keyframe_points)
        previous = float('-inf')
        for co, left, right, *_ in points:
            if not all(map(isfinite, co + left + right)) or not -1048574 <= co[0] <= 1048574:
                return None, _RANGE
            if co[0] - previous <= 0.01:
                return None, _COLLISION
            previous = co[0]
    return Channel(fc.data_path, fc.array_index, fc.as_pointer(), fc.auto_smoothing, points), ''


def isolated_handle(keys, flags):
    handles = bytearray(len(flags))
    for side in ('select_left_handle', 'select_right_handle'):
        keys.foreach_get(side, memoryview(handles).cast('?'))
        if any(h and not c for h, c in zip(handles, flags)):
            return True
    return False


def _pivot(op, signature):
    from . import edit_keys
    if op.command == edit_keys.SCALE or op.pivot == 'CURRENT':
        return signature[-4]
    if op.pivot == 'FIRST':
        return min(p[0][0] for row in signature[-1] for p in row.points if p[3])
    return op.custom_frame


def _plan(op, signature):
    from .edit_keys import _float32
    pivot = _pivot(op, signature)
    if not (isfinite(pivot) and 0.001 <= op.factor <= 1000.0):
        return (), _RANGE
    plans = []
    moved = False
    for row in signature[-1]:
        previous = float('-inf')
        changes = []
        for i, point in enumerate(row.points):
            old = new = point[0][0]
            if point[3]:
                new = _float32(pivot + (old - pivot) * op.factor)
                changes.append((i, old, new))
                moved |= old != new
            if not -1048574 <= new <= 1048574:
                return (), _RANGE
            if new - previous <= 0.01:
                return (), _COLLISION
            previous = new
        plans.append(changes)
    return plans, '' if moved else _NO_CHANGE


def draw(op):
    from . import edit_keys
    from .translations import iface
    layout = op.layout
    signature = op._signature
    layout.label(text=signature[-3], icon='OBJECT_DATA', translate=False)
    layout.label(text=signature[-2], icon='ACTION', translate=False)
    layout.prop(op, 'factor')
    if op.command == edit_keys.SCALE_OPTIONS:
        layout.prop(op, 'pivot', expand=True)
        if op.pivot == 'CUSTOM':
            layout.prop(op, 'custom_frame')
    layout.label(text=f"{iface('Time Pivot')}  {_pivot(op, signature):.9g}", translate=False)
    layout.label(text='Time only. Automatic handles on adjacent keys may change.')
    plans, issue = _plan(op, signature)
    if issue:
        layout.label(text=iface(issue), translate=False, icon='INFO' if plans else 'ERROR')
    for row, changes in zip(signature[-1], plans):
        text = ', '.join(f'{a:.9g} → {b:.9g}' for _, a, b in changes[:3])
        if len(changes) > 3:
            text += ', …'
        layout.label(text=f'{row.path}[{row.index}] × {len(changes)}  ({text})', translate=False)


def apply(op, context, signature):
    from .translations import iface
    plans, issue = _plan(op, signature)
    if issue:
        op.report({'WARNING'}, iface(issue))
        return {'CANCELLED'}
    curves = {fc.as_pointer(): fc for fc in context.selected_editable_fcurves}
    rows = signature[-1]
    if any(row.pointer not in curves for row in rows):
        return {'CANCELLED'}
    touched = []
    try:
        for row, changes in zip(rows, plans):
            if not any(a != b for _, a, b in changes):
                continue
            keys = curves[row.pointer].keyframe_points
            touched.append((keys, row))
            for i, old, new in changes:
                if new != old:
                    keys[i].co_ui = (new, row.points[i][0][1])
            # Do not call FCurve.update(), which may reorder and deduplicate keys.
            keys.handles_recalc()
            if any(keys[i].co[0] != new for i, _, new in changes):
                raise ValueError('Key time changed unexpectedly')
    except (RuntimeError, ReferenceError, AttributeError, TypeError, ValueError, OverflowError):
        for keys, row in reversed(touched):
            for key, point in zip(keys, row.points):
                key.co, key.handle_left, key.handle_right = point[:3]
        op.report({'WARNING'}, iface('Could not scale key times. Original positions restored.'))
        return {'CANCELLED'}
    context.area.tag_redraw()
    return {'FINISHED'}
