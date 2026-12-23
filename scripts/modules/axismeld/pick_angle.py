# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Set the source viewport's linked-face threshold without changing the pick mode."""

from math import degrees, isfinite, radians

import bpy
from bpy.props import BoolProperty, FloatProperty

from . import selection_constraints
from .commands import PRESET_NAME


_ANGLE = selection_constraints.PICK_ROWS['angle']
COMMAND = _ANGLE + '.options'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def available(context, command, *, cache=None):
    from bl_ui.space_axismeld_layout import is_maya_panel

    try:
        if (command == COMMAND and is_maya_panel(context) and
                not context.preferences.view.use_axismeld_blender_ui and
                context.window_manager.keyconfigs.active.name == PRESET_NAME and
                context.window.scene == context.scene and context.window.view_layer == context.view_layer and
                context.area.type == 'VIEW_3D' and context.area.spaces.active == context.space_data and
                context.region.type == 'WINDOW' and not context.window_manager.is_interface_locked):
            if not hasattr(context.space_data, 'axismeld_pick_angle'):
                return False, 'This gesture requires the matching AxisMeld interaction build.'
            return selection_constraints.available(context, _ANGLE)
    except _ERRORS:
        pass
    return False, 'Use a Maya 3D viewport with the AxisMeld keymap.'


def _source(context):
    try:
        if available(context, COMMAND)[0]:
            return (context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
                    context.scene.session_uid, context.view_layer.as_pointer(), context.area.as_pointer(),
                    context.region.as_pointer(), context.space_data.as_pointer(), context.space_data.axismeld_pick_angle,
                    context.space_data.axismeld_isolate_session, context.edit_object.session_uid,
                    tuple(sorted((obj.session_uid, obj.data.session_uid) for obj in context.objects_in_mode)))
    except _ERRORS:
        pass
    return None


def run(context, command):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    source = _source(context) if command == COMMAND else None
    if not source:
        return {'CANCELLED'}

    def open_options(ctx, _token):
        if source != _source(ctx):
            return {'CANCELLED'}
        return bpy.ops.mesh.axismeld_pick_angle('INVOKE_DEFAULT', False)

    return _after_hotbox_release(context, open_options, defer=True)


def _manual(self, _context):
    self.follow = False


class MESH_OT_axismeld_pick_angle(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_pick_angle'
    bl_label = 'Linked Face Angle'
    bl_options = {'INTERNAL'}

    angle: FloatProperty(min=0.0, max=180.0, precision=3, update=_manual, options={'SKIP_SAVE'})
    follow: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t

        self._origin = _source(context)
        if not self._origin:
            return {'CANCELLED'}
        value = context.space_data.axismeld_pick_angle
        last = context.window_manager.operator_properties_last('mesh.faces_select_linked_flat')
        self._native = min(180.0, degrees(last.sharpness)) if last else 1.0
        self.angle = self._native if value < 0 else degrees(value)
        self.follow = value < 0
        return context.window_manager.invoke_props_dialog(
            self, width=340, title=_t(context, 'Linked Face Angle · This View', '相连面角度 · 当前视区'),
            confirm_text=_t(context, 'Apply', '应用'), translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t

        self.layout.prop(self, 'angle', text=_t(context, 'Angle (°)', '角度 (°)'), translate=False)
        label = _t(context, 'Follow Select Linked Flat Faces', '跟随“选择相连平面”')
        self.layout.prop(self, 'follow', text=f'{label}  ({self._native:.3f}°)', translate=False)

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t

        if (not getattr(self, '_origin', None) or self._origin != _source(context) or
                not isfinite(self.angle)):
            self.report({'WARNING'}, _t(context, 'View or settings changed. Reopen the menu.',
                                        '视区或设置已变化，请重新打开菜单。'))
            return {'CANCELLED'}
        context.space_data.axismeld_pick_angle = -1.0 if self.follow else radians(self.angle)
        context.area.tag_redraw()
        return {'FINISHED'}


classes = (MESH_OT_axismeld_pick_angle,)
