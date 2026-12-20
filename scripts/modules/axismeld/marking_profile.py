# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed-width, non-executable marking configurations shared by the editor and runtime."""

ZONES = ('north', 'east', 'south', 'west')
CUSTOM = tuple('zone.custom' + str(i) for i in range(1, 5))
DIRECTIONS = ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')
ROW_LIMIT = 8
BUTTONS = ('LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE')
MENU_LABELS = {
    'zone.north': 'Panel Layouts',
    'zone.east': 'Interface',
    'zone.south': 'Editors',
    'zone.west': 'Selection Masks',
    **{root: 'Custom Marking Menu ' + str(i) for i, root in enumerate(CUSTOM, 1)},
}


def default_buttons():
    return {name + '.' + button: 'zone.' + name for name in ZONES for button in BUTTONS}


def default_menus():
    layouts = (
        ('Selection', ('vertex', 'grow', 'edge', 'select_all', 'face', 'deselect_all', 'object', 'shrink')),
        ('Transform', ('move', 'grow', 'scale', 'frame_all', 'rotate', 'frame_selected', 'object', 'shrink')),
        ('Views', ('top', 'shaded', 'side', 'frame_all', 'front', 'frame_selected', 'perspective', 'wireframe')),
        ('Editors', ('south.outliner', 'south.set_editor', 'south.graph_editor', 'south.dope_sheet',
                     'east.attribute_editor', 'east.tool_settings', 'south.hypershade', 'south.render_view')),
    )
    return {key: {'label': label, 'actions': {
        direction: ('zone.' if '.' in action else 'zone.action.') + action
        for direction, action in zip(DIRECTIONS, actions)}}
        for key, (label, actions) in zip(CUSTOM, layouts)}


def validate_buttons(buttons, *, partial):
    if not isinstance(buttons, dict):
        raise ValueError('zone_buttons must be a dictionary')
    expected = default_buttons().keys()
    if not buttons.keys() <= expected or (not partial and buttons.keys() != expected):
        raise ValueError('Unknown or missing outer hotbox button')
    for target in buttons.values():
        if target is not None and (not isinstance(target, str) or
                                   (target != 'views' and target not in MENU_LABELS)):
            raise ValueError('Unknown outer hotbox menu')


def link_error(menus):
    """Bound the total work of expanding all placements, including repeated submenus."""
    counts = {}
    active = set()

    def size(key):
        if key in active:
            raise ValueError('cycle')
        if key not in counts:
            active.add(key)
            cost = 1 + len(menus[key].get('rows', ()))
            counts[key] = cost + sum(size(target) if target in CUSTOM else 1
                                     for target in menus[key]['actions'].values() if target)
            active.remove(key)
        return counts[key]

    try:
        return 'capacity' if sum(size(root) for root in CUSTOM) > 256 else ''
    except ValueError:
        return 'cycle'


def branch(identifier):
    """Personal root and up to three directional menu segments, never a free-form path."""
    if not identifier.startswith('zone.custom'):
        return False
    parts = identifier.split('.')
    return (2 <= len(parts) <= 5 and '.'.join(parts[:2]) in CUSTOM and
            all(part in DIRECTIONS for part in parts[2:]))


def _validate_rows(rows, permitted):
    if not isinstance(rows, list) or not 1 <= len(rows) <= ROW_LIMIT:
        raise ValueError('Use one to eight lower list positions or omit the list')
    for index, row in enumerate(rows):
        if row is None:
            if not index or index == len(rows) - 1 or rows[index - 1] is None:
                raise ValueError('Place separators between actions')
            continue
        if (not isinstance(row, dict) or set(row) - {'label'} != {'action'} or
                not isinstance(row['action'], str) or row['action'] not in permitted):
            raise ValueError('Unknown lower list action')
        if 'label' in row:
            label = row['label']
            if (not isinstance(label, str) or not 1 <= len(label) <= 24 or
                    not label.isprintable() or label != label.strip()):
                raise ValueError('Use a printable label of 1 to 24 characters for a lower list action')


def list_slot(identifier, parent):
    # Do not accept arbitrary paths, leading zeros or Unicode numerals.
    prefix = parent + '.row'
    return (len(identifier) == len(prefix) + 1 and identifier.startswith(prefix) and
            '1' <= identifier[-1] <= str(ROW_LIMIT))


def validate_children(parent, children):
    """A list follows the last direction. It cannot change the gesture map."""
    rows = 0
    separator = False
    for index, item in enumerate(children):
        if not isinstance(item, dict):
            raise ValueError('Invalid marking menu entry')
        if 'direction' in item:
            if rows:
                raise ValueError('Marking directions must precede the lower list')
            continue
        rows += 1
        if not index or rows > ROW_LIMIT or item.get('id') != f'{parent}.row{rows}':
            raise ValueError('Invalid marking menu list order')
        if item.get('kind') == 'separator':
            if rows == 1 or separator or index == len(children) - 1:
                raise ValueError('Place separators between actions')
            separator = True
        else:
            separator = False
    if not children:
        raise ValueError('Empty personal marking menu')


def validate_menus(menus, *, partial):
    from . import hotbox_zones
    if (not isinstance(menus, dict) or not menus.keys() <= set(CUSTOM) or
            (not partial and menus.keys() != set(CUSTOM))):
        raise ValueError('Unknown or missing custom marking menu')
    for menu in menus.values():
        if not isinstance(menu, dict) or set(menu) - {'labels', 'rows'} != {'label', 'actions'}:
            raise ValueError('A marking menu requires a name and actions')
        label = menu['label']
        if (not isinstance(label, str) or not label.isprintable() or label != label.strip() or
                not 1 <= len(label) <= 32):
            raise ValueError('Use a marking menu name of 1 to 32 printable characters')
        actions = menu['actions']
        if not isinstance(actions, dict) or set(actions) != set(DIRECTIONS):
            raise ValueError('A marking menu must specify all eight directions')
        for action in actions.values():
            if action is not None and (not isinstance(action, str) or
                                       (action not in hotbox_zones.PARENTS and action not in CUSTOM)):
                raise ValueError('Unknown marking menu action')
        if 'rows' in menu:
            _validate_rows(menu['rows'], hotbox_zones.PARENTS)
        if 'labels' in menu:
            labels = menu['labels']
            if not isinstance(labels, dict) or not labels or not labels.keys() <= actions.keys():
                raise ValueError('Use labels only for assigned marking menu directions')
            for direction, text in labels.items():
                if (not actions[direction] or not isinstance(text, str) or
                        not 1 <= len(text) <= 24 or text != text.strip() or not text.isprintable()):
                    raise ValueError('Use a printable label of 1 to 24 characters for an assigned direction')
        if not any(actions.values()):
            raise ValueError('Assign at least one action to each marking menu')
    # Partial layers can point at pages from another layer. Validate the complete merged graph.
    if not partial:
        error = link_error(menus)
        if error:
            raise ValueError('Circular personal marking menu link' if error == 'cycle' else
                             'Expanded personal marking menus exceed the menu budget')
