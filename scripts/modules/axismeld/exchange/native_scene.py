# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Blender transaction and source binding for direct scene exchange."""

from contextlib import contextmanager
import json
from pathlib import Path
import uuid

import bpy

from .. import quick_sets, set_management, set_origins, view_isolation
from . import blender_scene, direct, mesh_patches, set_bindings


@contextmanager
def _transaction(context):
    scene = context.scene
    render = scene.render
    timing = (render.fps, render.fps_base, scene.frame_start, scene.frame_end,
              scene.frame_current, scene.frame_subframe)
    selected, active = list(context.selected_objects), context.view_layer.objects.active
    # Imported objects are removed on failure. Also restore the original scene directories.
    directories = (quick_sets.SETS, view_isolation.BOOKMARKS, set_origins.OBJECT_LINKS)
    previous_sets = [(scene, name, getattr(scene, name)) for name in directories]
    known = {key for key in quick_sets._known if key[0] == scene.session_uid}
    groups = ('objects', 'meshes', 'cameras', 'lights', 'actions', 'materials', 'images', 'collections')
    before = {key: set(getattr(bpy.data, key)) for key in groups}
    try:
        yield
    except Exception:
        added = [block for key in groups for block in getattr(bpy.data, key) if block not in before[key]]
        if added:
            bpy.data.batch_remove(ids=added)
        set_management.replace(previous_sets)
        for key in tuple(quick_sets._known):
            if key[0] == scene.session_uid and key not in known:
                quick_sets._known.pop(key, None)
        render.fps, render.fps_base, scene.frame_start, scene.frame_end = timing[:4]
        scene.frame_set(timing[4], subframe=timing[5])
        for obj in selected:
            obj.select_set(True)
        context.view_layer.objects.active = active
        raise


def _binding(obj):
    return direct.source_tag(obj.get(direct.TAG))


def source_name(context, selected):
    """Display the document to be reopened without accessing its contents."""
    objects = context.selected_objects if selected else context.view_layer.objects
    first = next(iter(objects), None)
    return (_binding(first) or {}).get('source', '') if first else ''


def _capture(context, objects, ids, binding):
    render = context.scene.render
    ratio = render.fps / render.fps_base / binding['fps']
    if abs(ratio - 1.0) < 1e-7:
        ratio = 1
    bounds = [f * ratio for f in binding['frames']]
    if not -1048574 <= bounds[0] <= bounds[1] <= 1048574:
        raise ValueError('Invalid source frame range / 原场景帧范围无效')
    return blender_scene.capture(context, objects, ids, frame_range=bounds)


def _mesh_groups(ids):
    """Canonical source IDs per shared Mesh, scoped to the current transfer only."""
    by_mesh = {}
    for obj, uid in ids.items():
        if obj.type == 'MESH':
            by_mesh.setdefault(obj.data, []).append(uid)
    return sorted(sorted(group) for group in by_mesh.values() if len(group) > 1)


def _export_instances(data, ids):
    groups = _mesh_groups(ids)
    if not groups:
        return
    excluded = {uid for obj, uid in ids.items() if obj.type == 'MESH' and (
        obj.library or obj.data.library or obj.modifiers or obj.data.shape_keys or obj.data.animation_data or
        obj.override_library or obj.data.override_library)}
    direct.retain_instances(data, groups, excluded)


