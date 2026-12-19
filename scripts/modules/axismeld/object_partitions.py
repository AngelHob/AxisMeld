# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Optional disjoint sets of local object quick-set tokens, scoped to one scene."""
import json

from . import set_management as sets, set_origins

FIELD = 'axismeld_quick_partitions'
_PREFIX = 'AMQP1:'


def rows(scene):
    raw = getattr(scene, FIELD, '')
    if not raw:
        return []
    try:
        if not isinstance(raw, str) or not raw.startswith(_PREFIX):
            raise ValueError
        parts = json.loads(raw[len(_PREFIX):])
        if not isinstance(parts, list) or not parts:
            raise ValueError
        ids, names = set(), set()
        for part in parts:
            if not isinstance(part, list):
                raise ValueError
            key, label, tokens = part
            if (sets.validate_name(label) != label or label in names or
                    not isinstance(tokens, list) or len(tokens) < 2):
                raise ValueError
            names.add(label)
            for token in (key, *tokens):
                if not sets.valid_token(token) or token in ids:
                    raise ValueError
                ids.add(token)
        return parts
    except (TypeError, ValueError, RecursionError) as exc:
        raise sets.SetError('DATA') from exc


def _change(scene, parts):
    raw = _PREFIX + json.dumps(parts, ensure_ascii=False, separators=(',', ':')) if parts else ''
    return scene, FIELD, raw


def _check(scene, tokens, replaced='', proposed=(), *, additional=()):
    from . import quick_sets as quick
    if set(tokens).intersection(set_origins.object_links(scene)):
        raise sets.SetError('PARTITION_LOCAL')
    index = {row[0]: row for row in quick.rows(scene)}
    if not index.keys() >= set(tokens):
        raise sets.SetError('MISSING')
    candidates = quick._candidates(scene, [index[t] for t in tokens if t != replaced])
    seen = set(additional)
    for token in tokens:
        if token == replaced:
            members = proposed
            if not set(members).issubset(scene.objects):
                raise sets.SetError('MISSING')
        else:
            members = quick._complete(scene, index[token], slots=candidates[token])
        if not seen.isdisjoint(members):
            raise sets.SetError('PARTITION_OVERLAP')
        seen.update(members)


def with_new_set(scene, key, token, members):
    """Stage a first membership only. Existing set tokens and their members never change."""
    from . import quick_sets as quick
    parts = rows(scene)
    part = sets.find(parts, key)
    objects = tuple(members)
    if not objects or not set(objects).issubset(scene.objects):
        raise sets.SetError('MISSING')
    if (not sets.valid_token(token) or any(token == k or token in slot for k, _, slot in parts)
            or any(row[0] == token for row in quick.rows(scene))):
        raise sets.SetError('DATA')
    _check(scene, part[2], additional=objects)
    part[2].append(token)
    return _change(scene, parts)


def edit(scene, action, *, key='', name='', tokens=()):
    """A partition edit never edits an object, a set, or the selection."""
    if not sets.writable(scene):
        raise sets.SetError('READ_ONLY')
    parts = rows(scene)
    tokens = list(tokens)
    if action == 'DISSOLVE':
        parts.remove(sets.find(parts, key))
    else:
        if not tokens or not all(map(sets.valid_token, tokens)) or len(tokens) != len(set(tokens)):
            raise sets.SetError('PARTITION_PICK')
        if action == 'CREATE' and not key:
            key = sets.new_token()
            part = [key, sets.unique_name(parts, name), []]
            parts.append(part)
        elif action in {'ADD', 'REMOVE'}:
            part = sets.find(parts, key)
        else:
            raise sets.SetError('MISSING')
        if action == 'REMOVE':
            if not set(tokens).issubset(part[2]):
                raise sets.SetError('PARTITION_PICK')
            part[2] = list(sets.combine(part[2], tokens, 'REMOVE'))
        else:
            if any(not set(tokens).isdisjoint(row[2]) for row in parts):
                raise sets.SetError('PARTITION_BOUND')
            part[2].extend(tokens)
        if len(part[2]) < 2:
            raise sets.SetError('PARTITION_SIZE')
        if action != 'REMOVE':
            _check(scene, part[2])
    sets.replace([_change(scene, parts)])
    return key


def revisions(scene, replacements, *, proposed=None):
    """Prepare atomic retagging. Join only removes slots. Explicit edits can add members."""
    if not replacements or not getattr(scene, FIELD, ''):
        return ()
    parts = rows(scene)
    dirty = False
    for _, _, tokens in parts:
        for i, old in enumerate(tokens):
            if old not in replacements:
                continue
            new = replacements[old]
            if not new:
                raise sets.SetError('PARTITION_BOUND')
            if proposed is not None:
                _check(scene, tokens, old, proposed)
            tokens[i] = new
            dirty = True
    if not dirty:
        return ()
    ids = [token for key, _, tokens in parts for token in (key, *tokens)]
    if len(ids) != len(set(ids)):
        raise sets.SetError('DATA')
    return (_change(scene, parts),)
