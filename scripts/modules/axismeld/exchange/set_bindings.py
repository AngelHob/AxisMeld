# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bind complete sets and isolation bookmarks to an import batch, never by display name."""

from collections import Counter
import json

from .. import face_bookmarks, set_management, set_origins
from . import direct, set_members


def _require(condition):
    if not condition:
        raise ValueError('Invalid quick set binding / 快速选择集来源不符，请重新导入')


def _owners(group):
    return sorted({row['id'] for row in group['members']})


_WIRE_KEYS = {'ISOLATE': 'isolateSets', 'FACE_BOOKMARK': 'faceBookmarks'}


def _warnings(rows):
    def label(item):
        if item.get('kind') == 'MAX_COMPONENT':
            return '3ds Max component set skipped / 已跳过 3ds Max 组件集'
        if item.get('kind') == 'FACE_BOOKMARK':
            if item.get('owner') or item['reason'] == 'MAX_FACE_BOOKMARK_UNSUPPORTED':
                return 'Skipped face bookmarks on object / 已跳过下列物体上的面书签'
            return 'Face bookmark skipped / 已跳过面书签'
        if item.get('kind') == 'ISOLATE':
            return 'Isolate Select bookmark skipped / 已跳过独立显示书签'
        if item.get('kind') == 'COMPONENT' and item['reason'] == 'MAX_COMPONENT_UNSUPPORTED':
            return '3ds Max skips component sets on / 3ds Max 不传递此物体上的组件集'
        if item.get('kind') == 'POSE':
            return '3ds Max skips pose sets on / 3ds Max 不传递此物体上的姿态集'
        return 'Quick set skipped / 已跳过快速选择集'

    return ['%s  %s  (%s)' % (label(item), str(item.get('name') or '…')[:80], item['reason'])
            for item in rows]


def install(context, data, mapping, common, *, objects_only=False, stats=None):
    """Include the manifest hash in existing source tags. Keep all names in hidden RNA."""
    if not any(k in data for k in ('quickSetsVersion', 'quickSets', 'isolateSetsVersion', 'isolateSets',
                                   'faceBookmarksVersion', 'faceBookmarks', 'referenceStamp',
                                   'maxComponentSetsVersion', 'maxComponentSets')):
        return 0, 0, []
    bindings, problems = set_members.install(context, data, mapping, objects_only=objects_only)
    groups = {(key, group['id']): group for key in ('quickSets', 'isolateSets', 'faceBookmarks')
              for group in data.get(key, ()) if isinstance(group, dict) and isinstance(group.get('id'), str)}
    rows, faces = [], []
    components = []
    local_count = 0
    for binding in bindings:
        if binding['kind'] == 'MAX_COMPONENT':
            _require(objects_only and bool(binding['origin']) == ('maxSource' in binding))
            if binding['origin']:
                components.append(dict(binding['maxSource'], origin=binding['origin'], localName=binding['name']))
            local_count += 1
            continue
        group = groups[_WIRE_KEYS.get(binding['kind'], 'quickSets'), binding['id']]
        _require(group['name'] == group.get('sourceName') and
                 direct.fingerprint(group['members']) == group.get('sourceHash'))
        target = faces if binding['kind'] == 'FACE_BOOKMARK' else rows
        target.append(dict(id=group['id'], kind=binding['kind'], origin=binding['origin'],
                           sourceName=group['sourceName'], localName=binding['name'],
                           sourceHash=group['sourceHash'], owners=_owners(group)))
    manifest = dict(version=1, batch=common['batch'], sets=rows)
    if 'faceBookmarksVersion' in data:
        _require(not objects_only and 'faceBookmarks' in data)
        manifest.update(faceBookmarksVersion=1, faceBookmarks=faces)
    if 'referenceStamp' in data:
        manifest['referenceStamp'] = data['referenceStamp']
    if objects_only:
        # Distinguish an explicitly empty Max catalog from a legacy import without a set inventory.
        manifest['maxSetsVersion'] = 1
        if components:
            manifest.update(maxComponentBindingsVersion=1, maxComponentBindings=components)
    elif 'isolateSetsVersion' in data and 'isolateSets' in data:
        # Even an empty list proves this source was checked for bookmarkModelView sets.
        manifest['isolateSetsVersion'] = 1
    raw = set_origins.MANIFEST_PREFIX + json.dumps(manifest, ensure_ascii=False, separators=(',', ':'))
    anchor = mapping[min(mapping)]
    _require(not getattr(anchor, set_origins.MANIFEST))
    set_management.replace([(anchor, set_origins.MANIFEST, raw)])
    _require(getattr(anchor, set_origins.MANIFEST) == raw)
    common['quickSetManifest'] = direct.fingerprint(manifest)
    isolated = sum(row['kind'] == 'ISOLATE' for row in rows)
    if stats is not None and faces:
        stats['face_bookmarks'] = len(faces)
    if stats is not None and 'maxComponentSets' in data:
        stats['max_component_sets'] = local_count
    return len(rows) - isolated, isolated, _warnings(problems)


