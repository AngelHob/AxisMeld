# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Workspace Append to Polygon tool. One undo boundary per completed outline."""

from math import pi

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from . import append_preview, append_session
from .translations import iface


def _redo_key(context, event):
    """Claim only effective, unchanged redo keys, never an arbitrary rebound command."""
    from .keymap import PRESET_NAME, _map_modes, command_targets

    configs = context.window_manager.keyconfigs
    if getattr(configs.active, 'name', '') != PRESET_NAME or not configs.user:
        return False
    native = event.type == 'Z' and event.ctrl and event.shift
    # Ctrl-Y is a secondary binding and depends on the original Shift-Z still being active.
    required = {('Z', True, True)} if native else {('Z', False, True)}
    if event.type == 'Y':
        required.add(('Y', True, False))
    found = set()
    for km in configs.user.keymaps:
        if 'Mesh' not in _map_modes(km):
            continue
        if km.name.startswith('3D View Tool:') and km.name != '3D View Tool: Edit Mesh, Append to Polygon':
            continue
        for item in km.keymap_items:
            if not item.active or item.type not in {'Y', 'Z'} or item.key_modifier != 'NONE':
                continue
            if item.alt == 1 or item.oskey == 1 or item.hyper == 1:
                continue
            if not any(item.type == key and item.ctrl in {-1, ctrl} and item.shift in {-1, shift}
                       for key, ctrl, shift in required):
                continue
            if (item.id <= 0 or item.is_user_defined or item.is_user_modified or item.any or
                    item.value != 'PRESS' or item.alt or item.oskey or item.hyper):
                return False
            chord = (item.type, item.ctrl, item.shift)
            if chord not in required:
                return False
            if native and km.name == 'Screen' and item.idname == 'asset.catalog_redo':
                continue  # Stock Screen fallback, polled only in the asset browser.
            if native:
                owner = km.name == 'Screen' and item.idname == 'ed.redo'
            else:
                owner = (km.name in command_targets('edit.redo') and item.idname == 'wm.axismeld_command' and
                         getattr(item.properties, 'command', '') == 'edit.redo')
            if not owner or chord in found:
                return False
            found.add(chord)
    return found == required


def draw_settings(context, layout, tool):
    props = tool.operator_properties('mesh.axismeld_append_polygon')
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


class MESH_OT_axismeld_append_hover(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_append_hover'
    bl_label = 'Open Edge Preview'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        try:
            append_session.hover(context, event)
        except append_session.ERRORS:
            append_preview.clear(context)
        return {'PASS_THROUGH'}


class MESH_OT_axismeld_append_polygon(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_append_polygon'
    bl_label = 'Append to Polygon'
    bl_description = 'Click an open edge, add corners or boundary edges, then press Enter to append a face'
    bl_options = {'UNDO', 'BLOCKING'}

    axismeld_confirm_on_switch: BoolProperty(default=True, options={'SKIP_SAVE', 'HIDDEN'})
    # Negative while a corner drag owns the pointer. Never persist a stroke in the tool.
    axismeld_menu_points: IntProperty(default=-1, options={'SKIP_SAVE', 'HIDDEN'})
    axismeld_menu_planar: BoolProperty(default=True, options={'SKIP_SAVE', 'HIDDEN'})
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
            tool = append_session.current(context).operator_properties(self.bl_idname)
            for name in ('divisions', 'planar', 'rotation', 'limit_points', 'corners', 'uv_mode'):
                setattr(self, name, getattr(tool, name))
            self.axismeld_menu_points = len(self._stroke.corners)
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
            if event.type == 'WINDOW_DEACTIVATE' or (
                    event.type == 'ESC' and event.value == 'PRESS' and not event.is_repeat):
                return self._end(context)
            stroke = self._stroke
            if not append_session.current(context):
                return self._end(context)
            stroke.menu_options(context, append_session.option_values(self))
            if stroke.snap_event(context, event):
                return {'RUNNING_MODAL'}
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
            elif (stroke.drag is None and
                  ((event.type == 'Z' and event.shift) or
                   (event.type == 'Y' and event.ctrl and not event.shift)) and _redo_key(context, event)):
                stroke.redo(context)
            return {'RUNNING_MODAL'}
        except append_session.ERRORS as error:
            return self._end(context, error)
        finally:
            points = -1 if self._stroke.drag is not None else len(self._stroke.corners)
            if points != self.axismeld_menu_points:
                self.axismeld_menu_points = points
            if self._stroke.can_planar != self.axismeld_menu_planar:
                self.axismeld_menu_planar = self._stroke.can_planar


classes = (MESH_OT_axismeld_append_hover, MESH_OT_axismeld_append_polygon)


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
