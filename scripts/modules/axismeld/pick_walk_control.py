# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Move an edit-point selection by one index on its own parameter grid."""

import bpy

from . import context_view
from .commands import PRESET_NAME
from .control_walk_bindings import DIRECTIONS, OPS, owns_event


_TYPES = {'CURVE': 'curve', 'SURFACE': 'surf', 'LATTICE': 'lattice'}
_ERRORS = (AttributeError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError)


def _source(context, direction):
    from bl_ui.space_axismeld_layout import is_maya_panel

    obj, view = context.edit_object, context.space_data
    if (direction not in DIRECTIONS or not obj or obj.type not in _TYPES or
            context.mode != 'EDIT_' + obj.type or context.active_object != obj or
            getattr(context.area, 'type', '') != 'VIEW_3D' or context.area.spaces.active != view or
            getattr(context.region, 'type', '') != 'WINDOW' or not context.region_data or
            not is_maya_panel(context) or not view.overlay.show_overlays or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            obj.hide_select or not obj.data.is_editmode or obj.data.users != 1 or
            any(item.library or item.override_library or not item.is_editable for item in (obj, obj.data)) or
            not getattr(view, 'show_object_viewport_' + _TYPES[obj.type]) or
            not getattr(view, 'show_object_select_' + _TYPES[obj.type]) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            context_view.camera_hidden(context, obj) or tuple(context.objects_in_mode) != (obj,)):
        return None
    if obj.type == 'LATTICE':
        if not view.axismeld_lattice_points or not bpy.ops.lattice.select_all.poll():
            return None
    elif (direction in {'IN', 'OUT'} or (obj.type == 'CURVE' and direction not in {'LEFT', 'RIGHT'}) or
          (obj.type == 'SURFACE' and not view.axismeld_surface_cvs) or
          not bpy.ops.curve.select_all.poll()):
        return None
    return obj


def run(context, direction):
    try:
        if not _source(context, direction):
            return {'PASS_THROUGH'}
        result = bpy.ops.view3d.axismeld_control_walk('EXEC_DEFAULT', False, direction=direction)
    except _ERRORS:
        return {'CANCELLED'}
    return {'PASS_THROUGH'} if 'PASS_THROUGH' in result else result


class _ControlWalk:
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return (context.mode in {'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'} and
                getattr(context.area, 'type', '') == 'VIEW_3D' and
                getattr(context.region, 'type', '') == 'WINDOW' and
                (cls.direction not in {'IN', 'OUT'} or context.mode == 'EDIT_LATTICE'))

    def invoke(self, context, event):
        if not owns_event(context, self.direction, event):
            return {'PASS_THROUGH'}
        return run(context, self.direction)

    def execute(self, context):
        result = run(context, self.direction)
        return {'CANCELLED'} if 'PASS_THROUGH' in result else result


def draw_depth(layout, context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    if (context.mode == 'EDIT_LATTICE' and is_maya_panel(context) and
            getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME):
        group = layout.column(align=True)
        group.operator_context = 'EXEC_REGION_WIN'
        group.operator(OPS['IN'])
        group.operator(OPS['OUT'])


# Separate command names keep all six rows searchable and independently remappable.
classes = tuple(
    type('VIEW3D_OT_axismeld_walk_control_' + direction.lower(), (_ControlWalk, bpy.types.Operator),
         {'__module__': __name__, 'direction': direction, 'bl_idname': OPS[direction], 'bl_label': title})
    for direction, (_, title) in DIRECTIONS.items()
)
