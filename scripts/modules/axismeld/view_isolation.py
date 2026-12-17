# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Scene bookmarks and per-viewport history for native local view."""
from array import array
from functools import lru_cache
import json

from .set_management import find, new_token, replace, unique_name, valid_token, writable


BOOKMARKS = 'axismeld_isolate_bookmarks'
TAGS = 'axismeld_isolate_tags'
_previous = {}


class IsolationError(ValueError):
    """An operation rejected before changing the view or scene."""


def _name(name):
    if not isinstance(name, str) or not name or len(name) > 80 or not name.isprintable():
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
    if not all(map(valid_token, tags)):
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
    changes.append((scene, BOOKMARKS, encoded))
    replace(changes)


def _panel(context):
    view = context.space_data
    return (context.scene.session_uid, context.view_layer.as_pointer(), view.id_data.session_uid, view.as_pointer())


def has_previous(context):
    return _panel(context) in _previous


def clear_previous():
    _previous.clear()
    _tags.cache_clear()


def current(context):
    # local_view_set writes Base, but local_view_get reads evaluated flags on Object.
    context.view_layer.update()
    view = context.space_data
    return tuple(ob for ob in context.view_layer.objects if ob.local_view_get(view))


def change(context, action, token=''):
    """Return how many saved members could not be found in this view layer."""
    before = set(current(context))
    objects = context.view_layer.objects
    key = _panel(context)
    missing = 0
    if action == 'BOOKMARK':
        row = find(bookmarks(context.scene), token, error=IsolationError)
        target = {obj for obj in objects if token in _tags(getattr(obj, TAGS))}
        missing = max(0, row[2] - len(target))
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
        view = context.space_data
        done = []
        try:
            for obj in before ^ target:
                obj.local_view_set(view, obj in target)
                done.append(obj)
        except (ReferenceError, RuntimeError, TypeError):
            for obj in reversed(done):
                obj.local_view_set(view, obj in before)
            raise
        _previous.pop(key, None)
        if len(_previous) >= 32:
            _previous.pop(next(iter(_previous)))
        # Compact per-panel storage. Build the lookup set only at recall time.
        _previous[key] = array('q', (obj.session_uid for obj in before))
        context.area.tag_redraw()
    return missing
