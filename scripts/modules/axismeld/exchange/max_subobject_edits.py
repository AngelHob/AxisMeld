# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Existing native memberships only. Any failure invalidates the disposable PATCH scene."""

from copy import deepcopy
import json
import os
from pathlib import Path
import re

if __package__:
    from . import max_named_sets as objects, max_subobject_sets as groups
else:
    import max_named_sets as objects
    import max_subobject_sets as groups


_FIELDS = {'handle', 'domain', 'name', 'items', 'sourceHash', 'topologyHash'}
_DOMAINS = {domain: (number, stem) for number, stem, domain in groups._LEVELS}
_WRITE = """(fn amReplaceMembers h label = (
    local api = (dotNetClass "Autodesk.Max.GlobalInterface").Instance
    local inode = api.COREInterface.GetINodeByHandle h
    if inode == undefined or inode.Handle != h do throw "Unresolved node handle"
    local obj = inode.ObjectRef
    local iface = (obj.GetType()).GetInterface "Autodesk.Max.IBaseObject"
    local methodInfo = iface.GetMethod "NewSetFromCurSel"
    local args = dotNetObject "System.Object[]" 1
    args.SetValue label 0
    methodInfo.Invoke obj args
    true
))"""


def _check(ok, reason):
    if not ok:
        raise ValueError('Max sub-object update / Max 子对象成员回写  ' + reason)


def _private(rt):
    _check(os.environ.get('AXISMELD_MAX_STANDALONE') == '1', 'STANDALONE_REQUIRED')
    job = Path(os.environ.get('AXISMELD_EXCHANGE_JOB', '')).resolve()
    _check(job.name == 'job.json' and job.is_file() and Path(rt.getMAXIniFile()).resolve() == job.parent / '3dsmax.ini'
           and json.loads(job.read_text(encoding='utf-8')).get('mode') == 'PATCH'
           and rt.maxVersion()[0] == 28000, 'PRIVATE_PATCH_REQUIRED')


def _key(row):
    return row['handle'], row['domain'], row['name']


def _edits(data, patch, *, capture=True):
    if 'maxComponentEdits' not in data and 'maxComponentEditsVersion' not in data:
        return {}
    version, rows = data.get('maxComponentEditsVersion'), data.get('maxComponentEdits')
    _check(patch is True and type(version) is int and version == 1 and isinstance(rows, list), 'VERSION')
    changes, seen = {}, set()
    for row in rows:
        _check(isinstance(row, dict) and row.keys() == _FIELDS, 'FIELDS')
        h, domain, name = key = _key(row)
        _check(isinstance(h, str) and re.fullmatch('[1-9][0-9]{0,9}', h) and int(h) <= 0xffffffff
               and isinstance(domain, str) and domain in _DOMAINS and isinstance(name, str)
               and name and name.isprintable() and name == name.strip(), 'KEY')
        lookup = h, domain, name.casefold()
        _check(lookup not in seen, 'DUPLICATE')
        seen.add(lookup)
        _check(all(isinstance(row[k], str) and re.fullmatch('[0-9a-f]{64}', row[k])
                   for k in ('sourceHash', 'topologyHash')), 'HASH')
        items = row['items']
        _check(isinstance(items, list) and items, 'EMPTY')
        for i, value in enumerate(items):
            if domain == 'EDGE':
                _check(isinstance(value, list) and len(value) == 2 and all(type(v) is int for v in value)
                       and 0 <= value[0] < value[1], 'EDGE')
            else:
                _check(type(value) is int and value >= 0, 'INDEX')
            _check(not i or items[i - 1] < value, 'ORDER')
        if objects._fingerprint(items) != row['sourceHash']:
            changes[key] = deepcopy(row) if capture else row
    return changes


def validate(data, *, patch):
    """The producer sends a non-empty delta, never local-only observations or no-op rows."""
    changes = _edits(data, patch, capture=False)
    _check(changes and len(changes) == len(data['maxComponentEdits']), 'NO_CHANGES')


def _topology(op, base):
    n = int(op.getNumVerts(base))
    edges = {}
    for i in range(1, op.getNumEdges(base) + 1):
        pair = tuple(sorted(int(v) - 1 for v in op.getEdgeVerts(base, i)))
        _check(len(pair) == 2 and 0 <= pair[0] < pair[1] < n and pair not in edges, 'AMBIGUOUS_EDGE')
        edges[pair] = i
    faces = []
    for i in range(1, op.getNumFaces(base) + 1):
        ring = [int(v) - 1 for v in op.getFaceVerts(base, i)]
        _check(len(ring) >= 3 and len(set(ring)) == len(ring) and
               all(tuple(sorted((ring[j - 1], v))) in edges for j, v in enumerate(ring)), 'FACE')
        faces.append(ring)
    return objects._fingerprint([n, faces, sorted(edges)]), edges, n, len(faces)


def _native_ids(changes, nodes, op):
    result = {}
    for handle in dict.fromkeys(k[0] for k in changes):
        _check(handle in nodes, 'UNSUPPORTED_OWNER')
        fingerprint, edges, point_count, face_count = _topology(op, nodes[handle].baseObject)
        for key, row in changes.items():
            if key[0] != handle:
                continue
            _check(row['topologyHash'] == fingerprint, 'TOPOLOGY')
            items = row['items']
            if key[1] == 'EDGE':
                _check(all(tuple(e) in edges for e in items), 'EDGE')
                result[key] = sorted(edges[tuple(e)] for e in items)
            else:
                _check(items[-1] < (point_count if key[1] == 'POINT' else face_count), 'INDEX')
                result[key] = [v + 1 for v in items]
    return result


