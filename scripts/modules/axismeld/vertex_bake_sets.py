# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object-only vertex bake sets. The calling undo operator confirms reassignment."""

from functools import wraps
import json
from typing import NamedTuple

from . import set_management as sets


SETS = 'axismeld_vertex_bake_sets'
TAGS = 'axismeld_vertex_bake_members'
_DIRECTORY = 'AXMBS1 '
_MEMBERS = 'AXMBM1 '
_LIMIT = 1 << 20


class Record(NamedTuple):
    token: str
    name: str
    mode: str
    domain: str
    output: str


class _Error(ValueError):
    pass


def _public(function):
    @wraps(function)
    def guarded(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except _Error:
            raise
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, RecursionError) as exc:
            raise _Error('Invalid vertex bake set data or unavailable target / 顶点烘焙集数据无效或目标已失效') from exc
    return guarded


def _bounded(raw):
    if not isinstance(raw, str) or len(raw) > _LIMIT or len(raw.encode('utf-8')) > _LIMIT:
        raise _Error('Invalid or oversized vertex bake set data / 顶点烘焙集数据无效或过大')
    return raw


def _record(token, name, mode, domain, output):
    if not sets.valid_token(token) or mode not in ('DIFFUSE', 'COMBINED', 'AO', 'EMIT') or domain not in ('POINT', 'CORNER'):
        raise _Error('Invalid bake set, mode or color domain / 烘焙集、模式或颜色域无效')
    try:
        name = sets.validate_name(name)
    except sets.SetError:
        raise _Error('Use a printable name of 1–80 characters / 名称限 1 至 80 个可打印字符') from None
    if (not isinstance(output, str) or not output.isprintable() or not output.strip() or
            output.strip().startswith('.') or len(output.strip().encode('utf-8')) > 63):
        raise _Error('Use a visible color name of 1–63 UTF-8 bytes / 颜色层名称须可见且为 1 至 63 个 UTF-8 字节')
    return Record(token, name, mode, domain, output.strip())


def _directory(scene):
    raw = _bounded(getattr(scene, SETS))
    if not raw:
        return '', ()
    if not raw.startswith(_DIRECTORY):
        raise ValueError
    scope, separator, data = raw[len(_DIRECTORY):].partition(' ')
    if not separator or not sets.valid_token(scope):
        raise ValueError
    values = json.loads(data)
    if not isinstance(values, list) or not values:
        raise ValueError
    result, tokens, names = [], set(), set()
    for value in values:
        if not isinstance(value, list) or len(value) != 5:
            raise ValueError
        record = _record(*value)
        if list(record) != value or record.name in names or record.token in tokens:
            raise ValueError
        names.add(record.name)
        tokens.add(record.token)
        result.append(record)
    return scope, tuple(result)


def _tags(obj):
    raw = _bounded(getattr(obj, TAGS))
    tags = {}
    if raw:
        if not raw.startswith(_MEMBERS):
            raise ValueError
        for pair in raw[len(_MEMBERS):].split(' '):
            scope, _, token = pair.partition(':')
            if not sets.valid_token(scope) or not sets.valid_token(token) or scope in tags:
                raise ValueError
            tags[scope] = token
    return tags


def _lookup(records, token):
    try:
        return sets.find(records, token)
    except sets.SetError:
        raise _Error('Vertex bake set no longer exists / 顶点烘焙集已不存在') from None


@_public
def rows(scene):
    return _directory(scene)[1]


@_public
def assigned(scene, obj):
    if obj is None or obj.type != 'MESH':
        return None
    scope, records = _directory(scene)
    if not scope:
        return None
    token = _tags(obj).get(scope)
    if not token:
        return None
    # Name lookup is only a fast path. Linked objects may have identical names.
    if scene.objects.get(obj.name) != obj and not any(other == obj for other in scene.objects):
        return None
    return next((record for record in records if record.token == token), None)


def _groups(scene, scope, records):
    result = {record.token: [] for record in records}
    if result:
        for obj in scene.objects:
            if obj.type == 'MESH':
                token = _tags(obj).get(scope)
                if token in result:
                    result[token].append(obj)
    return {key: tuple(items) for key, items in result.items()}


