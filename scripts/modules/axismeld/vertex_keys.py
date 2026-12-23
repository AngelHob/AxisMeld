# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Animate selected colors by native node sockets, without keying unstable mesh indices."""

from collections import Counter
from dataclasses import dataclass
import json
from uuid import uuid4

import bpy
from bpy.props import BoolProperty, EnumProperty

from . import color_set_options, menubar_runtime
from . import vertex_key_curves as curves, vertex_key_members as members, vertex_key_nodes as nodes
from .custom_axis import text

_TRACK = '_axm_vertex_track_v1'
_LIMIT = curves.MAX_SOCKETS
_ERRORS = (AttributeError, LookupError, ReferenceError, RuntimeError, TypeError, ValueError,
           OverflowError, RecursionError, MemoryError)


@dataclass(frozen=True)
class _Link:
    modifier: object
    tree: object
    inputs: tuple
    frames: tuple
    totals: tuple
    counts: tuple
    stamp: tuple


def _error(context, en, zh):
    return ValueError(text(context, en, zh))


def _allowed(context):
    try:
        edit = context.preferences.edit
        return bool(context.mode == 'EDIT_MESH' and edit.use_global_undo and edit.undo_steps and
                    not context.screen.is_animation_playing and not context.window_manager.is_interface_locked and
                    not bpy.app.is_job_running('RENDER') and not bpy.app.is_job_running('OBJECT_BAKE') and
                    not context.scene.frame_subframe and
                    context.scene.render.frame_map_old == context.scene.render.frame_map_new and
                    context.scene.frame_current_final == context.scene.frame_current and
                    color_set_options._apply(context))
    except _ERRORS:
        return False


COMMAND_POLLS = {'color.key_selected': _allowed}


def _source_names(tree):
    """Read ownership even when evaluation is disabled or the track needs repair."""
    names = set()
    raw = tree.get(_TRACK)
    if isinstance(raw, str) and len(raw) <= 4096:
        try:
            record = json.loads(raw)
            if isinstance(record, list) and len(record) == 6 and isinstance(record[0], str) and record[0]:
                names.add(record[0])
        except (ValueError, RecursionError):
            pass
    for label, kind in (('AXM Color', 'GeometryNodeInputNamedAttribute'),
                        ('AXM Store', 'GeometryNodeStoreNamedAttribute')):
        node = tree.nodes.get(label)
        if node and node.bl_idname == kind:
            socket = node.inputs.get('Name')
            if socket and not socket.is_linked and socket.default_value:
                names.add(socket.default_value)
    return names


def protect_attribute(context, active, destination=None):
    """Called on demand, never from menu polling. Another object may share this mesh."""
    obj = context.object
    mesh = obj.data
    owners = (obj,) if mesh.users == 1 else (o for o in bpy.data.objects if o.data == mesh)
    for owner in owners:
        for modifier in owner.modifiers:
            tree = modifier.node_group if modifier.type == 'NODES' else None
            if not tree or (_TRACK not in tree and nodes._OWNER not in tree):
                continue
            names = _source_names(tree)
            if not names:
                raise _error(context, 'Cannot identify the source of a damaged vertex color track.',
                             '无法识别已损坏的顶点色轨道所用的颜色属性。')
            if active.name in names:
                raise _error(context,
                             f'{owner.name}: In Edit Mode, select components and use Mesh Display > '
                             'Set Keyframe for Selected Vertex Colors > Remove Track. '
                             'Disabling the modifier keeps the link.',
                             f'{owner.name}：请在编辑模式选中组件，从“网格显示”中的顶点色关键帧入口'
                             '先移除轨道。仅关闭修改器仍保留关联。')
            if destination and any(mesh.attributes.get(name) is None for name in names):
                # A truncated or automatically suffixed name could reclaim a missing source.
                if (destination in names or len(destination.encode('utf8')) > 63 or
                        (destination != active.name and mesh.attributes.get(destination) is not None)):
                    raise _error(context, 'A missing track source reserves this name. Choose a unique name.',
                                 '缺失的轨道源可能占用该名称，请使用其他不重复的名称。')


