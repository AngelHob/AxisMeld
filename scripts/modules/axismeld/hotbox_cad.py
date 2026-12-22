# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Project CAD replacements onto a private Space menu, retaining native dispatch IDs."""

from .maya_menu_catalog import MAYA_SHELF_ROWS


_ROOTS = ('modeling.curves', 'modeling.surfaces', 'common.create')


def project(menus, settings, chinese):
    from . import cad_catalog as cad

    roots = {row['id']: row for group in menus if group['id'] in {'common', 'modeling'}
             for row in group['children'] if row['id'] in _ROOTS}
    seen = set()
    fallback = {}

    def prune(parent, root, direct):
        kept = []
        for row in parent['children']:
            identifier, key = row['id'], row['command']
            # A normalized m3 ID alone is not a Maya reference. Only use the
            # catalog's original reference for the matching parent and command.
            source = MAYA_SHELF_ROWS.get(identifier)
            original = (source[1] if source and source[0] == parent['id'] and source[2] == key else identifier)
            if original in cad.HIDDEN_ROWS or key in cad.RETIRED:
                continue
            if row['kind'] == 'menu':
                prune(row, root, direct)
                children = row['children']
                if not children:
                    fallback[identifier] = root
                    continue
                # A solitary replacement under the old Birail or Fillet group
                # is a plain list action, with its original native node ID.
                if len(children) == 1 and children[0]['command'] in cad.REPLACEMENTS:
                    fallback[identifier] = root
                    row = children[0]
            elif row['kind'] == 'command':
                target = cad.REPLACEMENTS.get(key)
                if target:
                    if target in seen or (parent['id'] != root and target in direct):
                        continue
                    seen.add(target)
                    row.update(label=cad.ITEMS[target][int(chinese)], reason='', children=[])
                elif key in cad.NATIVE_CAPTIONS:
                    row['label'] = cad.NATIVE_CAPTIONS[key]
            elif row['kind'] == 'separator':
                if kept and kept[-1]['kind'] == 'separator':
                    if not row['label']:
                        continue
                    kept.pop()
                if not kept and not row['label']:
                    continue
            kept.append(row)
        if kept and kept[-1]['kind'] == 'separator':
            kept.pop()
        parent['children'] = kept

    # The two modeling lists take priority over Create regardless of screen order.
    for root in _ROOTS:
        if root in roots:
            direct = {cad.REPLACEMENTS[row['command']] for row in roots[root]['children']
                      if row['command'] in cad.REPLACEMENTS}
            prune(roots[root], root, direct)

    # A saved shortcut may point to a group that no longer has any rows.
    # Keep the profile untouched and resolve only this invocation to its owner.
    for key in ('center_buttons', 'zone_buttons'):
        bindings = settings.get(key, {})
        if any(value in fallback for value in bindings.values()):
            settings = {**settings, key: {button: fallback.get(value, value) for button, value in bindings.items()}}
    return settings
