# SPDX-License-Identifier: GPL-2.0-or-later
"""PC2 sampling on managed deform copies. Playback never replaces a live rig."""

from array import array
from hashlib import blake2b
from math import isfinite
import os
import sys
from textwrap import wrap
from uuid import uuid4

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import (context_view, menubar_runtime, mesh_cache_create as pc2, muscle_bind as bind,
               muscle_capsule, muscle_direction as direction, muscle_displace as displace,
               muscle_keepout, muscle_spline, muscle_stretch, wire_rest)
from .context_history import _text


FILE = 'deform.muscle_cache_file'
CREATE = 'deform.create_muscle_cache'
UNLINK = 'deform.unlink_muscle_cache'
COMMANDS = frozenset({FILE, CREATE, UNLINK})
_TAG = '_axismeld_muscle_pc2_v1'
_PREFIX = 'Muscle PC2 '
_LIVE = 'Select one managed skin, spline, stretch, displacement or tangent slide copy'
_PLAY = 'Select one intact local PC2 playback copy'
_ERRORS = bind._ERRORS


def _player(obj):
    token = obj.get(_TAG)
    if (not isinstance(token, str) or len(token) != 32 or obj.data.get(_TAG) != token or
            len(obj.modifiers) != 1):
        raise ValueError(_PLAY)
    mod = obj.modifiers[0]
    if (mod.type != 'MESH_CACHE' or mod.name != _PREFIX + token or mod.cache_format != 'PC2' or
            mod.is_property_readonly('filepath')):
        raise ValueError(_PLAY)
    return mod


def _family(obj, full):
    if len(obj.modifiers) != 1 or not obj.modifiers[0].show_viewport:
        raise ValueError(_LIVE)
    mod = obj.modifiers[0]
    if bind.is_skin(obj):
        goal = bind.driver(obj)
        if not bind.is_proxy(goal) or not goal or obj == goal:
            raise ValueError(_LIVE)
        return bind._TAG, obj[bind._TAG], goal.session_uid
    spline = bind._spline(obj)
    if spline:
        return muscle_spline._TAG, obj[muscle_spline._TAG], tuple(p.session_uid for p in spline[1])
    if muscle_stretch.is_proxy(obj):
        return muscle_stretch._TAG, obj[muscle_stretch._TAG], tuple(p.session_uid for p in muscle_stretch.controls(obj))
    if displace._role(obj) == 'D.':
        items = displace._slots(displace._inputs(obj, full))
        tag = displace._TAG
    elif direction.is_copy(obj):
        items = tuple(row[0].value for row in direction._inputs(obj, full))
        tag = direction._TAG
    else:
        raise ValueError(_LIVE)
    return tag, obj[tag], mod.node_group.session_uid, tuple(o.session_uid if o else 0 for o in items)


def _source(context, command, full=False):
    if command not in COMMANDS or sys.byteorder != 'little' or array('f').itemsize != 4:
        raise ValueError(_LIVE)
    reason = pc2.layer._reason(context, pc2.layer.PATHS)
    if reason:
        raise ValueError(reason)
    obj = context.active_object
    if (not obj or obj.type != 'MESH' or context.view_layer.objects.active != obj or
            tuple(context.selected_objects) != (obj,) or not wire_rest._static(obj) or
            obj.rigid_body_constraint or obj.asset_data or obj.data.asset_data or
            obj.data.users != 1 or not obj.data.polygons or obj.data.is_editmode or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            obj.hide_select or context_view.camera_hidden(context, obj)):
        raise ValueError(pc2._SELECT)
    player = None
    if _TAG in obj:
        if command == CREATE:
            raise ValueError(_LIVE)
        player = _player(obj)
        if command == UNLINK and not player.filepath:
            raise ValueError(_PLAY)
        if command == FILE and (
                not player.show_viewport or player.vertex_group or player.factor != 1 or
                player.forward_axis != 'POS_Y' or player.up_axis != 'POS_Z' or any(player.flip_axis) or
                player.time_mode != 'FRAME' or player.play_mode != 'SCENE' or
                player.deform_mode != 'OVERWRITE' or player.interpolation != 'LINEAR'):
            raise ValueError(_PLAY)
        identity = (_TAG, obj[_TAG], player.show_render, player.vertex_group)
    else:
        if command == UNLINK:
            raise ValueError(_PLAY)
        identity = _family(obj, full)
    return pc2._source(context, command, obj, player) + (
        context.view_layer.as_pointer(), bind._identity(obj), identity)


