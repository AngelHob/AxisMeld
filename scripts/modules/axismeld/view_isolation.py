# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Scene bookmarks and per-viewport history for native local view."""
from array import array
from collections import Counter
from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
import json
from typing import NamedTuple

from . import set_origins
from .set_management import find, new_token, replace, unique_name, valid_token, validate_name, writable


BOOKMARKS = 'axismeld_isolate_bookmarks'
TAGS = 'axismeld_isolate_tags'
_previous = {}
_checks = {}
_generation = 0


class IsolationError(ValueError):
    """An invalid bookmark or unavailable view."""


def bookmarks(scene):
    """Return ordered (tag, label, original count) triples. Never repair files on read."""
    raw = getattr(scene, BOOKMARKS)
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if (not isinstance(data, dict) or data.keys() != {'version', 'sets'} or
                type(data['version']) is not int or data['version'] != 1 or not isinstance(data['sets'], list)):
            raise ValueError
        rows = []
        seen = set()
        names = set()
        for row in data['sets']:
            if not isinstance(row, list):
                raise ValueError
            tag, name, count = row
            # Preserve v1 labels verbatim. Only their comparison keys are trimmed.
            key = validate_name(name)
            if (not valid_token(tag) or tag in seen or key in names or
                    type(count) is not int or count < 0):
                raise ValueError
            seen.add(tag)
            names.add(key)
            rows.append((tag, name, count))
        return rows
    except (KeyError, ValueError, RecursionError) as exc:
        raise IsolationError('DATA') from exc


class BookmarkEntry(NamedTuple):
    kind: str
    token: str
    name: str  # Original text for editing and menu source checks.
    label: str  # Display only, with translate=False.
    editable: bool
    enabled: bool  # Identity only. The caller must still check viewport membership.


def _face_entries(scene, *, strict):
    # Imported lazily so opening an old scene does not register any new data.
    from . import face_bookmarks
    try:
        yield from face_bookmarks._scene_entries(scene, strict=strict)
    except ValueError as exc:
        raise IsolationError('DATA') from exc


def _names(scene, *, exclude=None, rows=None):
    for token, name, _ in bookmarks(scene) if rows is None else rows:
        if exclude != ('ISOLATE', token):
            yield token, name.strip()
    for token, name, library, _, _ in _face_entries(scene, strict=True):
        if library is not None or exclude != ('FACE_BOOKMARK', token):
            yield token, name


def suggested_name(scene, base):
    """Use the already-localized prefix supplied by the dialog."""
    base = validate_name(base, error=IsolationError)
    names = {label for _, label in _names(scene)}
    for index in range(1, len(names) + 2):
        suffix = f' {index}'
        label = base[:80 - len(suffix)].rstrip() + suffix
        if label not in names:
            return label


def menu_entries(scene, *, chinese=False, reserved=()):
    """List both catalogs without translating, modifying or matching user names."""
    commands = {'Bookmark Current Objects', '为当前对象建立书签', 'Bookmark Current Faces',
                '为当前面建立书签', 'Bookmarks', '书签'}
    commands.update(label.strip() for label in reserved)
    rows = [('ISOLATE', token, name, scene.library, writable(scene), True)
            for token, name, _ in bookmarks(scene)]
    for token, name, library, editable, enabled in _face_entries(scene, strict=False):
        rows.append(('FACE_BOOKMARK', token, name, library or scene.library, editable and writable(scene), enabled))
    names = Counter(row[2].strip() for row in rows)
    addresses = Counter((kind, token) for kind, token, *_ in rows)
    taken = commands | set(names)
    titles = {'ISOLATE': '物体' if chinese else 'Objects', 'FACE_BOOKMARK': '面' if chinese else 'Faces'}
    result = []
    for kind, token, name, library, editable, valid in rows:
        enabled = valid and addresses[kind, token] == 1
        key = name.strip()
        label = name
        if library is not None or key in commands or names[key] > 1:
            label = titles[kind] + ' · ' + name
            if library is not None:
                source = library.name.replace('\\', '/').rsplit('/', 1)[-1]
                label += (' · 链接库 ' if chinese else ' · Library ') + source
            base = label
            index = 1
            while label.strip() in taken:
                index += 1
                label = f'{base} ({index})'
            taken.add(label.strip())
        result.append(BookmarkEntry(kind, token, name, label, editable and enabled and library is None, enabled))
    return tuple(result)


@lru_cache(maxsize=128)
def _tags(raw):
    # Thousands of members in a production set typically carry identical tags.
    tags = tuple(raw.split())
    if len(set(tags)) != len(tags) or not all(map(valid_token, tags)):
        raise IsolationError('DATA')
    return tags


