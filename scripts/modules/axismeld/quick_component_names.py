# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Status-line index selection on one edit mesh. The quick-input operator owns undo."""

from array import array
from hashlib import blake2b
import re

import bmesh

from . import context_view
from .quick_components import SelectionChanged
from .quick_transform import _t


_DOMAINS = (('VERT', 'vtx'), ('EDGE', 'e'), ('FACE', 'f'))
_ADDRESS = re.compile(r'(?:(.+)\.)?(vtx|e|f)\[(?:([0-9]{1,10})(?::([0-9]{1,10}))?|(\*))\]')
_ERRORS = (AttributeError, IndexError, MemoryError, ReferenceError, RuntimeError, TypeError, ValueError)


def _source(ctx):
    obj = ctx.edit_object
    view = ctx.space_data
    mode = tuple(ctx.tool_settings.mesh_select_mode)
    if (ctx.mode != 'EDIT_MESH' or ctx.area.type != 'VIEW_3D' or ctx.region.type != 'WINDOW' or
            not obj or obj.type != 'MESH' or obj != ctx.active_object or obj != ctx.view_layer.objects.active or
            tuple(ctx.objects_in_mode) != (obj,) or obj.hide_select or obj.display_type == 'BOUNDS' or
            not obj.data.is_editmode or obj.data.users != 1 or ctx.screen.is_animation_playing or
            any(i.library or i.override_library or not i.is_editable for i in (obj, obj.data)) or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=view) or context_view.camera_hidden(ctx, obj)):
        raise ValueError(_t(ctx, 'Edit one visible local mesh with unshared data', '请编辑单个可见、独享的本地网格'))
    if (sum(mode) != 1 or view.axismeld_isolate_session or view.axismeld_selection_constraint != 'OFF' or
            not view.overlay.show_overlays or not view.show_object_select_mesh):
        raise ValueError(_t(ctx, 'Use one selection mode with overlays on, outside isolation and constraints',
                            '请启用叠加显示，关闭独显与选择约束，只用一种组件模式'))
    return obj, mode.index(True)


def binding(ctx):
    try:
        obj, domain = _source(ctx)
        return (obj.session_uid, obj.data.session_uid, obj.name, domain), ''
    except ValueError as exc:
        return None, str(exc)


def _capture(ctx, mode):
    obj, domain = _source(ctx)
    bm = bmesh.from_edit_mesh(obj.data)
    if mode != 'SELECT' or bm.select_mode != {_DOMAINS[domain][0]}:
        raise SelectionChanged(_t(ctx, 'Selection mode changed', '选择模式已变化'))
    digest = blake2b(digest_size=24)
    states = []
    for seq in (bm.verts, bm.edges, bm.faces):
        flags = bytearray()
        ids = array('q')
        for item in seq:
            flags.append(int(item.select) | (2 if item.hide else 0))
            ids.append(hash(item))
            if len(ids) == 8192:
                digest.update(ids)
                del ids[:]
        digest.update(ids)
        digest.update(len(flags).to_bytes(8, 'little'))
        digest.update(flags)
        if 3 in flags:
            raise ValueError(_t(ctx, 'Reveal hidden selected components first', '请先显示隐藏的选中组件'))
        states.append(flags)
    history = tuple(bm.select_history)
    stamp = (hash(bm), domain, digest.digest(), tuple(map(hash, history)), hash(bm.faces.active))
    return stamp, bm, states, history


def snapshot(ctx, mode):
    try:
        return _capture(ctx, mode)[0]
    except ValueError:
        raise
    except _ERRORS as exc:
        raise SelectionChanged(_t(ctx, 'Edit mesh unavailable', '编辑网格不可用')) from exc


def _indices(ctx, text, domain, flags):
    name = ctx.edit_object.name
    prefix = _DOMAINS[domain][1]
    match = _ADDRESS.fullmatch(text.strip()) if len(text) <= len(name) + 40 and text.isprintable() else None
    if not match or match[2] != prefix or match[1] not in (None, name):
        raise ValueError(_t(ctx, f'Use {prefix}[0:3] or the exact object name followed by .{prefix}[0]',
                            f'请输入 {prefix}[0:3] 或完整物体名加 .{prefix}[0]'))
    if match[5]:
        start, stop = 0, len(flags)
    else:
        start, stop = int(match[3]), int(match[4] or match[3]) + 1
        if not 0 <= start < stop <= len(flags):
            raise ValueError(_t(ctx, f'Use ascending indices from 0 to {len(flags) - 1}',
                                f'请使用 0 到 {len(flags) - 1} 之间的升序索引') if flags else
                             _t(ctx, 'No components in this mode', '当前模式没有可选组件'))
        if flags.find(b'\x02', start, stop) != -1:
            raise ValueError(_t(ctx, 'The range includes hidden components', '范围内含隐藏组件'))
    return start, stop


def _commit(ctx, bm, states, history, domain, start, stop):
    sequences = (bm.verts, bm.edges, bm.faces)
    flags = states[domain]
    desired = bytearray(len(flags))
    count = 0
    for index in range(start, stop):
        if not flags[index] & 2:
            desired[index] = 1
            count += 1
    if not count:
        raise ValueError(_t(ctx, 'No visible components matched', '没有匹配的可见组件'))
    if all((flag & 1) == want for flag, want in zip(flags, desired)):
        return None, count
    mesh = ctx.edit_object.data
    face = bm.faces.active
    old_active = face if domain == 2 else bm.select_history.active
    try:
        bm.select_history.clear()
        for seq in reversed(sequences):
            for item in seq:
                if item.select:
                    item.select_set(False)
        active = last = None
        for item, want in zip(sequences[domain], desired):
            if want:
                item.select_set(True)
                last = item
                if item == old_active:
                    active = item
        bm.select_flush_mode()
        if (any(item.select != bool(want) for item, want in zip(sequences[domain], desired)) or
                any(item.hide and item.select for seq in sequences for item in seq)):
            raise RuntimeError
        current = active if active is not None else last
        bm.select_history.add(current)
        if domain == 2:
            bm.faces.active = current
        elif face is not None and not face.select:
            bm.faces.active = None
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        return True, count
    except _ERRORS as exc:
        try:
            bm.select_history.clear()
            for seq in reversed(sequences):
                for item in seq:
                    if item.select:
                        item.select_set(False)
            for seq, saved in zip(sequences, states):
                for item, flag in zip(seq, saved):
                    if flag & 1:
                        item.select_set(True)
            bm.select_flush_mode()
            for item in history:
                bm.select_history.add(item)
            bm.faces.active = face
            bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
            if any(item.select != bool(flag & 1) for seq, saved in zip(sequences, states)
                   for item, flag in zip(seq, saved)):
                raise RuntimeError
        except _ERRORS:
            return True, 0  # Partial change: keep the operator's undo step.
        raise ValueError(_t(ctx, 'Could not select. Original selection restored.',
                            '选择失败，已恢复原选区')) from exc


def apply(ctx, text, stamp):
    try:
        current, bm, states, history = _capture(ctx, 'SELECT')
        if current != stamp:
            raise SelectionChanged(_t(ctx, 'Edit mesh or selection changed. Start a new entry',
                                      '网格或选择已变化，请重新输入'))
        domain = current[1]
        start, stop = _indices(ctx, text, domain, states[domain])
        return _commit(ctx, bm, states, history, domain, start, stop)
    except ValueError:
        raise
    except _ERRORS as exc:
        raise SelectionChanged(_t(ctx, 'Edit mesh unavailable', '编辑网格不可用')) from exc
