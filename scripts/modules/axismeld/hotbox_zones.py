# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Space-only outer marking menus. No dynamic operator names or stored actions."""

from . import zone_east, zone_north, zone_south, zone_west

_MODULES = (
    ('zone.north', 'Panel Layouts', zone_north),
    ('zone.east', 'Interface', zone_east),
    ('zone.south', 'Editors', zone_south),
    ('zone.west', 'Selection Masks', zone_west),
)
_ATTRIBUTES = 'zone.east.attributes'
_ENTRIES = {key: (root, module) for root, _, module in _MODULES
            for _, _, _, key in module.ROWS if key}
_ENTRIES.update({key: (_ATTRIBUTES, zone_east) for _, _, _, key in zone_east.ATTRIBUTES})
_ENTRIES[zone_west.FACES[3]] = ('zone.west', zone_west)
PARENTS = {key: parent for key, (parent, _) in _ENTRIES.items()}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def attach(context, menus):
    from .hotbox_catalog import _node

    def row(root, module, entry):
        suffix, direction, label, key = entry
        if not key:
            return _node(root + '.' + suffix, 'disabled', label, enabled=False, direction=direction,
                         reason='No matching Blender operation is available')
        try:
            enabled, reason = module.available(context, key)
            state = module.state(context, key) if hasattr(module, 'state') else None
        except _ERRORS:
            enabled, reason, state = False, 'Source window is unavailable', None
        node = _node(key, 'command', label, command=key, enabled=bool(enabled),
                     direction=direction, reason=reason or '')
        if state:
            node.update(indicator=state[0], checked=bool(state[1]))
        return node

    internal = next(menu for menu in menus if menu['id'] == 'internal')
    for root, label, module in _MODULES:
        items = module.rows(context) if module is zone_west else module.ROWS
        children = [row(root, module, item) for item in items]
        if module is zone_east:
            children.insert(2, _node(_ATTRIBUTES, 'menu', 'Attributes', presentation='radial',
                                     direction='E', children=[row(_ATTRIBUTES, module, item)
                                                              for item in module.ATTRIBUTES]))
        internal['children'].append(_node(root, 'menu', label, presentation='radial', children=children))


def run(context, key):
    if key not in _ENTRIES or getattr(context.area, 'type', '') != 'VIEW_3D':
        return {'CANCELLED'}
    module = _ENTRIES[key][1]
    try:
        if not module.available(context, key)[0]:
            return {'CANCELLED'}
        return module.run(context, key)
    except _ERRORS:
        return {'CANCELLED'}
