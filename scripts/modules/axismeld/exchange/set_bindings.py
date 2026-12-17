# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bind complete quick sets to one native import batch. Never match a set by name."""

from collections import Counter
import json

from .. import set_management, set_origins
from . import direct, set_members


def _require(condition):
    if not condition:
        raise ValueError('Invalid quick set binding / 快速选择集来源不符，请重新导入')


def _owners(group):
    return sorted({row['id'] for row in group['members']})


def _warnings(rows):
    return ['Quick set skipped / 已跳过快速选择集  %s  (%s)' %
            (str(item.get('name') or '…')[:80], item['reason']) for item in rows]


def install(context, data, mapping, common):
    """Include the manifest hash in existing source tags. Keep all names in hidden RNA."""
    if 'quickSetsVersion' not in data and 'quickSets' not in data:
        return 0, []
    bindings, problems = set_members.install(context, data, mapping)
    groups = {group['id']: group for group in data.get('quickSets', [])
              if isinstance(group, dict) and isinstance(group.get('id'), str)}
    rows = []
    for binding in bindings:
        group = groups[binding['id']]
        _require(group['name'] == group.get('sourceName') and
                 direct.fingerprint(group['members']) == group.get('sourceHash'))
        rows.append(dict(id=group['id'], kind=binding['kind'], origin=binding['origin'],
                         sourceName=group['sourceName'], localName=binding['name'],
                         sourceHash=group['sourceHash'], owners=_owners(group)))
    manifest = dict(version=1, batch=common['batch'], sets=rows)
    raw = set_origins.MANIFEST_PREFIX + json.dumps(manifest, ensure_ascii=False, separators=(',', ':'))
    anchor = mapping[min(mapping)]
    _require(not getattr(anchor, set_origins.MANIFEST))
    set_management.replace([(anchor, set_origins.MANIFEST, raw)])
    _require(getattr(anchor, set_origins.MANIFEST) == raw)
    common['quickSetManifest'] = direct.fingerprint(manifest)
    return len(rows), _warnings(problems)


def _manifest(mapping, source):
    raw = getattr(mapping[min(mapping)], set_origins.MANIFEST)
    _require(raw.startswith(set_origins.MANIFEST_PREFIX))
    try:
        value = json.loads(raw[len(set_origins.MANIFEST_PREFIX):])
    except (ValueError, TypeError, RecursionError) as exc:
        raise ValueError('Damaged quick set binding / 快速选择集来源记录损坏') from exc
    _require(isinstance(value, dict) and value.get('batch') == source['batch'] and value.get('version') == 1
             and direct.fingerprint(value) == source['quickSetManifest'] and isinstance(value.get('sets'), list))
    result, ids = {}, set()
    for row in value['sets']:
        _require(isinstance(row, dict) and row.get('kind') in {'OBJECT', 'COMPONENT'} and
                 isinstance(row.get('id'), str) and row['id'] and row['id'] not in ids and
                 set_management.valid_token(row.get('origin')) and row['origin'] not in result and
                 set_management.validate_name(row.get('sourceName')) == row['sourceName'] and
                 ('localName' not in row or set_management.validate_name(row['localName']) == row['localName']) and
                 isinstance(row.get('sourceHash'), str) and len(row['sourceHash']) == 64 and
                 isinstance(row.get('owners'), list) and row['owners'] and
                 all(isinstance(uid, str) and uid in mapping for uid in row['owners']))
        ids.add(row['id'])
        result[row['origin']] = row
    return result


def _changed(groups, originals, selected, problems):
    """Never modify an unselected owner, including one removed by an UPDATE."""
    counts = Counter(binding['origin'] for binding, _ in groups if binding['origin'])
    reserved = {item['sourceName'] for item in originals.values()}
    for binding, group in groups:
        origin = binding['origin']
        before = originals.get(origin)
        involved = set(_owners(group))
        if before:
            involved.update(before['owners'])
        if not involved.intersection(selected):
            continue
        if origin:
            if not before or counts[origin] != 1 or before['kind'] != binding['kind']:
                problems.append(dict(binding, reason='AMBIGUOUS_ORIGIN'))
                continue
            if group['name'] == before.get('localName'):
                group = dict(group, name=before['sourceName'])
            if (group['name'] == before['sourceName'] and
                    direct.fingerprint(group['members']) == before['sourceHash']):
                continue
        if not involved.issubset(selected):
            problems.append(dict(binding, reason='PARTIAL_SELECTION'))
            continue
        if group['name'] in reserved and (not before or group['name'] != before['sourceName']):
            problems.append(dict(binding, reason='SOURCE_NAME_CONFLICT'))
            continue
        if before:
            group.update(id=before['id'], sourceName=before['sourceName'], sourceHash=before['sourceHash'])
        yield group
    for origin, before in originals.items():
        if origin not in counts and selected.intersection(before['owners']):
            problems.append(dict(name=before['sourceName'], reason='SOURCE_SET_RETAINED'))


def capture(context, data, mapping, *, source=None, selected=None):
    """Called before filtering the full geometry snapshot down to changed objects."""
    if source is not None and 'quickSetManifest' not in source:
        # Old imports did not record native set identities. Do not create a lookalike.
        return 0
    problems = []
    if source is not None:
        try:
            originals = _manifest(mapping, source)
        except ValueError as exc:
            data.setdefault('warnings', []).append(str(exc))
            return 0
    captured = set_members.capture(context, data, mapping, warnings=problems)
    if source is None:
        groups = [group for _, group in captured]
    else:
        groups = list(_changed(captured, originals, selected, problems))
        component_ids = {row['id'] for group in groups for row in group['members'] if row['domain'] != 'OBJECT'}
        if component_ids:
            proofs = {node['id']: dict(total=len(node['mesh']['vertices']), faces=node['mesh']['faces'])
                      for node in data['nodes'] if node['id'] in component_ids}
            _require(proofs.keys() == component_ids)
            data['quickSetMeshes'] = proofs
    if problems:
        data.setdefault('warnings', []).extend(_warnings(problems))
    if groups:
        data.update(quickSetsVersion=1, quickSets=groups)
    return len(groups)
