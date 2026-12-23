# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Persist target group numbers and normalize a chosen set of shape masks once."""

from array import array
from collections import Counter
from hashlib import sha256
import json
from math import fsum, isfinite
from uuid import uuid4

import bpy
from bpy.props import BoolProperty, CollectionProperty, IntProperty, StringProperty

from .shape_swap import _text


_FIELD = '_axismeld_shape_masks'
_PREFIX = 'AMSM1:'


def _targets(context):
    obj = context.active_object
    if (context.mode != 'OBJECT' or not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or
            getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            context.screen.is_animation_playing or not context.preferences.edit.use_global_undo or
            not context.preferences.edit.undo_steps or not context.scene.is_editable or
            tuple(context.selected_editable_objects) != (obj,) or tuple(context.selected_objects) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            obj.show_only_shape_key or obj.data.is_editmode or obj.data.users != 1):
        return None
    keys = obj.data.shape_keys
    n = len(obj.data.vertices)
    if (not keys or not keys.use_relative or not keys.reference_key or
            not 2 <= len(keys.key_blocks) <= 65 or not 0 < n <= 100000 or
            n * (len(keys.key_blocks) - 1) > 2000000 or
            any(not item.is_editable or item.library or item.override_library or item.animation_data
                for item in (obj, obj.data, keys))):
        return None
    return obj


def _encode(rows):
    if rows:
        return _PREFIX + json.dumps(sorted(rows), ensure_ascii=False, separators=(',', ':'))
    return None


def _read(keys):
    if _FIELD not in keys:
        return None, []
    raw = keys[_FIELD]
    error = ValueError('Conflicting or invalid shape mask directory. Nothing was changed.')
    if not isinstance(raw, str) or len(raw) > 65536 or not raw.startswith(_PREFIX):
        raise error
    try:
        rows = json.loads(raw[len(_PREFIX):])
    except (ValueError, RecursionError):
        raise error from None
    if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
        raise error
    for row in rows:
        if not isinstance(row, list) or len(row) != 4:
            raise error
        name, mask, digest, number = row
        if (not all(isinstance(s, str) and s and len(s) <= 255 for s in (name, mask, digest)) or
                len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest) or
                type(number) is not int or not 1 <= number <= 999):
            raise error
    if (any(len({row[i] for row in rows}) != len(rows) for i in (0, 1)) or
            _encode(rows) != raw):
        raise error
    return raw, rows


def _snapshot(context):
    obj = _targets(context)
    if not obj or obj.users_scene != (context.scene,):
        raise ValueError('Select one static, single-user mesh with relative shape keys')
    keys = obj.data.shape_keys
    raw, saved = _read(keys)
    basis = keys.reference_key
    counts = Counter(key.vertex_group for key in keys.key_blocks)
    coords = array('f', [0]) * (len(obj.data.vertices) * 3)
    entries = []
    indices = set()
    for key in keys.key_blocks:
        if key == basis:
            continue
        mask = key.vertex_group
        group = obj.vertex_groups.get(mask) if mask else None
        valid = bool(group and counts[mask] == 1 and not group.lock_weight and not key.mute and
                     not key.lock_shape and key.relative_key == basis and
                     not key.is_property_readonly('vertex_group') and len(key.points) == len(obj.data.vertices))
        digest = ''
        if valid:
            key.points.foreach_get('co', coords)
            digest = sha256(coords).hexdigest()
            indices.add(group.index)
        entries.append((key.name, mask, digest, key.as_pointer(), group.index if valid else -1))
    weights = array('f')
    pairs = array('i')
    for v in obj.data.vertices:
        for member in v.groups:
            if member.group in indices:
                pairs.extend((v.index, member.group))
                weights.append(member.weight)
    return (context.scene.session_uid, obj.session_uid, obj.data.session_uid, keys.session_uid,
            basis.as_pointer(), tuple(entries), raw, sha256(pairs).digest(), sha256(weights).digest()), saved


def _normalized(obj, indices):
    by_index = {index: [] for index in indices}
    count = uncovered = 0
    changed = False
    for vertex in obj.data.vertices:
        row = [(g.group, g.weight) for g in vertex.groups if g.group in by_index]
        if any(not isfinite(w) or not 0 <= w <= 1 for _, w in row):
            raise ValueError('Invalid vertex weight')
        total = fsum(w for _, w in row)
        if total == 0:
            uncovered += 1
            continue
        changed |= abs(total - 1) > 1e-6
        for index, w in row:
            if w > 0:
                count += 1
                if count > 50000:
                    raise ValueError('Limit the chosen group to 50000 positive weights')
                by_index[index].append((vertex.index, w / total))
    if any(not weights for weights in by_index.values()):
        raise ValueError('Each target needs at least one positive mask weight')
    return by_index if changed else {}, uncovered


def _write(keys, raw):
    if raw is None:
        if _FIELD in keys:
            del keys[_FIELD]
    else:
        keys[_FIELD] = raw
    if keys.get(_FIELD) != raw:
        raise RuntimeError('Shape mask directory could not be saved')


