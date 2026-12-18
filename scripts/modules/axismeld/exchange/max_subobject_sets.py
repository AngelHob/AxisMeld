# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only extraction at the end of a disposable, standalone 3ds Max READ job."""

from collections import Counter
import json
import os
from pathlib import Path


_LEVELS = ((1, 'Vert', 'POINT'), (2, 'Edge', 'EDGE'), (4, 'Face', 'FACE'))

# Only fixed expressions. Labels are data, including quotes and non-ASCII text.
_ACCESS = """(fn amReadNativeSet h op label = (
    local api = (dotNetClass "Autodesk.Max.GlobalInterface").Instance
    local inode = api.COREInterface.GetINodeByHandle h
    if inode == undefined or inode.Handle != h do throw "Unresolved node handle"
    local obj = inode.ObjectRef
    if op == 0 then (
        local n = obj.NumNamedSelSets
        if n < 0 or n > 8192 do throw "Unexpected named set count"
        for i = 0 to (n - 1) collect (obj.GetNamedSelSetName i)
    ) else (
        local iface = (obj.GetType()).GetInterface "Autodesk.Max.IBaseObject"
        local methodInfo = iface.GetMethod "ActivateSubSelSet"
        local args = dotNetObject "System.Object[]" 1
        args.SetValue label 0
        methodInfo.Invoke obj args
        true
    )
))"""


class _Skip(ValueError):
    pass


class _Restore(RuntimeError):
    pass


def _require(ok, reason):
    if not ok:
        raise _Skip(reason)


def _warn(warnings, code, owner=''):
    warnings.add(('Max sub-object sets skipped / 已跳过 Max 子对象命名集  ' + code + ' ' + owner).rstrip())


def _private(rt):
    _require(os.environ.get('AXISMELD_MAX_STANDALONE') == '1', 'STANDALONE_REQUIRED')
    job = Path(os.environ['AXISMELD_EXCHANGE_JOB']).resolve(strict=True)
    _require(job.name == 'job.json' and Path(rt.getMAXIniFile()).resolve() == job.parent / '3dsmax.ini'
             and json.loads(job.read_text(encoding='utf-8')).get('mode') == 'READ', 'PRIVATE_READ_REQUIRED')
    _require(rt.maxVersion()[0] == 28000, 'VERSION')


def _eligible(rt, nodes, warnings):
    from pymxs import byref

    # A reference may share the base even when it has a different modifier stack.
    bases = Counter(int(rt.getHandleByAnim(n.baseObject)) for n in rt.objects
                    if str(rt.superClassOf(n)).lower() == 'geometryclass')
    seen = set()
    for node in nodes:
        owner = ''
        try:
            h = int(node.handle)
            owner = str(h)
            _require(h > 0 and rt.isValidNode(node) and rt.maxOps.getNodeByHandle(h) == node, 'IDENTITY')
            if h in seen:
                continue
            seen.add(h)
            if str(rt.superClassOf(node)).lower() != 'geometryclass':
                continue
            _require(not rt.isSceneXrefNode(node) and not rt.isKindOf(node, rt.XRefObject)
                     and (not rt.objXRefMgr.recordCount or rt.objXRefMgr.isNodeXRefed(node) is None), 'XREF')
            base = node.baseObject
            if len(node.modifiers) or str(rt.classOf(base)).lower() != 'editable_poly':
                _warn(warnings, 'STACK_OR_TYPE')
                continue
            key = int(rt.getHandleByAnim(base))
            _require(key > 0 and bases[key] == 1 and rt.instanceMgr.getInstances(node, byref(None))[0] == 1,
                     'SHARED')
            _require(not node.isHidden and not node.isFrozen, 'HIDDEN_OR_FROZEN')
            yield node
        except Exception as exc:
            _warn(warnings, str(exc) if isinstance(exc, _Skip) else 'IDENTITY', owner)


def _items(op, base, domain, ids):
    _require(ids, 'EMPTY_OR_UNAVAILABLE')
    n = op.getNumVerts(base)
    count = n if domain == 'POINT' else op.getNumEdges(base) if domain == 'EDGE' else op.getNumFaces(base)
    _require(1 <= ids[0] <= ids[-1] <= count and all(a < b for a, b in zip(ids, ids[1:])), 'INDICES')
    if domain == 'EDGE':
        edges = []
        for index in ids:
            a, b = sorted(int(v) for v in op.getEdgeVerts(base, index))
            _require(1 <= a < b <= n, 'ENDPOINTS')
            edges.append([a - 1, b - 1])
        edges.sort()
        _require(all(a != b for a, b in zip(edges, edges[1:])), 'AMBIGUOUS_EDGE')
        return edges
    if domain == 'FACE':
        for index in ids:
            ring = list(map(int, op.getFaceVerts(base, index)))
            _require(len(ring) >= 3 and len(set(ring)) == len(ring) and min(ring) >= 1 and max(ring) <= n, 'RING')
    return [i - 1 for i in ids]