def _read_manifest(mapping, source):
    raw = getattr(mapping[min(mapping)], set_origins.MANIFEST)
    _require(raw.startswith(set_origins.MANIFEST_PREFIX))
    try:
        value = json.loads(raw[len(set_origins.MANIFEST_PREFIX):])
    except (ValueError, TypeError, RecursionError) as exc:
        raise ValueError('Damaged quick set binding / 快速选择集来源记录损坏') from exc
    _require(isinstance(value, dict) and value.get('batch') == source['batch'] and value.get('version') == 1
             and direct.fingerprint(value) == source['quickSetManifest'] and isinstance(value.get('sets'), list))
    return value


def reference_stamp(mapping, source):
    """Separate dependency protection from optional recovery of damaged quick sets."""
    if 'quickSetManifest' not in source:
        return None
    return _read_manifest(mapping, source).get('referenceStamp')


def _manifest(mapping, source, *, objects_only=False, include_faces=False, components=None):
    value = _read_manifest(mapping, source)
    isolated = 'isolateSetsVersion' in value
    if objects_only:
        _require(not isolated and type(value.get('maxSetsVersion')) is int and value['maxSetsVersion'] == 1)
    else:
        _require('maxSetsVersion' not in value)
    if isolated:
        _require(type(value['isolateSetsVersion']) is int and value['isolateSetsVersion'] == 1)
    faces = 'faceBookmarksVersion' in value
    _require(faces == ('faceBookmarks' in value))
    if faces:
        _require(not objects_only and type(value['faceBookmarksVersion']) is int and
                 value['faceBookmarksVersion'] == 1 and isinstance(value['faceBookmarks'], list))
    kinds = ('OBJECT', 'COMPONENT', 'ISOLATE') if isolated else ('OBJECT', 'COMPONENT')
    result, ids, names = {}, set(), set()
    for index, row in enumerate(value['sets'] + value.get('faceBookmarks', [])):
        expected = kinds if index < len(value['sets']) else ('FACE_BOOKMARK',)
        _require(isinstance(row, dict) and row.get('kind') in expected and
                 isinstance(row.get('id'), str) and row['id'] and row['id'] not in ids and
                 set_management.valid_token(row.get('origin')) and row['origin'] not in result and
                 set_management.validate_name(row.get('sourceName')) == row['sourceName'] and
                 ('localName' not in row or set_management.validate_name(row['localName']) == row['localName']) and
                 isinstance(row.get('sourceHash'), str) and len(row['sourceHash']) == 64 and
                 isinstance(row.get('owners'), list) and row['owners'] and
                 all(isinstance(uid, str) and uid in mapping for uid in row['owners']))
        if objects_only:
            _require(row['kind'] == 'OBJECT' and direct.max_set_id(row['id']) and
                     row['owners'] == sorted(set(row['owners'])) and
                     direct.fingerprint([dict(id=uid, domain='OBJECT', items=[]) for uid in row['owners']])
                     == row['sourceHash'])
        label = (row['kind'] in _WIRE_KEYS, row['sourceName'])
        _require(label not in names and row['owners'] == sorted(set(row['owners'])))
        names.add(label)
        ids.add(row['id'])
        result[row['origin']] = row
    if 'maxComponentBindings' in value or 'maxComponentBindingsVersion' in value:
        from . import max_component_bindings
        _require(objects_only)
        bound = max_component_bindings.validate(value, mapping, result)
        if components is not None:
            components.update(bound)
    if include_faces:
        return result, isolated, faces
    return result, isolated


def _changed(groups, originals, selected, problems, *, bookmarks, full_scene, faces=False):
    """Never modify an unselected owner, including one removed by an UPDATE."""
    counts = Counter(binding['origin'] for binding, _ in groups if binding['origin'])
    reserved = {(item['kind'] in _WIRE_KEYS, item['sourceName']) for item in originals.values()}
    for binding, group in groups:
        origin = binding['origin']
        before = originals.get(origin)
        involved = set(_owners(group))
        if before:
            involved.update(before['owners'])
        if not full_scene and not involved.intersection(selected):
            continue
        isolated = binding['kind'] in _WIRE_KEYS
        if ((binding['kind'] == 'ISOLATE' and not bookmarks) or
                (binding['kind'] == 'FACE_BOOKMARK' and not faces)):
            problems.append(dict(binding, reason='SOURCE_UNTRACKED'))
            continue
        if binding['token'] in originals and binding['token'] != origin:
            problems.append(dict(binding, reason='AMBIGUOUS_ORIGIN'))
            continue
        if origin:
            if not before or counts[origin] != 1 or before['kind'] != binding['kind']:
                problems.append(dict(binding, reason='AMBIGUOUS_ORIGIN'))
                continue
            if group['name'] == before.get('localName'):
                group = dict(group, name=before['sourceName'])
            same_members = direct.fingerprint(group['members']) == before['sourceHash']
            # Object and isolate edits replace the token on every membership
            # change. An unchanged token and count do not prove object identity.
            if (not same_members and binding['kind'] in {'OBJECT', 'ISOLATE'} and
                    binding['token'] == origin):
                problems.append(dict(binding, reason='MEMBERS_CHANGED'))
                continue
            if group['name'] == before['sourceName'] and same_members:
                continue
        if not involved.issubset(selected):
            problems.append(dict(binding, reason='PARTIAL_SELECTION'))
            continue
        if (isolated, group['name']) in reserved and (not before or group['name'] != before['sourceName']):
            problems.append(dict(binding, reason='SOURCE_NAME_CONFLICT'))
            continue
        if before:
            group.update(id=before['id'], sourceName=before['sourceName'], sourceHash=before['sourceHash'])
        yield binding, group
    for origin, before in originals.items():
        if origin not in counts and (full_scene or selected.intersection(before['owners'])):
            problems.append(dict(name=before['sourceName'], kind=before['kind'], reason='SOURCE_SET_RETAINED'))


