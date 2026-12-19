# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Q/W/E/R share component selection and transform constraints in one viewport."""

SLIDE_OFF = 'transform.slide_off'
SLIDE_EDGE = 'transform.slide_edge'
SLIDE_SURFACE = 'transform.slide_surface'
NORMALS = 'transform.slide_normals'
SPACING = 'transform.keep_spacing'
PICKS = {
    'off': ('Off', 'Stop expanding mesh picks in this view.'),
    'angle': ('Angle', 'Pick linked faces by the angle for this view. Follow Select Linked Flat Faces by default.'),
    'border': ('Border', 'Pick a connected mesh boundary. Interior edges keep the previous selection.'),
    'loop': ('Edge Loop', 'Expand edge picks along the native edge loop.'),
    'ring': ('Edge Ring', 'Expand edge picks across faces to an edge ring.'),
    'shell': ('Shell', 'Expand a pick to the connected shell in the current component mode.'),
}
PICK_ROWS = {key: 'selection.constraint_' + key for key in PICKS}
_MODES = {command: key.upper() for key, command in PICK_ROWS.items()}
COMMANDS = {
    NORMALS: ('Along Normals (Surface Slide)',
              'During W/E/R surface slide, project both ways along the original vertex normals. Missed vertices remain in place.'),
    SLIDE_SURFACE: ('Surface Slide (W/E/R)',
                    'Middle-drag points or edges on one connected mesh along its original surface. Nearby thin walls may capture the pick.'),
    **{PICK_ROWS[key]: value for key, value in PICKS.items()},
    SLIDE_OFF: ('Off',
                 'Turn off W/E/R transform constraints in this view.'),
    SLIDE_EDGE: ('Edge Slide (W/E/R)',
                 'Free W middle drag uses native slide. W/E/R handles and E/R middle drag follow edges to unselected neighbors. Hold Ctrl+Shift for one gesture.'),
    SPACING: ('Keep Spacing (X Grid)',
                 'Turn off to align individual points of a static mesh when using X grid snapping during a Move drag.'),
}


def available(context, command):
    view = context.space_data
    if (command not in COMMANDS or getattr(view, 'type', None) != 'VIEW_3D' or
            getattr(context.region, 'type', None) != 'WINDOW'):
        return False, 'Requires a 3D View.'
    field = ('axismeld_selection_constraint' if command in _MODES else
             'axismeld_slide_along_normals' if command == NORMALS else
             'axismeld_keep_spacing' if command == SPACING else
             'axismeld_move_surface_slide' if command == SLIDE_SURFACE else 'axismeld_move_edge_slide')
    if not hasattr(view, field):
        return False, 'This gesture requires the matching AxisMeld interaction build.'
    if command in {SLIDE_OFF, SPACING, NORMALS, PICK_ROWS['off']}:
        return True, ''
    if context.mode != 'EDIT_MESH' or sum(context.tool_settings.mesh_select_mode) != 1:
        return False, 'Choose one mesh component mode.'
    isolated = view.axismeld_isolate_session
    if isolated and command in _MODES and len(context.objects_in_mode) != 1:
        return False, 'Component isolation needs a single edit mesh.'
    if command not in _MODES and (isolated or len(context.objects_in_mode) != 1):
        return False, 'Edit one mesh in a single component mode outside component isolation.'
    _, edges, faces = context.tool_settings.mesh_select_mode
    if command in {SLIDE_EDGE, SLIDE_SURFACE} and faces:
        return False, 'Choose Vertex or Edge mode for W/E/R sliding.'
    if command == PICK_ROWS['angle'] and not faces:
        return False, 'Choose Face mode to pick by angle.'
    if not edges and _MODES.get(command) in {'LOOP', 'RING', 'BORDER'}:
        return False, 'Choose Edge mode for loop, ring or boundary picks.'
    return True, ''


def state(context, command):
    view = context.space_data
    if command == NORMALS:
        return 'checkbox', getattr(view, 'axismeld_slide_along_normals', False)
    if command == SPACING:
        return 'checkbox', getattr(view, 'axismeld_keep_spacing', False)
    if command in _MODES:
        return 'radio', getattr(view, 'axismeld_selection_constraint', None) == _MODES[command]
    active = (SLIDE_SURFACE if getattr(view, 'axismeld_move_surface_slide', False) else
              SLIDE_EDGE if getattr(view, 'axismeld_move_edge_slide', False) else SLIDE_OFF)
    return 'radio', active == command


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    view = context.space_data
    if command == SPACING:
        view.axismeld_keep_spacing = not view.axismeld_keep_spacing
    elif command in _MODES:
        view.axismeld_selection_constraint = _MODES[command]
    elif command == NORMALS:
        view.axismeld_slide_along_normals = not view.axismeld_slide_along_normals
    elif command == SLIDE_OFF:
        view.axismeld_move_edge_slide = False
        view.axismeld_move_surface_slide = False
    elif command == SLIDE_EDGE:
        view.axismeld_move_edge_slide = True
    else:
        view.axismeld_move_surface_slide = True
    context.area.tag_redraw()
    return {'FINISHED'}
