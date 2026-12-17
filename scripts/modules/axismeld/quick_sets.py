# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Scene selection sets without ID users, collection links or visibility changes."""
import json
import re
import uuid

from .view_isolation import _replace, writable


SETS = 'axismeld_quick_sets'
TAGS = 'axismeld_quick_members'
_token = re.compile('[0-9a-f]{32}').fullmatch
_tag = re.compile('[0-9a-f]{32}:[0-9]+').fullmatch
# Session IDs survive undo. Never keep objects or use these numbers across loads.
_known = {}
_seen_scenes = set()


def clear_session(*_args):
    _known.clear()
    _seen_scenes.clear()


class SetError(ValueError):
    pass


def _name(value):
    if not isinstance(value, str) or not value.strip() or not value.isprintable() or len(value) > 80:
        raise SetError('NAME')
    return value.strip()


def rows(scene):
    raw = getattr(scene, SETS)
    if not raw:
        return []
    try:
        version, records = json.loads(raw)
        if type(version) is not int or version not in {1, 2} or not isinstance(records, list):
            raise ValueError
        tokens, labels = set(), set()
        for token, label, names in records:
            if (not _token(token) or token in tokens or _name(label) != label or label in labels or
                    not isinstance(names, list) or not names or not all(
                        (n is None and version == 2) or (isinstance(n, str) and n) for n in names)):
                raise ValueError
            labels_at_save = [n for n in names if n is not None]
            if len(set(labels_at_save)) != len(labels_at_save):
                raise ValueError
            tokens.add(token)
            labels.add(label)
        return records
    except (ValueError, TypeError, RecursionError) as exc:
        raise SetError('DATA') from exc


def find(records, token):
    for record in records:
        if record[0] == token:
            return record
    raise SetError('MISSING')


def selected(context):
    selectable = set(context.selectable_objects)
    active = context.view_layer.objects.active
    members = [obj for obj in context.selected_objects if obj in selectable]
    members.sort(key=lambda obj: obj != active)
    return members


def edit(data, scene, action, *, token='', name='', members=()):
    if not writable(scene):
        raise SetError('READ_ONLY')
    records = rows(scene)
    if action == 'CREATE':
        if token:
            raise SetError('MISSING')
        record = ['', '', []]
        records.append(record)
    else:
        record = find(records, token)
    if action in {'CREATE', 'RENAME'}:
        name = _name(name)
        if any(r is not record and r[1] == name for r in records):
            raise SetError('DUPLICATE')
        record[1] = name

    changes = []
    if action in {'CREATE', 'UPDATE', 'DELETE'}:
        if action == 'DELETE':
            records.remove(record)
            indices = {}
        else:
            indices = {obj: i for i, obj in enumerate(members)}
            if not indices:
                raise SetError('EMPTY')
            if not all(map(writable, indices)):
                raise SetError('READ_ONLY')
            record[0] = uuid.uuid4().hex
            record[2] = [obj.name for obj in indices]
        # A scene copy may still reference the old tags, even on shared objects.
        discard = token and not any(other != scene and any(r[0] == token for r in rows(other))
                                    for other in data.scenes)
        for obj in data.objects if discard else indices:
            if not writable(obj):
                continue
            raw = getattr(obj, TAGS)
            if obj not in indices and token not in raw:
                continue
            tags = raw.split()
            if not all(map(_tag, tags)):
                raise SetError('DATA')
            if discard:
                tags = [tag for tag in tags if not tag.startswith(token + ':')]
            if obj in indices:
                tags.append(f'{record[0]}:{indices[obj]}')
            changes.append((obj, TAGS, ' '.join(tags)))
    elif action != 'RENAME':
        raise SetError('MISSING')
    changes.append((scene, SETS, _encode(records)))
    _replace(changes)
    if action in {'CREATE', 'UPDATE'}:
        _known[scene.session_uid, record[0]] = {i: obj.session_uid for obj, i in indices.items()}
    return record[0]


def _candidates(scene, records):
    """Resolve before visibility filtering. A hidden copy is still a conflicting identity."""
    result = {token: [None] * len(names) for token, _, names in records}
    for obj in scene.objects:
        if not writable(obj):
            continue
        for tag in getattr(obj, TAGS).split():
            token = tag.partition(':')[0]
            if token not in result:
                continue
            if len(tag) > 45 or not _tag(tag):
                raise SetError('DATA')
            index = int(tag[33:])
            slots = result[token]
            if index >= len(slots):
                raise SetError('DATA')
            slots[index] = obj if slots[index] is None else False
    return result


def _resolve(scene, record, slots):
    token, _, names = record
    key = scene.session_uid, token
    if key not in _known:
        _known[key] = {i: obj.session_uid for i, obj in enumerate(slots) if obj and names[i] is not None}
    known = _known[key]
    return {i: obj for i, obj in enumerate(slots) if obj and names[i] is not None and known.get(i) == obj.session_uid}


def pin_new_scene(scene, *_args):
    # ED_scene_change_update evaluates the new frame before scene.new returns.
    # A depsgraph_update_post handler may first run after a subsequent deletion.
    if scene.session_uid not in _seen_scenes:
        checkpoint((scene,), saving=False)


def checkpoint(scenes, *, saving):
    """Pin after a load. On save only mark unresolved slots in the scene's own private metadata."""
    for scene in scenes:
        _seen_scenes.add(scene.session_uid)
        if not writable(scene) or not getattr(scene, SETS):
            continue
        try:
            records = rows(scene)
            candidates = _candidates(scene, records)
            dirty = False
            for record in records:
                token, _, names = record
                resolved = _resolve(scene, record, candidates[token])
                if saving:
                    for i, name in enumerate(names):
                        if name is not None and i not in resolved:
                            names[i] = None
                            dirty = True
            if dirty:
                setattr(scene, SETS, _encode(records))
        except (SetError, RuntimeError, AttributeError, TypeError, ValueError) as error:
            # Never try to repair unrecognized data or prevent saving unrelated work.
            print('AxisMeld Quick Select Sets: unable to verify membership:', error)


def _encode(records):
    return json.dumps([2, records], ensure_ascii=False, separators=(',', ':')) if records else ''


def recall(context, token):
    scene = context.scene
    record = find(rows(scene), token)
    slots = _candidates(scene, [record])[token]
    if any(obj is False for obj in slots):
        raise SetError('AMBIGUOUS')
    selectable = set(context.selectable_objects)
    resolved = _resolve(scene, record, slots)
    matched = {i: obj for i, obj in resolved.items() if obj in selectable}
    if not matched:
        raise SetError('UNAVAILABLE')

    layer = context.view_layer
    old = set(context.selected_objects) & selectable
    active = layer.objects.active
    target = set(matched.values())
    try:
        for obj in old ^ target:
            obj.select_set(obj in target, view_layer=layer)
        layer.objects.active = matched[min(matched)]
    except (RuntimeError, TypeError, ValueError):
        for obj in old ^ target:
            obj.select_set(obj in old, view_layer=layer)
        layer.objects.active = active
        raise
    return len(slots) - len(target)
