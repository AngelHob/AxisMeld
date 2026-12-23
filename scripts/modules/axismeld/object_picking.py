# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Viewport object picking presets using the native type restrictions."""

import bpy
from bpy.props import EnumProperty
from bpy.types import Operator

from .modeling_common import PICKING_PRESETS

COMMANDS = {'selection.pick_' + key.lower(): key for key in PICKING_PRESETS}
_history = {}


def _view(context):
    view = context.space_data
    if context.mode == 'OBJECT' and getattr(view, 'type', '') == 'VIEW_3D':
        return view
    return None


def _read(view):
    return frozenset(name for name in _fields(view) if getattr(view, name))


def _fields(view):
    return tuple(name for name in view.bl_rna.properties.keys() if name.startswith('show_object_select_'))


def _mask(view, preset):
    kinds = PICKING_PRESETS[preset][1]
    return frozenset('show_object_select_' + kind for kind in kinds) if kinds else frozenset(_fields(view))


def _snapshot(context, view):
    key = (view.id_data.session_uid, context.area.as_pointer(), view.as_pointer())
    current = _read(view)
    record = _history.get(key)
    if record is not None and record[1] != current:
        # Native per-type edits supersede our old restore point.
        del _history[key]
        record = None
    return key, current, record


def current(view):
    """Read live RNA flags without creating a restore point or changing another viewport."""
    selected = _read(view)
    return next((key for key in PICKING_PRESETS if _mask(view, key) == selected), None)


def checked(context, preset):
    view = _view(context)
    return view is not None and _snapshot(context, view)[1] == _mask(view, preset)


def available(context, preset):
    view = _view(context)
    if view is None:
        return False
    _, current, record = _snapshot(context, view)
    if current == _mask(view, preset):
        return record is not None
    kinds = PICKING_PRESETS[preset][1]
    return not kinds or any(getattr(view, 'show_object_viewport_' + kind) for kind in kinds)


class VIEW3D_OT_axismeld_m3_object_picking(Operator):
    bl_idname = 'view3d.axismeld_m3_object_picking'
    bl_label = 'Object Picking'
    bl_options = {'INTERNAL'}

    preset: EnumProperty(
        items=[(key, label, '') for key, (label, _) in PICKING_PRESETS.items()],
        options={'SKIP_SAVE'},
    )

    def execute(self, context):
        if not self.properties.is_property_set('preset') or not available(context, self.preset):
            return {'CANCELLED'}
        view = context.space_data
        key, current, record = _snapshot(context, view)
        wanted = _mask(view, self.preset)
        original = record[0] if record else current
        target = original if wanted == current else wanted
        changes = current ^ target
        if any(view.is_property_readonly(name) for name in changes):
            return {'CANCELLED'}
        written = []
        try:
            for name in changes:
                setattr(view, name, name in target)
                written.append(name)
        except (AttributeError, RuntimeError, TypeError):
            for name in reversed(written):
                setattr(view, name, name in current)
            return {'CANCELLED'}
        if target == original:
            _history.pop(key, None)
        else:
            if len(_history) >= 128 and key not in _history:
                live = {(screen.session_uid, area.as_pointer(), space.as_pointer())
                        for screen in bpy.data.screens for area in screen.areas
                        for space in area.spaces if space.type == 'VIEW_3D'}
                for expired in _history.keys() - live:
                    del _history[expired]
            _history[key] = original, target
        context.area.tag_redraw()
        return {'FINISHED'}
