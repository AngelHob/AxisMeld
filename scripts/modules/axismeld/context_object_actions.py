# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object context actions after the caller has checked the captured target."""

import bpy

from . import modeling_adapter
from .object_modeling_hotbox import object_modeling_targets


BOUNDS = 'context.object.bounds'
PAINT_3D = 'context.object.paint_3d'
COMMANDS = frozenset({BOUNDS, PAINT_3D})


def _display_command(obj):
    return 'display.hide_bounds' if obj.display_type == 'BOUNDS' else 'display.bounds'


def available(context, command, *, cache=None):
    if command not in COMMANDS:
        return False, 'Unknown AxisMeld command'
    # Object Display processes the entire view-layer selection, even outside Local View.
    if cache is None:
        cache = {}
    if 'context_object_targets' not in cache:
        cache['context_object_targets'] = object_modeling_targets(context)
    targets = cache['context_object_targets']
    if len(targets) != 1:
        return False, 'Select a single editable mesh object'
    obj = targets[0]
    if command == BOUNDS:
        if obj.display_bounds_type != 'BOX' or obj.display_type not in {'TEXTURED', 'BOUNDS'}:
            return False, 'Requires Box bounds and Textured or Bounds display'
        return modeling_adapter.available(context, _display_command(obj))
    if not obj.data.polygons or obj.display_type not in {'SOLID', 'TEXTURED'}:
        return False, 'Texture Paint requires a mesh with faces and Solid or Textured display'
    if not bpy.ops.paint.texture_paint_toggle.poll():
        return False, 'Native operation is unavailable'
    return True, ''


def run(context, command):
    valid, reason = available(context, command)
    if not valid:
        raise ValueError(reason)
    if command == BOUNDS:
        return modeling_adapter.run(context, _display_command(context.active_object), invoke=False)
    return bpy.ops.paint.texture_paint_toggle('EXEC_DEFAULT', True)