def _selection(rt):
    return [int(n.handle) for n in rt.selection]


def _hidden(op, base, indices):
    """A partial activation can look valid, even if only one member is hidden."""
    try:
        return (tuple(indices(op.getHiddenFaces(base))), tuple(indices(op.getHiddenVerts(base))))
    except Exception as exc:
        raise _Skip('VISIBILITY') from exc


def _show_all(op, base, indices):
    try:
        op.unHideAllFaces(base)
        op.unHideAllVerts(base)
    except Exception as exc:
        raise _Skip('VISIBILITY') from exc
    _require(not any(_hidden(op, base, indices)), 'VISIBILITY')


def _focus(rt, node):
    rt.select(node)
    rt.execute('max modify mode')
    rt.modPanel.setCurrentObject(node.baseObject)
    _require(_selection(rt) == [int(node.handle)] and rt.modPanel.getCurrentObject() == node.baseObject, 'FOCUS')


def _selected(op, base, indices):
    return {stem: list(indices(getattr(op, 'get' + stem + 'Selection')(base))) for _, stem, _ in _LEVELS}


def _same_mesh(op, source, clone):
    for count, get, point in ((op.getNumVerts, op.getVert, True), (op.getNumEdges, op.getEdgeVerts, False),
                              (op.getNumFaces, op.getFaceVerts, False)):
        n = count(source)
        _require(n == count(clone), 'COPY_TOPOLOGY')
        for i in range(1, n + 1):
            a, b = get(source, i), get(clone, i)
            if point:
                _require((a.x, a.y, a.z) == (b.x, b.y, b.z), 'COPY_TOPOLOGY')
            else:
                _require(tuple(a) == tuple(b), 'COPY_TOPOLOGY')


def _copy_rows(rt, node, access, level, bits, indices, warnings):
    # Only enumerate on the source. Re-applying even an identical edge selection
    # after hiding its face can drop a preselected edge in 3ds Max 2026.
    expected = {}
    try:
        _focus(rt, node)
        for number, stem, _ in _LEVELS:
            _require(level(number) == number and _selection(rt) == [int(node.handle)]
                     and rt.modPanel.getCurrentObject() == node.baseObject, 'LEVEL')
            expected[stem] = list(access(int(node.handle), 0, ""))
    finally:
        level(0)
    if not any(expected.values()):
        return []

    def inventory():
        return {int(n.handle): int(rt.getHandleByAnim(n.baseObject)) for n in rt.objects}

    prior = inventory()
    clone = None
    try:
        candidate = rt.copy(node)
        h, key = int(candidate.handle), int(rt.getHandleByAnim(candidate.baseObject))
        _require(h > 0 and h not in prior and key > 0 and key not in prior.values()
                 and rt.isValidNode(candidate) and rt.maxOps.getNodeByHandle(h) == candidate
                 and inventory() == {**prior, h: key}, 'COPY_IDENTITY')
        clone = candidate
        _require(not len(clone.modifiers) and str(rt.classOf(clone.baseObject)).lower() == 'editable_poly',
                 'COPY_TYPE')
        _same_mesh(rt.polyOp, node.baseObject, clone.baseObject)
        rows = _owner(rt, clone, access, level, bits, indices, warnings, expected=expected)
        for row in rows:
            row['handle'] = str(node.handle)
        return rows
    finally:
        try:
            if clone is not None:
                if (not rt.isValidNode(clone) or rt.maxOps.getNodeByHandle(h) != clone
                        or inventory() != {**prior, h: key}):
                    raise _Restore()
                rt.delete(clone)
            if inventory() != prior:
                raise _Restore()
        except Exception as exc:
            raise _Restore() from exc


