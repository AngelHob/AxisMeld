# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Align selected static meshes using Blender's high-quality world bounds."""

from math import fsum, isfinite

import bpy
from bpy.props import EnumProperty

from . import menubar_runtime
from .translations import iface


def _selection(context):
    settings = context.tool_settings
    undo = context.preferences.edit
    if (context.mode != 'OBJECT' or getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            not context.scene.is_editable or context.window_manager.is_interface_locked or
            context.screen.is_animation_playing or settings.use_keyframe_insert_auto or
            settings.use_transform_data_origin or not undo.use_global_undo or not undo.undo_steps):
        return ()
    objects = tuple(context.selected_objects)
    active = context.active_object
    if len(objects) < 2 or active not in objects:
        return ()
    for obj in objects:
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.data.is_editmode or not obj.data.vertices or
                obj.data.shape_keys or obj.parent or obj.constraints or obj.modifiers or
                obj.instance_type != 'NONE' or obj.rigid_body or obj.rigid_body_constraint or
                obj.is_property_readonly('location') or
                any(item.library or item.override_library or item.animation_data or not item.is_editable
                    for item in (obj, obj.data))):
            return ()
    return (active, *sorted((obj for obj in objects if obj != active), key=lambda obj: obj.session_uid))


def available(context):
    return bool(_selection(context))


def _snapshot(context):
    from bl_operators.object_align import worldspace_bounds_from_object_data

    context.view_layer.update()
    objects = _selection(context)
    if not objects or not set(objects).issubset(context.selectable_objects):
        return None, ()
    selected = set(objects)
    if (any(obj.parent in selected for obj in bpy.data.objects) or
            any(tuple(obj.users_scene) != (context.scene,) for obj in objects)):
        return None, ()
    graph = context.evaluated_depsgraph_get()
    rows = []
    for obj in objects:
        matrix = tuple(value for row in obj.matrix_world for value in row)
        if not all(map(isfinite, matrix)):
            return None, ()
        a, b = worldspace_bounds_from_object_data(graph, obj)
        if not all(map(isfinite, (*a, *b))):
            return None, ()
        # Blender returns (left, front, up), (right, back, down).
        bounds = tuple((min(x, y), (x + y) * .5, max(x, y)) for x, y in zip(a, b))
        rows.append((obj.session_uid, obj.data.session_uid, obj.name, tuple(obj.location),
                     tuple(obj.lock_location), matrix, bounds))
    return (context.workspace.session_uid, context.scene.session_uid, tuple(rows)), objects


def _apply(operator, objects, rows):
    axes = [i for i, axis in enumerate('XYZ') if axis in operator.axes]
    if not axes:
        operator.report({'WARNING'}, iface('Choose at least one world axis'))
        return {'CANCELLED'}
    side = ('MIN', 'CENTER', 'MAX').index(operator.side)
    fixed = operator.reference == 'ACTIVE'
    offsets = [tuple(row[-1][i][side] for i in axes) for row in rows]
    reference = offsets[0] if fixed else tuple(fsum(values) / len(rows) for values in zip(*offsets))
    changes = []
    for obj, positions in zip(objects, offsets):
        if fixed and obj == objects[0]:
            continue
        for axis, position, target in zip(axes, positions, reference):
            if obj.lock_location[axis]:
                operator.report({'WARNING'}, iface('A moving object is locked on a chosen axis'))
                return {'CANCELLED'}
            old = obj.location[axis]
            new = old + (target - position)
            if not isfinite(new) or abs(new) > 3.402823466e38:
                return {'CANCELLED'}
            if new != old:
                changes.append((obj, axis, old, new))
    if not changes:
        operator.report({'INFO'}, iface('Objects already aligned'))
        return {'CANCELLED'}
    applied = []
    try:
        for obj, axis, old, new in changes:
            obj.location[axis] = new
            applied.append((obj, axis, old))
    except (RuntimeError, TypeError, ValueError, OverflowError) as error:
        for obj, axis, old in reversed(applied):
            obj.location[axis] = old
        operator.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


class TRANSFORM_OT_axismeld_align_objects_options(bpy.types.Operator):
    bl_idname = 'transform.axismeld_align_objects_options'
    bl_label = 'Align Objects Options'
    bl_options = {'UNDO', 'INTERNAL'}

    side: EnumProperty(name='Align Mode', items=(
        ('MIN', 'Minimum', ''), ('CENTER', 'Centers', ''), ('MAX', 'Maximum', '')),
        default='CENTER', options={'SKIP_SAVE'})
    reference: EnumProperty(name='Align To', items=(
        ('ACTIVE', 'Active Object (Fixed)', 'Keep the active object in place'),
        ('AVERAGE', 'Average of Matching Positions', 'Average the chosen side or center of each selected mesh')),
        default='ACTIVE', options={'SKIP_SAVE'})
    axes: EnumProperty(name='World Axes', items=(('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', '')),
                       default={'X'}, options={'ENUM_FLAG', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context)

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        self._state, _objects = _snapshot(context)
        if not self._state or not menubar_runtime._from_token(context, self._token, True):
            self.report({'WARNING'}, iface('Select independent static meshes in one scene'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=iface(self.bl_label), confirm_text=iface('Align'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'reference')
        if self.reference == 'ACTIVE':
            layout.label(text=self._state[-1][0][2], translate=False, icon='OBJECT_DATA')
        else:
            layout.label(text='All selected objects may move, including the active object.', icon='INFO')
        layout.label(text='Align Mode')
        layout.row(align=True).prop(self, 'side', expand=True)
        layout.label(text='World Axes')
        layout.row(align=True).prop(self, 'axes', expand=True)

    def execute(self, context):
        state = getattr(self, '_state', None)
        if not state:
            return {'CANCELLED'}
        self._state = None
        source = menubar_runtime._from_token(context, self._token, True)
        if source:
            with menubar_runtime._override(source):
                current, objects = _snapshot(bpy.context)
                if current == state:
                    return _apply(self, objects, state[-1])
        self.report({'WARNING'}, iface('Source, selection or bounds changed. Reopen Align Objects.'))
        return {'CANCELLED'}


COMMAND_POLLS = {'transform.align.options': available}
classes = (TRANSFORM_OT_axismeld_align_objects_options,)