def edit(data, scene, action, *, token='', name='', members=()):
    """Explicit scene edit. Pass only the isolated objects for CREATE and UPDATE."""
    if not writable(scene):
        raise IsolationError('READ_ONLY')
    rows = bookmarks(scene)
    index = next((i for i, row in enumerate(rows) if row[0] == token), None)
    if (action == 'CREATE' and token) or (action != 'CREATE' and index is None):
        raise IsolationError('MISSING')
    if action in {'CREATE', 'RENAME'}:
        others = _names(scene, exclude=('ISOLATE', token), rows=rows)
        name = unique_name(others, name.strip() if isinstance(name, str) else name, error=IsolationError)
    changes = []
    if action == 'RENAME':
        rows[index] = (token, name, rows[index][2])
    else:
        # A copied scene may still use the old set. Assign a fresh tag on update.
        discard = action in {'UPDATE', 'DELETE'} and not any(
            other != scene and any(row[0] == token for row in bookmarks(other)) for other in data.scenes)
        if action in {'CREATE', 'UPDATE'}:
            new_tag = new_token()
            members = set(members)
            if not all(map(writable, members)):
                raise IsolationError('READ_ONLY')
            if action == 'CREATE':
                rows.append((new_tag, name, len(members)))
            else:
                rows[index] = (new_tag, rows[index][1], len(members))
        elif action == 'DELETE':
            rows.pop(index)
            members = set()
        else:
            raise IsolationError('MISSING')
        for obj in data.objects if discard else members:
            if not writable(obj):
                continue
            raw = getattr(obj, TAGS)
            if obj not in members and token not in raw:
                continue
            tags = list(_tags(raw))
            if discard and token in tags:
                tags.remove(token)
            elif obj not in members:
                continue
            if obj in members:
                tags.append(new_tag)
            changes.append((obj, TAGS, ' '.join(tags)))
    encoded = json.dumps({'version': 1, 'sets': rows}, ensure_ascii=False) if rows else ''
    if action in {'UPDATE', 'DELETE'}:
        try:
            changes.extend(set_origins.revise_object(scene, token, new_tag if action == 'UPDATE' else ''))
        except ValueError as exc:
            raise IsolationError('DATA') from exc
    changes.append((scene, BOOKMARKS, encoded))
    replace(changes)
    if action in {'CREATE', 'UPDATE'}:
        return new_tag


def _import_views(context):
    """Yield only explicit Local View choices for this transaction's scene and layer."""
    if getattr(context, 'mode', None) != 'OBJECT':
        return
    manager = getattr(context, 'window_manager', None)
    for window in getattr(manager, 'windows', ()):
        if window.scene != context.scene or window.view_layer != context.view_layer:
            continue
        screen = window.screen
        for area in screen.areas:
            if area.type != 'VIEW_3D':
                continue
            view = area.spaces.active
            policy = getattr(view, 'axismeld_isolate_new_override', 0)
            if (not policy or view.id_data != screen or not view.local_view or
                    not view.axismeld_isolate_session or view.axismeld_isolate_auto_selected):
                continue
            key = (window.as_pointer(), screen.session_uid, area.as_pointer(), view.as_pointer(),
                   window.scene.session_uid, window.view_layer.as_pointer(),
                   view.axismeld_isolate_session, policy)
            yield key, view


def import_targets(context):
    # Never keep a screen, area, layer or object reference across a host read.
    return frozenset(key for key, _ in _import_views(context))


def apply_import(context, targets, created):
    """Called inside the import transaction, after all new objects are linked and selected."""
    if not targets:
        return
    # The same object may have a Base in other view layers. The RNA setter uses
    # the layer of the window owning this area, checked again in _import_views.
    for key, view in _import_views(context):
        if key in targets:
            for obj in created:
                obj.local_view_set(view, key[-1] > 0)


def _panel(context):
    view = context.space_data
    window = getattr(context, 'window', None)
    # Object.local_view_set uses the active view layer of the window owning this screen.
    # An overridden context can name another layer, for which a missing Base only warns.
    if window is not None and (window.scene != context.scene or window.view_layer != context.view_layer or
                               window.screen != view.id_data):
        raise IsolationError('MISSING')
    if getattr(getattr(context.area, 'spaces', None), 'active', view) != view:
        raise IsolationError('MISSING')
    if getattr(view, 'local_view', True) is None:
        raise IsolationError('MISSING')
    return (window.as_pointer() if window is not None else 0, context.scene.session_uid,
            context.view_layer.as_pointer(), view.id_data.session_uid, view.as_pointer())


