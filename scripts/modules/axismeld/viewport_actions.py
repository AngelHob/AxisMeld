# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed hotbox actions. User names, paths and revisions stay in the panel."""
from types import MappingProxyType


BOOKMARK = 'display.isolation_bookmark'
COMMANDS = MappingProxyType({
    BOOKMARK: ('BOOKMARK', ('Show', 'Isolate Select', 'Bookmarks', 'Bookmark Current Objects'),
               'Save the isolated objects from this viewport in an editable scene.'),
    'display.preset_save': ('SAVE', ('Show', 'Save Current Selection...'),
                            'Save a new combination of visible object types in this viewport.'),
    'display.preset_reset': ('RESET', ('Show', 'Reset Current Preset'),
                             'Restore the last named preset after changing visible object types.'),
    'display.preset_delete': ('DELETE', ('Show', 'Delete Current Preset'),
                              'Select a named viewport preset to delete it with confirmation.'),
})


def _call(context, command, *, execute):
    if (command not in COMMANDS or getattr(getattr(context, 'space_data', None), 'type', None) != 'VIEW_3D' or
            getattr(getattr(context, 'area', None), 'type', None) != 'VIEW_3D' or
            getattr(getattr(context, 'region', None), 'type', None) != 'WINDOW'):
        return {'CANCELLED'} if execute else False
    from bl_ui.space_axismeld_view import panel_action
    return panel_action(context, COMMANDS[command][0], execute=execute)


def available(context, command):
    if command not in COMMANDS:
        return False, ''
    return (True, '') if _call(context, command, execute=False) else (False, COMMANDS[command][2])


def run(context, command):
    return _call(context, command, execute=True)
