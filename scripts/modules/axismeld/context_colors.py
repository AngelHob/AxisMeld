# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open native mesh color controls after the object menu checks its target."""

from . import modeling_adapter


EDITOR = 'context.color_editor'
SETS = 'context.color_sets'
PAINT = 'context.paint_color_attribute'
COMMANDS = frozenset({EDITOR, SETS, PAINT})
_PANEL = 'VIEW3D_PT_slots_color_attributes'
_CHOOSE = 'color.attribute_active'


def paintable(layer):
    return (layer is not None and not layer.is_internal and layer.domain in {'POINT', 'CORNER'} and
            layer.data_type in {'BYTE_COLOR', 'FLOAT_COLOR'})


def available(context, command, *, cache=None):
    return _available(context, command, cache=cache, weight=False)


def weight_target(context, *, cache=None):
    """Use the same single-mesh gate without requiring a color layer."""
    return _available(context, PAINT, cache=cache, weight=True)


def _available(context, command, *, cache, weight):
    if command not in COMMANDS:
        return False, 'Unknown AxisMeld command'
    obj = context.active_object
    if not (modeling_adapter.menu_context(context) and context.mode == 'OBJECT' and
            obj and obj == context.object and obj.type == 'MESH' and obj.mode == 'OBJECT' and
            obj.select_get(view_layer=context.view_layer) and not obj.hide_select and
            obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return False, 'Select an active visible mesh object'

    # Both the active and the default render color belong to the Mesh, not an instance.
    mesh = obj.data
    if (not mesh or mesh.users != 1 or len(obj.users_scene) != 1 or
            any(not data.is_editable or data.library or data.override_library
                for data in (context.scene, obj, mesh))):
        return False, 'Color Sets require a local single-user mesh in one editable scene'
    if command == SETS:
        if mesh.color_attributes.active_color is None:
            return False, 'Choose or create a color attribute in the Color Set Editor first'
        return modeling_adapter.available(context, _CHOOSE)

    import bpy
    if command == PAINT:
        from .object_modeling_hotbox import object_modeling_targets
        if cache is None:
            cache = {}
        if 'context_object_targets' not in cache:
            cache['context_object_targets'] = object_modeling_targets(context)
        if cache['context_object_targets'] != (obj,):
            return False, 'Select a single editable mesh object'
        if mesh.is_editmode or not mesh.polygons or obj.display_type not in {'SOLID', 'TEXTURED'}:
            return False, 'Vertex Paint requires a mesh with faces and Solid or Textured display'
        if weight:
            if not bpy.ops.paint.weight_paint_toggle.poll():
                return False, 'Native operation is unavailable'
            return True, ''
        colors = mesh.color_attributes
        if (not any(map(paintable, colors)) or
                (colors.active_color_name and colors.active_color is None)):
            return False, 'Choose or create a color attribute in the Color Set Editor first'
        if not bpy.ops.paint.vertex_paint_toggle.poll():
            return False, 'Native operation is unavailable'
        return True, ''
    if not hasattr(bpy.types, _PANEL) or not bpy.ops.wm.call_panel.poll():
        return False, 'Native operation is unavailable'
    return True, ''


def _editor_target(context):
    if not available(context, EDITOR)[0]:
        return None
    obj = context.active_object
    return (context.scene.session_uid, context.view_layer.as_pointer(),
            obj.session_uid, obj.data.session_uid)


def hotbox_editor(context):
    from bl_ui import space_axismeld_dock as dock

    target = _editor_target(context)
    if not target or not dock.hotbox_editor_available(context):
        return {'CANCELLED'}

    def after_release(ctx, _token):
        if _editor_target(ctx) != target:
            return {'CANCELLED'}
        return run(ctx, EDITOR)

    return dock._after_hotbox_release(context, after_release, defer=True)


def run(context, command):
    valid, reason = available(context, command)
    if not valid:
        raise ValueError(reason)
    if command == SETS:
        return modeling_adapter.run(context, _CHOOSE, invoke=True)

    import bpy
    if command == PAINT:
        return bpy.ops.mesh.axismeld_paint_color_attribute('INVOKE_DEFAULT', True)
    status = bpy.ops.wm.call_panel('EXEC_DEFAULT', name=_PANEL, keep_open=True)
    return {'FINISHED'} if 'INTERFACE' in status else status
