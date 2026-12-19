# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object render visibility popover and native active-material navigation."""

import bpy

from . import menubar_runtime as runtime


FLAGS = 'window.render_flags'
MATERIAL = 'window.shading_group'
COMMANDS = frozenset({FLAGS, MATERIAL})
_PANEL = 'VIEW3D_PT_axismeld_render_flags'
_GEOMETRY = frozenset({'MESH', 'CURVE', 'SURFACE', 'FONT', 'META', 'CURVES', 'POINTCLOUD', 'VOLUME'})
_ERRORS = (AttributeError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError)
_SOURCE = 'Source window is unavailable'
_OBJECT = 'Select one editable geometry object or light in Object Mode'
_SLOT = 'Select an object with an active material'
# Only scalar identities, never RNA references to objects or windows.
_opened = {}


def _plan(context, key):
    from . import menubar_actions
    window = context.window
    if (key not in COMMANDS or bpy.app.background or not window or window.screen != context.screen or
            window.scene != context.scene or window.view_layer != context.view_layer or
            not context.area or context.area.type != 'VIEW_3D' or
            context.area.spaces.active != context.space_data or not context.region or
            context.region.type != 'WINDOW' or not runtime._visible(context.region) or
            context.window_manager.is_interface_locked):
        return None, _SOURCE
    token = runtime.source_token(context)
    obj = context.view_layer.objects.active
    if (not token or not obj or not obj.data or context.active_object != obj or
            not obj.select_get(view_layer=context.view_layer) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None, _OBJECT if key == FLAGS else _SLOT
    identity = (token, key, context.workspace.session_uid, context.space_data.as_pointer(),
                context.mode, obj.session_uid, obj.data.session_uid, context.engine)
    if key == FLAGS:
        if (context.mode != 'OBJECT' or (obj.type not in _GEOMETRY and obj.type != 'LIGHT') or
                not obj.is_editable or obj.library or obj.override_library or
                tuple(context.selected_objects) != (obj,)):
            return None, _OBJECT
        if (context.engine not in {'BLENDER_EEVEE', 'BLENDER_WORKBENCH', 'CYCLES'} or
                not hasattr(bpy.types, _PANEL) or not bpy.ops.wm.call_panel.poll()):
            return None, 'Native operation is unavailable'
        return identity, ''
    if (obj.type not in _GEOMETRY or not obj.active_material or
            not 0 <= obj.active_material_index < len(obj.material_slots)):
        return None, _SLOT
    slot = obj.material_slots[obj.active_material_index]
    if slot.material != obj.active_material:
        return None, _SLOT
    editor = menubar_actions._render_editor(context, MATERIAL)
    if editor:
        source, area = editor
        if source.view_layer != context.view_layer or source.scene != context.scene:
            return None, _SOURCE
        destination = (menubar_actions.render_target(context, MATERIAL), area.spaces.active.context)
    elif bpy.ops.wm.window_new.poll():
        destination = ()
    else:
        return None, 'Cannot create a new window'
    return (*identity, obj.active_material_index, slot.link, slot.material.session_uid, destination), ''


def available(context, key):
    try:
        stamp, reason = _plan(context, key)
        return stamp is not None, reason
    except _ERRORS:
        return False, _SOURCE


def target(context, key):
    """Compare non-empty tokens across menu release, before calling run()."""
    try:
        return _plan(context, key)[0]
    except _ERRORS:
        return None


def _original(context):
    try:
        stamp = _opened.get(context.window.as_pointer())
        source = stamp and runtime._from_token(context, stamp[0], True)
        if source and source.area == context.area:
            with runtime._override(source):
                if target(bpy.context, FLAGS) == stamp:
                    return source.view_layer.objects.active
    except _ERRORS:
        pass
    return None


class VIEW3D_PT_axismeld_render_flags(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Object Render Visibility'
    bl_ui_units_x = 22

    @classmethod
    def unregister(cls):
        _opened.clear()

    def draw(self, context):
        ui = self.layout
        obj = _original(context)
        if obj is None:
            ui.label(text='Reopen to refresh', icon='ERROR')
            return
        ui.label(text=obj.name_full, translate=False, icon='OBJECT_DATA')
        ui.use_property_split = True
        ui.use_property_decorate = False
        ui.context_pointer_set('object', obj)
        ui.prop(obj, 'hide_render', text='Show in Renders', invert_checkbox=True, toggle=False)
        # Same ray fields as OBJECT_PT_visibility and Cycles' Ray Visibility panel.
        if context.engine in {'BLENDER_EEVEE', 'CYCLES'}:
            col = ui.column(heading='Ray Visibility')
            col.prop(obj, 'visible_camera', text='Camera', toggle=False)
            if obj.type == 'LIGHT' or context.engine == 'CYCLES':
                col.prop(obj, 'visible_diffuse', text='Diffuse', toggle=False)
                col.prop(obj, 'visible_glossy', text='Glossy', toggle=False)
                col.prop(obj, 'visible_transmission', text='Transmission', toggle=False)
                col.prop(obj, 'visible_volume_scatter', text='Volume Scatter', toggle=False)
            if obj.type != 'LIGHT':
                col.prop(obj, 'visible_shadow', text='Shadow', toggle=False)
                col.prop(obj, 'visible_raycast', text='Raycast', toggle=False)
        if obj.type != 'LIGHT':
            mask = ui.column(heading='Mask')
            mask.prop(obj, 'is_holdout', toggle=False)
            if context.engine == 'CYCLES':
                mask.prop(obj, 'is_shadow_catcher', toggle=False)
        ui.label(text='Cell edits apply immediately. Closing keeps committed changes.', icon='INFO')


def run(context, key):
    from . import menubar_actions, property_navigation
    stamp = target(context, key)
    if not stamp:
        return {'CANCELLED'}
    try:
        if key == MATERIAL:
            editor = menubar_actions._render_editor(context, key)
            if bool(editor) != bool(stamp[-1]):
                return {'CANCELLED'}
            if editor:
                return property_navigation._set_tab(*editor, 'MATERIAL')
            return menubar_actions._open_editor(context, key)
        window_id = context.window.as_pointer()
        _opened[window_id] = stamp
        status = bpy.ops.wm.call_panel('EXEC_DEFAULT', False, name=_PANEL, keep_open=True)
        if 'INTERFACE' in status:
            return {'FINISHED'}
        if 'CANCELLED' in status:
            _opened.pop(window_id, None)
        return status
    except _ERRORS:
        return {'CANCELLED'}


classes = (VIEW3D_PT_axismeld_render_flags,)
