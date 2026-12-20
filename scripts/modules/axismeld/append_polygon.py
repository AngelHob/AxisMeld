# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Workspace Append to Polygon tool. One undo boundary per completed outline."""

from math import pi

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from . import append_preview, append_session
from .translations import iface


def draw_settings(context, layout, tool):
    props = tool.operator_properties('axismeld.append_polygon')
    compact = context.region.type in {'TOOL_HEADER', 'HEADER'}
    if not compact:
        layout.use_property_split = True
        layout.use_property_decorate = False
        layout.label(text=iface('Click an open boundary edge to begin'), icon='EDGESEL', translate=False)
    layout.prop(props, 'divisions', text=iface('Divisions per Edge'), translate=False)
    layout.prop(props, 'planar', text=iface('Keep New Faces Planar'), translate=False, toggle=compact)
    if props.planar:
        layout.prop(props, 'rotation', text=iface('Rotation Angle'), translate=False)
    row = layout.row(align=True)
    row.prop(props, 'limit_points', text=iface('Limit Points'), translate=False, toggle=True)
    row = row.row(align=True)
    row.active = props.limit_points
    row.prop(props, 'corners', text='')
    if not compact:
        layout.label(text=iface('Texture Space'), translate=False)
        row = layout.row(align=True)
        for mode, name in (('NONE', 'None'), ('NORMALIZE', 'Normalize'), ('UNITIZE', 'Unitize')):
            row.prop_enum(props, 'uv_mode', mode, text=iface(name), translate=False)
        mesh = getattr(context, 'mesh', None)
        if props.uv_mode != 'NONE' and (not mesh or mesh.uv_layers.active is None):
            layout.label(text=iface('No active UV map. New face only.'), translate=False, icon='INFO')
        layout.label(text=iface('Home or Insert edits new corners.'), translate=False)
        layout.label(text=iface('Delete steps back. Enter finishes.'), translate=False)
        row = layout.row()
        row.operator_context = 'INVOKE_REGION_WIN'
        native = row.operator('wm.tool_set_by_id', text=iface('Poly Build'), translate=False, icon='MESH_PLANE')
        native.name = 'builtin.poly_build'
        native.space_type = 'VIEW_3D'


class AXISMELD_OT_append_hover(bpy.types.Operator):
    bl_idname = 'axismeld.append_hover'
    bl_label = 'Open Edge Preview'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        try:
            append_session.hover(context, event)
        except append_session.ERRORS:
            append_preview.clear(context)
        return {'PASS_THROUGH'}


