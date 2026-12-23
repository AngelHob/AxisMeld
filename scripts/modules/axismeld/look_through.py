# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Settings for looking down a selected object's local negative Z in one view."""

from math import isfinite

import bpy
from bpy.props import FloatProperty, StringProperty

from . import menubar_runtime, panel_views
from .translations import iface


def object_target(context):
    # Existing cameras retain their own projection and clipping settings.
    from bl_ui.space_axismeld_layout import is_maya
    from . import view_bookmarks

    view, obj = context.space_data, context.active_object
    if (context.mode != 'OBJECT' or not obj or obj.type == 'CAMERA' or
            getattr(context.area, 'type', None) != 'VIEW_3D' or not is_maya(context) or
            not view_bookmarks.available(view) or view.local_view or view.region_3d.use_clip_planes or
            getattr(view, 'mirror_xr_session', False) or tuple(context.selected_objects) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    basis = obj.matrix_world.to_3x3()
    if not all(isfinite(v) for row in obj.matrix_world for v in row) or abs(basis.determinant()) < 1e-12:
        return None
    return obj


def can_set(context):
    return (object_target(context) is not None and
            not any(context.space_data.is_property_readonly(prop) for prop in ('clip_start', 'clip_end')))


def _snapshot(context):
    if not can_set(context):
        return None
    view, obj = context.space_data, context.active_object
    return (obj.session_uid, obj.name, view.as_pointer(), context.workspace.session_uid,
            view.region_3d.as_pointer(), view.region_3d.view_perspective, view.use_local_camera,
            view.camera.session_uid if view.camera else 0, panel_views._values(view, False))


class VIEW3D_OT_axismeld_look_through_options(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_look_through_options'
    bl_label = 'Look Through Selected Options'
    bl_description = 'Adjust viewport clipping for a selected light or object. Camera data stays unchanged'
    bl_options = {'INTERNAL'}

    target_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source_panel: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    near: FloatProperty(name='Near Clip Plane', min=1e-6, precision=5, subtype='DISTANCE', options={'SKIP_SAVE'})
    far: FloatProperty(name='Far Clip Plane', min=1e-6, precision=5, subtype='DISTANCE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return can_set(context)

    def invoke(self, context, _event):
        from bl_ui import space_axismeld_dock as dock
        self._source = menubar_runtime.source_token(context)
        self._state = _snapshot(context)
        if (not self._source or not self._state or
                (self.target_uid and self.target_uid != str(self._state[0])) or
                (self.source_panel and self.source_panel != dock._panel_token(context, context.area))):
            return {'CANCELLED'}
        self.near, self.far = self._state[-1]
        return context.window_manager.invoke_props_dialog(
            self, width=430, title=iface(self.bl_label), confirm_text=iface('Look Through'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._state[1], icon='OBJECT_DATA', translate=False)
        layout.prop(self, 'near')
        layout.prop(self, 'far')
        if self.far < self.near + .001:
            layout.label(text='Keep the far plane at least 0.001 beyond the near plane.', icon='ERROR')
        layout.label(text='These values stay with this viewport in perspective view.', icon='INFO')
        layout.label(text='Existing cameras and scene rendering are unchanged.')

    def execute(self, context):
        from bl_ui import space_axismeld_dock as dock
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner:
            return {'CANCELLED'}
        self._source = ''
        if (not all(map(isfinite, (self.near, self.far))) or self.far <= self.near or
                self.far < self.near + .001):
            self.report({'WARNING'}, iface('Keep the far plane at least 0.001 beyond the near plane.'))
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            ctx = bpy.context
            if _snapshot(ctx) != self._state:
                self.report({'WARNING'}, iface('Object or viewport changed. Open the options again.'))
                return {'CANCELLED'}
            view = ctx.space_data
            try:
                panel_views._write(view, False, (self.near, self.far))
                if (panel_views._values(view, False) == (self.near, self.far) and
                        'FINISHED' in dock.look_through_selected(ctx)):
                    ctx.area.tag_redraw()
                    return {'FINISHED'}
            except (RuntimeError, TypeError, ValueError) as exc:
                self.report({'WARNING'}, str(exc))
            panel_views._write(view, False, self._state[-1])
            return {'CANCELLED'}


classes = (VIEW3D_OT_axismeld_look_through_options,)
