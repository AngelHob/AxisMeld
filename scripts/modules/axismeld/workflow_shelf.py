# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Map fixed professional Space menu placements back to existing shelf buttons."""


def _plain(node, kind, field, key):
    # Options attached to the body are fine. A cell or a special launcher
    # cannot travel as an unparameterized menubar action.
    return (node.get('kind') == kind and node.get(field) == key and
            not node.get('children') and not node.get('dynamic') and
            not any(node.get(name) for name in ('native_key', 'host', 'operator', 'skin_operation')) and
            not any(name in node for name in ('args', 'kwargs', 'properties', 'value')) and
            not node.get('action_key' if kind == 'command' else 'command'))


def lookup(placement, binding, commands):
    """Resolve one visible placement to (direct owner, shelf ID, semantic key).

    The native row and its hotbox command are BOTH the placement ID. The
    third tuple member is the original command/action for menubar_runtime.
    """
    from . import hotbox_workflow as workflow, menubar_actions, menubar_runtime
    from .modeling_registry import SPECS

    if (binding.row not in workflow.EXTRA_ROWS or binding.options or binding.modes or
            not binding.parent.startswith(workflow.PREFIX + binding.row + '.')):
        return None
    source = binding.source
    kind = source['kind']
    if kind not in {'command', 'action'}:
        return None
    identifier = source.get('id')
    key = binding.key
    if not identifier or not key or identifier.endswith('.options') or key.endswith('.options'):
        return None
    if kind == 'action':
        # Stereo uses after_release rather than the plain workflow route.
        if (key not in menubar_actions.ACTIONS or key in menubar_actions.STEREO_ACTIONS or
                key in menubar_actions.STEREO_EDITS):
            return None
        field = 'action_key'
    else:
        # Only the static modeling and core routes used by these chapters.
        # Do not import the bpy-dependent runtime adapters at shelf startup.
        if key not in SPECS and key not in menubar_runtime.CORE_COMMANDS:
            return None
        field = 'command'

    shelf = '#' + identifier
    existing = commands.get(shelf)
    if (existing and existing.get('id') == identifier and
            _plain(source, kind, field, key) and _plain(existing, kind, field, key)):
        return binding.parent, shelf, key
    return None
