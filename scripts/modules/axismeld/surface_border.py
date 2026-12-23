# SPDX-License-Identifier: GPL-2.0-or-later
"""One NURBS patch, four independent open sides, one native selection update."""

import bpy
from bpy.props import BoolProperty


def _patch(context, *, allow_closed=False, allow_hidden=False):
    view = context.space_data
    obj = context.edit_object
    if (context.mode != 'EDIT_SURFACE' or not obj or obj.type != 'SURFACE' or
            obj != context.active_object or not obj.data.is_editable or
            not view or view.type != 'VIEW_3D' or not view.overlay.show_overlays or
            not view.show_object_viewport_surf or not view.show_object_select_surf or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            tuple(context.objects_in_mode) != (obj,) or len(obj.data.splines) != 1):
        return None
    if not getattr(view, 'axismeld_surface_cvs', True):
        from bl_ui.space_axismeld_layout import is_maya
        from .commands import PRESET_NAME
        config = context.window_manager.keyconfigs.active
        if config and config.name == PRESET_NAME and is_maya(context) and not context.screen.show_fullscreen:
            return None
    row = obj.data.splines[0]
    if (row.type != 'NURBS' or (row.hide and not allow_hidden) or row.point_count_u < 2 or row.point_count_v < 2 or
            (not allow_closed and row.use_cyclic_u and row.use_cyclic_v)):
        return None
    return (obj.session_uid, obj.data.session_uid, row.as_pointer(), row.points[0].as_pointer(),
            row.point_count_u, row.point_count_v, row.use_cyclic_u, row.use_cyclic_v)


class VIEW3D_OT_axismeld_m3_surface_border(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_m3_surface_border'
    bl_label = 'Surface Border'
    bl_description = 'Select visible control points along open NURBS surface borders'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})
    first_u: BoolProperty(name='First U', default=True, options={'SKIP_SAVE'})
    last_u: BoolProperty(name='Last U', default=True, options={'SKIP_SAVE'})
    first_v: BoolProperty(name='First V', default=True, options={'SKIP_SAVE'})
    last_v: BoolProperty(name='Last V', default=True, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _patch(context) is not None and bpy.ops.curve.axismeld_surface_border.poll()

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        self._original = _patch(context)
        if not self._source or not self._original:
            return {'CANCELLED'}
        self.first_u = self.last_u = not self._original[-2]
        self.first_v = self.last_v = not self._original[-1]
        return context.window_manager.invoke_props_dialog(self, width=300)

    def draw(self, _context):
        for axis, cyclic in zip(('u', 'v'), self._original[-2:]):
            row = self.layout.row(align=True)
            row.enabled = not cyclic
            row.prop(self, 'first_' + axis)
            row.prop(self, 'last_' + axis)

    def execute(self, context):
        if not self.show_options:
            return bpy.ops.curve.axismeld_surface_border(
                'EXEC_DEFAULT', False, first_u=True, last_u=True, first_v=True, last_v=True)
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if source is None:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            if _patch(bpy.context) != self._original:
                self.report({'WARNING'}, 'The edited surface changed. Reopen Surface Border.')
                return {'CANCELLED'}
            return bpy.ops.curve.axismeld_surface_border(
                'EXEC_DEFAULT', False, first_u=self.first_u, last_u=self.last_u,
                first_v=self.first_v, last_v=self.last_v)


classes = (VIEW3D_OT_axismeld_m3_surface_border,)
