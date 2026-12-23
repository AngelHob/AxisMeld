# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open attributes of the checked, selected active RMB target without selecting it."""
import bpy

from . import context_view


OBJECT = 'context.object_attributes'
MESH = 'context.mesh_attributes'
COMMANDS = frozenset({OBJECT, MESH})
_TARGET = 'Right-click the selected active object in Object Mode.'
_MESH = 'Requires a local editable mesh with single-user data.'
_INTERNAL = 'Choose a visible attribute in Mesh Data Properties first.'
_ENGINE = 'Mesh Attributes are unavailable for this render engine.'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _target(context):
    from bl_ui import space_axismeld_dock as dock
    if (context.mode != 'OBJECT' or not context.area or context.area.type != 'VIEW_3D' or
            not context.window or context.window.scene != context.scene or
            context.window.view_layer != context.view_layer or not dock.is_maya(context)):
        return None
    obj = context.active_object
    if (obj and obj == context.view_layer.objects.active and obj == context.object and
            obj.select_get(view_layer=context.view_layer) and
            obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) and
            not context_view.camera_hidden(context, obj)):
        return obj
    return None


def _mesh_panel(context, obj):
    from bl_ui.properties_data_mesh import DATA_PT_mesh_attributes
    if (obj.type != 'MESH' or obj.data.users != 1 or obj.data.is_editmode or
            not all(block.is_editable and not block.library and not block.override_library
                    for block in (context.scene, obj, obj.data))):
        return False, _MESH
    # The native list hides internal attributes, while Remove uses the active storage index.
    attrs = obj.data.attributes
    if 0 <= attrs.active_index < len(attrs) and attrs[attrs.active_index].is_internal:
        return False, _INTERNAL
    with context.temp_override(object=obj, mesh=obj.data):
        if context.mesh != obj.data or not DATA_PT_mesh_attributes.poll(context):
            return False, _ENGINE
    return True, ''


def available(context, command, *, cache=None):
    try:
        if command not in COMMANDS or not context.region or context.region.type != 'WINDOW':
            return False, _TARGET
        obj = _target(context)
        if not obj:
            return False, _TARGET
        if command == MESH:
            return _mesh_panel(context, obj)
        from bl_ui import space_axismeld_dock as dock
        if 'OBJECT' not in dock._attribute_pages(context):
            return False, _TARGET
        return dock.menu_panel(context, 'ATTRIBUTE', show=False)
    except _ERRORS:
        return False, _TARGET


class VIEW3D_PT_axismeld_mesh_attributes(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Mesh Attributes'
    bl_ui_units_x = 26

    @classmethod
    def poll(cls, context):
        return available(context, MESH)[0]

    def draw(self, context):
        from bl_ui.properties_data_mesh import DATA_PT_mesh_attributes
        obj = _target(context)
        if not obj or not _mesh_panel(context, obj)[0]:
            return
        self.layout.label(text=obj.name, icon='MESH_DATA', translate=False)
        # The Properties panel reads context.mesh now. Its child operators resolve
        # context.object later, after the draw-time override has unwound.
        self.layout.context_pointer_set('object', obj)
        self.layout.context_pointer_set('mesh', obj.data)
        with context.temp_override(object=obj, mesh=obj.data):
            DATA_PT_mesh_attributes.draw(self, context)


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    if command == MESH:
        result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False,
                                       name='VIEW3D_PT_axismeld_mesh_attributes', keep_open=False)
        return {'FINISHED'} if 'INTERFACE' in result else result
    from bl_ui import space_axismeld_dock as dock
    token = dock._attribute_token(context)
    if not dock.menu_panel(context, 'ATTRIBUTE', show=True)[0]:
        return {'CANCELLED'}
    return bpy.ops.ui.axismeld_attribute_tab('EXEC_DEFAULT', False, page='OBJECT', token=token)


classes = (VIEW3D_PT_axismeld_mesh_attributes,)
