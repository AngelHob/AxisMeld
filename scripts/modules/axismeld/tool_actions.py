# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed, synchronous tool settings shared by the Q, W, E and R marking menus."""
from . import asset_picking, preselection, selection_constraints, selection_depth, soft_selection, surface_axis, symmetry, tool_snap, transform_gestures

_PROVIDERS = (asset_picking, preselection, selection_constraints, selection_depth, soft_selection, surface_axis, symmetry, tool_snap, transform_gestures)
COMMANDS = {key: module for module in _PROVIDERS for key in module.COMMANDS}


def hint(command):
    metadata = COMMANDS[command].COMMANDS
    return metadata[command][1] if isinstance(metadata, dict) else ''


def available(context, command):
    return COMMANDS[command].available(context, command)


def state(context, command):
    return COMMANDS[command].state(context, command)


def run(context, command):
    return COMMANDS[command].run(context, command)
