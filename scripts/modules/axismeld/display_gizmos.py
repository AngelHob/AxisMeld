# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Set one group of existing gizmo switches in the originating viewport."""
import bpy
from bpy.props import BoolProperty, EnumProperty

from .gizmo_entries import MODES, SPECS
from .translations import iface


_PROPERTIES = {
    'LIGHT': ('show_gizmo_light_size', 'show_gizmo_light_look_at'),
    'CAMERA': ('show_gizmo_camera_lens', 'show_gizmo_camera_dof_distance'),
}


def _available(context):
    area = context.area
    view = context.space_data
    return bool(area and area.type == 'VIEW_3D' and view and area.spaces.active == view and
                context.mode in MODES and context.screen and context.screen.is_editable)


def _set_flags(operator, view, values):
    previous = {name: getattr(view, name) for name in values}
    try:
        for name, value in values.items():
            if previous[name] != value:
                setattr(view, name, value)
    except (AttributeError, RuntimeError, TypeError):
        for name, value in previous.items():
            if getattr(view, name) != value:
                setattr(view, name, value)
        operator.report({'WARNING'}, iface('Could not change viewport manipulators'))
        return {'CANCELLED'}
    return {'FINISHED'}


class VIEW3D_OT_axismeld_display_gizmos(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_display_gizmos'
    bl_label = 'Viewport Manipulators'
    bl_options = {'INTERNAL'}

    kind: EnumProperty(items=(('LIGHT', 'Light', ''), ('CAMERA', 'Camera', '')),
                       options={'SKIP_SAVE'})
    show: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _available(context)

    def execute(self, context):
        if not all(self.properties.is_property_set(key) for key in ('kind', 'show')):
            return {'CANCELLED'}
        view = context.space_data
        names = _PROPERTIES[self.kind]
        if _set_flags(self, view, dict.fromkeys(names, self.show)) != {'FINISHED'}:
            return {'CANCELLED'}
        if self.show and not (view.show_gizmo and view.show_gizmo_context):
            self.report({'INFO'}, iface('Manipulator settings enabled. Turn on Gizmos and Context Gizmos '
                                        'in this viewport to see them.'))
        return {'FINISHED'}


# The native switches are per viewport and per kind, not per camera datablock.
_CONTROL_FIELDS = {
    'PERSP': (('lens', 'Camera Lens'), ('focus', 'Focus Distance')),
    'ORTHO': (('lens', 'Orthographic Scale'), ('focus', 'Focus Distance')),
    'SPOT': (('size', 'Spot Size'), ('aim', 'Light Direction')),
    'AREA': (('size', 'Area Size'), ('aim', 'Light Direction')),
    'POINT': (('size', 'Light Radius'),),
    'SUN': (('aim', 'Light Direction'),),
}
_CONTROL_NAMES = dict(zip(('lens', 'focus', 'size', 'aim'), _PROPERTIES['CAMERA'] + _PROPERTIES['LIGHT']))


def _control_target(context):
    if not _available(context) or context.mode != 'OBJECT':
        return None
    obj = context.active_object
    if (not obj or obj.type not in _PROPERTIES or not obj.data or not obj.data.is_editable or
            obj.data.type not in _CONTROL_FIELDS or obj.hide_select or
            not obj.select_get(view_layer=context.view_layer) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None
    return obj


def _control_state(context):
    obj = _control_target(context)
    if not obj:
        return None
    view = context.space_data
    values = tuple((key, getattr(view, _CONTROL_NAMES[key])) for key, _ in _CONTROL_FIELDS[obj.data.type])
    return (context.workspace.session_uid, view.as_pointer(), obj.session_uid, obj.data.session_uid,
            obj.name, obj.data.type, view.show_gizmo and view.show_gizmo_context,
            obj.type == 'CAMERA' and not obj.data.show_limits, values)


class VIEW3D_OT_axismeld_camera_light_controls(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_camera_light_controls'
    bl_label = 'Camera or Light Handles'
    bl_options = {'INTERNAL'}

    lens: BoolProperty(options={'SKIP_SAVE'})
    focus: BoolProperty(options={'SKIP_SAVE'})
    size: BoolProperty(options={'SKIP_SAVE'})
    aim: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _control_target(context) is not None

    def invoke(self, context, event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        self._original = _control_state(context)
        if not self._source or not self._original:
            return {'CANCELLED'}
        for key, value in self._original[-1]:
            setattr(self, key, value)
        return context.window_manager.invoke_props_dialog(self, width=365)

    def draw(self, context):
        label, kind, visible, no_limits = self._original[4:8]
        column = self.layout.column(align=True)
        column.label(text=label, icon='CAMERA_DATA' if kind in {'PERSP', 'ORTHO'} else 'LIGHT_DATA',
                     translate=False)
        column.label(text='Applies to this type in the current viewport')
        for key, caption in _CONTROL_FIELDS[kind]:
            column.prop(self, key, text=caption)
        if no_limits and self.focus:
            column.label(text='Focus handle needs camera limits enabled', icon='INFO')
        if not visible:
            column.label(text='Gizmos or Context Gizmos are off', icon='INFO')

    def execute(self, context):
        from . import menubar_runtime
        original = getattr(self, '_original', None)
        if not original:
            return {'CANCELLED'}
        self._original = None
        source = menubar_runtime._from_token(context, self._source, True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            if _control_state(ctx) != original:
                self.report({'WARNING'}, iface('Source or selection changed. Reopen the command.'))
                return {'CANCELLED'}
            return _set_flags(self, ctx.space_data, {
                _CONTROL_NAMES[key]: getattr(self, key) for key, _ in original[-1]})


COMMAND_POLLS = {spec.id: _available for spec in SPECS}
classes = (VIEW3D_OT_axismeld_display_gizmos, VIEW3D_OT_axismeld_camera_light_controls)
