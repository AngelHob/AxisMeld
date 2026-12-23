# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed position or orientation edits for a single shared object origin."""

from math import isfinite

import bpy
from bpy.props import EnumProperty

from . import bake_pivot, match_pivots, menubar_runtime
from .translations import iface


def _axes():
    return EnumProperty(name='World Axes', items=(('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', '')),
                        options={'ENUM_FLAG', 'SKIP_SAVE'}, default={'X', 'Y', 'Z'})


def _position(context, operator, obj, reference):
    point = obj.matrix_world.translation.copy()
    for i, axis in enumerate('XYZ'):
        if axis in operator.axes:
            point[i] = reference[i]
    if point == obj.matrix_world.translation:
        operator.report({'INFO'}, iface('Choose an axis with a different pivot position'))
        return {'CANCELLED'}
    cursor = context.scene.cursor
    saved = cursor.location.copy()
    with context.temp_override(object=obj, active_object=obj, selected_objects=[obj],
                               selected_editable_objects=[obj]):
        if not bpy.ops.object.origin_set.poll():
            return {'CANCELLED'}
        try:
            cursor.location = point
            return bpy.ops.object.origin_set('EXEC_DEFAULT', False, type='ORIGIN_CURSOR')
        finally:
            cursor.location = saved


def _position_ui(layout, operator):
    layout.label(text='World Axes')
    layout.row(align=True).prop(operator, 'axes', expand=True)
    layout.label(text='Rotation and scale share one origin. Geometry stays in place.')
    layout.label(text='Local vertex coordinates and object location will change.')


def _confirm(operator, context):
    stamp = getattr(operator, '_stamp', None)
    operator._stamp = None
    if not stamp:
        return {'CANCELLED'}
    source = menubar_runtime._from_token(context, operator._token, True)
    if source and context.workspace.session_uid == operator._workspace:
        with menubar_runtime._override(source):
            state = operator.snapshot(bpy.context)
            if state == stamp:
                return operator.apply_choice(bpy.context, state)
    operator.report({'WARNING'}, iface('Pivot source or reference changed. Reopen the options.'))
    return {'CANCELLED'}


def _dialog(operator, context):
    operator._token = menubar_runtime.source_token(context)
    operator._workspace = context.workspace.session_uid
    operator._stamp = operator.snapshot(context)
    if not operator._stamp or not menubar_runtime._from_token(context, operator._token, True):
        operator.report({'WARNING'}, iface('Choose independent static meshes and a different pivot reference'))
        return {'CANCELLED'}
    return context.window_manager.invoke_props_dialog(
        operator, width=500, title=iface(operator.bl_label), confirm_text=iface('Apply'), translate=False)


class TRANSFORM_OT_axismeld_match_pivots_options(bpy.types.Operator):
    bl_idname = 'transform.axismeld_match_pivots_options'
    bl_label = 'Match Pivot Position Options'
    bl_options = {'INTERNAL', 'UNDO'}

    axes: _axes()

    @classmethod
    def poll(cls, context):
        return match_pivots._pair(context) is not None

    def snapshot(self, context):
        result = match_pivots._snapshot(context)
        return result[0] if result else None

    def invoke(self, context, event):
        return _dialog(self, context)

    def draw(self, context):
        _, moving, target = self._stamp
        self.layout.label(text=moving[2] + '    →    ' + target[2], translate=False)
        _position_ui(self.layout, self)

    def execute(self, context):
        return _confirm(self, context)

    def apply_choice(self, context, state):
        moving, target = match_pivots._pair(context)
        return _position(context, self, moving, target.matrix_world.translation)


def _cursor_target(context):
    if context.tool_settings.transform_pivot_point != 'CURSOR':
        return None
    obj = bake_pivot._mesh_target(context)
    cursor = context.scene.cursor.location
    if obj and all(map(isfinite, cursor)) and obj.matrix_world.translation != cursor:
        return obj
    return None


class TRANSFORM_OT_axismeld_bake_pivot_options(bpy.types.Operator):
    bl_idname = 'transform.axismeld_bake_pivot_options'
    bl_label = 'Bake Pivot Options'
    bl_options = {'INTERNAL', 'UNDO'}

    axes: _axes()
    mode: EnumProperty(name='Bake', items=(
        ('ORIENTATION', 'Custom Tool Orientation', ''),
        ('POSITION', '3D Cursor Pivot Position', '')),
        default='ORIENTATION', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bake_pivot._target(context) is not None or _cursor_target(context) is not None

    def snapshot(self, context):
        orientation = bake_pivot._snapshot(context)
        obj = _cursor_target(context)
        position = None
        if obj and (orientation or bake_pivot._independent(context, obj)):
            world = tuple(tuple(row) for row in obj.matrix_world)
            if all(isfinite(x) for row in world for x in row):
                position = (obj.session_uid, obj.data.session_uid, obj.name, world,
                            tuple(context.scene.cursor.location))
        if orientation or position:
            return orientation, position
        return None

    def invoke(self, context, event):
        self.mode = 'POSITION' if _cursor_target(context) is not None else 'ORIENTATION'
        return _dialog(self, context)

    def draw(self, context):
        orientation, position = self._stamp
        layout = self.layout
        layout.label(text=orientation[3] if orientation else position[2], translate=False, icon='OBJECT_DATA')
        row = layout.row(align=True)
        for key, stamp in (('ORIENTATION', orientation), ('POSITION', position)):
            cell = row.row(align=True)
            cell.enabled = bool(stamp)
            cell.prop_enum(self, 'mode', key)
        if not position:
            layout.label(text='Position requires a distinct 3D Cursor set as the transform pivot.')
        if not orientation:
            layout.label(text='Orientation requires a different named W/E/R tool orientation.')
        if self.mode == 'POSITION' and position:
            _position_ui(layout, self)
        elif orientation:
            layout.label(text=orientation[5], translate=False, icon='ORIENTATION_LOCAL')
            layout.label(text='Origin position and world geometry stay in place.')
            layout.label(text='Rotation channels and local vertex coordinates will change.')
        layout.label(text='Generated/Object coordinates and local attributes may change.', icon='ERROR')

    def execute(self, context):
        return _confirm(self, context)

    def apply_choice(self, context, state):
        orientation, position = state
        if self.mode == 'POSITION' and position:
            return _position(context, self, context.active_object, position[-1])
        if self.mode == 'ORIENTATION' and orientation:
            return bpy.ops.transform.axismeld_bake_pivot_axis('EXEC_DEFAULT', False, axismeld_pivot_owner=orientation[1])
        return {'CANCELLED'}


COMMAND_POLLS = {
    'transform.match_pivots.options': TRANSFORM_OT_axismeld_match_pivots_options.poll,
    'transform.bake_pivot.options': TRANSFORM_OT_axismeld_bake_pivot_options.poll,
}
classes = (TRANSFORM_OT_axismeld_match_pivots_options, TRANSFORM_OT_axismeld_bake_pivot_options)
