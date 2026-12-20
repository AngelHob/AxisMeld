# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Space and held-key marking menus. No dynamic operator names or stored actions."""

from . import marking_profile, zone_actions, zone_east, zone_north, zone_south, zone_west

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
_ENTRIES.update({key: ('', zone_actions) for key in zone_actions.ACTIONS})
PARENTS = {key: parent for key, (parent, _) in _ENTRIES.items()}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def action_labels():
    labels = dict(zone_actions.ACTIONS)
    for _, _, module in _MODULES:
        labels.update({key: label for _, _, label, key in module.ROWS if key})
    labels.update({key: label for _, _, label, key in (*zone_east.ATTRIBUTES, zone_west.FACES)})
    return labels


def command_allowed(identifier, parent, direction, command):
    if command not in PARENTS:
        return False
    if parent in marking_profile.CUSTOM:
        return direction in marking_profile.DIRECTIONS and identifier == parent + '.' + direction
    return bool(parent) and command == identifier and PARENTS[command] == parent


def bound_menus(settings):
    return frozenset(target for group in ('center_buttons', 'zone_buttons')
                     for target in settings.get(group, {}).values() if target)


def attach(context, menus, settings, *, personal_only=False):
    from .hotbox_catalog import _node

    def row(root, module, entry, *, slot=None):
        suffix, direction, label, key = entry
        if not key:
            return _node(root + '.' + suffix, 'disabled', label, enabled=False, direction=direction,
                         reason='No matching Blender operation is available')
        try:
            enabled, reason = module.available(context, key) if context is not None else (False, '')
            state = module.state(context, key) if context is not None and hasattr(module, 'state') else None
        except _ERRORS:
            enabled, reason, state = False, 'Source window is unavailable', None
        node = _node(slot or key, 'command', label, command=key, enabled=bool(enabled),
                     direction=direction, reason=reason or '')
        if state:
            node.update(indicator=state[0], checked=bool(state[1]))
        return node

    internal = next(menu for menu in menus if menu['id'] == 'internal')
    for root, label, module in (() if personal_only else _MODULES):
        items = module.rows(context) if module is zone_west and context is not None else module.ROWS
        children = [row(root, module, item) for item in items]
        if module is zone_east:
            children.insert(2, _node(_ATTRIBUTES, 'menu', 'Attributes', presentation='radial',
                                     direction='E', children=[row(_ATTRIBUTES, module, item)
                                                              for item in module.ATTRIBUTES]))
        internal['children'].append(_node(root, 'menu', label, presentation='radial', children=children))

    labels = action_labels()
    used = bound_menus(settings)
    for root, menu in settings.get('marking_menus', {}).items():
        if root not in used:
            continue
        children = []
        for direction in marking_profile.DIRECTIONS:
            action = menu['actions'][direction]
            if action:
                module = _ENTRIES[action][1]
                # The native renderer treats each resolved personal caption as user text.
                # Translate only factory names, using the same context as other zone commands.
                caption = menu.get('labels', {}).get(direction)
                if not caption:
                    caption = labels[action]
                    if context is not None:
                        from .translations import iface
                        caption = iface(caption, 'AxisMeld Maya')
                entry = (direction.lower(), direction, caption, action)
                children.append(row(root, module, entry, slot=root + '.' + direction))
        internal['children'].append(_node(root, 'menu', menu['label'], presentation='radial',
                                          children=children))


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