def _commit(obj, rows, replacements, old):
    keys = obj.data.shape_keys
    groups = obj.vertex_groups
    active = groups.active_index
    created, switched = [], []
    try:
        for row in rows:
            name, mask, digest, number = row
            weights = replacements.get(groups[mask].index)
            if not weights:
                continue
            # A new name cannot shadow a pre-existing unresolved shape mask.
            label = f'Shape Mask {number} ' + uuid4().hex
            if (groups.get(label) or obj.data.attributes.get(label) or
                    any(k.vertex_group == label for k in keys.key_blocks)):
                raise ValueError('New mask name is already in use')
            group = groups.new(name=label)
            created.append(group)
            if group.name != label:
                raise RuntimeError('Cannot reserve the new mask name')
            for index, weight in weights:
                group.add([index], weight, 'REPLACE')
            row[1] = label
        if created:
            groups.active_index = active
            for name, mask, _, _ in rows:
                key = keys.key_blocks[name]
                if key.vertex_group != mask:
                    switched.append((key, key.vertex_group))
                    key.vertex_group = mask
                    if key.vertex_group != mask:
                        raise RuntimeError('Cannot bind a normalized vertex group')
        _write(keys, _encode(rows))
    except Exception:
        for key, previous in reversed(switched):
            key.vertex_group = previous
            if key.vertex_group != previous:
                raise RuntimeError('Cannot restore the previous mask binding')
        for group in reversed(created):
            groups.remove(group)
        if created:
            groups.active_index = active
        if keys.get(_FIELD) != old:
            _write(keys, old)
        raise


class AXISMELD_PG_shape_mask_row(bpy.types.PropertyGroup):
    target: StringProperty()
    mask: StringProperty()
    eligible: BoolProperty()
    number: IntProperty(min=0, max=999)


class AXISMELD_UL_shape_mask_rows(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.enabled = item.eligible
        row.label(text=item.target, translate=False)
        row.label(text=item.mask or '—', translate=False)
        row.prop(item, 'number', text='')


class OBJECT_OT_axismeld_shape_mask_groups(bpy.types.Operator):
    bl_idname = 'object.axismeld_shape_mask_groups'
    bl_label = 'Shape Key Mask Groups'
    bl_options = {'INTERNAL', 'UNDO'}

    rows: CollectionProperty(type=AXISMELD_PG_shape_mask_row, options={'SKIP_SAVE'})
    index: IntProperty(default=0, options={'SKIP_SAVE'})
    normalize: IntProperty(default=0, min=0, max=999, options={'SKIP_SAVE'})
    discard: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _targets(context) is not None

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        try:
            self._state, saved = _snapshot(context)
        except (ValueError, RuntimeError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        assignments = {tuple(row[:3]): row[3] for row in saved}
        self.rows.clear()
        for entry in self._state[5]:
            row = self.rows.add()
            row.target, row.mask = entry[:2]
            row.eligible = entry[4] >= 0
            row.number = assignments.pop(entry[:3], 0)
        self._missing = len(assignments)
        return context.window_manager.invoke_props_dialog(
            self, width=590, title=_text(context, 'Shape Key Mask Groups', '形态键遮罩分组'),
            confirm_text=_text(context, 'Apply', '应用'), translate=False)

    def draw(self, context):
        layout = self.layout
        def caption(en, zh):
            layout.label(text=_text(context, en, zh), translate=False)
        caption('Target  /  Exclusive vertex group  /  Group number (0 removes membership)',
                '目标  /  独占顶点组  /  组号（0 退出）')
        layout.template_list('AXISMELD_UL_shape_mask_rows', '', self, 'rows', self, 'index',
                             rows=min(8, len(self.rows)))
        caption('Use unmuted, unlocked targets relative to Basis with separate unlocked masks.',
                '仅限相对基准、未静音且未锁定的目标，各自需独占未锁定的遮罩。')
        if self._missing:
            layout.prop(self, 'discard', text=_text(context, 'Forget unmatched assignments',
                                                   '丢弃失配的旧分组记录'), translate=False)
        layout.prop(self, 'normalize', text=_text(context, 'Normalize group (0 saves numbers only)',
                                                 '归一化组号（0 只保存编号）'), translate=False)
        caption('Once per vertex. Rebind to new groups and keep the originals. Zero coverage stays zero.',
                '逐点执行一次。改用新遮罩并保留原组，无覆盖点仍为零。')
        caption('Removing a group number does not restore previous masks.',
                '取消编号不会恢复旧遮罩。')

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            try:
                state, _ = _snapshot(bpy.context)
                entries, old = state[5:7]
                if state != self._state or len(entries) != len(self.rows):
                    raise ValueError('Targets or masks changed. Reopen the editor.')
                if self._missing and not self.discard:
                    raise ValueError('Confirm removal of unmatched assignments first')
                rows, indices = [], set()
                for entry, item in zip(entries, self.rows):
                    if not item.number:
                        continue
                    if entry[4] < 0 or entry[:2] != (item.target, item.mask):
                        raise ValueError('Unavailable shape mask')
                    rows.append([*entry[:3], item.number])
                    if item.number == self.normalize:
                        indices.add(entry[4])
                obj = bpy.context.active_object
                replacements, uncovered = {}, 0
                if self.normalize:
                    if len(indices) < 2:
                        raise ValueError('Choose a group with at least two eligible targets')
                    replacements, uncovered = _normalized(obj, indices)
                if not replacements and _encode(rows) == old:
                    self.report({'INFO'}, 'No changes needed')
                    return {'CANCELLED'}
                _commit(obj, rows, replacements, old)
            except Exception as error:
                if error.__context__ is not None and not error.__suppress_context__:
                    self.report({'WARNING'}, 'Mask rollback incomplete. Undo this operation.')
                    return {'FINISHED'}
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
            if replacements:
                self.report({'INFO'}, f'{len(replacements)} new masks, {uncovered} uncovered vertices')
            else:
                self.report({'INFO'}, 'Group numbers saved. Masks unchanged.')
        return {'FINISHED'}


classes = (AXISMELD_PG_shape_mask_row, AXISMELD_UL_shape_mask_rows, OBJECT_OT_axismeld_shape_mask_groups)
