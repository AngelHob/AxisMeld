# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicit Mesh Tools entry from one selected Object into a named sculpt brush."""

import bpy
from bpy.props import StringProperty

from . import object_sculpt, property_navigation, sculpt_brushes
from .translations import iface


def _target(context):
    obj = context.active_object
    if not (context.mode == 'OBJECT' and obj and obj.select_get(view_layer=context.view_layer)
            and object_sculpt.allowed(context, obj)):
        return False, 'Select one local, unshared mesh without modifiers, shape keys, face sets or dynamic topology'
    if not object_sculpt.can_replace_brush(context):
        return False, 'Enter Sculpt Mode manually to keep your custom brush'
    if not bpy.ops.sculpt.sculptmode_toggle.poll():
        return False, 'Sculpt Mode is unavailable in this view'
    return True, ''


def available(context, command, *, cache=None):
    body = sculpt_brushes.OPTIONS.get(command, command)
    if body not in sculpt_brushes.BRUSHES:
        return False, 'Unknown AxisMeld command'
    if cache is None:
        ok, reason = _target(context)
    else:
        if _target not in cache:
            cache[_target] = _target(context)
        ok, reason = cache[_target]
    if ok and body != command:
        return property_navigation.menu_panel(context, 'TOOL', hotbox=True)
    return ok, reason


class AXISMELD_OT_sculpt_entry(bpy.types.Operator):
    bl_idname = 'axismeld.sculpt_entry'
    bl_label = 'Enter Sculpt Mode and Activate Brush'
    bl_description = 'Enter Sculpt Mode on the selected mesh and activate the requested brush'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(context.mode == 'OBJECT' and context.area and context.area.type == 'VIEW_3D' and
                    context.region and context.region.type == 'WINDOW')

    def execute(self, context):
        ok, reason = available(context, self.command)
        if not ok:
            self.report({'WARNING'}, iface(reason))
            return {'CANCELLED'}
        body = sculpt_brushes.OPTIONS.get(self.command, self.command)
        return object_sculpt.run(context, context.active_object, self, options=body != self.command,
                                 brush_command=body)


def run(context, command):
    if command not in sculpt_brushes.BRUSHES and command not in sculpt_brushes.OPTIONS:
        return {'CANCELLED'}
    if not bpy.ops.axismeld.sculpt_entry.poll():
        return {'CANCELLED'}
    return bpy.ops.axismeld.sculpt_entry('EXEC_DEFAULT', True, command=command)


classes = (AXISMELD_OT_sculpt_entry,)
