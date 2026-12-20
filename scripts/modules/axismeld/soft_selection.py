# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use the native proportional-editing settings shared with the viewport header."""

TOGGLE = 'selection.soft'
OBJECT = 'selection.soft_object'
VOLUME = 'selection.soft_volume'
SURFACE = 'selection.soft_surface'
GLOBAL = 'selection.soft_global'
COLOR = 'selection.soft_color'
COMMANDS = {
    COLOR: ('Color Feedback During Transform',
            'Show proportional weights during transforms. Blue is low, yellow is half and red is full weight.'),
    TOGGLE: ('Soft Select', 'Toggle proportional editing in the current mode. Hold the shortcut and drag to adjust radius.'),
    OBJECT: ('Object Falloff', 'Enable proportional editing of whole objects in Object Mode.'),
    VOLUME: ('Volume Falloff', 'Use 3D distance across all edited meshes, even those with no selected vertices. Turn off projected editing.'),
    SURFACE: ('Surface Falloff', 'Limit proportional editing to connected geometry along the mesh surface.'),
    GLOBAL: ('Global Falloff', 'Move, Rotate and Scale can also affect visible, selectable local meshes outside '
             'Edit Mode in this view. Requires single-user meshes without shape keys or modifiers.'),
}
ROWS = {'toggle': TOGGLE, 'object': OBJECT, 'volume': VOLUME, 'surface': SURFACE, 'color': COLOR, 'global': GLOBAL}


def _color_reason(context, view):
    # Explain a native refusal only. Do not try to reproduce evaluated mesh/material checks.
    obj = getattr(context, 'edit_object', None)
    if (getattr(context, 'mode', None) != 'EDIT_MESH' or obj is None or
            getattr(view, 'type', None) != 'VIEW_3D'):
        return 'Edit meshes in the 3D Viewport for soft selection feedback.'
    if view.local_view:
        return 'Exit Local View or isolation for soft selection feedback.'
    if view.shading.type != 'SOLID':
        return 'Use Solid shading for soft selection feedback.'
    if not view.overlay.show_overlays:
        return 'Show overlays for soft selection feedback.'
    if view.shading.show_xray:
        return 'Turn off X-Ray for soft selection feedback.'
    if obj.show_in_front or obj.display_type in {'WIRE', 'BOUNDS'}:
        return 'Feedback requires a solid mesh with In Front off.'
    if obj.modifiers:
        return 'Soft selection feedback requires a mesh without modifiers.'
    mesh = obj.data
    if mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z:
        return 'Soft selection feedback is unavailable with mesh symmetry.'
    if view.shading.color_type not in {'MATERIAL', 'SINGLE', 'OBJECT', 'RANDOM'}:
        return 'For feedback, use Material, Single, Object or Random Solid color.'
    return 'Use opaque Solid shading and independent edit meshes without modifiers or symmetry, up to 200,000 vertices in total.'


def color_row(context):
    view = getattr(context, 'space_data', None)
    checked = bool(getattr(view, 'axismeld_soft_colors', False))
    if getattr(view, 'axismeld_soft_colors_supported', lambda: False)():
        return True, COMMANDS[COLOR][1], checked
    if checked:
        return True, 'Feedback paused in this view. Click to turn it off.', True
    return False, _color_reason(context, view), False


def available(context, command):
    if command == COLOR:
        enabled, hint, _ = color_row(context)
        return enabled, '' if enabled else hint
    if (command not in COMMANDS or context.mode not in {
            'OBJECT', 'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'} or
            getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW' or not context.tool_settings or
            not context.scene or not context.scene.is_editable):
        return False, 'Requires an editable 3D view in Object, Mesh, Curve, Surface or Lattice Edit Mode.'
    if command == OBJECT and context.mode != 'OBJECT':
        return False, 'Object falloff requires Object Mode.'
    if command == GLOBAL:
        if context.mode != 'EDIT_MESH':
            return False, 'Global falloff requires Mesh Edit Mode.'
        if not global_enabled(context) and not global_supported(context):
            return False, 'Use the Maya layout and enable Global Undo to use global falloff.'
    if command in {VOLUME, SURFACE} and context.mode != 'EDIT_MESH':
        return False, 'Volume and Surface falloff require Mesh Edit Mode.'
    return True, ''


def global_enabled(context):
    return context.mode == 'EDIT_MESH' and getattr(context.space_data, 'axismeld_global_soft', False)


def global_supported(context):
    return getattr(context.space_data, 'axismeld_global_soft_supported', lambda: False)()


def mesh_scope(context):
    settings = context.tool_settings
    if settings.use_proportional_connected:
        return SURFACE
    if settings.use_proportional_projected:
        return None
    return GLOBAL if global_enabled(context) else VOLUME


def state(context, command):
    if not available(context, command)[0]:
        return 'checkbox', False
    if command == COLOR:
        return 'checkbox', context.space_data.axismeld_soft_colors
    settings = context.tool_settings
    if context.mode == 'OBJECT':
        return 'checkbox', settings.use_proportional_edit_objects
    if command == TOGGLE:
        return 'checkbox', settings.use_proportional_edit
    return 'checkbox', mesh_scope(context) == command


def _clear_global(context):
    if global_enabled(context):
        context.space_data.axismeld_global_soft = False
    return not global_enabled(context)


def toggle_projected(context):
    settings = context.tool_settings
    if not available(context, VOLUME)[0] or settings.use_proportional_connected or not _clear_global(context):
        return {'CANCELLED'}
    settings.use_proportional_projected = not settings.use_proportional_projected
    context.area.tag_redraw()
    return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    if command == COLOR:
        view = context.space_data
        view.axismeld_soft_colors = not view.axismeld_soft_colors
        context.area.tag_redraw()
        return {'FINISHED'}
    settings = context.tool_settings
    if context.mode == 'OBJECT':
        settings.use_proportional_edit_objects = command == OBJECT or not settings.use_proportional_edit_objects
    elif command == TOGGLE:
        settings.use_proportional_edit = not settings.use_proportional_edit
    elif command == GLOBAL:
        if mesh_scope(context) == GLOBAL or not global_supported(context):
            if not _clear_global(context):
                return {'CANCELLED'}
        else:
            previous = (settings.use_proportional_projected, settings.use_proportional_connected,
                        settings.use_proportional_edit)
            settings.use_proportional_projected = False
            settings.use_proportional_connected = False
            settings.use_proportional_edit = True
            context.space_data.axismeld_global_soft = True
            if not global_enabled(context):
                (settings.use_proportional_projected, settings.use_proportional_connected,
                 settings.use_proportional_edit) = previous
                return {'CANCELLED'}
    else:
        if not _clear_global(context):
            return {'CANCELLED'}
        settings.use_proportional_projected = False
        settings.use_proportional_connected = command == SURFACE
        settings.use_proportional_edit = True
    context.area.tag_redraw()
    return {'FINISHED'}