def available(context, command):
    if pc2._ACTIVE is not None:
        return False, 'PC2 sampling is already running'
    try:
        _source(context, command)
        return True, ''
    except _ERRORS as error:
        return False, str(error) if isinstance(error, ValueError) else _LIVE


def target(context, command):
    try:
        return _source(context, command), pc2._time(context.scene)
    except _ERRORS:
        return None


def _safe_nodes(obj, mod):
    tree = mod.node_group
    if not tree or tree.animation_data or not wire_rest._local(tree):
        return False
    if muscle_capsule.is_capsule(obj):
        return len(tree.nodes) <= 48 and all(n.bl_idname in muscle_keepout._NODES for n in tree.nodes)
    if displace._role(obj) in {'G.', 'D.'}:
        tag, digest = displace._TAG, displace._HASH
    elif direction.is_copy(obj):
        tag, digest = direction._TAG, direction._HASH
    else:
        return False
    return (len(obj.modifiers) == 1 and len(tree.nodes) <= 72 and tree.get(tag) == obj[tag] and
            tree.get(digest) == displace._structure(tree))


def _safe_scene(scene):
    pc2._handlers()
    if scene.rigidbody_world or any(marker.camera for marker in scene.timeline_markers):
        raise ValueError(pc2._UNSAFE)
    for obj in scene.objects:
        if obj.particle_systems or any(c.type == 'TRANSFORM_CACHE' for c in obj.constraints):
            raise ValueError(pc2._UNSAFE)
        for mod in obj.modifiers:
            if mod.type == 'NODES' and _safe_nodes(obj, mod):
                continue
            if mod.type == 'MESH_CACHE' and not mod.filepath:
                continue
            if mod.type in pc2._CACHES:
                raise ValueError(pc2._UNSAFE)


def _sample(context, topology, coords):
    graph = context.evaluated_depsgraph_get()
    obj = context.active_object
    evaluated = obj.evaluated_get(graph)
    if not evaluated.is_evaluated or evaluated.original != obj or pc2._topology(evaluated.data) != topology:
        raise ValueError(pc2._STALE)
    evaluated.data.vertices.foreach_get('co', coords)
    if not all(map(isfinite, coords)):
        raise ValueError(pc2._STALE)


def _capture(context, command):
    source = _source(context, command, True)
    obj = context.active_object
    if (obj not in context_view.selectable(context) or tuple(obj.users_scene) != (context.scene,) or
            pc2.layer._shared(context, {obj})):
        raise ValueError(pc2._SELECT)
    if _TAG in obj and any(pc2.layer._reads_driver(owner, obj)
                           for owner in bpy.data.user_map(subset={obj})[obj]):
        raise ValueError(_PLAY)
    topology = pc2._topology(obj.data)
    if pc2._HEADER.size + topology[0] * 12 > pc2._LIMIT:
        raise ValueError(pc2._SAFE)
    coords = array('f', [0]) * (3 * topology[0])
    if command == CREATE:
        _safe_scene(context.scene)
        _sample(context, topology, coords)
    else:
        obj.data.vertices.foreach_get('co', coords)
    return source, pc2._time(context.scene), topology, blake2b(coords, digest_size=24).digest()


def _header(path, points):
    info = pc2._header(path, points)
    start, step, frames = info[:3]
    end = start + step * (frames - 1)
    if (not -1048574 <= start <= end <= 1048574 or not 0 < 1 / step <= 100 or
            abs(start / step) > 1048574):
        raise ValueError
    return info


