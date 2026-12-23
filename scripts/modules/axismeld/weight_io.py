# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Single Blender vertex group snapshots, indexed by exact local mesh geometry."""

from array import array
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import secrets
import stat
import struct
import sys
import tempfile
from typing import NamedTuple
import unicodedata

import bpy
from bpy.props import BoolProperty, StringProperty

from . import menubar_runtime
from .cleanup_selection import _text

_EXT = '.axweights.json'
_LIMIT = 4 * 1024 * 1024
_PENDING = {}


def _target(context, importing):
    obj, view = context.active_object, context.space_data
    undo = context.preferences.edit
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.is_evaluated or
            obj != context.object or obj != context.view_layer.objects.active or
            not context.scene.is_editable or context.screen.is_animation_playing or
            tuple(context.selected_objects) != (obj,) or tuple(context.selected_editable_objects) != (obj,) or
            obj.hide_select or not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            (importing and (not undo.use_global_undo or not undo.undo_steps))):
        return None
    mesh = obj.data
    if (mesh.is_editmode or mesh.shape_keys or obj.parent or obj.constraints or obj.rigid_body or
            obj.rigid_body_constraint or obj.instance_type != 'NONE' or obj.particle_systems or
            not 0 < len(mesh.vertices) <= 65536 or len(mesh.edges) > 262144 or len(mesh.loops) > 524288 or
            len(obj.vertex_groups) >= 1024 or (not importing and not obj.vertex_groups.active) or
            any(block.users != 1 or not block.is_editable or block.library or block.override_library or
                block.animation_data for block in (obj, mesh)) or
            any(mesh.attributes.get(name) is not None for name in ('.hide_vert', '.hide_edge', '.hide_poly')) or
            any(m.type != 'SMOOTH' or not obj.vertex_groups.get(m.vertex_group) for m in obj.modifiers)):
        return None
    return obj


def _geometry(mesh):
    digest = sha256(b'AxisMeld indexed mesh 1')
    for items, field, kind, size in (
            (mesh.vertices, 'co', 'f', 3), (mesh.edges, 'vertices', 'i', 2),
            (mesh.polygons, 'loop_start', 'i', 1), (mesh.loops, 'vertex_index', 'i', 1),
            (mesh.loops, 'edge_index', 'i', 1)):
        data = array(kind, [0]) * (size * len(items))
        if data:
            items.foreach_get(field, data)
        if kind == 'f' and not all(map(math.isfinite, data)):
            raise ValueError
        if sys.byteorder != 'little':
            data.byteswap()
        digest.update(struct.pack('<I', len(items)))
        digest.update(data)
    return digest.hexdigest()


def _weights(obj, group):
    index = group.index
    result = []
    for vertex in obj.data.vertices:
        weight = None
        for entry in vertex.groups:
            if entry.group == index:
                if weight is not None or not 0 <= entry.weight <= 1:
                    raise ValueError
                weight = entry.weight
        result.append(weight)
    return tuple(result)


class _Stamp(NamedTuple):
    object_id: int
    mesh_id: int
    name: str
    count: int
    geometry: str
    groups: tuple
    modifiers: tuple
    active: int
    weights: tuple


def _capture(context, importing):
    obj = _target(context, importing)
    if (not obj or obj.children or tuple(obj.users_scene) != (context.scene,) or
            any(o != obj and (o.select_get(view_layer=context.view_layer) or o.mode == 'EDIT')
                for o in context.view_layer.objects) or
            any(o.instance_collection and obj.name in o.instance_collection.all_objects for o in bpy.data.objects)):
        raise ValueError
    mesh = obj.data
    refs = bpy.data.user_map(subset={obj, mesh})
    if refs[mesh] - {obj} or refs[obj] - set(obj.users_collection) - {context.scene}:
        raise ValueError
    groups = obj.vertex_groups
    if sum(len(v.groups) for v in mesh.vertices) > 1_000_000:
        raise ValueError
    current = groups.active
    signature = _Stamp(obj.session_uid, mesh.session_uid, obj.name, len(mesh.vertices), _geometry(mesh),
                 tuple((g.name, g.as_pointer(), g.lock_weight) for g in groups),
                 tuple((m.name, m.as_pointer(), m.vertex_group) for m in obj.modifiers),
                 groups.active_index, _weights(obj, current) if current else ())
    return obj, signature


