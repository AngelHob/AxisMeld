# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-viewport hover display. Deliberately separate from edit_preselection actions."""

TOGGLE = 'selection.preselection'
CLOSEST = 'selection.preselection_closest'
BACKFACES = 'selection.preselection_backfaces'
COMMANDS = {
    TOGGLE: ('Preselection Highlight', 'Preview an object or mesh component under the pointer.'),
    CLOSEST: ('Highlight Nearest Component', 'Use the viewport pick radius instead of requiring a direct hit.'),
    BACKFACES: ('Highlight Backfaces', 'Allow back-facing components in the hover preview without changing selection.'),
}
ROWS = {'options': TOGGLE, 'closest': CLOSEST, 'backfaces': BACKFACES}
_FIELDS = {
    TOGGLE: 'axismeld_preselection',
    CLOSEST: 'axismeld_preselection_closest',
    BACKFACES: 'axismeld_preselection_backfaces',
}


def available(context, command):
    view = context.space_data
    object_toggle = context.mode == 'OBJECT' and command == TOGGLE
    if (command not in COMMANDS or (context.mode != 'EDIT_MESH' and not object_toggle) or
            getattr(view, 'type', '') != 'VIEW_3D' or getattr(context.region, 'type', '') != 'WINDOW' or
            not hasattr(view, _FIELDS[command])):
        return False, 'Requires a 3D view in Mesh Edit Mode.'
    if command == TOGGLE and view.axismeld_preselection:
        return True, ''
    if object_toggle:
        return True, ''
    shading = view.shading
    if (shading.type not in {'SOLID', 'WIREFRAME', 'MATERIAL'} or not view.overlay.show_overlays or
            not any(context.tool_settings.mesh_select_mode)):
        return False, 'Use Solid, Wireframe or Material Preview with overlays and at least one mesh selection mode.'
    # Keep this in sync with ED_view3d.hh SHADING_XRAY_FLAG, including Material Preview.
    xray = shading.show_xray_wireframe if shading.type == 'WIREFRAME' else shading.show_xray
    if xray:
        if shading.type == 'MATERIAL':
            return False, 'Turn off X-Ray in Solid view before using Material Preview hover highlighting.'
        return False, 'Turn off X-Ray for mesh hover highlighting.'
    return True, ''


def state(context, command):
    return 'checkbox', bool(getattr(context.space_data, _FIELDS.get(command, ''), False))


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    view = context.space_data
    key = _FIELDS[command]
    setattr(view, key, not getattr(view, key))
    context.area.tag_redraw()
    return {'FINISHED'}
