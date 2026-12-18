# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native interchange boundary. No Blender or Autodesk imports in this module."""

from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile

from . import _FORMATS, _run_job, _valid_scene_file, mesh_patches, native_references


TAG = '_axismeld_source_v1'


def unique_mapping(items):
    row = dict(items)
    if len(row) != len(items):
        raise ValueError('Duplicate JSON key')
    return row


def source_tag(raw):
    """Read the complete receipt, including pre-manifest V1 files, without touching its path."""
    if not isinstance(raw, str) or not raw.startswith('{'):
        return None

    def hex_id(value, size=64):
        return isinstance(value, str) and len(value) == size and all(c in '0123456789abcdef' for c in value)

    def number(value):
        return type(value) in (int, float) and math.isfinite(value)

    try:
        row = json.loads(raw, object_pairs_hook=unique_mapping)
        expected = {'version', 'batch', 'source', 'sha', 'members', 'fps', 'frames', 'id', 'fields'}
        fields = {'name', 'structure', 'vertices', 'uvs', 'normals', 'materials', 'camera', 'light',
                  'matrix', 'samples'}
        if 'quickSetManifest' in row:
            expected.add('quickSetManifest')
            if not hex_id(row['quickSetManifest']):
                return None
        valid = (row.keys() == expected and type(row['version']) is int and row['version'] == 1 and
                 isinstance(row['id'], str) and bool(row['id']) and isinstance(row['source'], str) and
                 row['source'].lower().endswith(('.ma', '.mb', '.max')) and
                 hex_id(row['batch'], 32) and hex_id(row['sha']) and hex_id(row['members']) and
                 number(row['fps']) and 0 < row['fps'] <= 1000 and isinstance(row['frames'], list) and
                 len(row['frames']) == 2 and all(map(number, row['frames'])) and row['frames'][0] <= row['frames'][1]
                 and isinstance(row['fields'], dict) and row['fields'].keys() == fields and
                 all(map(hex_id, row['fields'].values())))
        return row if valid else None
    except (ValueError, RecursionError, TypeError, OverflowError):
        return None


def is_source_tag(raw):
    return source_tag(raw) is not None


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fingerprint(value):
    # Streaming hashes avoid retaining additional copies of dense geometry in .blend.
    h = hashlib.sha256()
    for part in json.JSONEncoder(sort_keys=True, separators=(',', ':'), allow_nan=False).iterencode(value):
        h.update(part.encode('utf-8'))
    return h.hexdigest()


def mesh_members(ids, groups, references=None):
    """Keep the v1 source schema readable by older FBX and glTF export filters."""
    members = sorted(ids)
    if not groups and references is None:
        return fingerprint(members)
    value = {'members': members, 'meshInstances': sorted(sorted(group) for group in groups)}
    if references is not None:
        value['referenceStamp'] = native_references.validate(references)
    return fingerprint(value)


def source_file(path, expected=None):
    if not path.is_absolute() or path.suffix.lower() not in _FORMATS:
        raise ValueError('Invalid source path / 源路径不正确')
    resolved = path.resolve(strict=True)
    if resolved.suffix.lower() != path.suffix.lower() or not _valid_scene_file(resolved):
        raise ValueError('Invalid native scene / 原生文件格式不正确')
    if expected is not None and digest(resolved) != expected:
        raise ValueError('Source changed. Reimport before writing / 原件已变化，请重新导入')
    return resolved


def _matrix(values):
    if len(values) != 16 or not all(math.isfinite(x) for x in values):
        raise ValueError('Invalid transform / 变换矩阵无效')


def _set_changes(data):
    """A bookmark-only patch still requires native save and reopen."""
    changed = False
    for key in ('quickSets', 'isolateSets', 'faceBookmarks', 'maxComponentEdits'):
        version = key + 'Version'
        if key in data or version in data:
            if (type(data.get(version)) is not int or data[version] != 1 or
                    not isinstance(data.get(key), list)):
                raise ValueError('Invalid native set data / 原生集合数据或版本无效')
            changed |= bool(data[key])
    return changed


def max_set_id(value):
    return isinstance(value, str) and re.fullmatch(r'max-set:[0-9a-f]{64}', value) is not None


_XREF_READ_ONLY = ('XRef Scene previews are read-only. Edit the library or export a new scene / '
                   'XRef Scene 预览只读，请编辑原库或新建导出')


def _preview_id(uid):
    return isinstance(uid, str) and uid.startswith('max-xref:')


_MAX_LOCAL = {'maxComponentSets', 'maxComponentSetsVersion', 'maxComponentWritable'}
_MAX_EDITS = {'maxComponentEdits', 'maxComponentEditsVersion'}