def _check_name(name):
    if (type(name) is not str or not name.strip() or name.startswith('.') or
            len(name.encode('utf-8')) > 63 or any(unicodedata.category(c).startswith('C') for c in name)):
        raise ValueError


def _path(value):
    path = Path(value)
    if (not path.is_absolute() or not path.name.lower().endswith(_EXT) or
            path.drive.startswith('\\') or ':' in value[len(path.drive):] or
            (hasattr(os.path, 'isreserved') and os.path.isreserved(value))):
        raise ValueError
    return path


def _unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError
    return fields


def _native_float(text):
    value = float(text)
    if repr(value) != text:
        raise ValueError
    return value


def _read(path, count, geometry):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= _LIMIT:
        raise ValueError
    with path.open('rb') as file:
        raw = file.read(_LIMIT + 1)
    if len(raw) != info.st_size:
        raise ValueError
    doc = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique, parse_float=_native_float)
    if (type(doc) is not dict or set(doc) != {'format', 'group', 'geometry', 'weights'} or
            doc['format'] != 'AxisMeld.VertexGroup.1' or doc['geometry'] != geometry or
            type(doc['weights']) is not list or len(doc['weights']) != count):
        raise ValueError
    _check_name(doc['group'])
    for value in doc['weights']:
        if value is not None and (type(value) not in (int, float) or not 0 <= value <= 1 or
                                  struct.unpack('<f', struct.pack('<f', value))[0] != value):
            raise ValueError
    if not any(v is not None for v in doc['weights']):
        raise ValueError
    return doc['group'], tuple(doc['weights'])