@_public
def grouped(scene):
    """Resolve all groups in one scene traversal, including groups with no remaining members."""
    return _groups(scene, *_directory(scene))


@_public
def members(scene, token):
    scope, records = _directory(scene)
    _lookup(records, token)
    return _groups(scene, scope, records)[token]


def _writable(owner, key):
    if (not sets.writable(owner) or owner.is_evaluated or owner.is_property_readonly(key)):
        raise _Error('Choose editable local objects and scene / 请使用本地可编辑物体和场景')


def _changes(scene, scope, records, action, token, targets):
    import bpy

    if scene not in set(bpy.data.scenes):
        raise _Error('Scene no longer exists / 场景已不存在')
    # A scene copy can share both the directory and the object IDs. Keep the
    # previous namespace intact for that scene, also on shared objects.
    shared = bool(scope) and any(
        other != scene and getattr(other, SETS).startswith(_DIRECTORY + scope + ' ')
        for other in bpy.data.scenes)
    valid = {r.token for r in records}
    pending = {}
    changed = False
    found = set()
    for obj in scene.objects:
        if obj.type != 'MESH':
            continue
        chosen = obj in targets
        if chosen:
            found.add(obj)
            _writable(obj, TAGS)
        if not chosen and not shared and action != 'DELETE':
            continue
        tags = _tags(obj)
        old = tags.get(scope)
        new = old
        if chosen and action in ('CREATE', 'ASSIGN'):
            new = token
        elif old == token and (action == 'DELETE' or (chosen and action == 'REMOVE')):
            new = None
        if new != old:
            changed = True
            _writable(obj, TAGS)
        if new != old or (shared and new in valid):
            pending[obj] = (tags, new)
    if found != targets:
        raise _Error('Choose mesh objects in this scene / 请使用本场景中的网格物体')

    if not changed:
        return scope, []
    destination = sets.new_token() if shared or not scope else scope
    changes = []
    for obj, (tags, new) in pending.items():
        if new:
            if destination != scope and destination in tags:
                raise ValueError
            tags[destination] = new
        elif shared:
            continue
        else:
            tags.pop(scope, None)
        _writable(obj, TAGS)
        value = _MEMBERS + ' '.join(f'{s}:{t}' for s, t in tags.items()) if tags else ''
        changes.append((obj, TAGS, _bounded(value)))
    return destination, changes


@_public
def edit(scene, action, *, token='', name='', mode='DIFFUSE', domain='CORNER', output='Prelight', objects=()):
    """Validate the complete plan before replacing RNA fields. No mesh data writes."""
    if action not in ('CREATE', 'ASSIGN', 'EDIT', 'REMOVE', 'DELETE'):
        raise _Error('Unknown vertex bake set action / 未知的顶点烘焙集操作')
    _writable(scene, SETS)
    scope, previous = _directory(scene)
    records = list(previous)
    if action == 'CREATE':
        if token:
            raise ValueError
        token = sets.new_token()
        if any(row.token == token for row in records):
            raise ValueError
        current = None
    else:
        current = _lookup(records, token)
    if action in ('CREATE', 'EDIT'):
        record = _record(token, name, mode, domain, output)
        if any(row != current and row.name == record.name for row in records):
            raise _Error('Vertex bake set name already exists / 顶点烘焙集名称已存在')
        if current:
            records[records.index(current)] = record
        else:
            records.append(record)
    elif action == 'DELETE':
        records.remove(current)

    changes = []
    if action != 'EDIT':
        targets = set(objects) if action != 'DELETE' else set()
        if action != 'DELETE' and not targets:
            raise _Error('Select at least one mesh object / 请至少选择一个网格物体')
        scope, changes = _changes(scene, scope, records, action, token, targets)

    value = (_DIRECTORY + scope + ' ' + json.dumps(records, ensure_ascii=False, separators=(',', ':'))
             if records else '')
    changes.append((scene, SETS, _bounded(value)))
    try:
        sets.replace(changes)
    except Exception as exc:
        if getattr(exc, 'rollback_incomplete', False):
            error = _Error('Incomplete rollback. Undo this operation / 回滚未完成，请撤销本次操作')
            error.rollback_incomplete = True
            raise error from exc
        raise _Error('Could not update vertex bake sets / 无法更新顶点烘焙集') from exc
    return token
