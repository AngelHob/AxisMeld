# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Face-only bookmark records. No viewport or selection side effects."""
from functools import lru_cache

from . import component_sets as groups, set_management as sets


DIRECTORY = groups.FACE_DIRECTORY


def available():
    """Python registration alone does not prove native edit undo support."""
    try:
        import bpy
    except ImportError:
        return False
    flag = getattr(getattr(bpy, 'app', None), 'axismeld_face_bookmarks', None)
    return flag is True or (type(flag) is int and flag == 1)


def _require_support():
    if not available():
        raise sets.SetError('UNSUPPORTED')


def read(obj):
    return groups._read(obj, directory=DIRECTORY)


def decode(raw):
    return groups._decode(raw, directory=DIRECTORY)


def encode(rows):
    return groups._encode(rows, directory=DIRECTORY)


def validate_pair(quick_rows, bookmark_rows):
    """Check two already decoded catalogs before publishing on a shared Mesh."""
    groups._validate_pair(quick_rows, bookmark_rows)


def capture(bm, token, indices, existing=(), *, origin=''):
    """Stage one record on a private import BMesh. Caller owns atomic publication."""
    _require_support()
    existing = tuple(existing)
    indices = tuple(indices)
    if (not sets.valid_token(token) or (origin != '' and not sets.valid_token(origin)) or
            not indices or any(type(i) is not int or not 0 <= i < len(bm.faces) for i in indices) or
            len(set(indices)) != len(indices)):
        raise sets.SetError('DATA')
    if existing:
        encode(existing)
        if token in groups._identifiers(existing):
            raise sets.SetError('CONFLICT')
    selection = {'FACE': tuple(sorted(indices))}
    candidates = ((row[0], row[4]) for row in existing)
    record = groups.evidence.capture(bm, token, selection, candidates)
    try:
        groups.component_local.stamp(bm, token, record, selection)
        if origin:
            record['origin'] = origin
        if groups._resolve(bm, token, record) != selection:
            raise sets.SetError('DATA')
        return record
    except Exception:
        groups.evidence.remove(bm, groups.evidence.layers(token, record) - groups._references(existing))
        raise


def rows(context):
    return groups._display(context, directory=DIRECTORY)[0]


def members(context, token):
    owners = groups._owners(context)
    _, catalog = groups._catalog(owners, directory=DIRECTORY)
    parts = groups._group(catalog, token, reading=True, directory=DIRECTORY)
    groups._other_directory(parts, DIRECTORY)
    return groups._members(parts, token, groups._meshes(parts))


def _headers(raw):
    return tuple((token, name, slot, total, record.get('copy'), record.get('origin'))
                 for token, name, slot, total, record in decode(raw))


# Keep no IDs or mesh wrappers. Larger directories are intentionally uncached.
_cached_headers = lru_cache(maxsize=64)(_headers)


def _scene_entries(scene, *, strict):
    """Read only immutable directory metadata. Never infer a copy from its label."""
    grouped = {}
    for obj in getattr(scene, 'objects', ()):
        if getattr(obj, 'type', None) != 'MESH':
            continue
        raw = getattr(obj, DIRECTORY, '')
        if not isinstance(raw, str) or not raw.startswith('AMFB1:'):
            continue
        try:
            items = (_cached_headers if len(raw) <= 32768 else _headers)(raw)
        except ValueError:
            if strict:
                raise
            continue
        library = obj.library or obj.data.library
        source = getattr(library, 'session_uid', id(library))
        for token, name, slot, total, copy, origin in items:
            grouped.setdefault((token, name, source), []).append((obj, slot, total, copy, origin))
    for (token, name, _), items in grouped.items():
        obj, _, total, _, origin = items[0]
        slots, occurrences, copies = set(), set(), set()
        valid = True
        editable = True
        for owner, slot, count, copy, source in items:
            valid &= (count == total and source == origin and (slot, copy) not in occurrences and copy not in copies)
            slots.add(slot)
            occurrences.add((slot, copy))
            if copy:
                copies.add(copy)
            editable &= sets.writable(owner) and sets.writable(owner.data)
        yield token, name, obj.library or obj.data.library, editable and available(), valid and len(slots) == total


def _affected_scenes(context, action, token, *, explicit=False):
    """A directory belongs to its object and may also be visible in other scenes."""
    scene = context.scene
    yield scene
    seen = {getattr(scene, 'session_uid', id(scene))}
    owners = set(groups._owners(context))
    if action == 'RENAME':
        # A selected instance may be represented by its shared edit mesh.
        meshes = {obj.data for obj in owners}
        owners.update(obj for obj in getattr(context, 'selected_objects', ())
                      if obj.type == 'MESH' and obj.data in meshes)
    for obj in owners:
        if action == 'RENAME' and not any(row[0] == token for row in read(obj)):
            continue
        if action == 'CREATE' and not explicit and not getattr(obj.data, 'total_face_sel', 1):
            continue
        for other in getattr(obj, 'users_scene', ()):
            key = getattr(other, 'session_uid', id(other))
            if key not in seen:
                seen.add(key)
                yield other


def _check_new_scenes(parts, selected, name):
    """Only a new owner can bring this unchanged label into another scene."""
    added = selected.keys() - parts.keys()
    if not added:
        return
    from . import view_isolation
    seen = {scene.session_uid for obj in parts for scene in obj.users_scene}
    for obj in added:
        for scene in obj.users_scene:
            if scene.session_uid in seen:
                continue
            seen.add(scene.session_uid)
            try:
                sets.unique_name(view_isolation._names(scene), name)
            except view_isolation.IsolationError as exc:
                raise sets.SetError(str(exc)) from exc


def edit(context, action, *, token='', name='', visible_faces=None):
    """The caller must obtain a live, topology-checked mask from this viewport."""
    _require_support()
    if getattr(context.scene, 'library', None) is not None or getattr(context.scene, 'override_library', None):
        raise sets.SetError('READ_ONLY')
    if action not in {'CREATE', 'UPDATE', 'RENAME', 'DELETE', 'ADD', 'REMOVE'}:
        raise sets.SetError('DATA')
    if action == 'CREATE' and token:
        raise sets.SetError('MISSING')
    if visible_faces is not None:
        if action not in {'CREATE', 'UPDATE'}:
            raise sets.SetError('DATA')
    elif action in {'CREATE', 'UPDATE', 'ADD', 'REMOVE'}:
        if tuple(context.tool_settings.mesh_select_mode) != (False, False, True):
            raise sets.SetError('FACE_ONLY')
    if action in {'CREATE', 'RENAME'}:
        from . import view_isolation
        name = sets.validate_name(name)
        try:
            for scene in _affected_scenes(context, action, token, explicit=visible_faces is not None):
                others = view_isolation._names(scene, exclude=('FACE_BOOKMARK', token))
                sets.unique_name(others, name)
        except view_isolation.IsolationError as exc:
            raise sets.SetError(str(exc)) from exc
    return groups._edit(context, action, name=name, token=token, directory=DIRECTORY,
                        visible_faces=visible_faces)