class AXISMELD_OT_append_polygon(bpy.types.Operator):
    bl_idname = 'axismeld.append_polygon'
    bl_label = 'Append to Polygon'
    bl_description = 'Click an open edge, add corners or boundary edges, then press Enter to append a face'
    bl_options = {'UNDO', 'BLOCKING'}

    axismeld_confirm_on_switch: BoolProperty(default=True, options={'SKIP_SAVE', 'HIDDEN'})
    divisions: IntProperty(name='Divisions per Edge', min=1, max=64, default=1)
    planar: BoolProperty(name='Keep New Faces Planar', default=True)
    rotation: FloatProperty(name='Rotation Angle', subtype='ANGLE', min=-pi, max=pi, default=0.0)
    limit_points: BoolProperty(name='Limit Points', default=False)
    corners: IntProperty(name='Limit Points To', min=3, max=256, default=4)
    uv_mode: EnumProperty(name='Texture Space', items=(
        ('NONE', 'None', 'Leave default UVs on the new face'),
        ('NORMALIZE', 'Normalize', 'Fit the face to the UV square while keeping its proportions'),
        ('UNITIZE', 'Unitize', 'Map corners to the unit boundary or an equilateral triangle'),
    ), default='NONE')

    @classmethod
    def poll(cls, context):
        return append_session.current(context) is not None

    def invoke(self, context, event):
        self._stroke = None
        if (event.type != 'LEFTMOUSE' or event.value != 'PRESS' or event.alt or event.ctrl
                or event.shift or event.oskey or event.hyper):
            return {'PASS_THROUGH'}
        try:
            self._stroke = append_session.Session(context, append_session.mouse(context, event))
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        except append_session.ERRORS as error:
            return self._end(context, error)

    def _end(self, context, error=None):
        changed = bool(self._stroke and self._stroke.changed)
        try:
            if self._stroke:
                self._stroke.clear(context)
            else:
                append_preview.clear(context)
        except append_session.ERRORS:
            append_preview.clear(context)
        if error is not None:
            message = 'Append stopped during editing. Use Undo to restore the mesh.' if changed else str(error)
            self.report({'WARNING'}, iface(message))
        return {'FINISHED'} if changed else {'CANCELLED'}

    def cancel(self, context):
        self._end(context)

    def modal(self, context, event):
        try:
            if event.type == 'WINDOW_DEACTIVATE' or event.type == 'ESC':
                return self._end(context)
            stroke = self._stroke
            if not append_session.current(context):
                return self._end(context)
            if event.alt or event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN', 'TRACKPADZOOM',
                                          'MOUSEROTATE', 'MOUSESMARTZOOM', 'NDOF_MOTION'}:
                # Return navigation to the viewport. Never pass an unfinished drag through as an edit.
                if stroke.drag is None:
                    append_preview.clear(context)
                    return {'PASS_THROUGH'}
                if event.type != stroke.drag[0] or event.value != 'RELEASE':
                    return {'RUNNING_MODAL'}
            if event.type == 'RIGHTMOUSE' and event.value == 'PRESS':
                return self._end(context)
            if event.type in {'LEFTMOUSE', 'MIDDLEMOUSE', 'MOUSEMOVE'}:
                pos = append_session.mouse(context, event)
                if event.type == 'MOUSEMOVE':
                    stroke.move(context, pos)
                elif event.value == 'RELEASE':
                    stroke.release(context, pos, event.type)
                elif event.value == 'PRESS' and pos is not None and stroke.press(context, pos, event.type):
                    if stroke.commit(context, retry=True):
                        return self._end(context)
                return {'RUNNING_MODAL'}
            if event.value != 'PRESS' or event.is_repeat or event.oskey or event.hyper:
                return {'RUNNING_MODAL'}
            if not event.ctrl and not event.shift:
                if event.type in {'RET', 'NUMPAD_ENTER', 'Y'}:
                    # WM also sends Return before handing an unfinished tool to the next shortcut.
                    stroke.commit(context)
                    return self._end(context)
                if event.type in {'HOME', 'INSERT'}:
                    stroke.edit(context)
                elif event.type in {'DEL', 'BACK_SPACE'}:
                    stroke.back(context)
            elif event.ctrl and not event.shift and event.type == 'Z':
                stroke.back(context)
            return {'RUNNING_MODAL'}
        except append_session.ERRORS as error:
            return self._end(context, error)


classes = (AXISMELD_OT_append_hover, AXISMELD_OT_append_polygon)


def register():
    handlers = bpy.app.handlers
    for group in (handlers.load_pre, handlers.undo_pre, handlers.redo_pre):
        if append_preview.clear_all not in group:
            group.append(append_preview.clear_all)
        if append_session.invalidate not in group:
            group.append(append_session.invalidate)
    if append_session.invalidate not in handlers.depsgraph_update_post:
        handlers.depsgraph_update_post.append(append_session.invalidate)


def unregister():
    handlers = bpy.app.handlers
    for group in (handlers.load_pre, handlers.undo_pre, handlers.redo_pre, handlers.depsgraph_update_post):
        for callback in (append_preview.clear_all, append_session.invalidate):
            if callback in group:
                group.remove(callback)
    append_preview.clear_all()
    append_session.invalidate()