def _track(context, obj, active, frame):
    found = None
    for index, modifier in enumerate(obj.modifiers):
        tree = modifier.node_group if modifier.type == 'NODES' else None
        if tree is None or _TRACK not in tree:
            continue
        raw = tree[_TRACK]
        if not isinstance(raw, str) or len(raw) > 4096:
            raise _error(context, 'Invalid color track metadata', '颜色轨道记录无效')
        name, domain, storage, marker, counts, totals = json.loads(raw)
        if active.name != name:
            continue
        if (found or (active.domain, active.data_type) != (domain, storage) or
                not isinstance(totals, list) or not 1 <= len(totals) <= _LIMIT or
                not all(type(x) is int and x > 0 for x in totals) or
                not isinstance(marker, str) or modifier.show_in_editmode or
                any(m.type != 'NODES' or not m.node_group or _TRACK not in m.node_group
                    for m in list(obj.modifiers)[:index])):
            raise _error(context, 'Color track, modifier order or attribute changed',
                         '颜色轨道、修改器顺序或颜色属性已变化')
        inputs = tuple(nodes.sockets(tree, name, domain, storage, marker, counts, len(totals)))
        anim = tree.animation_data
        action = anim and anim.action
        if (not action or action.get(_TRACK) != marker or
                action.users != 1 + int(action.use_fake_user) or tree.users != 1 + int(tree.use_fake_user)):
            raise _error(context, 'Shared or replaced color action', '颜色动作已共享或被替换')
        state = curves.inspect(tree, inputs, frame)
        found = (_Link(modifier, tree, inputs, tuple(state.frames), tuple(totals), tuple(counts),
                       (raw, index, tree.session_uid, modifier.persistent_uid, state.stamp)), marker)
    return found or (None, '')


def _read(context):
    if not _allowed(context):
        raise _error(context, 'At a whole frame, select components on one editable mesh with active colors',
                     '请在整数帧选中单一可编辑网格上的组件，并激活颜色属性')
    obj = context.edit_object
    frame = context.scene.frame_current
    active = obj.data.color_attributes.active_color
    if active.name in obj.vertex_groups:
        raise _error(context, 'A vertex group has the same name as the color attribute',
                     '有顶点组和颜色属性重名')
    track, marker = _track(context, obj, active, frame)
    sample = members.sample(context, marker)
    stamp = (sample.stamp, frame, track.stamp if track else None,
             tuple((m.persistent_uid, m.type) for m in obj.modifiers))
    return stamp, sample, track, frame


def _palette(source, merge):
    if not merge:
        if len(source.colors) > _LIMIT:
            return (), ()
        return tuple(range(1, len(source.colors) + 1)), source.colors
    indices = {}
    slots = []
    for color in source.colors:
        slot = indices.setdefault(color, len(indices) + 1)
        if slot > _LIMIT:
            return (), ()
        slots.append(slot)
    return tuple(slots), tuple(indices)


def _intact(source, track):
    return source.counts == track.counts and source.totals == dict(enumerate(track.totals, 1))


def _colors(source, track):
    if not _intact(source, track) or Counter(source.slots) != source.totals:
        return (), 'SELECTION'
    palette = [None] * len(track.totals)
    for slot, color in zip(source.slots, source.colors):
        if palette[slot - 1] is not None and palette[slot - 1] != color:
            return (), 'SPLIT'
        palette[slot - 1] = color
    return tuple(palette), ''


def _rollback_failure(context):
    error = _error(context, 'Incomplete color track cleanup. Undo this operation.',
                   '未能完整清理本次颜色轨道，请撤销此次操作。')
    error.rollback_incomplete = True
    return error


def _attach(context, source, slots, palette, frame):
    obj = context.edit_object
    marker = '.amvc_' + uuid4().hex
    args = (source.name, source.domain, source.data_type, marker, source.counts, len(palette))
    totals = Counter(slots)
    tree = modifier = None
    marked = False
    try:
        tree = nodes.create(*args)
        tree[_TRACK] = json.dumps((*args[:-1], [totals[i] for i in range(1, len(palette) + 1)]),
                                  ensure_ascii=False, separators=(',', ':'))
        inputs = nodes.sockets(tree, *args)
        members.add(context, source, marker, slots)
        marked = True
        modifier = obj.modifiers.new(text(context, 'Color Keys · ', '颜色关键帧 · ') + source.name, 'NODES')
        modifier.show_in_editmode = False
        modifier.node_group = tree
        if obj.modifiers[0] != modifier:
            obj.modifiers.move(list(obj.modifiers).index(modifier), 0)
        if obj.modifiers[0] != modifier or modifier.node_group != tree or tree.users != 1:
            raise _error(context, 'Cannot place the color animation before the existing modifiers',
                         '无法将颜色动画放在现有修改器之前')
        curves.put(tree, inputs, frame, palette)
        tree.animation_data.action[_TRACK] = marker
        obj.update_tag(refresh={'DATA'})
    except Exception as exc:
        try:
            if modifier is not None:
                obj.modifiers.remove(modifier)
            if tree is not None:
                action = tree.animation_data and tree.animation_data.action
                if tree.users:
                    raise RuntimeError
                bpy.data.node_groups.remove(tree, do_unlink=False)
                if action and not action.users:
                    bpy.data.actions.remove(action, do_unlink=False)
            if marked:
                members.remove(context, source, marker)
        except Exception:
            raise _rollback_failure(context) from exc
        raise