def _check_data(path, points, info):
    # PC2 does not encode topology. Reject non-finite samples before handing the file to Blender.
    import numpy as np
    if _header(path, points) != info:
        raise ValueError(pc2._STALE)
    with path.open('rb') as file:
        st = os.fstat(file.fileno())
        if (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size) != info[3:]:
            raise ValueError(pc2._STALE)
        file.seek(pc2._HEADER.size)
        remaining = info[-1] - pc2._HEADER.size
        while remaining:
            n = min(remaining, 2 ** 21)
            data = file.read(n)
            if len(data) != n or not np.isfinite(np.frombuffer(data, dtype='<f4')).all():
                raise ValueError
            remaining -= n
    if _header(path, points) != info:
        raise ValueError(pc2._STALE)


def _play(op, ctx, path, info):
    src = ctx.active_object
    if _TAG in src:
        return pc2._replace(op, ctx, _player(src), path, info, True)
    tag = _family(src, True)[0]
    token = uuid4().hex
    mesh = src.data.copy()
    obj = None
    try:
        mesh.use_fake_user = False
        if tag in mesh:
            del mesh[tag]
        mesh[_TAG] = token
        mesh.name = src.name + ' PC2'
        obj = bpy.data.objects.new(mesh.name, mesh)
        obj[_TAG] = token
        obj.matrix_world = src.matrix_world.copy()
        obj.hide_render = True
        mod = obj.modifiers.new(_PREFIX + token, 'MESH_CACHE')
        mod.cache_format = 'PC2'
        mod.frame_start = info[0] / info[1]
        mod.frame_scale = 1 / info[1]
        mod.filepath = str(path)
        if mod.filepath != str(path) or _player(obj) != mod:
            raise ValueError
        ctx.scene.collection.objects.link(obj)
        ctx.view_layer.update()
        if obj not in context_view.selectable(ctx):
            raise ValueError(pc2._SELECT)
    except Exception:
        try:
            if obj is not None:
                bpy.data.objects.remove(obj, do_unlink=True)
            if mesh.users:
                raise RuntimeError
            bpy.data.meshes.remove(mesh)
        except _ERRORS:
            op.report({'WARNING'}, _text(ctx, 'Cleanup incomplete. Undo this operation.',
                                        '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        raise
    return {'FINISHED'}



def _fail(op, ctx, error):
    if isinstance(error, ValueError) and str(error) in {_LIVE, _PLAY}:
        op.report({'WARNING'}, bpy.app.translations.pgettext_iface(str(error)))
        return {'CANCELLED'}
    return pc2._fail(op, ctx, error)


class OBJECT_OT_axismeld_muscle_cache(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_cache'
    bl_label = 'Muscle Copy PC2'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    filepath: StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(default='*.pc2', options={'HIDDEN', 'SKIP_SAVE'})
    filter_folder: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    relative_path: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        if pc2._ACTIVE is not None:
            return {'CANCELLED'}
        try:
            stamp = _capture(context, self.command)
            if self.command == UNLINK:
                return pc2._dispatch(bpy.ops.object.axismeld_muscle_playback_review, (stamp, None, None), undo=True)
            self._stamp = stamp
            self.filepath = ''
            context.window_manager.fileselect_add(self)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            return _fail(self, context, exc)

    def draw(self, context):
        self.layout.label(text=_text(context, 'New PC2 only. Confirm after choosing a path.',
                                     '只另存为新 PC2，选择路径后再确认。') if self.command == CREATE else
                          _text(context, 'Choose a trusted PC2 for the same vertex order.',
                                '请选择可信且顶点顺序一致的 PC2。'), icon='INFO', translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or stamp[0][0] != self.command or pc2._ACTIVE is not None:
            return {'CANCELLED'}
        try:
            source = menubar_runtime._from_token(context, stamp[0][1], True)
            if not source:
                raise ValueError(pc2._STALE)
            with menubar_runtime._override(source):
                if _capture(bpy.context, self.command) != stamp:
                    raise ValueError(pc2._STALE)
                creating = self.command == CREATE
                path = pc2._path(self.filepath, creating)
                if creating:
                    return pc2._dispatch(bpy.ops.object.axismeld_muscle_write_review, (stamp, path))
                return pc2._dispatch(bpy.ops.object.axismeld_muscle_playback_review,
                                     (stamp, path, _header(path, stamp[2][0])), undo=True)
        except Exception as exc:
            return _fail(self, context, exc)


class OBJECT_OT_axismeld_muscle_playback_review(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_playback_review'
    bl_label = 'Review PC2 Playback Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    confirmed: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        payload = pc2._receive()
        if not payload or len(payload) != 3 or payload[0][0][0] not in {FILE, UNLINK}:
            return {'CANCELLED'}
        self._stamp, self._path, self._info = payload
        self._unlink = self._stamp[0][0] == UNLINK
        self._redirect = bool(self._stamp[0][11])
        self.confirmed = False
        if self._unlink:
            title = _text(context, 'Unlink PC2 from Playback Copy', '解除回放副本的 PC2 引用')
        elif self._redirect:
            title = _text(context, 'Redirect PC2 Playback Copy', '重定向 PC2 回放副本')
        else:
            title = _text(context, 'Create Separate PC2 Playback Copy', '创建独立 PC2 回放副本')
        return context.window_manager.invoke_props_dialog(self, width=600, title=title, translate=False)

    def draw(self, context):
        layout = self.layout
        name = self._stamp[0][6][2]
        layout.label(text=f'{name} · {self._stamp[2][0]:,} ' + _text(context, 'vertices', '个顶点'),
                     icon='MESH_DATA', translate=False)
        if self._redirect and self._stamp[0][11][0]:
            layout.label(text=_text(context, 'Current file', '当前文件'), translate=False)
            for line in wrap(self._stamp[0][11][0], 54, replace_whitespace=False, drop_whitespace=False):
                layout.label(text=line, translate=False)
        if self._unlink:
            layout.label(text=_text(context, 'Restore the base mesh. Keep the file and modifier.',
                                    '回到基础网格形状，保留文件和修改器。'), icon='INFO', translate=False)
            label = _text(context, 'Clear this file reference only', '仅解除此文件引用')
        else:
            start, step, count = self._info[:3]
            end = start + step * (count - 1)
            layout.label(text=_text(context, 'Read PC2', '读取 PC2'), translate=False)
            for line in wrap(str(self._path), 54, replace_whitespace=False, drop_whitespace=False):
                layout.label(text=line, translate=False)
            layout.label(text=_text(context, f'{count} samples · Frames {start:g}–{end:g} · Step {step:g}',
                                    f'{count} 个样本 · 帧 {start:g}–{end:g} · 间隔 {step:g}'), translate=False)
            if self._redirect:
                text = _text(context, 'Update this modifier path and timing. Keep both files.',
                             '更新此修改器的文件路径和帧映射，保留磁盘文件。')
            else:
                text = _text(context, 'New non-rendering copy at the same location. Keep the original rig.',
                             '在原位创建不渲染的回放副本，保留原绑定。')
            layout.label(text=text, icon='INFO', translate=False)
            label = _text(context, 'I trust the PC2 and confirm matching point order and local axes',
                          '我信任此 PC2，并确认顶点顺序与局部坐标轴匹配')
        layout.prop(self, 'confirmed', text=label, translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or not self.confirmed or pc2._ACTIVE is not None:
            return {'CANCELLED'}
        try:
            source = menubar_runtime._from_token(context, stamp[0][1], True)
            if not source:
                raise ValueError(pc2._STALE)
            with menubar_runtime._override(source):
                ctx = bpy.context
                if _capture(ctx, stamp[0][0]) != stamp:
                    raise ValueError(pc2._STALE)
                if self._unlink:
                    mod = _player(ctx.active_object)
                    old = mod.filepath
                    try:
                        mod.filepath = ''
                        if mod.filepath:
                            raise ValueError(pc2._STALE)
                    except Exception:
                        try:
                            mod.filepath = old
                            if mod.filepath != old:
                                raise RuntimeError
                        except _ERRORS:
                            self.report({'WARNING'}, _text(ctx, 'Incomplete restoration. Undo this operation.',
                                                           '恢复不完整，请撤销本次操作。'))
                            return {'FINISHED'}
                        raise
                    return {'FINISHED'}
                path = pc2._path(self._path, False)
                _check_data(path, stamp[2][0], self._info)
                return _play(self, ctx, path, self._info)
        except Exception as exc:
            return _fail(self, context, exc)


class OBJECT_OT_axismeld_muscle_write_review(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_write_review'
    bl_label = 'Cache Deformed Copy to PC2'
    bl_options = {'INTERNAL'}
    _create = True
    _command = pc2.CREATE + '.options'

    start: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'}, update=pc2._unconfirm)
    end: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'}, update=pc2._unconfirm)
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    unsaved_ok: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        payload = pc2._receive()
        if not payload or len(payload) != 2 or payload[0][0][0] != CREATE:
            return {'CANCELLED'}
        self._stamp, self._path = payload
        self.start, self.end = pc2._range(context.scene)
        self.confirmed = self.unsaved_ok = False
        self._unsaved = not bpy.data.is_saved or bpy.data.is_dirty
        return context.window_manager.invoke_props_dialog(
            self, width=620, title=_text(context, 'Cache Deformed Copy to PC2', '变形副本另存为 PC2'),
            translate=False)

    def draw(self, context):
        self.layout.label(text=_text(context, 'Evaluated local vertices only. No rig or jiggle cache.',
                                     '仅记录求值后的局部顶点，不包含绑定和抖动缓存。'), translate=False)
        pc2._Review.draw(self, context)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if (not stamp or not self.confirmed or pc2._ACTIVE is not None or
                ((self._unsaved or not bpy.data.is_saved or bpy.data.is_dirty) and not self.unsaved_ok)):
            return {'CANCELLED'}
        try:
            source = menubar_runtime._from_token(context, stamp[0][1], True)
            if not source:
                raise ValueError(pc2._STALE)
            with menubar_runtime._override(source):
                if _capture(bpy.context, CREATE) != stamp:
                    raise ValueError(pc2._STALE)
                if self.start > self.end or pc2._size(stamp, self.start, self.end) > pc2._LIMIT:
                    raise ValueError
                path = pc2._path(self._path, True)
                return pc2._dispatch(bpy.ops.object.axismeld_muscle_sample, (stamp, path, self.start, self.end))
        except Exception as exc:
            return _fail(self, context, exc)



class OBJECT_OT_axismeld_muscle_sample(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_sample'
    bl_label = 'Write Deformed Copy PC2'
    bl_options = {'INTERNAL', 'BLOCKING'}

    invoke = pc2.OBJECT_OT_axismeld_pc2_sample.invoke
    modal = pc2.OBJECT_OT_axismeld_pc2_sample.modal
    cancel = pc2.OBJECT_OT_axismeld_pc2_sample.cancel
    _restore = pc2.OBJECT_OT_axismeld_pc2_sample._restore

    def _step(self, context):
        source, _, topology, _ = self._stamp
        scene = context.scene
        pc2._handlers()
        if pc2._time(scene) != self._owned_time or _source(context, CREATE) != source:
            raise ValueError(pc2._STALE)
        if self._owned_time != (self._next, 0.0):
            self._owned_time = (self._next, 0.0)
            scene.frame_set(self._next)
        _sample(context, topology, self._coords)
        if pc2._time(scene) != self._owned_time or _source(context, CREATE) != source:
            raise ValueError(pc2._STALE)
        self._stream.write(self._coords)
        self._next += 1
        context.window_manager.progress_update(self._next - self._first)
        if self._next <= self._end:
            return False
        self._restore()
        if _capture(context, CREATE) != self._stamp:
            raise ValueError(pc2._STALE)
        self._stream.flush()
        os.fsync(self._stream.fileno())
        self._stream.close()
        path = pc2._path(self._path, True)
        info = pc2.shelf_config._plain_stat(self._tmp)
        if (not os.path.samestat(info, self._file_id) or
                info.st_size != pc2._size(self._stamp, self._first, self._end)):
            raise ValueError
        if os.name == 'nt':
            os.rename(self._tmp, path)
            self._tmp = None
        else:
            os.link(self._tmp, path)
        return True


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_cache('INVOKE_DEFAULT', False, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_cache, OBJECT_OT_axismeld_muscle_playback_review,
           OBJECT_OT_axismeld_muscle_write_review, OBJECT_OT_axismeld_muscle_sample)
