# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One per-view point-pick target for all four tool marking menus."""

KEY = 'selection.pick_asset'
LABEL = 'Pick Nearest Asset Object'
COMMANDS = {
    KEY: (LABEL, 'Pick the nearest marked asset on the object or its parent chain. '
                 'Otherwise pick normally. Replaces Pick Hierarchy Root.'),
}


def available(context, command):
    view = getattr(context, 'space_data', None)
    if (command != KEY or context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            not hasattr(view, 'axismeld_pick_asset')):
        return False, 'Requires Object Mode'
    return True, ''


def state(context, command):
    view = context.space_data
    return 'checkbox', (command == KEY and not getattr(view, 'axismeld_pick_root', False) and
                        bool(getattr(view, 'axismeld_pick_asset', False)))


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    view = context.space_data
    view.axismeld_pick_asset = not state(context, command)[1]
    context.area.tag_redraw()
    return {'FINISHED'}
