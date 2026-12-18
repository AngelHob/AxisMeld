# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""3ds Max object-level named selection sets. No scene selection is changed."""

from collections import Counter
from hashlib import sha256
import json


def _require(value, reason):
    if not value:
        raise ValueError('Max named selection set / Max 命名选择集  ' + reason)


def _fingerprint(value):
    # Keep in sync with exchange.direct.fingerprint in the Blender process.
    digest = sha256()
    for chunk in json.JSONEncoder(sort_keys=True, separators=(',', ':'), allow_nan=False).iterencode(value):
        digest.update(chunk.encode('utf8'))
    return digest.hexdigest()


def _safe_name(value):
    return (isinstance(value, str) and 0 < len(value) <= 80 and
            value == value.strip() and value.isprintable())


def _uid(name, handles):
    # Anchor to the specific host file, which the caller also verifies by SHA-256.
    return 'max-set:' + _fingerprint([name, handles])


def _rows(handles):
    return [dict(id=key, domain='OBJECT', items=[]) for key in sorted(handles)]


def _editable(rt, node):
    return not (rt.isSceneXrefNode(node) or rt.isKindOf(node, rt.XRefObject))


def _handle(rt, i, j):
    # A stale native wrapper can be non-None and still throw on .handle. Never
    # accept an XRef or a deleted node by matching an unrelated local handle.
    try:
        node = rt.getNamedSelSetItem(i, j)
        if node is not None and rt.isValidNode(node):
            handle = node.handle
            if rt.maxOps.getNodeByHandle(handle) == node:
                return str(handle)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        pass
    return None


def snapshot(rt, *, reading=False, request=None):
    """Indexed lookup preserves distinct members even under duplicate labels."""
    if request is not None:
        _validate_domains(request)
    result = []
    for i in range(1, int(rt.getNumNamedSelSets()) + 1):
        name = str(rt.getNamedSelSetName(i))
        keys = tuple(_handle(rt, i, j) for j in range(1, int(rt.getNamedSelSetItemCount(i)) + 1))
        _require(reading or None not in keys, 'INVALID_NODE')
        result.append((name, keys))
    return tuple(result)


def read(rt, nodes, warnings):
    mapping = {str(node.handle): node for node in nodes}
    native = snapshot(rt, reading=True)
    counts = Counter(name for name, _ in native)
    groups = []
    for name, handles in native:
        reason = None
        if not _safe_name(name) or counts[name] != 1:
            reason = 'NAME'
        elif not handles:
            reason = 'EMPTY'
        elif len(set(handles)) != len(handles) or not all(key in mapping for key in handles):
            reason = 'MEMBERS'
        elif not all(_editable(rt, mapping[key]) for key in handles):
            reason = 'REFERENCE'
        if reason:
            label = name[:80] if _safe_name(name) else '…'
            warnings.add(f'Named selection set skipped / 已跳过命名选择集  {label}  ({reason})')
            continue
        members = _rows(handles)
        groups.append(dict(id=_uid(name, handles), name=name, members=members,
                           sourceName=name, sourceHash=_fingerprint(members)))
    return groups


def _plan(rt, mapping, native, groups, *, patch):
    # Resolve the full request before changing anything. A native rename to an
    # occupied name can alias two distinct sets, including a pre-existing empty one.
    expected = list(native)
    reserved = Counter(name for name, _ in native)
    sources = {_uid(name, keys): i for i, (name, keys) in enumerate(native)
               if reserved[name] == 1 and _safe_name(name) and keys and
               None not in keys and len(set(keys)) == len(keys)}
    changes = []
    touched = set()
    by_handle = {str(node.handle): node for node in mapping.values()}
    _require(len(by_handle) == len(mapping), 'AMBIGUOUS_NODE')
    for group in groups:
        _require(isinstance(group, dict) and isinstance(group.get('id'), str), 'GROUP')
        uid, name, members = group['id'], group.get('name'), group.get('members')
        _require(_safe_name(name) and isinstance(members, list) and members, 'EMPTY')
        old, prior = None, ()
        if uid:
            _require(patch and uid in sources and uid not in touched, 'SOURCE')
            i = sources[uid]
            old, prior = native[i]
            _require(group.get('sourceName') == old and
                     group.get('sourceHash') == _fingerprint(_rows(prior)), 'MEMBERS_CHANGED')
            touched.add(uid)
        else:
            _require('sourceName' not in group and 'sourceHash' not in group, 'SOURCE')
            i = len(expected)
            expected.append(None)
        if name != old:
            _require(not reserved[name], 'NAME_CONFLICT')
            reserved[name] = 1
        keys = []
        for row in members:
            _require(row['id'] in mapping, 'NODE')
            keys.append(str(mapping[row['id']].handle))
        incoming = set(keys)
        original = set(prior)
        _require(len(incoming) == len(keys) and all(h in by_handle and _editable(rt, by_handle[h])
                                                   for h in original | incoming), 'REFERENCE')
        ordered = tuple(h for h in prior if h in incoming) + tuple(h for h in keys if h not in original)
        expected[i] = (name, ordered)
        changes.append((old, name, [by_handle[h] for h in ordered] if prior != ordered else None))
    return tuple(expected), changes


def _validate_domains(data):
    """Reject unsupported roles before geometry edits, even for empty directories."""
    _require(isinstance(data, dict) and not {'isolateSets', 'isolateSetsVersion', 'quickSetMeshes',
                                            'faceBookmarks', 'faceBookmarksVersion',
                                            'maxComponentSets', 'maxComponentSetsVersion',
                                            'maxComponentWritable'}.intersection(data), 'DOMAIN')
    groups = data.get('quickSets', [])
    if 'quickSets' in data or 'quickSetsVersion' in data:
        _require(type(data.get('quickSetsVersion')) is int and data['quickSetsVersion'] == 1 and
                 isinstance(data.get('quickSets'), list), 'VERSION')
    for group in groups:
        _require(isinstance(group, dict), 'GROUP')
        members = group.get('members')
        _require(isinstance(members, list) and members, 'EMPTY')
        for row in members:
            _require(isinstance(row, dict) and row.keys() == {'id', 'domain', 'items'} and
                     row['domain'] == 'OBJECT' and row['items'] == [] and isinstance(row['id'], str), 'NODE')
    return groups


def apply(rt, data, mapping, native, *, patch):
    """Use fixed MAXScript functions with names and nodes passed only as values."""
    groups = _validate_domains(data)
    _require(snapshot(rt) == native, 'SOURCE_CHANGED')
    if not groups:
        return native
    expected, changes = _plan(rt, mapping, native, groups, patch=patch)
    selected = tuple(n.handle for n in rt.selection)
    rename = rt.execute('(fn amRenameSet oldLabel newLabel = (local grp = selectionSets[oldLabel]; '
                        'grp.name = newLabel; true))')
    put = rt.execute('(fn amPutSet label nodes = (selectionSets[label] = nodes; true))')
    for old, name, nodes in changes:
        if old is not None and old != name:
            _require(rename(old, name), 'RENAME')
        if nodes is not None:
            _require(put(name, rt.Array(*nodes)), 'UPDATE')
    _require(tuple(n.handle for n in rt.selection) == selected, 'SELECTION_CHANGED')
    _require(snapshot(rt) == expected, 'WRITE')
    return expected


def verify(rt, expected):
    _require(snapshot(rt) == expected, 'REOPEN')