def capture(context, data, mapping, *, source=None, selected=None, full_scene=False, objects_only=False):
    """Called before filtering the full geometry snapshot down to changed objects."""
    problems = []
    untracked = source is not None and 'quickSetManifest' not in source
    components = {}
    synchronized = ()
    if objects_only:
        scope = set(mapping.values()) if source is None or full_scene else {mapping[uid] for uid in selected}
        if source is not None and not untracked:
            try:
                originals, bookmarks, tracked_faces = _manifest(
                    mapping, source, objects_only=True, include_faces=True, components=components)
            except ValueError as exc:
                data.setdefault('warnings', []).append(str(exc))
                untracked = True
            if components:
                from . import max_component_bindings
                synchronized = max_component_bindings.capture(context, data, mapping, components, scope, problems)
        skipped = list(set_members.max_omissions(context.scene, scope, full_scene=full_scene and source is None,
                                                 untracked=untracked, synchronized=synchronized))
        if skipped:
            data.setdefault('warnings', []).extend(_warnings(skipped))
        if untracked:
            return 0
    elif untracked:
        # Old imports did not record native identities. Warn for relevant bookmarks
        # without resolving unrelated mesh sets or assigning new IDs to old data.
        scope = set(mapping.values()) if full_scene else {mapping[uid] for uid in selected}
        try:
            for _, name, _ in set_members._isolate_candidates(context.scene, scope, False, unowned=full_scene):
                problems.append(dict(name=name, kind='ISOLATE', reason='SOURCE_UNTRACKED'))
        except ValueError as exc:
            problems.append(dict(name='', kind='ISOLATE', reason=str(exc)))
        for obj in scope:
            if getattr(obj, face_bookmarks.DIRECTORY, '').startswith('AMFB1:'):
                problems.append(dict(name=obj.name, kind='FACE_BOOKMARK', reason='SOURCE_UNTRACKED', owner=True))
        if problems:
            data.setdefault('warnings', []).extend(_warnings(problems))
        return 0
    if source is not None and not objects_only:
        try:
            originals, bookmarks, tracked_faces = _manifest(
                mapping, source, objects_only=objects_only, include_faces=True)
        except ValueError as exc:
            data.setdefault('warnings', []).append(str(exc))
            return 0
    captured = set_members.capture(context, data, mapping, warnings=problems,
                                   full_scene=full_scene and source is None,
                                   report_unbound=full_scene and source is not None, objects_only=objects_only,
                                   expanding=source is None and not objects_only,
                                   face_bookmarks=not objects_only and face_bookmarks.available())
    if source is not None:
        captured = _changed(captured, originals, selected, problems, bookmarks=bookmarks,
                            full_scene=full_scene, faces=tracked_faces)
    groups, isolated, faces = [], [], []
    catalogs = {'ISOLATE': isolated, 'FACE_BOOKMARK': faces}
    for binding, group in captured:
        catalogs.get(binding['kind'], groups).append(group)
    if source is not None and not objects_only:
        component_ids = {row['id'] for group in groups + faces for row in group['members']
                         if row['domain'] != 'OBJECT'}
        if component_ids:
            proofs = {node['id']: dict(total=len(node['mesh']['vertices']), faces=node['mesh']['faces'])
                      for node in data['nodes'] if node['id'] in component_ids}
            _require(proofs.keys() == component_ids)
            data['quickSetMeshes'] = proofs
    if problems:
        data.setdefault('warnings', []).extend(_warnings(problems))
    if groups:
        data.update(quickSetsVersion=1, quickSets=groups)
    if isolated:
        data.update(isolateSetsVersion=1, isolateSets=isolated)
    if faces:
        data.update(faceBookmarksVersion=1, faceBookmarks=faces)
    return len(groups)