def _included(obj, view, graph):
    # An original Object caches the flags from the last evaluated view layer.
    # Read the evaluated copy for this layer only, never retain it across updates.
    return (obj.evaluated_get(graph) if graph is not None else obj).local_view_get(view)


def has_previous(context):
    # Menu draw must not update the dependency graph or discard temporarily excluded IDs.
    try:
        saved = _previous.get(_panel(context))
        if saved is None:
            return False
        ids = set(saved)
        found = changed = False
        view = context.space_data
        graph = getattr(context.view_layer, 'depsgraph', None)
        for obj in context.view_layer.objects:
            included = obj.session_uid in ids
            found = found or included
            changed = changed or included != _included(obj, view, graph)
            if changed and (found or not ids):
                return True
    except (ReferenceError, RuntimeError, TypeError, IsolationError):
        pass
    return False


def clear_checks():
    global _generation
    _checks.clear()
    _generation += 1


def clear_previous():
    clear_checks()
    _previous.clear()
    _tags.cache_clear()


def session(context):
    """Only an ephemeral menu/checkbox guard. Manual history has a separate lifetime."""
    view = context.space_data
    local = getattr(view, 'local_view', None)
    pointer = local.as_pointer() if hasattr(local, 'as_pointer') else id(local)
    area = context.area
    return (_generation, area.as_pointer() if hasattr(area, 'as_pointer') else id(area),
            pointer, getattr(view, 'axismeld_isolate_session', 0))


@contextmanager
def changing_faces(context):
    """Keep the object's checks only for a successful face-only edit of this same local view."""
    if not _checks or context.space_data.local_view is None:
        yield
        return
    key = _panel(context)
    previous = _checks.get(key)
    if not previous or previous[0] != session(context):
        yield
        return
    yield
    if _checks.get(key) is not previous or context.space_data.local_view is None:
        return
    current = session(context)
    # A new mask gets a fresh serial, but it must not cross a reset, area or localvd.
    # _inspect still validates live Base membership and the directory at the next use.
    if current[:-1] == previous[0][:-1] and _panel(context) == key:
        _checks[key] = (current, *previous[1:])


def _check_panel(context, key, origin):
    if _panel(context) != key:
        raise IsolationError('MISSING')
    if session(context) != origin:
        _checks.pop(key, None)
        raise IsolationError('CHANGED')


def current(context):
    # local_view_set writes Base, but local_view_get reads evaluated flags on Object.
    key = _panel(context)
    origin = session(context)
    context.view_layer.update()
    _check_panel(context, key, origin)
    view = context.space_data
    graph = getattr(context.view_layer, 'depsgraph', None)
    return tuple(ob for ob in context.view_layer.objects if _included(ob, view, graph))


def _apply(context, key, before, target):
    view = context.space_data
    origin = session(context)
    touched = []
    try:
        _check_panel(context, key, origin)
        for obj in before ^ target:
            touched.append(obj)
            obj.local_view_set(view, obj in target)
        if set(current(context)) != target:
            raise RuntimeError('Could not verify local view membership')
        _check_panel(context, key, origin)
    except (ReferenceError, RuntimeError, TypeError, ValueError):
        # A setter can fail after a write. Try every touched object even if one fails again.
        for obj in reversed(touched):
            _check_panel(context, key, origin)
            try:
                obj.local_view_set(view, obj in before)
            except (ReferenceError, RuntimeError, TypeError, ValueError):
                continue
        _check_panel(context, key, origin)
        if set(current(context)) != before:
            raise RuntimeError('Could not restore local view membership')
        raise


def _inspect(context, key, before, rows, *, drawing=False):
    """One membership pass per opened list, never per button or ordinary viewport redraw."""
    objects = context.view_layer.objects
    groups = {token: array('q') for token, _, _ in rows}
    layer = set()
    for obj in objects:
        uid = obj.session_uid
        layer.add(uid)
        for token in _tags(getattr(obj, TAGS)):
            if token in groups:
                groups[token].append(uid)
    # A duplicate can offset a missing member. Check the scene separately.
    excluded = set()
    for obj in getattr(context.scene, 'objects', ()):
        if obj.session_uid not in layer:
            excluded.update(token for token in _tags(getattr(obj, TAGS)) if token in groups)
    records = {row[0]: (row, groups[row[0]]) for row in rows
               if row[0] not in excluded and len(groups[row[0]]) >= row[2]}
    state = _checks.get(key)
    if state and state[0] != session(context):
        _checks.pop(key)
        state = None
    if state:
        _, manual, active = state
        if (not layer.issuperset(manual) or
                any(records.get(token) != value for token, value in active.items()) or
                {uid for _, ids in active.values() for uid in ids} != {obj.session_uid for obj in before}):
            _checks.pop(key)
            if not drawing:
                raise IsolationError('CHANGED')
            state = None
    if not state:
        manual, active = array('q', sorted(obj.session_uid for obj in before)), {}
    # A visible menu button must still describe the same objects and checked groups at execution.
    digest = sha256(manual)
    for token in sorted(active):
        digest.update(token.encode('ascii'))
    return manual, active, records, digest