def load(context, path):
    targets = view_isolation.import_targets(context)
    source, sha, data = direct.read(path)
    with _transaction(context):
        mapping = blender_scene.build(context, data)
        ids = {obj: key for key, obj in mapping.items()}
        groups = _mesh_groups(ids)
        if groups != sorted(sorted(group) for group in data.get('meshInstances', ())):
            raise ValueError('Mesh import links differ / 导入的网格实例关系不符')
        if groups:
            data.setdefault('warnings', []).insert(
                0, 'Editing a linked mesh affects all its instances / 编辑关联网格会影响它的所有实例')
        common = dict(version=1, batch=uuid.uuid4().hex, source=str(source), sha=sha,
                      members=direct.mesh_members(mapping, groups, data.get('referenceStamp')), fps=data['fps'],
                      frames=[data['start'], data['end']])
        # Record what is actually editable after unit conversion, float storage,
        # name disambiguation, normal quantisation and host-to-host differences.
        stats = {}
        count, isolated, warnings = set_bindings.install(
            context, data, mapping, common, objects_only=source.suffix.lower() == '.max', stats=stats)
        baseline = _capture(context, list(ids), ids, common)
        for node in baseline['nodes']:
            ref = direct.fields(node, baseline['materials'])
            obj = mapping[node['id']]
            obj[direct.TAG] = json.dumps(dict(common, id=node['id'], fields=ref),
                                        ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        for obj in list(context.selected_objects):
            obj.select_set(False)
        for obj in mapping.values():
            obj.select_set(True)
        context.view_layer.objects.active = next(iter(mapping.values()))
        view_isolation.apply_import(context, targets, mapping.values())
    return dict(objects=len(mapping), quick_sets=count, isolate_sets=isolated,
                warnings=data.get('warnings', []) + baseline.get('warnings', []) + warnings, **stats)


def _check_keys(obj, render, binding):
    """Refuse edits outside the source sampling grid before comparing mapped fields."""
    anim = obj.animation_data
    if anim is None:
        return
    error = 'Unsupported animation. Export a new scene / 此动画不能回写，请新建导出 (%s)' % obj.name
    if anim.drivers or anim.nla_tracks:
        raise ValueError(error)
    action = anim.action
    if action is None:
        return
    if not anim.action_slot or len(action.layers) != 1 or len(action.layers[0].strips) != 1:
        raise ValueError(error)
    strip = action.layers[0].strips[0]
    bag = strip.channelbag(anim.action_slot)
    if not bag:
        raise ValueError(error)
    first, last = binding['frames']
    ratio = render.fps / render.fps_base / binding['fps']
    for curve in bag.fcurves:
        if (curve.modifiers or curve.sampled_points or
                curve.data_path not in {'location', 'rotation_quaternion', 'rotation_euler', 'scale'}):
            raise ValueError(error)
        for point in curve.keyframe_points:
            frame = point.co.x / ratio
            # Blender stores key times as single precision, including after an FPS conversion.
            tolerance = max(1e-5, abs(frame) * 1e-7)
            if abs(frame - round(frame)) > tolerance or not first <= round(frame) <= last:
                raise ValueError('Keys outside source frames / 存在非原始整帧或超出原范围的键 (%s)' % obj.name)


def _patch(context, objects, destination, *, full_scene=False):
    # Selection limits edits, not which original objects survive in the new file.
    first = _binding(objects[0])
    if not first:
        raise ValueError('Select native imports / 回写请选原生直传导入的对象')
    source = Path(first['source'])
    if source.suffix.lower() != destination.suffix.lower():
        raise ValueError('Match the original file format / 回写须使用原件格式')
    direct.source_file(source, first['sha'])
    ids, bindings = {}, {}
    for obj in context.scene.objects:
        info = _binding(obj)
        if not info or info.get('batch') != first['batch']:
            continue
        if (any(info.get(k) != first[k] for k in ('source', 'sha', 'members', 'frames', 'fps'))
                or info.get('quickSetManifest') != first.get('quickSetManifest') or info['id'] in bindings):
            raise ValueError('Duplicated or ambiguous ID / 回写对象有重复或冲突的标识')
        ids[obj] = info['id']
        bindings[info['id']] = info
    if not set(objects).issubset(ids):
        raise ValueError('Use a single imported scene / 只可回写同一批导入对象，请使用仅选中对象')
    groups = _mesh_groups(ids)
    mapping = {key: obj for obj, key in ids.items()}
    references = None
    if direct.mesh_members(bindings, groups) != first['members']:
        # Legacy receipts and ordinary scenes need no lookup. A reference-aware
        # receipt must also match the protected anchor before capturing edits.
        references = set_bindings.reference_stamp(mapping, first)
        if references is None or direct.mesh_members(bindings, groups, references) != first['members']:
            raise ValueError('Mesh instance links changed or imported objects missing. Export a new scene / '
                             '网格实例关系已改变或原批次有对象丢失，请新建导出')
    selected = {ids[obj] for obj in objects}
    for obj in objects:
        if (obj.modifiers or obj.constraints or obj.rigid_body or getattr(obj.data, 'shape_keys', None)
                or getattr(obj.data, 'animation_data', None) or obj.instance_type != 'NONE'):
            raise ValueError('Cannot patch evaluated data / 不支持回写求值数据 (%s)' % obj.name)
        _check_keys(obj, context.scene.render, first)
        if obj.parent and obj.parent not in ids:
            raise ValueError('Parent changed / 父级已变更')
    data = _capture(context, list(ids), ids, first)
    edits = []
    for node in data['nodes']:
        key = node['id']
        if key not in selected:
            continue
        fields = direct.changes(node, data['materials'], bindings[key]['fields'])
        if fields:
            if 'samples' in fields and abs(data['fps'] - first['fps']) > 1e-4:
                raise ValueError('Match source FPS before animation edits / 动画回写需使用原始帧率')
            node['changes'] = fields
            edits.append(node)
    shared = mesh_patches.plan(groups, edits)
    if shared:
        data['meshEdits'] = shared
    if references is not None:
        data['referenceStamp'] = references
    count = set_bindings.capture(context, data, mapping, source=first, selected=selected,
                                 full_scene=full_scene, objects_only=source.suffix.lower() == '.max')
    data['nodes'] = edits
    result = direct.write(destination, data, source=source, sha=first['sha'])
    result['patched'] = len(edits)
    result['isolate_sets'] = len(data.get('isolateSets', ()))
    if data.get('faceBookmarks'):
        result['face_bookmarks'] = len(data['faceBookmarks'])
    result['quick_sets'] = count
    if result.get('copied'):
        result.setdefault('warnings', []).extend(data.get('warnings', ()))
    return result


def save(context, destination, selected, patch):
    objects = list(context.selected_objects if selected else context.view_layer.objects)
    if not objects:
        raise ValueError('No objects to export / 没有可导出的对象')
    if patch:
        return _patch(context, objects, destination, full_scene=not selected)
    ids = {obj: str(i) for i, obj in enumerate(objects)}
    scene = blender_scene.capture(context, objects, ids)
    count = set_bindings.capture(context, scene, {key: obj for obj, key in ids.items()},
                                 full_scene=not selected, objects_only=destination.suffix.lower() == '.max')
    _export_instances(scene, ids)
    result = direct.write(destination, scene)
    result['isolate_sets'] = len(scene.get('isolateSets', ()))
    if scene.get('faceBookmarks'):
        result['face_bookmarks'] = len(scene['faceBookmarks'])
    result['quick_sets'] = count
    return result
