# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A workspace tool with no long-lived modal session or secondary undo stack."""

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty

from . import quad_dots, quad_guard, quad_preview, quad_stroke
from .translations import iface


class MESH_OT_axismeld_quad_hover(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_quad_hover'
    bl_label = 'Quad Draw Preview'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        try:
            if event.type in {'LEFT_ALT', 'RIGHT_ALT', 'WINDOW_DEACTIVATE'}:
                quad_preview.clear(context)
            else:
                quad_stroke.hover(context, event)
        except quad_guard.ERRORS:
            quad_preview.clear(context)
        return {'PASS_THROUGH'}


def _show_released_dots(context, event):
    # The stroke's picker predates the edit. Reproject the final mesh without
    # running hover planning or letting display errors affect the undo result.
    try:
        quad_stroke.position(context, event)
        obj = quad_guard.edit_object(context)
        quad_stroke._show(context, quad_guard.picker_for(context, obj, validate=False), {})
    except quad_guard.ERRORS:
        quad_preview.clear(context)


def _redraw_overlay(_props, context):
    if not context or not context.window_manager:
        return
    for win in context.window_manager.windows:
        if win.workspace == context.workspace:
            for area in win.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()


class MESH_OT_axismeld_quad_draw(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_quad_draw'
    bl_label = 'Quad Draw'
    bl_description = 'Click to drop dots. Shift-click to fill.'
    bl_options = {'UNDO', 'BLOCKING'}

    axismeld_confirm_on_switch: BoolProperty(default=True, options={'SKIP_SAVE', 'HIDDEN'})
    auto_weld: BoolProperty(name='Auto-weld', default=True)
    weld_tolerance: IntProperty(name='Weld Tolerance', min=0, max=64, soft_max=40, default=10, subtype='PIXEL')
    surface_offset: FloatProperty(name='Surface Offset', min=0.0, default=0.0, soft_max=0.1,
                                  subtype='DISTANCE', unit='LENGTH', precision=4,
                                  description='Offset projected points along the live mesh normal in world space')
    snap_to_backfaces: BoolProperty(name='Snap to Backfaces', default=True,
                                    description='Allow projection on the back side of a live face')
    wire_override: BoolProperty(name='Wireframe Overlay', default=False, update=_redraw_overlay)
    wire_color: FloatVectorProperty(name='Wireframe Color', size=3, subtype='COLOR',
                                    min=0.0, max=1.0, default=(0.15, 0.57, 1.0), update=_redraw_overlay)
    mesh_override: BoolProperty(name='Mesh Color', default=False, update=_redraw_overlay)
    mesh_color: FloatVectorProperty(name='Mesh Color', size=3, subtype='COLOR',
                                    min=0.0, max=1.0, default=(0.06, 0.28, 0.65), update=_redraw_overlay)
    mesh_alpha: FloatProperty(name='Mesh Alpha', min=0.0, max=1.0, default=0.35, subtype='FACTOR',
                              update=_redraw_overlay)
    extend_mode: EnumProperty(name='Extend', items=(
        ('EDGE', 'Edge', 'Extend one open edge', 0),
        ('LOOP', 'Loop', 'Extend a run of open edges up to the next corner', 1),
        ('BORDER', 'Border', 'Extend the connected border', 2),
    ), default='EDGE')
    relax_mode: EnumProperty(name='Relax', items=(
        ('AUTO', 'Auto-Lock', 'Lock the opposite group on the first brush contact', 0),
        ('INTERIOR', 'Interior Vertices', 'Keep borders fixed', 1),
        ('BORDER', 'Border Vertices', 'Relax along a single connected border', 2),
        ('ALL', 'All Vertices', 'Relax interior and border vertices', 3),
    ), default='AUTO')
    relax_radius: IntProperty(name='Relax Radius', min=2, max=600, default=42, subtype='PIXEL')
    relax_strength: FloatProperty(name='Relax Strength', min=0.01, max=1.0, default=0.35, subtype='FACTOR')
    strip_width: IntProperty(name='Quad Strip Width', min=2, max=600, soft_min=4, soft_max=200, default=32, subtype='PIXEL')
    fill_radius: IntProperty(name='Face Search Radius', min=8, max=1500, default=180, subtype='PIXEL')

    @classmethod
    def poll(cls, context):
        return bool(quad_guard.tool(context))

    def _begin(self, context, event, extend=False):
        self._stroke = quad_stroke.Stroke(context, event, extend)

    def invoke(self, context, event):
        self._stroke = None
        if event.alt or event.oskey or event.hyper or event.is_repeat or event.value != 'PRESS':
            return {'PASS_THROUGH'}
        try:
            if event.type == 'TAB':
                if event.shift or event.ctrl or not quad_guard.tab_free(context):
                    return {'PASS_THROUGH'}
                quad_guard.edit_object(context)
                self._waiting = context.window.as_pointer(), context.area.as_pointer(), context.region.as_pointer()
            elif event.type in {'LEFTMOUSE', 'MIDDLEMOUSE'}:
                self._begin(context, event)
            else:
                return {'PASS_THROUGH'}
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        except quad_guard.ERRORS as error:
            return self._abort(context, error)

    def _abort(self, context, error=None):
        quad_preview.clear(context)
        if self._stroke and self._stroke.mutated:
            self.report({'WARNING'}, iface('Quad Draw stopped during editing. Use Undo to restore the mesh.'))
            return {'FINISHED'}
        if error is not None:
            self.report({'WARNING'}, iface(str(error)))
        return {'CANCELLED'}

    def cancel(self, context):
        quad_preview.clear(context)

    def _tab(self, context, event):
        if (not quad_guard.tool(context) or self._waiting !=
                (context.window.as_pointer(), context.area.as_pointer(), context.region.as_pointer())):
            return self._abort(context)
        if event.type == 'TAB' and event.value == 'RELEASE':
            quad_preview.clear(context)
            if quad_guard.tab_free(context) and bpy.ops.wm.search_menu.poll():
                bpy.ops.wm.search_menu('INVOKE_DEFAULT')
            return {'CANCELLED'}
        if event.type in {'LEFTMOUSE', 'MIDDLEMOUSE'} and event.value == 'PRESS':
            self._begin(context, event, extend=True)
        elif event.type in {'RET', 'NUMPAD_ENTER'}:
            return self._abort(context)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        try:
            if event.type in {'ESC', 'RIGHTMOUSE', 'WINDOW_DEACTIVATE'} or event.alt:
                return self._abort(context)
            if self._stroke is None:
                return self._tab(context, event)
            if event.type == 'MOUSEMOVE':
                self._stroke.move(context, event)
            elif ((event.type == self._stroke.button and event.value == 'RELEASE') or
                  (event.type in {'RET', 'NUMPAD_ENTER'} and event.value == 'PRESS')):
                changed = self._stroke.confirm(context, event)
                _show_released_dots(context, event)
                return {'FINISHED'} if changed else {'CANCELLED'}
            return {'RUNNING_MODAL'}
        except quad_guard.ERRORS as error:
            return self._abort(context, error)


class MESH_OT_axismeld_quad_clear_dots(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_quad_clear_dots'
    bl_label = 'Clear Dots'
    bl_description = 'Remove only isolated dots still tracked in this editing session'
    bl_options = {'UNDO', 'INTERNAL'}

    def invoke(self, context, _event):
        try:
            obj = quad_guard.edit_object(context)
            bm = bmesh.from_edit_mesh(obj.data)
            if not quad_dots.clear(obj, bm):
                self.report({'INFO'}, iface('No tracked loose dots in this edit session'))
                return {'CANCELLED'}
            quad_preview.clear(context)
            quad_guard.refresh(obj, bm)
            return {'FINISHED'}
        except quad_guard.ERRORS as error:
            self.report({'WARNING'}, iface(str(error)))
            return {'CANCELLED'}


classes = (MESH_OT_axismeld_quad_hover, MESH_OT_axismeld_quad_draw, MESH_OT_axismeld_quad_clear_dots)


def register():
    quad_preview.register()
    quad_dots.register()


def unregister():
    quad_preview.unregister()
    quad_dots.unregister()
