# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Direct material choices only in the live, checked component RMB tree."""

from itertools import chain

from .context_hotbox import COMPONENT_MENU, COMPONENT_MENU_COMMANDS


_LIMIT = 8
_EXISTING = COMPONENT_MENU + '.assign_existing_material'
_FAVORITE = COMPONENT_MENU + '.assign_favorite_material'
_GROUPS = {_EXISTING, _FAVORITE}


def binding(identifier):
    parent, _, suffix = identifier.rpartition('.')
    if parent not in _GROUPS or not suffix.startswith('m'):
        return None
    value = suffix[1:]
    if (not 1 <= len(value) <= 10 or value[0] == '0' or not value.isascii() or
            not value.isdecimal() or int(value) > 0xFFFFFFFF):
        return None
    return COMPONENT_MENU_COMMANDS[parent + '.data']


def displayable(label):
    # Use the exact ID name. Abbreviating/normalizing here could alias another material.
    return bool(label and not label.isspace() and label.isprintable() and len(label.encode('utf-8')) <= 63)


def _groups(menus):
    root = next((item for item in menus if item['id'] == COMPONENT_MENU), None)
    if root:
        for group in root['children']:
            if group['id'] in _GROUPS:
                yield group


def _quick_rows(context, groups, cache):
    from . import context_materials as materials

    obj = context.active_object
    if not obj or obj.type != 'MESH':
        return {}
    face = context.mode == 'EDIT_MESH'
    if face:
        from . import face_material_assign
        target = cache.get('face_material_target')
        if not target:
            return {}
        slots, active = target
        full = len(slots) >= materials._MAXMAT
        indices = cache.get('face_material_indices')
        if indices is None:
            indices = face_material_assign._indices(slots, active)
    rows = {group: [] for group in groups}
    seen = set()
    favorites = materials._favorites if _FAVORITE in groups else set()
    remaining = {group: _LIMIT for group in groups}
    if _FAVORITE in remaining:
        remaining[_FAVORITE] = min(_LIMIT, len(favorites))
    # Prefer slots on the active mesh. In a large file stop when both lists are full.
    for mat in chain(obj.data.materials, materials._materials()):
        if not mat or mat.session_uid in seen:
            continue
        key = mat.session_uid
        if face:
            index = indices.get(key)
            if index == -1 or (full and index is None):
                continue
        group = _FAVORITE if key in favorites and remaining.get(_FAVORITE) else _EXISTING
        if not remaining.get(group) or not materials._local(mat) or mat.is_grease_pencil:
            continue
        uid = key & 0xFFFFFFFF
        label = mat.name
        if not uid or not displayable(label):
            continue
        seen.add(key)
        rows[group].append(dict(id=f'{group}.m{uid}', kind='command', label=label,
                                command=COMPONENT_MENU_COMMANDS[group + '.data'],
                                enabled=True, reason='', children=[]))
        remaining[group] -= 1
        if not any(remaining.values()):
            break
    return rows


def attach(context, menus, cache):
    if context.mode not in {'OBJECT', 'EDIT_MESH'}:
        return
    groups = {item['id']: item for item in _groups(menus)
              if any(child['id'] == item['id'] + '.data' and child['enabled'] for child in item['children'])}
    if not groups:
        return
    try:
        rows = _quick_rows(context, groups, cache)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, UnicodeError, ValueError):
        # Nothing has been appended yet. A stale optional shortcut cannot hide the original picker.
        return
    for group, children in rows.items():
        groups[group]['children'][:0] = children


def remove(menus):
    """Drop only the bounded convenience entries if the original catalog is near its size limit."""
    changed = False
    for group in _groups(menus):
        items = group['children']
        original = [item for item in items if not binding(item['id'])]
        if len(original) < len(items):
            items[:] = original
            changed = True
    return changed