def _owner(rt, node, access, level, bits, indices, warnings, *, expected=None):
    handle, base = int(node.handle), node.baseObject
    op = rt.polyOp
    get = {stem: getattr(op, 'get' + stem + 'Selection') for _, stem, _ in _LEVELS}
    put = {stem: getattr(op, 'set' + stem + 'Selection') for _, stem, _ in _LEVELS}
    if expected is None:
        _require(not any(_hidden(op, base, indices)), 'VISIBILITY')
        before = _selected(op, base, indices)
    rows = []
    try:
        _focus(rt, node)
        if expected is not None:
            _show_all(op, base, indices)
        for number, stem, domain in _LEVELS:
            _require(level(number) == number, 'LEVEL')
            labels = list(access(handle, 0, ""))
            if expected is not None:
                _require(labels == expected[stem], 'COPY_NAMES')
            counts = Counter(s.casefold() for s in labels if isinstance(s, str))
            for label in labels:
                try:
                    _require(isinstance(label, str) and label and label.isprintable()
                             and label == label.strip() and counts[label.casefold()] == 1, 'LABEL')
                    put[stem](base, bits(rt.Array()))
                    _require(not len(indices(get[stem](base))), 'CLEAR')
                    access(handle, 1, label)
                    _require(_selection(rt) == [handle] and rt.modPanel.getCurrentObject() == base
                             and rt.subObjectLevel == number, 'FOCUS')
                    _require(not any(_hidden(op, base, indices)), 'VISIBILITY')
                    items = _items(op, base, domain, list(map(int, indices(get[stem](base)))))
                    rows.append(dict(handle=str(handle), domain=domain, name=label, items=items))
                except _Skip as exc:
                    if expected is not None or str(exc) in {'FOCUS', 'CLEAR', 'VISIBILITY'}:
                        raise
                    _warn(warnings, str(exc), f'{handle}/{domain}')
    finally:
        try:
            level(0)
            if expected is None:
                if any(_hidden(op, base, indices)):
                    _show_all(op, base, indices)
                for stem, old in before.items():
                    if list(indices(get[stem](base))) != old:
                        put[stem](base, bits(rt.Array(*old)))
                if any(_hidden(op, base, indices)) or _selected(op, base, indices) != before:
                    raise _Restore()
        except Exception as exc:
            raise _Restore() from exc
    return rows


def _collect(rt, nodes, warnings, *, writable=None):
    mode = rt.getCommandPanelTaskMode()
    modify = mode == rt.name('modify')
    previous = list(rt.selection)
    handles = _selection(rt)
    current = rt.modPanel.getCurrentObject() if modify else None
    old_level = rt.subObjectLevel if modify else None
    _require(not rt.modPanel.getPinStack(), 'PINNED')
    if old_level:
        _require(len(previous) == 1 and previous[0] in nodes and current == previous[0].baseObject, 'ACTIVE_LEVEL')
    access = rt.execute(_ACCESS)
    level = rt.execute('(fn amSetLevel n = (subObjectLevel = n; subObjectLevel))')
    bits = rt.execute('(fn amSetBits values = (values as bitarray))')
    indices = rt.execute('(fn amSetIDs bits = (bits as array))')
    rows = []
    pending, protected, direct_owners = [], [], []
    for node in nodes:
        try:
            base = node.baseObject
            masks = _hidden(rt.polyOp, base, indices)
            if any(masks):
                protected.append((base, masks, _selected(rt.polyOp, base, indices)))
            pending.append((node, _copy_rows if any(masks) else _owner))
        except Exception:
            _warn(warnings, 'VISIBILITY', str(node.handle))
    try:
        if old_level:
            level(0)
        for node, collect in pending:
            try:
                owner_rows = collect(rt, node, access, level, bits, indices, warnings)
                rows.extend(owner_rows)
                if collect is _owner and owner_rows:
                    direct_owners.append(str(node.handle))
            except _Restore:
                raise
            except Exception as exc:
                _warn(warnings, str(exc) if isinstance(exc, _Skip) else 'UNAVAILABLE', str(node.handle))
    finally:
        try:
            if _selection(rt) != handles:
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
            for base, masks, selected in protected:
                if _hidden(rt.polyOp, base, indices) != masks or _selected(rt.polyOp, base, indices) != selected:
                    raise _Restore()
            if (_selection(rt) != handles or rt.getCommandPanelTaskMode() != mode or
                    (modify and (rt.modPanel.getCurrentObject() != current or rt.subObjectLevel != old_level))):
                raise _Restore()
        except Exception as exc:
            raise _Restore() from exc
    # Publish capabilities only after verifying all original selections and panel state.
    if writable is not None:
        writable.extend(direct_owners)
    return rows


def read(rt, nodes, warnings, *, writable=None):
    """Best-effort groups only. The caller must close this private process without saving."""
    try:
        nodes = tuple(nodes)
        if not nodes:
            return []
        _private(rt)
        allowed = list(_eligible(rt, nodes, warnings))
        return _collect(rt, allowed, warnings, writable=writable) if allowed else []
    except _Restore:
        _warn(warnings, 'RESTORE_FAILED')
    except Exception as exc:
        _warn(warnings, str(exc) if isinstance(exc, _Skip) else 'UNAVAILABLE')
    return []