def _selections(rt, nodes, ids):
    return {h: groups._selected(rt.polyOp, n.baseObject, ids) for h, n in nodes.items()}


def _inspect(rt, changes):
    ids = rt.execute('(fn amSetIDs bits = (bits as array))')
    # Never ask the READ copy fallback to reveal unrelated hidden members.
    nodes = {str(n.handle): n for n in groups._eligible(rt, list(rt.objects), set())
             if not any(groups._hidden(rt.polyOp, n.baseObject, ids))}
    native = _native_ids(changes, nodes, rt.polyOp)
    selected = _selections(rt, nodes, ids)
    scene = objects.snapshot(rt)
    warnings = set()
    rows = groups._collect(rt, list(nodes.values()), warnings)
    _check(not warnings, 'INCOMPLETE')
    table = {_key(r): r['items'] for r in rows}
    _check(len(table) == len(rows) and changes.keys() <= table.keys(), 'MISSING_OR_DUPLICATE')
    _check(selected == _selections(rt, nodes, ids) and scene == objects.snapshot(rt), 'READ_SIDE_EFFECT')
    return nodes, native, dict(groups=table, selected=selected, objects=scene)


def snapshot(rt, request, *, patch):
    changes = _edits(request, patch)
    if not changes:
        return None
    _private(rt)
    _, _, before = _inspect(rt, changes)
    for key, row in changes.items():
        _check(objects._fingerprint(before['groups'][key]) == row['sourceHash'], 'MEMBERS_CHANGED')
    return changes, before


def _replace(rt, nodes, native, before):
    mode = rt.getCommandPanelTaskMode()
    modify = mode == rt.name('modify')
    current = rt.modPanel.getCurrentObject() if modify else None
    old_level = rt.subObjectLevel if modify else None
    previous = list(rt.selection)
    handles = groups._selection(rt)
    level = rt.execute('(fn amSetLevel n = (subObjectLevel = n; subObjectLevel))')
    bits = rt.execute('(fn amSetBits values = (values as bitarray))')
    ids = rt.execute('(fn amSetIDs bits = (bits as array))')
    access = rt.execute(groups._ACCESS)
    write = rt.execute(_WRITE)
    op = rt.polyOp
    try:
        if old_level:
            level(0)
        for key, values in native.items():
            h, domain, name = key
            number, stem = _DOMAINS[domain]
            node = nodes[h]
            base = node.baseObject
            get = getattr(op, 'get' + stem + 'Selection')
            put = getattr(op, 'set' + stem + 'Selection')
            groups._focus(rt, node)
            try:
                _check(level(number) == number and not any(groups._hidden(op, base, ids)), 'FOCUS')
                labels = list(access(int(h), 0, ''))
                _check([s for s in labels if s.casefold() == name.casefold()] == [name], 'NAME')
                put(base, bits(rt.Array()))
                _check(not len(ids(get(base))), 'CLEAR')
                access(int(h), 1, name)
                _check(groups._items(op, base, domain, list(ids(get(base)))) == before['groups'][key],
                       'MEMBERS_CHANGED')
                put(base, bits(rt.Array(*values)))
                _check(list(ids(get(base))) == values and groups._selection(rt) == [int(h)]
                       and rt.modPanel.getCurrentObject() == base and rt.subObjectLevel == number
                       and not any(groups._hidden(op, base, ids))
                       and list(access(int(h), 0, '')) == labels, 'TARGET')
                _check(write(int(h), name), 'UPDATE')
                _check(sorted(access(int(h), 0, '')) == sorted(labels), 'LABELS_CHANGED')
            finally:
                level(0)
                for part, old in before['selected'][h].items():
                    if list(ids(getattr(op, 'get' + part + 'Selection')(base))) != old:
                        getattr(op, 'set' + part + 'Selection')(base, bits(rt.Array(*old)))
    finally:
        if groups._selection(rt) != handles:
            if previous:
                rt.select(rt.Array(*previous))
            else:
                rt.clearSelection()
        if rt.getCommandPanelTaskMode() != mode:
            rt.setCommandPanelTaskMode(mode=mode)
        if current is not None and rt.modPanel.getCurrentObject() != current:
            rt.modPanel.setCurrentObject(current)
        if old_level:
            level(old_level)
        _check(groups._selection(rt) == handles and rt.getCommandPanelTaskMode() == mode and
               (not modify or (rt.modPanel.getCurrentObject() == current and rt.subObjectLevel == old_level))
               and _selections(rt, nodes, ids) == before['selected'], 'RESTORE')


def apply(rt, snapshot):
    if snapshot is None:
        return None
    _private(rt)
    changes, original = snapshot
    nodes, native, before = _inspect(rt, changes)
    # The caller may already have applied a separate scene object-set patch.
    _check(before['groups'] == original['groups'] and before['selected'] == original['selected'], 'STALE')
    _replace(rt, nodes, native, before)
    expected = dict(before, groups={**before['groups'], **{k: row['items'] for k, row in changes.items()}})
    _check(_inspect(rt, changes)[2] == expected, 'WRITE')
    return changes, expected


def verify(rt, receipt):
    if receipt is not None:
        _private(rt)
        changes, expected = receipt
        _check(_inspect(rt, changes)[2] == expected, 'REOPEN')