def menu_state(context, rows):
    """Return checked tokens and short-lived per-row evidence. Never refresh the depsgraph here."""
    try:
        key = _panel(context)
        if getattr(context.space_data, 'axismeld_isolate_auto_selected', False):
            _checks.pop(key, None)
            return frozenset(), {}
        graph = getattr(context.view_layer, 'depsgraph', None)
        before = {obj for obj in context.view_layer.objects if _included(obj, context.space_data, graph)}
        _, active, records, digest = _inspect(context, key, before, rows, drawing=True)
        return frozenset(active), {tag: _proof(digest, record) for tag, record in records.items()}
    except (AttributeError, ReferenceError, RuntimeError, TypeError, IsolationError):
        return frozenset(), {}


def _proof(digest, record):
    row, members = record
    proof = digest.copy()
    proof.update(str(row).encode('utf8'))
    proof.update(members)
    return proof.hexdigest()


def checked(context):
    """Read current check marks without changing view membership."""
    if not _checks:
        return frozenset()
    try:
        if _panel(context) in _checks:
            return menu_state(context, bookmarks(context.scene))[0]
    except (AttributeError, ReferenceError, RuntimeError, TypeError, IsolationError):
        pass
    return frozenset()


def _toggle(context, key, before, token, proof):
    if getattr(context.space_data, 'axismeld_isolate_auto_selected', False):
        _checks.pop(key, None)
        raise IsolationError('AUTO')
    rows = bookmarks(context.scene)
    find(rows, token, error=IsolationError)
    manual, active, records, digest = _inspect(context, key, before, rows)
    if token not in records:
        raise IsolationError('PARTIAL')
    if proof and proof != _proof(digest, records[token]):
        raise IsolationError('CHANGED')
    selected = active.copy()
    if token in selected:
        del selected[token]
    else:
        selected[token] = records[token]
    ids = {uid for _, members in selected.values() for uid in members} if selected else set(manual)
    target = {obj for obj in context.view_layer.objects if obj.session_uid in ids}
    return target, (session(context), manual, selected) if selected else None


def change(context, action, token='', *, toggle=False, proof=''):
    """Return how many saved members could not be found in this view layer."""
    key = _panel(context)
    before = set(current(context))
    objects = context.view_layer.objects
    missing = 0
    state = None
    if toggle:
        if action != 'BOOKMARK' or not token:
            raise IsolationError('MISSING')
        target, state = _toggle(context, key, before, token, proof)
    elif action == 'BOOKMARK':
        row = find(bookmarks(context.scene), token, error=IsolationError)
        target = {obj for obj in objects if token in _tags(getattr(obj, TAGS))}
        # Copies inherit a tag. A copy in this layer can offset the saved count
        # of an original object that is still in the scene but outside the layer.
        excluded = 0
        for obj in getattr(context.scene, 'objects', ()):
            if obj not in target:
                raw = getattr(obj, TAGS)
                if token in raw and token in _tags(raw):
                    excluded += 1
        missing = max(excluded, row[2] - len(target))
    elif action == 'PREVIOUS':
        if key not in _previous:
            raise IsolationError('MISSING')
        ids = set(_previous[key])
        target = {obj for obj in objects if obj.session_uid in ids}
        missing = len(ids) - len(target)
    else:
        # Outliner selections can include objects outside this local view.
        selected = {obj for obj in objects if obj.select_get(view_layer=context.view_layer)}
        if not selected:
            raise IsolationError('SELECTION')
        if action == 'LOAD':
            target = selected
        elif action == 'ADD':
            target = before | selected
        elif action == 'REMOVE':
            target = before - selected
        else:
            raise IsolationError('MISSING')
    if missing and not target:
        raise IsolationError('EMPTY')
    if target != before:
        previous = array('q', (obj.session_uid for obj in before))
        _apply(context, key, before, target)
        _previous.pop(key, None)
        if len(_previous) >= 32:
            _previous.pop(next(iter(_previous)))
        # Compact per-panel storage. Build the lookup set only at recall time.
        _previous[key] = previous
    # Manual commands, including no-op loads, take ownership of the current display.
    old = _checks.pop(key, None)
    if state:
        if len(_checks) >= 32:
            _checks.pop(next(iter(_checks)))
        _checks[key] = state
    if target != before or old or state:
        context.area.tag_redraw()
    return missing
