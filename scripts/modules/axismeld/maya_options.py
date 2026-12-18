# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve an option box once for both the menu bar and the hotbox."""
from .creation_hotbox import POLYGON_OPTIONS, polygon_option
from .modeling_common import NURBS_OPTIONS, nurbs_option
from .modeling_mesh import NORMAL_OPTIONS, normal_option
from .modeling_registry import SPECS
from .modeling_shapes import CURVE_OPTIONS, curve_option
from .tool_hotbox import OPTION_REASON, TRANSFORM_OPTIONS, transform_option


def _duplicate_option(reference, command):
    option = reference.get('options') or {}
    if (command == 'edit.duplicate_special' and reference.get('id') == 'maya.common.edit.duplicate_special' and
            reference.get('maya_command') == 'DuplicateSpecial' and
            option.get('id') == 'maya.common.edit.duplicate_special.options' and
            option.get('maya_command') == 'DuplicateSpecialOptions'):
        return 'edit.duplicate_special.options'
    return None


def _primitive_option(reference, command):
    return polygon_option(reference, command) or nurbs_option(reference, command)


_RESOLVERS = {
    'common.create': _primitive_option,
    'common.modify': transform_option,
    'common.edit': _duplicate_option,
    'modeling.curves': curve_option,
    'modeling.mesh_display': normal_option,
}
DIALOGS = frozenset({
    *POLYGON_OPTIONS.values(), *NURBS_OPTIONS, *CURVE_OPTIONS, 'edit.duplicate_special.options',
    *(body + '.options' for body in NORMAL_OPTIONS),
})
OPTION_COMMANDS = DIALOGS.union(TRANSFORM_OPTIONS)


def resolve(root, reference, command):
    factory = _RESOLVERS.get(root)
    if not factory or not command or not reference.get('options'):
        return None
    key = factory(reference, command)
    if key in TRANSFORM_OPTIONS:
        return key, OPTION_REASON
    if key in DIALOGS and key in SPECS:
        return key, SPECS[key].difference
    return None