def validate_max_sets(data, *, reading=False, patch=False):
    """Keep the object-set receipt, component inventory and authenticated updates separate."""
    def require(ok):
        if not ok:
            raise ValueError('Invalid 3ds Max named object set / 3ds Max 命名物体集数据无效')

    require(not {'isolateSets', 'isolateSetsVersion', 'quickSetMeshes',
                 'faceBookmarks', 'faceBookmarksVersion'}.intersection(data))
    if _MAX_LOCAL.intersection(data):
        require(reading and not patch and 'quickSets' in data and
                type(data.get('maxComponentSetsVersion')) is int and data['maxComponentSetsVersion'] == 1 and
                isinstance(data.get('maxComponentSets'), list))
        if 'maxComponentWritable' in data:
            handles = data['maxComponentWritable']
            meshes = {n['id'] for n in data.get('nodes', ()) if n.get('type') == 'MESH'}
            observed = {r['handle'] for r in data['maxComponentSets']
                        if isinstance(r, dict) and isinstance(r.get('handle'), str)}
            require(isinstance(handles, list) and all(
                isinstance(h, str) and re.fullmatch('[1-9][0-9]{0,9}', h) and int(h) <= 0xffffffff
                and h in meshes and h in observed for h in handles) and len(handles) == len(set(handles)))
    if _MAX_EDITS.intersection(data):
        from . import max_subobject_edits
        max_subobject_edits.validate(data, patch=patch and not reading)
    for node in data.get('nodes', ()):
        uid = node['id']
        if _preview_id(uid):
            if not reading:
                raise ValueError(_XREF_READ_ONLY)
            stamp = native_references.validate(data.get('referenceStamp'), 'MAX')
            match = re.fullmatch(r'max-xref:([1-9][0-9]{0,9}):[1-9][0-9]{0,9}', uid)
            require(match and int(match[1]) <= stamp['count'] and stamp['loaded'] > 0 and
                    (node['parent'] is None or str(node['parent']).startswith(uid.rpartition(':')[0] + ':')))
        elif reading:
            require(not _preview_id(node.get('parent')))
    if not _set_changes(data) or 'quickSets' not in data:
        return
    from ..set_management import validate_name

    owners = {node['id'] for node in data['nodes']} if not patch and 'nodes' in data else None
    names, ids = set(), set()
    for group in data['quickSets']:
        require(isinstance(group, dict) and isinstance(group.get('id'), str))
        uid, name, members = group['id'], group.get('name'), group.get('members')
        require(validate_name(name) == name and name not in names)
        names.add(name)
        require(isinstance(members, list) and members)
        previous = ''
        for row in members:
            require(isinstance(row, dict) and row.keys() == {'id', 'domain', 'items'} and
                    row['domain'] == 'OBJECT' and row['items'] == [] and isinstance(row['id'], str) and
                    row['id'].isprintable() and row['id'].strip() == row['id'] and row['id'] > previous)
            if _preview_id(row['id']):
                raise ValueError(_XREF_READ_ONLY)
            require(owners is None or row['id'] in owners)
            previous = row['id']
        if uid:
            require((reading or patch) and max_set_id(uid) and uid not in ids)
            ids.add(uid)
            require(group.keys() == {'id', 'name', 'members', 'sourceName', 'sourceHash'} and
                    validate_name(group['sourceName']) == group['sourceName'] and
                    isinstance(group['sourceHash'], str) and re.fullmatch(r'[0-9a-f]{64}', group['sourceHash']))
            if reading:
                require(group['sourceName'] == name and group['sourceHash'] == fingerprint(members))
        else:
            require(not reading and group.keys() == {'id', 'name', 'members'})


_INSTANCE_ERROR = 'Invalid mesh instance group / 网格实例组不完整或数据不一致'


def _component_owners(data):
    return {m['id'] for key in ('quickSets', 'faceBookmarks') for group in data.get(key, ())
            if isinstance(group, dict)
            for m in group.get('members', ()) if isinstance(m, dict) and
            m.get('domain') != 'OBJECT' and isinstance(m.get('id'), str)}


def instance_roots(data, *, patch=False):
    """Validate a complete partition before allocating or linking any Blender datablocks."""
    if 'meshInstances' not in data:
        return {}
    groups = data['meshInstances']
    if patch or not isinstance(groups, list) or not groups:
        raise ValueError(_INSTANCE_ERROR)
    meshes = {row['id']: row['mesh'] for row in data['nodes'] if row['type'] == 'MESH'}
    roots = {}
    reserved = _component_owners(data)
    for group in groups:
        if not isinstance(group, list) or len(group) < 2:
            raise ValueError(_INSTANCE_ERROR)
        for uid in group:
            if (not isinstance(uid, str) or uid in roots or uid not in meshes or uid in reserved or
                    meshes[uid] != meshes[group[0]]):
                raise ValueError(_INSTANCE_ERROR)
            roots[uid] = group[0]
    return roots


