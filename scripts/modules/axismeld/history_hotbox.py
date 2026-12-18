# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A + left mouse history operations. Only A release may dispatch a choice."""
from .modeling_registry import SPECS

HISTORY_ROOT = 'context.history'
HISTORY_TRIGGER = 'view.frame_all'
HISTORY_COMMANDS = {
    'inputs': 'context.select_modifier_inputs',
    'outputs': 'context.select_modifier_outputs',
    'enable': 'context.enable_modifier_outputs',
    'disable': 'context.disable_modifier_outputs',
    'delete': 'edit.bake_selected',
    'delete_non_deformer': 'edit.bake_selected_non_deform',
    'freeze': 'transform.apply_all',
    'reset': 'transform.reset_all',
}
HISTORY_LINKS = {HISTORY_ROOT + '.' + suffix: command
                 for suffix, command in HISTORY_COMMANDS.items() if command.startswith('context.')}


def history_menu(node):
    rows = []
    for suffix, label, direction in (
            ('inputs', 'Select Linked Inputs…', 'W'), ('outputs', 'Select Modifier Users…', 'E'),
            ('enable', 'Enable Output Modifiers…', 'N'), ('disable', 'Disable Output Modifiers…', 'S'),
            ('delete', 'Delete History', 'NW'), ('delete_non_deformer', 'Delete Non-Deformer History', 'NE'),
            ('freeze', 'Freeze Transformations', 'SE'), ('reset', 'Reset Transformations', 'SW')):
        identifier = HISTORY_ROOT + '.' + suffix
        command = HISTORY_COMMANDS[suffix]
        reason = ('Show direct modifier links for the active mesh. Render visibility is unchanged.'
                  if identifier in HISTORY_LINKS else SPECS[command].difference)
        item = node(identifier, 'command', label, command=command, direction=direction, reason=reason)
        if suffix in {'freeze', 'reset'}:
            option = command + '.options'
            item['children'] = [node(identifier + '.options', 'command', 'Options', command=option,
                                     reason=SPECS[option].difference)]
        rows.append(item)
    return node(HISTORY_ROOT, 'menu', 'History Operations', children=rows, presentation='radial')