def _write(path, name, geometry, weights):
    _check_name(name)
    if not any(v is not None for v in weights):
        raise ValueError
    raw = json.dumps(dict(format='AxisMeld.VertexGroup.1', group=name, geometry=geometry, weights=weights),
                     ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    if len(raw) > _LIMIT:
        raise ValueError
    file = tempfile.NamedTemporaryFile(dir=path.parent, prefix='.axm-', delete=False)
    try:
        with file:
            if file.write(raw) != len(raw):
                raise OSError
            file.flush()
            os.fsync(file.fileno())
        os.link(file.name, path)  # No overwrite, even if the destination appeared after selection.
    finally:
        os.unlink(file.name)


def _change(group, before, after):
    batches = {}
    for i, (old, new) in enumerate(zip(before, after, strict=True)):
        if old != new:
            batches.setdefault(new, []).append(i)
    remove = batches.pop(None, ())
    if remove:
        group.remove(remove)
    for value, indices in batches.items():
        group.add(indices, value, 'REPLACE')


def _replaceable(obj, name):
    active = obj.vertex_groups.active
    return bool(active and active.name == name and not active.lock_weight)


def _apply(obj, name, values, replace):
    groups = obj.vertex_groups
    old_index = groups.active_index
    group = None
    if replace and not _replaceable(obj, name):
        raise ValueError
    before = _weights(obj, groups.active) if replace else (None,) * len(values)
    if before == values:
        raise ValueError
    try:
        group = groups.active if replace else groups.new(name=name)
        if obj.data.attributes.get(group.name) is not None or group.lock_weight:
            raise ValueError
        _change(group, before, values)
        if _weights(obj, group) != values:
            raise ValueError
    except Exception:
        if group is not None:
            try:
                if replace:
                    _change(group, _weights(obj, group), before)
                    if _weights(obj, group) != before:
                        return False
                else:
                    groups.remove(group)
                    if groups:
                        groups.active_index = old_index
            except Exception:
                return False
        raise
    return True


class OBJECT_OT_axismeld_apply_weights(bpy.types.Operator):
    bl_idname = 'object.axismeld_apply_weights'
    bl_label = 'Import Vertex Group'
    bl_options = {'INTERNAL', 'UNDO'}

    request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    replace: BoolProperty(default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        payload = _PENDING.pop(self.request, None)
        if payload is None:
            return {'CANCELLED'}
        self._payload = payload
        self.replace = False
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=_text(context, 'Import Local Vertex Group', '导入本地顶点组'),
            confirm_text=_text(context, 'Apply', '应用'))

    def draw(self, context):
        _, signature, name, _, count, can_replace, filename = self._payload
        layout = self.layout
        layout.label(text=filename, icon='FILE', translate=False)
        layout.label(text=signature.name + '  /  ' + name, icon='GROUP_VERTEX', translate=False)
        layout.label(text=_text(context, f'{count} members / {signature.count} vertices',
                                f'{count} 个成员 / {signature.count} 个顶点'))
        if can_replace:
            layout.prop(self, 'replace', text=_text(context, 'Replace matching unlocked active group',
                                                     '替换同名未锁定活动组'))
        if self.replace:
            layout.label(text=_text(context, 'Missing members will be removed. Smoothing may change.',
                                    '文件中缺少的成员将移除，平滑效果可能改变。'), icon='ERROR')
        else:
            layout.label(text=_text(context, 'Create a new group with a unique name. Keep all existing groups.',
                                    '另建组，重名时自动编号。保留所有已有组。'))

    def execute(self, context):
        if not hasattr(self, '_payload'):
            return {'CANCELLED'}
        token, signature, name, values, _, can_replace, _ = self._payload
        source = menubar_runtime._from_token(context, token, True)
        if not source or (self.replace and not can_replace):
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            try:
                obj, current = _capture(context, True)
                if current != signature:
                    raise ValueError
                if not _apply(obj, name, values, self.replace):
                    self.report({'WARNING'}, _text(context, 'Recovery incomplete. Undo immediately.',
                                                   '未能完整恢复，请立即撤销。'))
            except Exception:
                self.report({'WARNING'}, _text(context, 'Target changed, unchanged weights or import failed.',
                                               '目标已变、权重相同或导入失败。'))
                return {'CANCELLED'}
        return {'FINISHED'}


class _WeightFile:
    bl_options = {'INTERNAL'}
    filepath: StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(default='*' + _EXT, options={'HIDDEN', 'SKIP_SAVE'})
    filter_folder: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _target(context, cls.importing) is not None

    def invoke(self, context, event):
        try:
            self._token = menubar_runtime.source_token(context)
            if not self._token:
                raise ValueError
            _, self._signature = _capture(context, self.importing)
        except Exception:
            self.report({'WARNING'}, _text(context, 'Choose one local static mesh without external users.',
                                           '请选择单个无外部引用的本地静态网格。'))
            return {'CANCELLED'}
        if not self.importing:
            self.filepath = 'Weights' + _EXT
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            try:
                obj, signature = _capture(context, self.importing)
                if signature != self._signature:
                    raise ValueError
                path = _path(self.filepath)
                if not self.importing:
                    _write(path, obj.vertex_groups.active.name, signature.geometry, signature.weights)
                    return {'FINISHED'}
                name, values = _read(path, signature.count, signature.geometry)
                count = sum(v is not None for v in values)
                key = secrets.token_hex(16)
                _PENDING[key] = (self._token, signature, name, values, count,
                                 _replaceable(obj, name), path.name)
                try:
                    result = bpy.ops.object.axismeld_apply_weights('INVOKE_DEFAULT', True, request=key)
                finally:
                    _PENDING.pop(key, None)
                return {'FINISHED'} if 'RUNNING_MODAL' in result else {'CANCELLED'}
            except FileExistsError:
                self.report({'WARNING'}, _text(context, 'Choose a new filename. Overwrite is disabled.',
                                               '请选择新文件名，不覆盖已有文件。'))
            except Exception:
                self.report({'WARNING'}, _text(
                    context, 'Check the target, indexed geometry and local .axweights.json file.',
                    '请检查目标、顶点顺序与几何，以及本地 .axweights.json 文件。'))
            return {'CANCELLED'}


class OBJECT_OT_axismeld_export_weights(_WeightFile, bpy.types.Operator):
    bl_idname = 'object.axismeld_export_weights'
    bl_label = 'Export Active Vertex Group (Local Snapshot)'
    importing = False
    check_existing: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})


class OBJECT_OT_axismeld_import_weights(_WeightFile, bpy.types.Operator):
    bl_idname = 'object.axismeld_import_weights'
    bl_label = 'Import Vertex Group (Local Snapshot)'
    importing = True


classes = (OBJECT_OT_axismeld_apply_weights, OBJECT_OT_axismeld_export_weights, OBJECT_OT_axismeld_import_weights)
