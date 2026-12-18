# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-viewport hover display. Deliberately separate from edit_preselection actions."""

TOGGLE = 'selection.preselection'
CLOSEST = 'selection.preselection_closest'
BACKFACES = 'selection.preselection_backfaces'
COMMANDS = {
    TOGGLE: ('Preselection Highlight', 'Preview a mesh vertex, edge or face under the pointer in Solid view.'),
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
    if (command not in COMMANDS or context.mode != 'EDIT_MESH' or
            getattr(view, 'type', '') != 'VIEW_3D' or getattr(context.region, 'type', '') != 'WINDOW' or
            not hasattr(view, _FIELDS[command])):
        return False, 'Requires a 3D view in Mesh Edit Mode.'
    if command == TOGGLE and view.axismeld_preselection:
        return True, ''
    if (view.shading.type != 'SOLID' or view.shading.show_xray or not view.overlay.show_overlays or
            sum(context.tool_settings.mesh_select_mode) != 1):
        return False, 'Requires Solid view with overlays, X-Ray off and one mesh selection mode.'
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
