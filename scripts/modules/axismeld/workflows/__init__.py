# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicit workflow composition. No discovery in user paths or Blender imports."""
from .. import cad_commands
from . import modeling, uv, rigging, animation, fx, rendering, shared

MODULES = (modeling, uv, rigging, animation, fx, rendering, shared)


def _collect(field, modules=MODULES):
    result = {}
    for module in modules:
        for key, value in getattr(module, field, {}).items():
            if key in result:
                raise ValueError(f'Duplicate {field} key {key} in {module.__name__}')
            result[key] = value
    return result


def _ordered(field):
    # Preserve the reviewed menu ordering independently of module import order.
    entries = _collect(field)
    result = {}
    for position in sorted(entries):
        name, *value = entries[position]
        if name in result:
            raise ValueError(f'Duplicate {field} entry {name}')
        result[name] = tuple(value)
    return result


def _menus():
    labels, translated, hints, roots = {}, {}, {}, {}
    for module in MODULES:
        if hasattr(module, 'MENU_SET'):
            key, label, zh, hint = module.MENU_SET
            if key in labels:
                raise ValueError(f'Duplicate menu set {key}')
            labels[key], translated[key], hints[key] = label, zh, hint
            roots[key] = module.ROOTS
    for module in MODULES:
        if hasattr(module, 'EXTEND_SET'):
            roots[module.EXTEND_SET] += module.ROOTS
    return labels, translated, hints, roots


SET_LABELS, SETS_ZH, SET_HINTS, MENU_ROOTS = _menus()
PRIMITIVES = _collect('PRIMITIVES')
if PRIMITIVES.keys() & cad_commands.ITEMS.keys():
    raise ValueError('Duplicate CAD shelf key')
PRIMITIVES.update(cad_commands.ITEMS)
TOOLS = _collect('TOOLS')
CREATES = _ordered('CREATES')
EDITORS = _ordered('EDITORS')


def _shelves():
    for name, (zh, keys) in _ordered('SHELVES').items():
        if name in modeling.CAD_PAGES:
            keys += ' | ' + ' '.join(getattr(cad_commands, modeling.CAD_PAGES[name]))
        yield name, zh, keys


SHELVES = tuple(_shelves())


def compose_menu_sets(reference, excluded_modeling):
    """Bind contributed menus inside the audited common menus and footer."""
    if tuple(reference) != tuple(MENU_ROOTS):
        raise ValueError('Maya menu sets changed, review F2 through F6')
    result = {}
    for key, baseline in reference.items():
        excluded = excluded_modeling if key == 'MODELING' else ()
        expected = tuple(name for name in baseline if name not in excluded)
        prefix = tuple(name for name in baseline if name.startswith('common.'))
        footer = baseline[baseline.index('menubar.cache'):]
        result[key] = prefix + MENU_ROOTS[key] + footer
        if result[key] != expected:
            raise ValueError(f'Unreviewed root menu order in {key}')
    return result


def validate_shortcuts(targets, fixed_icons=()):
    """Only factory defaults are exclusive. Personal shelves may repeat shortcuts."""
    if PRIMITIVES.keys() & TOOLS.keys():
        raise ValueError('Conflicting primitive and tool IDs')
    icons = {key: item[2] for key, item in {**PRIMITIVES, **TOOLS}.items()}
    icons.update({'@' + key: item[2] for key, item in targets.items()})
    icons.update(modeling.SHELF_COMMAND_ICONS)
    assigned = dict(fixed_icons)
    for owner, keys in [('Toolbox', shared.TOOLBOX), *((en, keys) for en, _, keys in SHELVES)]:
        items = keys.split()
        if not items or items[0] == '|' or items[-1] == '|' or '| |' in ' '.join(items):
            raise ValueError(f'Invalid separator in {owner}')
        for key in items:
            if key == '|':
                continue
            if key not in icons:
                raise ValueError(f'Unknown shortcut {key} in {owner}')
            if icons[key] in assigned:
                raise ValueError(f'{owner}: {key} conflicts with {assigned[icons[key]]} ({icons[key]})')
            assigned[icons[key]] = key
    return assigned
