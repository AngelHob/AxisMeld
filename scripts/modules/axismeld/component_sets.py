# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object-scoped component sets with mesh-local topology evidence."""
import json

from . import component_tracking as tracking
from . import set_management as sets


DIRECTORY = 'axismeld_component_sets'
_PREFIX = 'AMCS1:'  # Also checked by editmesh_undo.cc.
_DOMAINS = ('POINT', 'EDGE', 'FACE')
_MODES = ('VERT', 'EDGE', 'FACE')


def _read(owner):
    raw = getattr(owner, DIRECTORY)
    if not raw:
        return []
    try:
        if not raw.startswith(_PREFIX):
            raise ValueError
        items = json.loads(raw[len(_PREFIX):])
        if not isinstance(items, list):
            raise ValueError
        tokens, labels = set(), set()
        for item in items:
            token, name, slot, size, record = item
            if (not isinstance(item, list) or not sets.valid_token(token) or token in tokens or
                    sets.validate_name(name) != name or name in labels or
                    type(slot) is not int or type(size) is not int or not 0 <= slot < size or
                    not isinstance(record, dict) or record.get('domain') not in _DOMAINS or
                    type(record.get('version')) is not int or record['version'] != 1):
                raise ValueError
            labels.add(name)
            tokens.add(token)
        return items
    except (TypeError, ValueError, RecursionError):
        raise sets.SetError('DATA') from None


def _encode(items):
    return _PREFIX + json.dumps(items, ensure_ascii=False, separators=(',', ':')) if items else ''


def _owners(context):
    objects = tuple(obj for obj in context.objects_in_mode if obj.type == 'MESH')
    if not objects or context.mode != 'EDIT_MESH':
        raise sets.SetError('MISSING')
    if len({obj.data for obj in objects}) != len(objects):
        raise sets.SetError('AMBIGUOUS')
    return objects


def signature(context):
    """Bind a pending menu/dialog to the same edit session owners."""
    return ','.join(sorted(f'{obj.session_uid}/{obj.data.session_uid}' for obj in _owners(context)))


def _catalog(owners):
    records, groups = {}, {}
    for owner in owners:
        records[owner] = _read(owner)
        for item in records[owner]:
            groups.setdefault(item[0], {})[owner] = item
    return records, groups


def _rows(groups):
    for token, parts in groups.items():
        _, name, _, _, record = next(iter(parts.values()))
        yield token, name, record['domain']


def rows(context):
    # Drawing a menu must never enumerate vertices or touch the mesh.
    return list(_rows(_catalog(_owners(context))[1]))


def menu_rows(context):
    """Only disambiguate labels that collide across different objects."""
    from collections import Counter
    groups = _catalog(_owners(context))[1]
    records = list(_rows(groups))
    counts = Counter(row[1] for row in records)
    for token, name, domain in records:
        if counts[name] > 1:
            name += '  ·  ' + ', '.join(obj.name for obj in groups[token])
        yield token, name, domain


def _broken(parts, token):
    # A multi-object set can outlive one of its objects. Conversely a copy may
    # introduce two plausible owners for a slot. Never substitute either copy.
    import bpy
    _, label, _, total, first = next(iter(parts.values()))
    if total == 1:
        return False
    slots = set()
    for obj in bpy.data.objects:
        if obj.library is not None or obj.type != 'MESH' or token not in getattr(obj, DIRECTORY):
            continue
        item = parts.get(obj)
        if item is None:
            item = next((row for row in _read(obj) if row[0] == token), None)
        if item is None:
            continue
        _, name, slot, size, record = item
        if name != label or size != total or record['domain'] != first['domain'] or slot in slots:
            return True
        slots.add(slot)
    return len(slots) != total


def needs_repair(context, token):
    parts = _catalog(_owners(context))[1].get(token)
    return bool(parts and _broken(parts, token))


def _group(groups, token, *, detach=False):
    if token not in groups:
        raise sets.SetError('MISSING')
    parts = groups[token]
    if _broken(parts, token):
        if detach:
            return parts
        raise sets.SetError('BROKEN')
    if detach:
        raise sets.SetError('MISSING')
    total = next(iter(parts.values()))[3]
    if len(parts) > total:
        raise sets.SetError('COPIES')
    if len(parts) < total:
        raise sets.SetError('PARTIAL')
    return parts


def _elements(bm, domain):
    return (bm.verts, bm.edges, bm.faces)[_DOMAINS.index(domain)]