def retain_instances(data, groups, blocked=()):
    """A source group must be linked in full or exported as its existing independent records."""
    if not groups:
        return
    meshes = {row['id']: row['mesh'] for row in data['nodes'] if row['type'] == 'MESH'}
    excluded = _component_owners(data).union(blocked)
    linked = [group for group in groups if excluded.isdisjoint(group) and
              all(meshes[uid] == meshes[group[0]] for uid in group[1:])]
    if len(linked) != len(groups):
        data.setdefault('warnings', []).insert(0, 'Instances expanded into separate objects / 实例已展开为独立对象')
    if linked:
        data['meshInstances'] = linked


def validate(data, *, patch=False):
    changed_sets = _set_changes(data)
    sets_only = patch and data.get('nodes') == [] and changed_sets
    if data.get('version') != 1 or not (data.get('nodes') or sets_only) or not 0 < data['fps'] <= 1000:
        raise ValueError('Invalid scene data / 场景数据无效')
    if not math.isfinite(data['start']) or not math.isfinite(data['end']) or data['end'] < data['start']:
        raise ValueError('Invalid time span / 时间范围无效')
    parents = {}
    for n in data['nodes']:
        uid = n['id']
        if not isinstance(uid, str) or not uid or uid in parents or n['type'] not in {'MESH','EMPTY','CAMERA','LIGHT'}:
            raise ValueError('Invalid or duplicate node / 对象类型或身份无效')
        parents[uid] = n['parent']
        _matrix(n['matrix'])
        last = -math.inf
        for frame, matrix in n.get('samples', ()):
            if not math.isfinite(frame) or frame <= last:
                raise ValueError('Invalid sample time')
            last = frame
            _matrix(matrix)
        if n['type'] != 'MESH':
            continue
        mesh = n['mesh']
        points, faces = mesh['vertices'], mesh['faces']
        if not points or any(len(p) != 3 or not all(math.isfinite(x) for x in p) for p in points):
            raise ValueError('Missing or invalid vertices / 顶点数据无效')
        if any(len(f) < 3 or any(type(i) is not int or not 0 <= i < len(points) for i in f) for f in faces):
            raise ValueError('Invalid face indices / 面索引无效')
        corners = sum(map(len, faces))
        if any(len(layer['data']) != corners for layer in mesh.get('uvs', ())):
            raise ValueError('Invalid UV count / 面角 UV 数量不符')
        if mesh.get('normals') and len(mesh['normals']) != corners:
            raise ValueError('Invalid normal count / 面角法线数量不符')
        if mesh.get('material_indices') and len(mesh['material_indices']) != len(faces):
            raise ValueError('Invalid material indices / 材质索引数量不符')
    instance_roots(data, patch=patch)
    mesh_patches.validate(data, patch=patch)
    if 'referenceStamp' in data:
        native_references.validate(data['referenceStamp'])
    done = set()
    for uid in parents:
        chain = set()
        while uid is not None and uid not in done:
            if uid in chain or (uid not in parents and not patch):
                raise ValueError('Invalid hierarchy / 父子层级无效')
            chain.add(uid)
            uid = parents.get(uid)
        done.update(chain)


def fields(node, materials):
    """Track what Blender actually built, not a lossy projection of the source object."""
    mesh = node.get('mesh') or {}
    slots = mesh.get('materials', [])
    values = {
        'name': node['name'],
        'structure': [node['type'], node['parent'], len(mesh.get('vertices', [])), mesh.get('faces', [])],
        'vertices': mesh.get('vertices'),
        'uvs': mesh.get('uvs'),
        'normals': mesh.get('normal_signature', mesh.get('normals')),
        'materials': [slots, mesh.get('material_indices'), [materials.get(k) for k in slots]],
        'camera': node.get('camera'),
        'light': node.get('light'),
        'matrix': None if node.get('samples') else node['matrix'],
        'samples': node.get('samples') or [],
    }
    return {key: fingerprint(value) for key, value in values.items()}


def changes(node, materials, reference):
    current = fields(node, materials)
    if current.keys() != reference.keys() or current['structure'] != reference['structure']:
        raise ValueError('Topology, type or hierarchy changed. Export a new scene / 拓扑、类型或层级已改变，请新建导出')
    changed = [key for key, value in current.items() if reference[key] != value]
    if 'normals' in changed:
        raise ValueError('Custom normals changed. Export a new scene / 自定义法线或软硬边已改变，请新建导出')
    if 'samples' in changed and 'matrix' in changed:
        changed.remove('matrix')
    return changed


@contextmanager
def _work():
    with tempfile.TemporaryDirectory(prefix='axm-', ignore_cleanup_errors=True) as name:
        yield Path(name).resolve(strict=True)


