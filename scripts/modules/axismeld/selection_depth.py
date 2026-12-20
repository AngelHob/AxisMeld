# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mesh gesture depth is per viewport. Older hosts keep the two X-Ray channels."""
TOGGLE = 'selection.camera_depth'
AUTOMATIC = 'selection.auto_depth'
DRAG = 'selection.drag_style'
COMMANDS = {
    TOGGLE: ('Camera-Based Selection', 'Pick visible mesh components only. The viewport shading stays unchanged.'),
    AUTOMATIC: ('Automatic Camera-Based Selection',
                'Select through in Wireframe and X-Ray, visible only otherwise. Turn off to follow the viewport.'),
    DRAG: ('Drag Select', 'Drag across mesh components to select them. Turn off to draw a selection box.'),
}


def _pair(shading):
    return shading.show_xray, shading.show_xray_wireframe


def _opacity(shading):
    return shading.xray_alpha, shading.xray_alpha_wireframe


def _target(shading, command):
    solid, wire = _pair(shading)
    current = int(shading.type == 'WIREFRAME')
    active = (solid, wire)[current] and _opacity(shading)[current] < 1.0
    if command == AUTOMATIC:
        return ((active, active) if (solid, wire) == (False, True) and shading.xray_alpha_wireframe < 1.0
                else (False, True))
    return (solid, not active) if current else (not active, wire)


def xray_available(context, command):
    view = getattr(context, 'space_data', None)
    if (command not in {TOGGLE, AUTOMATIC} or context.mode != 'EDIT_MESH' or
            getattr(view, 'type', None) != 'VIEW_3D' or getattr(context.region, 'type', None) != 'WINDOW' or
            view.shading.type not in {'SOLID', 'WIREFRAME'}):
        return False, 'Edit a mesh in Solid or Wireframe view.'
    shading = view.shading
    target, before = _target(shading, command), _pair(shading)
    for new, old, opacity in zip(target, before, _opacity(shading)):
        if new and opacity >= 1.0 and (new != old or command == AUTOMATIC or target == before):
            return False, 'Set X-Ray opacity below 100% in the viewport shading options first.'
    return True, ''


def xray_state(context, command):
    view = getattr(context, 'space_data', None)
    if getattr(view, 'type', None) != 'VIEW_3D' or context.mode != 'EDIT_MESH':
        return 'checkbox', False
    shading = view.shading
    if shading.type not in {'SOLID', 'WIREFRAME'}:
        return 'checkbox', False
    if command == AUTOMATIC:
        return 'checkbox', _pair(shading) == (False, True) and shading.xray_alpha_wireframe < 1.0
    index = int(shading.type == 'WIREFRAME')
    return 'checkbox', not (_pair(shading)[index] and _opacity(shading)[index] < 1.0)


def xray_run(context, command):
    if not xray_available(context, command)[0]:
        return {'CANCELLED'}
    shading = context.space_data.shading
    before = _pair(shading)
    target = _target(shading, command)
    try:
        for index, attr in enumerate(('show_xray', 'show_xray_wireframe')):
            if target[index] != before[index]:
                setattr(shading, attr, target[index])
    except (AttributeError, TypeError, RuntimeError):
        if shading.show_xray != before[0]:
            shading.show_xray = before[0]
        return {'CANCELLED'}
    context.area.tag_redraw()
    return {'FINISHED'}


def available(context, command):
    view = getattr(context, 'space_data', None)
    if (command not in COMMANDS or context.mode != 'EDIT_MESH' or
            getattr(view, 'type', None) != 'VIEW_3D' or getattr(context.region, 'type', None) != 'WINDOW'):
        return False, 'Requires a 3D view in Mesh Edit Mode.'
    if command == DRAG:
        if not hasattr(view, 'axismeld_drag_selection'):
            return False, 'Requires a 3D view in Mesh Edit Mode.'
    elif not hasattr(view, 'axismeld_selection_depth'):
        return xray_available(context, command)
    return True, ''


def state(context, command):
    view = getattr(context, 'space_data', None)
    if getattr(view, 'type', None) != 'VIEW_3D' or context.mode != 'EDIT_MESH':
        return 'checkbox', False
    if command == DRAG:
        return 'checkbox', getattr(view, 'axismeld_drag_selection', False)
    policy = getattr(view, 'axismeld_selection_depth', None)
    if policy is None:
        return xray_state(context, command)
    if command == AUTOMATIC:
        return 'checkbox', policy == 'AUTO'
    if policy == 'FOLLOW':
        # Match XRAY_FLAG_ENABLED, including an opacity of 100 percent.
        return 'checkbox', not _pair(view.shading)[int(view.shading.type == 'WIREFRAME')]
    if policy == 'AUTO':
        shading = view.shading
        return 'checkbox', (shading.type != 'WIREFRAME' and not
                            (shading.type == 'SOLID' and shading.show_xray and shading.xray_alpha < 1.0))
    return 'checkbox', policy == 'VISIBLE'


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    view = context.space_data
    if command == DRAG:
        view.axismeld_drag_selection = not view.axismeld_drag_selection
    elif not hasattr(view, 'axismeld_selection_depth'):
        return xray_run(context, command)
    elif command == AUTOMATIC:
        view.axismeld_selection_depth = 'FOLLOW' if state(context, command)[1] else 'AUTO'
    else:
        view.axismeld_selection_depth = 'THROUGH' if state(context, command)[1] else 'VISIBLE'
    context.area.tag_redraw()
    return {'FINISHED'}