def _flush(mesh):
    import bmesh
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def recall(context, token):
    import bmesh
    owners = _owners(context)
    parts = _group(_catalog(owners)[1], token)
    domain = next(iter(parts.values()))[4]['domain']
    visible = {}
    missed = 0
    # Verify every participant before changing selection mode, history, or any flags.
    for obj, item in parts.items():
        bm = bmesh.from_edit_mesh(obj.data)
        try:
            indices = tracking.resolve(bm, token, item[4])
        except tracking.TrackingError:
            raise sets.SetError('TOPOLOGY') from None
        elements = _elements(bm, domain)
        elements.ensure_lookup_table()
        visible[obj] = [i for i in indices if not elements[i].hide]
        missed += len(indices) - len(visible[obj])
    if not any(visible.values()):
        raise sets.SetError('UNAVAILABLE')

    context.tool_settings.mesh_select_mode = tuple(d == domain for d in _DOMAINS)
    for obj in owners:
        bm = bmesh.from_edit_mesh(obj.data)
        bm.select_mode = {_MODES[_DOMAINS.index(domain)]}
        bm.select_history.clear()
        bm.faces.active = None
        for seq in (bm.faces, bm.edges, bm.verts):
            for elem in seq:
                if elem.select:
                    elem.select_set(False)
        selected = visible.get(obj)
        if selected:
            elements = _elements(bm, domain)
            elements.ensure_lookup_table()
            for i in selected:
                elements[i].select_set(True)
            bm.select_history.add(elements[selected[-1]])
            if domain == 'FACE':
                bm.faces.active = elements[selected[-1]]
        bm.select_flush_mode()
        _flush(obj.data)
    return missed


def _selection(context, owners):
    import bmesh
    modes = tuple(context.tool_settings.mesh_select_mode)
    if sum(modes) != 1:
        raise sets.SetError('MODE')
    domain = _DOMAINS[modes.index(True)]
    selected = {}
    for obj in owners:
        bm = bmesh.from_edit_mesh(obj.data)
        indices = [i for i, elem in enumerate(_elements(bm, domain)) if elem.select and not elem.hide]
        if indices:
            selected[obj] = indices
    if not selected:
        raise sets.SetError('COMPONENT_EMPTY')
    return domain, selected


def _retained(parts, token):
    """Linked copies inherit the directory. Keep layers while another copy refers to them."""
    import bpy
    shared = {obj.data for obj in parts if obj.data.users > 1}
    if not shared:
        return set()
    return {obj.data for obj in bpy.data.objects if obj not in parts and
            obj.type == 'MESH' and obj.data in shared and token in getattr(obj, DIRECTORY)}


def edit(context, action, *, name='', token=''):
    import bmesh
    if action not in {'CREATE', 'UPDATE', 'DELETE', 'RENAME', 'DETACH'}:
        raise sets.SetError('DATA')
    owners = _owners(context)
    records, groups = _catalog(owners)
    parts = {} if action == 'CREATE' else _group(groups, token, detach=action == 'DETACH')
    if action in {'CREATE', 'RENAME'}:
        name = sets.unique_name((row for row in _rows(groups) if not parts or row[0] != token), name)
    elif action == 'UPDATE':
        name = next(iter(parts.values()))[1]

    selected = {}
    if action in {'CREATE', 'UPDATE'}:
        domain, selected = _selection(context, owners)
        new_token = sets.new_token()
        for obj in selected:
            if any((action == 'CREATE' or item[0] != token) and item[1] == name for item in records[obj]):
                raise sets.SetError('DUPLICATE')
    affected = set(parts) | set(selected)
    if any(not sets.writable(obj) or not sets.writable(obj.data) for obj in affected):
        raise sets.SetError('READ_ONLY')

    discard = set()
    if action == 'RENAME':
        for item in parts.values():
            item[1] = name
    elif parts:
        keep = _retained(parts, token)
        for obj, item in parts.items():
            records[obj].remove(item)
            if obj.data not in keep:
                discard.add(obj.data)

    staged = []
    try:
        for slot, (obj, indices) in enumerate(selected.items()):
            bm = bmesh.from_edit_mesh(obj.data)
            record = tracking.capture(bm, new_token, domain, indices)
            staged.append(obj.data)
            records[obj].append([new_token, name, slot, len(selected), record])
        sets.replace((obj, DIRECTORY, _encode(records[obj])) for obj in affected)
    except Exception:
        for mesh in staged:
            tracking.remove(bmesh.from_edit_mesh(mesh), new_token)
            _flush(mesh)
        raise
    for mesh in discard:
        tracking.remove(bmesh.from_edit_mesh(mesh), token)
    for mesh in discard.union(staged):
        _flush(mesh)