def _job(mode, source, target, work, payload):
    ext = (target or source).suffix.lower()
    return _run_job(ext, work, dict(mode=mode, source=str(source) if source else None,
                                  target=str(target) if target else None, payload=str(payload)), direct=True)


def read(path):
    source = source_file(path)
    sha = digest(source)
    with _work() as work:
        payload = work / 'transfer.json'
        report = _job('READ', source, None, work, payload)
        if payload.is_symlink() or not payload.is_file():
            raise RuntimeError('Missing native scene data')
        with payload.open(encoding='utf-8-sig') as stream:
            data = json.load(stream)
        validate(data)
        if source.suffix.lower() == '.max':
            validate_max_sets(data, reading=True)
        elif (_MAX_LOCAL | _MAX_EDITS).intersection(data):
            raise ValueError('Max component sets require a .max source')
        if 'referenceStamp' in data:
            host = 'MAX' if source.suffix.lower() == '.max' else 'MAYA'
            stamp = native_references.validate(data['referenceStamp'], host)
            data.setdefault('warnings', []).insert(0, native_references.read_warning(stamp))
        if len(data['nodes']) != report['objects']:
            raise ValueError('Incomplete native scene / 对象数量不符')
        source_file(source, sha)
        data.setdefault('warnings', []).extend(report.get('warnings', []))
        return source, sha, data


def publish(staged, destination, *, expected=None):
    """Copy to the destination volume and install exclusively. Never replace an existing file."""
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='axm-', ignore_cleanup_errors=True) as temp:
        copied = Path(temp) / staged.name
        shutil.copyfile(staged, copied)
        checksum = digest(copied)
        if expected is not None and checksum != expected:
            raise ValueError('Source changed during copy / 复制时原件已变化，请重新导入')
        if checksum != digest(staged):
            raise OSError('Scene copy failed verification / 场景复制校验失败')
        if os.name == 'nt':
            copied.rename(destination)
        else:
            os.link(copied, destination)


def write(destination, data, *, source=None, sha=None):
    if _MAX_LOCAL.intersection(data):
        raise ValueError('Max component sets are import-only / 3ds Max 组件集仅支持导入')
    suffix = destination.suffix.lower()
    if suffix not in _FORMATS or not destination.is_absolute() or not destination.parent.is_dir():
        raise ValueError('Invalid output path / 目标路径无效')
    if os.path.lexists(destination):
        raise FileExistsError('File exists. Choose a new name / 已有文件，请换一个名字')
    references = None
    if 'referenceStamp' in data:
        if source is None:
            raise ValueError('External references require a source scene / 外部引用需要原件')
        references = native_references.validate(data['referenceStamp'], 'MAX' if suffix == '.max' else 'MAYA')
    changed_sets = _set_changes(data)
    if suffix == '.max':
        validate_max_sets(data, patch=source is not None)
    elif _MAX_EDITS.intersection(data):
        raise ValueError('Max component updates require a .max source / 组件集回写需要 .max 原件')
    elif changed_sets and suffix not in {'.ma', '.mb'}:
        raise ValueError('Unsupported set format / 不支持此格式的集合')
    if source is not None:
        if 'meshInstances' in data:
            # Never let a requested link change pass through the verbatim copy shortcut.
            raise ValueError(_INSTANCE_ERROR)
        if not sha or source.suffix.lower() != suffix:
            raise ValueError('Match the original file format / 回写须使用原件格式')
        source = source_file(source, sha)
        if not data['nodes'] and not changed_sets:
            if 'meshEdits' in data:
                raise ValueError(_INSTANCE_ERROR)
            publish(source, destination, expected=sha)
            report = dict(objects=0, meshes=0, copied=True)
            if references:
                report['warnings'] = [native_references.COPY_WARNING]
            return report
        if references:
            native_references.require_verified(references)
    validate(data, patch=source is not None)
    with _work() as work:
        payload = work / 'transfer.json'
        with payload.open('x', encoding='utf-8') as f:
            json.dump(data, f, allow_nan=False, ensure_ascii=False, separators=(',', ':'))
        staged = work / ('result' + suffix)
        report = _job('PATCH' if source else 'CREATE', source, staged, work, payload)
        native_references.verify(references, report.get('referenceStamp'))
        if 'maxComponentEdits' in data:
            updated = report.get('max_component_sets')
            if type(updated) is not int or updated != len(data['maxComponentEdits']):
                raise RuntimeError('Incomplete Max component update / Max 组件集回写结果不完整')
        if not _valid_scene_file(staged):
            raise RuntimeError('Invalid host output / 原生输出文件无效')
        if source:
            source_file(source, sha)
        publish(staged, destination)
        report.setdefault('warnings', []).extend(data.get('warnings', []))
        return report
