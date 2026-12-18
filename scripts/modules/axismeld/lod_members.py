# SPDX-License-Identifier: GPL-2.0-or-later
"""Local manual level membership. No collection edges, ID users or exchange bindings."""
import json
from . import set_management as sets

DIRECTORY = 'axismeld_lod_groups'
MEMBER = 'axismeld_lod_member'
PREFIX = 'AMLG1:'


def tag(obj):
    raw = getattr(obj, MEMBER, '')
    if raw.startswith(PREFIX):
        token, sep, index = raw[len(PREFIX):].partition(':')
        if sep and sets.valid_token(token) and len(index) == 1 and index in '0123456789':
            return token, int(index)
    return '', -1


def rows(scene):
    raw = getattr(scene, DIRECTORY, '')
    if not raw:
        return []
    try:
        if raw.startswith(PREFIX) and len(raw) <= 2_000_000:
            result = json.loads(raw[len(PREFIX):])
            if isinstance(result, list) and 1 <= len(result) <= 4096:
                seen = set()
                for record in result:
                    if not isinstance(record, list):
                        raise ValueError
                    token, labels = record
                    if (not sets.valid_token(token) or token in seen or not isinstance(labels, list)
                            or not 2 <= len(labels) <= 10
                            or not all(isinstance(item, str) and item for item in labels)):
                        raise ValueError
                    seen.add(token)
                return result
    except (ValueError, TypeError, RecursionError):
        pass
    raise sets.SetError('Invalid manual LOD directory')


def _directory(scene, records):
    raw = PREFIX + json.dumps(records, ensure_ascii=False, separators=(',', ':')) if records else ''
    if len(raw) > 2_000_000 or len(records) > 4096:
        raise sets.SetError('Manual LOD directory full')
    return scene, DIRECTORY, raw


def create(scene, objects):
    records = rows(scene)
    if not sets.writable(scene) or any(not sets.writable(o) or getattr(o, MEMBER) for o in objects):
        raise sets.SetError('Choose writable meshes without existing LOD memberships')
    token = sets.new_token()
    records.append([token, [obj.name for obj in objects]])
    changes = [(obj, MEMBER, f'{PREFIX}{token}:{i}') for i, obj in enumerate(objects)]
    sets.replace([*changes, _directory(scene, records)])


def dissolve(data, scene, token):
    records = rows(scene)
    records.remove(sets.find(records, token))
    changes = []
    if not any(other != scene and any(t == token for t, _ in rows(other)) for other in data.scenes):
        for obj in data.objects:
            if tag(obj)[0] == token:
                if not sets.writable(obj):
                    raise sets.SetError('Read-only LOD member')
                changes.append((obj, MEMBER, ''))
    sets.replace([*changes, _directory(scene, records)])


def members(scene, record):
    token, labels = record
    result = [None] * len(labels)
    for obj in scene.objects:
        identity, index = tag(obj)
        if identity == token:
            if index >= len(result) or result[index] or not sets.writable(obj) or obj.type != 'MESH':
                return None
            result[index] = obj
    return tuple(result) if all(result) else None


def detach_copies(scene, pairs):
    candidates = [(new, tag(old)) for old, new in pairs.items()
                  if getattr(old, MEMBER, '') and getattr(old, MEMBER) == getattr(new, MEMBER, '')]
    if not candidates:
        return
    try:
        sizes = {token: len(labels) for token, labels in rows(scene)}
    except sets.SetError:
        return
    sets.replace([(new, MEMBER, '') for new, (token, index) in candidates
                  if token in sizes and 0 <= index < sizes[token]])
