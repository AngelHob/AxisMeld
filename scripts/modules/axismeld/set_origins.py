# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Follow explicit set revisions without making a stale UI token valid again."""

import json

from . import set_management as sets

OBJECT_LINKS = 'axismeld_quick_origins'
MANIFEST = 'axismeld_quick_manifest'
_LINK_PREFIX = 'AMQO1:'
MANIFEST_PREFIX = 'AMQM1:'


def object_links(scene):
    """Only imported sets have an entry. Empty native scenes require no property."""
    raw = getattr(scene, OBJECT_LINKS, '')
    if not raw:
        return {}
    try:
        if not raw.startswith(_LINK_PREFIX):
            raise ValueError
        rows = json.loads(raw[len(_LINK_PREFIX):])
        if not isinstance(rows, list):
            raise ValueError
        result = {}
        for row in rows:
            if not isinstance(row, list) or len(row) != 2 or not all(map(sets.valid_token, row)):
                raise ValueError
            current, origin = row
            if current in result:
                raise ValueError
            result[current] = origin
        if len(set(result.values())) != len(result):
            raise ValueError
        return result
    except (ValueError, RecursionError, TypeError) as exc:
        raise sets.SetError('DATA') from exc


def _change(scene, links):
    rows = sorted(links.items())
    value = _LINK_PREFIX + json.dumps(rows, separators=(',', ':')) if rows else ''
    return scene, OBJECT_LINKS, value


def link_objects(scene, tokens):
    tokens = list(tokens)
    if not tokens:
        return ()
    links = object_links(scene)
    if (not all(map(sets.valid_token, tokens)) or len(set(tokens)) != len(tokens) or
            set(tokens).intersection(links) or set(tokens).intersection(links.values())):
        raise sets.SetError('DATA')
    links.update((token, token) for token in tokens)
    return (_change(scene, links),)


def revise_object(scene, old, new):
    """Return an extra RNA write for the same transaction as the scene directory."""
    if not old or not getattr(scene, OBJECT_LINKS, ''):
        return ()
    links = object_links(scene)
    if old not in links:
        return ()
    origin = links.pop(old)
    if new:
        if not sets.valid_token(new) or new in links or new in links.values() or new == old:
            raise sets.SetError('DATA')
        links[new] = origin
    return (_change(scene, links),)


def component(parts):
    """All participants must describe the very same imported set."""
    values = {row[4].get('origin', '') for row in parts.values()}
    if len(values) > 1:
        raise sets.SetError('BROKEN')
    return next(iter(values), '')