def _detach(context, source, track):
    obj = context.edit_object
    # Keep orphan data in Blender's normal undo / save lifecycle. Never globally unlink an ID.
    obj.modifiers.remove(track.modifier)
    try:
        members.remove(context, source, source.marker)
    except Exception as exc:
        raise _rollback_failure(context) from exc


class ANIM_OT_axismeld_vertex_keys(bpy.types.Operator):
    bl_idname = 'anim.axismeld_vertex_keys'
    bl_label = 'Vertex Color Keys'
    bl_options = {'INTERNAL', 'UNDO'}

    operation: EnumProperty(items=(('SET', 'Key', ''), ('REMOVE', 'Remove Key', ''),
                                   ('SELECT', 'Select Members', ''), ('DETACH', 'Remove Track', '')), options={'SKIP_SAVE'})
    merge: BoolProperty(options={'SKIP_SAVE'})
    confirmed: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._stamp, source, track, self._frame = _read(context)
            self._attribute = source.name
            self._count = len(source.indices)
            self._elements = source.counts[0 if source.domain == 'POINT' else 3]
            self._corner = source.domain == 'CORNER'
            self._existing = bool(track)
            if track:
                self._size = len(track.inputs)
                self._frames = track.frames
                self._issue = _colors(source, track)[1]
                self._replacement = self._frame in self._frames
                self._intact = _intact(source, track)
                self._has_members = any(source.slots)
                self._capacity = curves.capacity(self._size)
            else:
                self._unique = len(_palette(source, True)[1])
                if not self._unique:
                    raise _error(context, 'More than 128 colors. Select a smaller region or use fewer colors.',
                                 '颜色超过 128 种，请缩小选区或减少颜色种类。')
                self.merge = self._count > _LIMIT
                self._replacement = False
            self.operation = self._last = ('SELECT' if track and self._issue == 'SELECTION' and
                                           self._intact else 'SET')
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=398, title=text(context, 'Vertex Color Keys', '顶点色关键帧'),
            confirm_text=text(context, 'Apply', '应用'))

    def check(self, _context):
        if self.operation != self._last:
            self._last = self.operation
            self.confirmed = False
        return True

    def draw(self, context):
        col = self.layout
        col.use_property_decorate = False
        col.label(text=self._attribute, icon='GROUP_VCOL', translate=False)
        item = text(context, 'face corners', '个面角') if self._corner else text(context, 'vertices', '个顶点')
        col.label(text=text(context, f'Frame {self._frame}  ·  {self._count} {item}',
                            f'第 {self._frame} 帧  ·  {self._count} {item}'), translate=False)
        if not self._existing:
            row = col.row()
            row.enabled = self._count <= _LIMIT
            row.prop(self, 'merge', text=text(context, 'Keep matching colors together', '同色成员共用一组动画'),
                     translate=False)
            size = self._unique if self.merge else self._count
            mib = 4 * self._elements / (1024 * 1024)
            col.label(text=text(context, f'{size} RGBA groups · {4 * size} curves · {mib:.3f} MiB marker',
                                f'{size} 组 RGBA · {4 * size} 条曲线 · 约 {mib:.3f} MiB 标记'), translate=False)
            if size <= _LIMIT:
                capacity = curves.capacity(size)
                col.label(text=text(context, f'Up to {capacity} keyed frames on this track',
                                    f'此轨道最多可记录 {capacity} 帧'), translate=False)
            col.label(text=text(context, 'Add a modifier and an action. Keep the original colors.',
                                '新增修改器和动作，保留原始颜色。'), translate=False)
        else:
            row = col.row(align=True)
            select = row.row(align=True)
            select.enabled = self._intact
            select.prop_enum(self, 'operation', 'SELECT', text=text(context, 'Select Members', '选回成员'),
                             translate=False)
            key = row.row(align=True)
            key.enabled = self._replacement or len(self._frames) < self._capacity
            key.prop_enum(self, 'operation', 'SET',
                          text=text(context, 'Replace Key', '替换当帧') if self._replacement else
                          text(context, 'Set Key', '设置关键帧'), translate=False)
            remove = row.row(align=True)
            remove.enabled = self._replacement and len(self._frames) > 1
            remove.prop_enum(self, 'operation', 'REMOVE', text=text(context, 'Remove Key', '移除当帧'),
                             translate=False)
            detach = row.row(align=True)
            detach.enabled = self._has_members
            detach.prop_enum(self, 'operation', 'DETACH', text=text(context, 'Remove Track', '移除轨道'),
                             translate=False)
            n = len(self._frames)
            col.label(text=text(context, f'{self._size} RGBA groups · {n}/{self._capacity} keyed frames',
                                f'{self._size} 组 RGBA · 已记录 {n}/{self._capacity} 帧'), translate=False)
            if self.operation == 'SELECT':
                col.label(text=text(context, 'Replace the selection with all members. Leave colors and keys intact.',
                                    '替换当前选区，保留原有颜色和关键帧。'), translate=False, icon='INFO')
                return
            if self.operation == 'SET' and not self._replacement and n >= self._capacity:
                col.label(text=text(context, 'Track full. Remove a frame before adding another.',
                                    '轨道已满，新增前请先移除一个已有帧。'), translate=False, icon='ERROR')
            if self.operation == 'DETACH':
                col.prop(self, 'confirmed', text=text(context, 'Remove this whole track and its mesh marker',
                                                     '确认移除整条轨道及其网格标记'), translate=False)
                return
            if self._issue == 'SELECTION':
                col.label(text=text(context, 'Restore the topology and select all original members',
                                    '请恢复原拓扑并选中整条轨道的成员'), translate=False, icon='ERROR')
            elif self._issue == 'SPLIT' and self.operation == 'SET':
                col.label(text=text(context, 'A shared group now contains different colors',
                                    '同组成员的颜色已分化，无法共用关键帧'), translate=False, icon='ERROR')
        col.label(text=text(context, 'Edit base colors here. Preview the animation in Object Mode.',
                            '编辑模式修改原色，物体模式预览动画。'), translate=False, icon='INFO')

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not owner:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(owner):
                ctx = bpy.context
                stamp, source, track, frame = _read(ctx)
                if stamp != self._stamp or self._last != self.operation:
                    raise _error(ctx, 'Selection, colors or keys changed. Reopen the menu.',
                                 '选区、颜色或关键帧已变化，请重新打开菜单。')
                if not track:
                    slots, palette = _palette(source, self.merge)
                    if self.operation != 'SET' or not slots:
                        raise _error(ctx, 'Choose up to 128 color groups', '请选择不超过 128 组颜色')
                    _attach(ctx, source, slots, palette, frame)
                elif self.operation == 'SELECT':
                    if not _intact(source, track):
                        raise _error(ctx, 'Restore the original mesh and track members first',
                                     '请先恢复原始网格与轨道成员')
                    members.reselect(ctx, source)
                elif self.operation == 'DETACH':
                    if not self.confirmed or not any(source.slots):
                        raise _error(ctx, 'Confirm removal of the entire track first', '请先确认移除整条轨道')
                    _detach(ctx, source, track)
                else:
                    colors, issue = _colors(source, track)
                    if issue == 'SELECTION':
                        raise _error(ctx, 'Select all track members on the original topology',
                                     '请在原拓扑上选中整条轨道的成员')
                    if self.operation == 'SET' and colors:
                        curves.put(track.tree, track.inputs, frame, colors)
                    elif self.operation == 'REMOVE' and frame in track.frames and len(track.frames) > 1:
                        curves.remove(track.tree, track.inputs, frame)
                    else:
                        raise _error(ctx, 'Cannot modify this color key', '无法修改此颜色关键帧')
                    ctx.edit_object.update_tag(refresh={'DATA'})
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc))
            return {'FINISHED'} if getattr(exc, 'rollback_incomplete', False) else {'CANCELLED'}
        return {'FINISHED'}


classes = (ANIM_OT_axismeld_vertex_keys,)
