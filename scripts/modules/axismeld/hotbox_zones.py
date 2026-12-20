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
    if marking_profile.branch(parent):
        if direction is None:
            return marking_profile.list_slot(identifier, parent)
        return direction in marking_profile.DIRECTIONS and identifier == parent + '.' + direction
    return bool(parent) and command == identifier and PARENTS[command] == parent


def bound_menus(settings):
    return frozenset(target for group in ('center_buttons', 'zone_buttons')
                     for target in settings.get(group, {}).values() if target)


def attach(context, menus, settings, *, personal_only=False):
    from .hotbox_catalog import _node

    # One read per action even when multiple menus refer to the same branch.
    availability = {}

    def row(root, module, entry, *, slot=None):
        suffix, direction, label, key = entry
        if not key:
            return _node(root + '.' + suffix, 'disabled', label, enabled=False, direction=direction,
                         reason='No matching Blender operation is available')
        if key not in availability:
            try:
                enabled, reason = module.available(context, key) if context is not None else (False, '')
                state = module.state(context, key) if context is not None and hasattr(module, 'state') else None
            except _ERRORS:
                enabled, reason, state = False, 'Source window is unavailable', None
            availability[key] = enabled, reason, state
        enabled, reason, state = availability[key]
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

    personal = settings.get('marking_menus', {})
    if not personal:
        return
    marking_profile.validate_menus(personal, partial=False)
    labels = action_labels()

    def action_row(path, slot, direction, action, caption):
        if not caption:
            caption = labels[action]
            if context is not None:
                from .translations import iface
                caption = iface(caption, 'AxisMeld Maya')
        return row(path, _ENTRIES[action][1], (slot, direction, caption, action), slot=slot)

    def expand(key, path):
        menu = personal[key]
        children = []
        for direction in marking_profile.DIRECTIONS:
            action = menu['actions'][direction]
            if not action:
                continue
            slot = path + '.' + direction
            caption = menu.get('labels', {}).get(direction)
            if action in personal:
                children.append(_node(slot, 'menu', caption or personal[action]['label'], direction=direction,
                                      presentation='radial', children=expand(action, slot)))
                continue
            children.append(action_row(path, slot, direction, action, caption))
        for number, entry in enumerate(menu.get('rows', ()), 1):
            slot = f'{path}.row{number}'
            if entry is None:
                children.append(_node(slot, 'separator', '', enabled=False))
            else:
                children.append(action_row(path, slot, None, entry['action'], entry.get('label')))
        return children

    used = bound_menus(settings)
    for root, menu in personal.items():
        if root in used:
            internal['children'].append(_node(root, 'menu', menu['label'], presentation='radial',
                                              children=expand(root, root)))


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
