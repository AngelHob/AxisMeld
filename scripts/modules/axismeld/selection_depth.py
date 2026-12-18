# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Camera-based component selection, using Blender's two X-Ray channels."""

TOGGLE = 'selection.camera_depth'
AUTOMATIC = 'selection.auto_depth'
COMMANDS = {
    TOGGLE: ('Visible Only (X-Ray Off)', 'Use depth for mesh selection by turning off X-Ray in the current shading mode.'),
    AUTOMATIC: ('Automatic Camera-Based Selection (X-Ray)',
                'Use depth in Solid and select through in Wireframe. Turn off to use the current setting for both.'),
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


def available(context, command):
    view = getattr(context, 'space_data', None)
    if (command not in COMMANDS or context.mode != 'EDIT_MESH' or
            getattr(view, 'type', None) != 'VIEW_3D' or getattr(context.region, 'type', None) != 'WINDOW' or
            view.shading.type not in {'SOLID', 'WIREFRAME'}):
        return False, 'Edit a mesh in Solid or Wireframe view.'
    shading = view.shading
    target, before = _target(shading, command), _pair(shading)
    for new, old, opacity in zip(target, before, _opacity(shading)):
        if new and opacity >= 1.0 and (new != old or command == AUTOMATIC or target == before):
            return False, 'Set X-Ray opacity below 100% in the viewport shading options first.'
    return True, ''


def state(context, command):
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


def run(context, command):
    if not available(context, command)[0]:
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
