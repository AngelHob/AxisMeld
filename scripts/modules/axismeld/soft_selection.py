# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use the native proportional-editing settings shared with the viewport header."""

TOGGLE = 'selection.soft'
OBJECT = 'selection.soft_object'
VOLUME = 'selection.soft_volume'
SURFACE = 'selection.soft_surface'
COLOR = 'selection.soft_color'
COMMANDS = {
    COLOR: ('Color Feedback During Transform',
            'Color affected vertices during a proportional move, rotation or scale.'),
    TOGGLE: ('Soft Select', 'Toggle proportional editing in the current mode. Hold the shortcut and drag to adjust radius.'),
    OBJECT: ('Object Falloff', 'Enable proportional editing of whole objects in Object Mode.'),
    VOLUME: ('Volume Falloff', 'Use 3D distance within the meshes being edited. Turn off projected editing.'),
    SURFACE: ('Surface Falloff', 'Limit proportional editing to connected geometry along the mesh surface.'),
}
ROWS = {'toggle': TOGGLE, 'object': OBJECT, 'volume': VOLUME, 'surface': SURFACE, 'color': COLOR}


def available(context, command):
    if command == COLOR:
        view = getattr(context, 'space_data', None)
        if getattr(view, 'axismeld_soft_colors', False):
            return True, ''
        if not getattr(view, 'axismeld_soft_colors_supported', lambda: False)():
            return False, 'Use an opaque Solid view of one plain edit mesh with up to 200,000 vertices.'
        return True, ''
    if (command not in COMMANDS or context.mode not in {
            'OBJECT', 'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'} or
            getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW' or not context.tool_settings or
            not context.scene or not context.scene.is_editable):
        return False, 'Requires an editable 3D view in Object, Mesh, Curve, Surface or Lattice Edit Mode.'
    if command == OBJECT and context.mode != 'OBJECT':
        return False, 'Object falloff requires Object Mode.'
    if command in {VOLUME, SURFACE} and context.mode != 'EDIT_MESH':
        return False, 'Volume and Surface falloff require Mesh Edit Mode.'
    return True, ''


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
    if command == SURFACE:
        return 'checkbox', settings.use_proportional_connected
    return 'checkbox', not (settings.use_proportional_connected or settings.use_proportional_projected)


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
    else:
        settings.use_proportional_projected = False
        settings.use_proportional_connected = command == SURFACE
        settings.use_proportional_edit = True
    context.area.tag_redraw()
    return {'FINISHED'}
