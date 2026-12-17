# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Scene bookmarks and per-viewport history for native local view."""
from array import array
from functools import lru_cache
import json

from . import set_origins
from .set_management import find, new_token, replace, unique_name, valid_token, writable


BOOKMARKS = 'axismeld_isolate_bookmarks'
TAGS = 'axismeld_isolate_tags'
_previous = {}


class IsolationError(ValueError):
    """An invalid bookmark or unavailable view."""


def _name(name):
    if not isinstance(name, str) or not name or name != name.strip() or len(name) > 80 or not name.isprintable():
        raise IsolationError('NAME')
    return name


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
            if (not valid_token(tag) or tag in seen or _name(name) in names or
                    type(count) is not int or count < 0):
                raise ValueError
            seen.add(tag)
            names.add(name)
            rows.append((tag, name, count))
        return rows
    except (KeyError, ValueError, RecursionError) as exc:
        raise IsolationError('DATA') from exc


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
        name = unique_name(rows, name.strip(), exclude=rows[index] if index is not None else None,
                           error=IsolationError)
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


def _panel(context):
    view = context.space_data
    window = getattr(context, 'window', None)
    # Object.local_view_set uses the active view layer of the window owning this screen.
    # An overridden context can name another layer, for which a missing Base only warns.
    if window is not None and (window.scene != context.scene or window.view_layer != context.view_layer or
                               window.screen != view.id_data):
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


def clear_previous():
    _previous.clear()
    _tags.cache_clear()


def _check_panel(context, key):
    if _panel(context) != key:
        raise IsolationError('MISSING')


def current(context):
    # local_view_set writes Base, but local_view_get reads evaluated flags on Object.
    key = _panel(context)
    context.view_layer.update()
    _check_panel(context, key)
    view = context.space_data
    graph = getattr(context.view_layer, 'depsgraph', None)
    return tuple(ob for ob in context.view_layer.objects if _included(ob, view, graph))


def _apply(context, key, before, target):
    view = context.space_data
    touched = []
    try:
        _check_panel(context, key)
        for obj in before ^ target:
            touched.append(obj)
            obj.local_view_set(view, obj in target)
        if set(current(context)) != target:
            raise RuntimeError('Could not verify local view membership')
        _check_panel(context, key)
    except (ReferenceError, RuntimeError, TypeError, ValueError):
        # A setter can fail after a write. Try every touched object even if one fails again.
        for obj in reversed(touched):
            _check_panel(context, key)
            try:
                obj.local_view_set(view, obj in before)
            except (ReferenceError, RuntimeError, TypeError, ValueError):
                continue
        _check_panel(context, key)
        if set(current(context)) != before:
            raise RuntimeError('Could not restore local view membership')
        raise


def change(context, action, token=''):
    """Return how many saved members could not be found in this view layer."""
    key = _panel(context)
    before = set(current(context))
    objects = context.view_layer.objects
    missing = 0
    if action == 'BOOKMARK':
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
        context.area.tag_redraw()
    return missing
