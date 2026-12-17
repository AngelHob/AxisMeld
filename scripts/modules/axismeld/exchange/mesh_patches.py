# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared validation for the private PATCH request. No Blender or Autodesk imports."""

_GEOMETRY = frozenset({'vertices', 'uvs'})
_ALLOWED = _GEOMETRY | {'name', 'matrix'}
_SELECT = ('Select all mesh instances to patch shared geometry, or export a new scene / '
           '回写共享网格请选中全部实例，或新建导出')
_INVALID = 'Invalid shared mesh patch / 共享网格回写数据无效'
_DIFFERENT = ('Shared mesh edits must agree. Export a new scene / '
              '共享网格仅支持一致的顶点和 UV 改动，其他改动请新建导出')


def plan(groups, edits):
    """Only the recorded mesh partition grants scope. Never add an unselected sibling."""
    if not groups:
        return []
    changes = {node['id']: set(node['changes']) for node in edits}
    planned = []
    for group in groups:
        if any('materials' in changes.get(uid, ()) for uid in group):
            raise ValueError(_DIFFERENT)
        if any(not _GEOMETRY.isdisjoint(changes.get(uid, ())) for uid in group):
            if not all(uid in changes for uid in group):
                raise ValueError(_SELECT)
            planned.append(group)
    return planned


def validate(data, *, patch):
    """Return member -> writer. Both hosts must independently prove each native owner set."""
    if 'meshEdits' not in data:
        return {}
    groups = data['meshEdits']
    nodes = data.get('nodes')
    if (not patch or 'meshInstances' in data or not isinstance(groups, list) or not groups or
            not isinstance(nodes, list) or not nodes):
        raise ValueError(_INVALID)
    records = {}
    for node in nodes:
        uid = node.get('id') if isinstance(node, dict) else None
        if not isinstance(uid, str) or not uid or uid in records:
            raise ValueError(_INVALID)
        records[uid] = node
    writers = {}
    for group in groups:
        if not isinstance(group, list) or len(group) < 2:
            raise ValueError(_INVALID)
        expected = mask = None
        for uid in group:
            if not isinstance(uid, str) or uid in writers or uid not in records:
                raise ValueError(_INVALID)
            node = records[uid]
            changes, mesh = node.get('changes'), node.get('mesh')
            if (node.get('type') != 'MESH' or not isinstance(mesh, dict) or
                    not isinstance(changes, list) or not all(isinstance(k, str) for k in changes) or
                    len(set(changes)) != len(changes)):
                raise ValueError(_INVALID)
            fields = _GEOMETRY.intersection(changes)
            if (not fields or not _ALLOWED.issuperset(changes) or
                    any(not mesh.get(k) for k in fields) or
                    (mask is not None and (fields != mask or mesh != expected))):
                raise ValueError(_DIFFERENT)
            mask, expected = fields, mesh
            writers[uid] = group[0]
    return writers
