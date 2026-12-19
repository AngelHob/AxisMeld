# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed panel camera choices shared by menu and hotbox catalogs."""
from types import MappingProxyType


_AXES = ('front', 'back', 'right', 'left', 'top', 'bottom')
ROWS = MappingProxyType({
    'panel.new_perspective': ('maya.pane.panels.perspective.new', 'New Perspective Camera'),
    **{'panel.new_' + axis: ('maya.pane.panels.orthographic.new.' + axis, f'New {axis.title()} Camera')
       for axis in _AXES},
})
HINTS = MappingProxyType({
    'panel.new_perspective': 'Create a perspective camera along the current view direction in this panel only',
    **{'panel.new_' + axis: f'Create a {axis} orthographic camera in this panel only' for axis in _AXES},
})
