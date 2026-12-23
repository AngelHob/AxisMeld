# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-FileCopyrightText: 2010-2022 Blender Foundation
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local PC2 samples. Format and sampling adapted from Florian Meyer's io_export_pc2 1.1.2.
https://github.com/blender/blender-addons/blob/main/io_export_pc2.py
"""

from array import array
from hashlib import blake2b
from math import isfinite
import os
from pathlib import Path, PureWindowsPath
import stat
from struct import Struct
import sys
import tempfile
from textwrap import wrap

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import context_view, layer_cleanup as layer, menubar_runtime, quick_sets, shelf_config
from .context_history import _text
from .modal_timer import timer_advanced


from .cache_menu import CREATE, PC2_COMMANDS as COMMANDS, REPLACE

_CREATE = {CREATE, CREATE + '.options'}
_HEADER = Struct('<12siiffi')
_MAGIC = b'POINTCACHE2\0'
_LIMIT = 2 ** 31 - 1
_DEFORM = {'ARMATURE', 'CAST', 'CURVE', 'DISPLACE', 'HOOK', 'LATTICE', 'SHRINKWRAP',
           'SIMPLE_DEFORM', 'SMOOTH', 'SMOOTH_CORRECTIVE', 'SMOOTH_LAPLACIAN', 'WARP', 'WAVE'}
_CACHES = {'CLOTH', 'DYNAMIC_PAINT', 'FLUID', 'MESH_CACHE', 'MESH_SEQUENCE_CACHE',
           'NODES', 'OCEAN', 'PARTICLE_SYSTEM', 'SOFT_BODY'}
_SELECT = 'Select only one visible editable local mesh in Object Mode'
_SAFE = 'Use a mesh with only point-order-preserving deform modifiers'
_EXISTING = 'Use one assigned PC2 Mesh Cache without animation or topology modifiers'
_STALE = 'Source mesh, frame or selection changed. Reopen the command.'
_UNSAFE = 'Frame handlers, camera cuts, simulations or caches prevent safe sampling'
_ACTIVE = None
_HANDOFF = None


def _binding(mod):
    return (mod.filepath, mod.cache_format, mod.time_mode, mod.play_mode, mod.frame_scale,
            mod.frame_start, mod.forward_axis, mod.up_axis, tuple(mod.flip_axis),
            mod.factor, mod.deform_mode, mod.interpolation)


def _subject(context, command):
    if command not in COMMANDS or sys.byteorder != 'little' or array('f').itemsize != 4:
        raise ValueError('PC2 is unavailable')
    reason = layer._reason(context, layer.PATHS)
    if reason:
        raise ValueError(reason)
    obj = context.view_layer.objects.active
    if (not obj or obj != context.active_object or tuple(context.selected_objects) != (obj,) or
            obj.type != 'MESH' or obj.mode != 'OBJECT' or not obj.data or obj.data.is_editmode or
            not obj.data.vertices or obj.hide_select or obj.is_instancer or
            any(i.library or i.override_library or not i.is_editable or i.is_evaluated
                for i in (obj, obj.data)) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            context_view.camera_hidden(context, obj)):
        raise ValueError(_SELECT)
    cache = None
    for mod in obj.modifiers:
        if mod.type in _DEFORM:
            continue
        if command in _CREATE:
            raise ValueError(_SAFE)
        if (cache or mod.type != 'MESH_CACHE' or mod.cache_format != 'PC2' or not mod.filepath or
                mod.is_property_readonly('filepath')):
            raise ValueError(_EXISTING)
        cache = mod
    if command not in _CREATE:
        ad = obj.animation_data
        if (not cache or obj.asset_data or (ad and (ad.action or ad.drivers or ad.nla_tracks or
                                                    ad.use_tweak_mode))):
            raise ValueError(_EXISTING)
    return obj, cache


def available(context, command):
    if _ACTIVE is not None:
        return False, 'PC2 sampling is already running'
    try:
        _subject(context, command)
        return True, ''
    except ValueError as error:
        return False, str(error)
    except (AttributeError, RuntimeError, ReferenceError, TypeError):
        return False, _SELECT


def _range(scene):
    return ((scene.frame_preview_start, scene.frame_preview_end) if scene.use_preview_range else
            (scene.frame_start, scene.frame_end))


def _source(context, command, obj, cache):
    return (command, menubar_runtime.source_token(context), context.workspace.session_uid,
            context.space_data.as_pointer(), context.scene.session_uid, context.view_layer.name,
            layer._id(obj), layer._id(obj.data), len(obj.data.vertices), _range(context.scene),
            tuple((m.as_pointer(), m.persistent_uid, m.name, m.type, m.show_viewport)
                  for m in obj.modifiers), _binding(cache) if cache else (), bpy.data.filepath)


def _time(scene):
    return scene.frame_current, scene.frame_subframe


def target(context, command):
    try:
        return _source(context, command, *_subject(context, command)), _time(context.scene)
    except (AttributeError, RuntimeError, ReferenceError, TypeError, ValueError):
        return None


def _topology(mesh):
    digest = blake2b(digest_size=24)
    for items, field, width in ((mesh.edges, 'vertices', 2), (mesh.loops, 'vertex_index', 1),
                                (mesh.polygons, 'loop_start', 1)):
        data = array('i', [0]) * (width * len(items))
        items.foreach_get(field, data)
        digest.update(len(items).to_bytes(8, 'little'))
        digest.update(data)
    return len(mesh.vertices), digest.digest()


def _handlers():
    h = bpy.app.handlers
    if h.frame_change_pre or any(callback is not quick_sets.pin_new_scene for callback in h.frame_change_post):
        raise ValueError(_UNSAFE)


def _capture(context, command):
    obj, cache = _subject(context, command)
    scene = context.scene
    if (obj not in context_view.selectable(context) or tuple(obj.users_scene) != (scene,) or
            layer._shared(context, {obj})):
        raise ValueError(_SELECT)
    if command in _CREATE:
        _handlers()
        if (scene.rigidbody_world or any(marker.camera for marker in scene.timeline_markers) or
                any(o.particle_systems or any(m.type in _CACHES for m in o.modifiers) or
                    any(c.type == 'TRANSFORM_CACHE' for c in o.constraints) for o in scene.objects)):
            raise ValueError(_UNSAFE)
    else:
        if any(layer._reads_driver(owner, obj) for owner in bpy.data.user_map(subset={obj})[obj]):
            raise ValueError(_EXISTING)
    return _source(context, command, obj, cache), _time(scene), _topology(obj.data)


def _path(raw, creating):
    path = Path(raw)
    if (not path.is_absolute() or path.anchor.startswith(('\\\\', '//')) or
            not path.name or '..' in path.parts):
        raise ValueError
    if creating and path.suffix.lower() != '.pc2':
        path = path.with_name(path.name + '.pc2')
    if path.suffix.lower() != '.pc2' or len(str(path).encode('utf8')) >= 1024:
        raise ValueError
    if os.name == 'nt':
        import ctypes
        reserved = getattr(os.path, 'isreserved', lambda part: PureWindowsPath(part).is_reserved())
        if (ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in {2, 3, 6} or
                any(':' in part or reserved(part) for part in path.parts[1:])):
            raise ValueError
    for parent in reversed(path.parents):
        if not stat.S_ISDIR(shelf_config._plain_stat(parent).st_mode):
            raise ValueError
    if creating and os.path.lexists(path):
        raise FileExistsError
    return path


def _header(path, count):
    info = shelf_config._plain_stat(path)
    if not stat.S_ISREG(info.st_mode) or not _HEADER.size < info.st_size <= _LIMIT:
        raise ValueError
    with path.open('rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError
        magic, version, verts, start, step, frames = _HEADER.unpack(stream.read(_HEADER.size))
    if (magic != _MAGIC or version != 1 or verts != count or frames < 1 or
            not isfinite(start) or not isfinite(step) or step <= 0 or
            info.st_size != _HEADER.size + 12 * verts * frames):
        raise ValueError
    return start, step, frames, info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size


def _replace(op, context, mod, path, header, align):
    old = {name: getattr(mod, name) for name in
           ('filepath', 'time_mode', 'play_mode', 'frame_start', 'frame_scale')}
    values = {'filepath': str(path)}
    if align:
        start, step = header[:2]
        if not 0 < 1 / step <= 100 or abs(start / step) > 1048574:
            raise ValueError
        values.update(time_mode='FRAME', play_mode='SCENE', frame_start=start / step,
                      frame_scale=1 / step)
    if any(mod.is_property_readonly(name) for name in values):
        raise ValueError
    if all(old[name] == value for name, value in values.items()):
        return {'CANCELLED'}
    try:
        for name, value in values.items():
            setattr(mod, name, value)
        if mod.filepath != str(path):
            raise ValueError
        return {'FINISHED'}
    except Exception:
        for name in reversed(values):
            try:
                setattr(mod, name, old[name])
            except Exception:
                pass
        try:
            if all(getattr(mod, name) == value for name, value in old.items()):
                raise ValueError(_STALE)
        except (ReferenceError, RuntimeError):
            pass
        op.report({'WARNING'}, _text(context, 'Incomplete restoration. Undo this operation.',
                                    '恢复不完整，请撤销本次操作。'))
        return {'FINISHED'}


def _size(stamp, start, end):
    return _HEADER.size + 12 * stamp[2][0] * (end - start + 1)


def _dispatch(op, payload, *, undo=False):
    # The receiving operator consumes the value synchronously in invoke. No persistent
    # ownership, and direct EXEC calls cannot bypass the path chooser or confirmation.
    global _HANDOFF
    if _HANDOFF is not None:
        return {'CANCELLED'}
    _HANDOFF = payload
    try:
        result = op('INVOKE_DEFAULT', undo)
        return {'FINISHED'} if 'RUNNING_MODAL' in result else {'CANCELLED'}
    finally:
        _HANDOFF = None


def _receive():
    global _HANDOFF
    data, _HANDOFF = _HANDOFF, None
    return data


def _fail(op, context, error):
    known = {_SELECT, _SAFE, _EXISTING, _STALE, _UNSAFE}
    if isinstance(error, FileExistsError):
        msg = _text(context, 'Choose a new PC2 name. Existing files are protected.',
                    '请改用新的 PC2 文件名。不会覆盖已有文件。')
    elif isinstance(error, ValueError) and str(error) in known:
        msg = bpy.app.translations.pgettext_iface(str(error))
    else:
        msg = _text(context, 'Check the local path, matching PC2 data, frame range and free space.',
                    '请检查本地路径、PC2 数据与点数、帧范围及剩余空间。')
    op.report({'WARNING'}, msg)
    return {'CANCELLED'}


class OBJECT_OT_axismeld_pc2_file(bpy.types.Operator):
    bl_idname = 'object.axismeld_pc2_file'
    bl_label = 'Choose PC2 Path'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    filepath: StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(default='*.pc2', options={'HIDDEN', 'SKIP_SAVE'})
    filter_folder: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    relative_path: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp = _capture(context, self.command)
            self.filepath = ''
            context.window_manager.fileselect_add(self)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            return _fail(self, context, exc)

    def draw(self, context):
        self.layout.label(text=_text(context, 'New PC2 only. Confirm after choosing a path.',
                                     '只能创建新 PC2，选定路径后确认。') if self.command in _CREATE else
                          _text(context, 'Choose a trusted PC2 to read its header before confirmation.',
                                '请选可信 PC2，读取文件头后确认。'), icon='INFO', translate=False)

    def execute(self, context):
        try:
            stamp = getattr(self, '_stamp', None)
            if not stamp or _ACTIVE is not None:
                return {'CANCELLED'}
            self._stamp = None
            source = menubar_runtime._from_token(context, stamp[0][1], True)
            if not source:
                raise ValueError(_STALE)
            with menubar_runtime._override(source):
                if _capture(bpy.context, self.command) != stamp:
                    raise ValueError(_STALE)
                create = self.command in _CREATE
                path = _path(self.filepath, create)
                info = None if create else _header(path, stamp[2][0])
                op = bpy.ops.object.axismeld_pc2_create if create else bpy.ops.object.axismeld_pc2_replace
                return _dispatch(op, (stamp, path, info), undo=not create)
        except Exception as exc:
            return _fail(self, context, exc)


def _unconfirm(self, _context):
    self.confirmed = False


class _Review:
    def invoke(self, context, event):
        payload = _receive()
        if not payload or len(payload) != 3:
            return {'CANCELLED'}
        self._stamp, self._path, self._info = payload
        self._command = self._stamp[0][0]
        if (self._command in _CREATE) != self._create:
            return {'CANCELLED'}
        if self._create:
            self.start, self.end = _range(context.scene)
            title = _text(context, 'Create Local Mesh PC2', '创建网格局部坐标 PC2')
        else:
            self.align_time = False
            title = _text(context, 'Replace PC2 File Binding', '替换 PC2 文件绑定')
        self.confirmed = False
        self.unsaved_ok = False
        self._unsaved = not bpy.data.is_saved or bpy.data.is_dirty
        return context.window_manager.invoke_props_dialog(self, title=title, width=600,
                                                          translate=False)

    def draw(self, context):
        layout = self.layout
        name = self._stamp[0][6][2]
        count = self._stamp[2][0]
        layout.label(text=f'{name} · {count:,} ' + _text(context, 'vertices', '个顶点'),
                     icon='MESH_DATA', translate=False)
        for line in wrap(str(self._path), 54, replace_whitespace=False, drop_whitespace=False):
            layout.label(text=line, translate=False)
        if self._create:
            if self._command == CREATE + '.options':
                row = layout.row(align=True)
                row.prop(self, 'start', text=_text(context, 'Start', '起始帧'), translate=False)
                row.prop(self, 'end', text=_text(context, 'End', '结束帧'), translate=False)
            size = _size(self._stamp, self.start, self.end)
            if self.start > self.end or size > _LIMIT:
                layout.label(text=_text(context, 'Choose a valid range under 2 GiB', '请设置有效范围，文件须小于 2 GiB'),
                             icon='ERROR', translate=False)
                return
            layout.label(text=f'{self.start} – {self.end} · {size / 1048576:.2f} MiB', translate=False)
            layout.label(text=_text(context, 'Steps scene frames. Local coordinates only. Esc cancels between frames.',
                                    '将逐帧求值，只写局部坐标。按 Esc 可在帧间取消。'),
                         icon='INFO', translate=False)
            layout.label(text=_text(context, 'No automatic binding. Undo does not remove the new file.',
                                    '不自动绑定。撤销不会移除新文件。'), translate=False)
            confirm = _text(context, 'Write a new PC2 file', '确认写入新的 PC2 文件')
        else:
            start, step, frames = self._info[:3]
            layout.label(text=_text(context, 'Previous path', '原文件') + ' · ' + self._stamp[0][11][0],
                         translate=False)
            layout.label(text=_text(context, f'{frames} samples · Start {start:g} · Step {step:g}',
                                    f'{frames} 个样本 · 起始帧 {start:g} · 间隔 {step:g}'), translate=False)
            if self._command == REPLACE + '.options':
                layout.prop(self, 'align_time', text=_text(context, 'Use scene frames and file timing',
                                                           '使用场景帧并按文件起始帧和间隔对齐'), translate=False)
            layout.label(text=_text(context, 'Changes viewport and render deformation. Existing files stay intact.',
                                    '影响视口与渲染变形。不会修改磁盘文件。'), icon='ERROR', translate=False)
            confirm = _text(context, 'I trust this file and confirm matching point order and axes',
                            '我信任此文件，并确认顶点顺序与坐标轴匹配')
        if self._unsaved:
            layout.prop(self, 'unsaved_ok', text=_text(context, 'Continue with unsaved changes',
                                                       '当前工程或更改尚未保存，仍要继续'), translate=False)
        layout.prop(self, 'confirmed', text=confirm, translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        if (not stamp or not self.confirmed or _ACTIVE is not None or
                ((self._unsaved or not bpy.data.is_saved or bpy.data.is_dirty) and not self.unsaved_ok)):
            return {'CANCELLED'}
        self._stamp = None
        try:
            source = menubar_runtime._from_token(context, stamp[0][1], True)
            if not source:
                raise ValueError(_STALE)
            with menubar_runtime._override(source):
                if _capture(bpy.context, self._command) != stamp:
                    raise ValueError(_STALE)
                path = _path(self._path, self._create)
                if self._create:
                    if (self.start > self.end or _size(stamp, self.start, self.end) > _LIMIT or
                            (self._command == CREATE and (self.start, self.end) != stamp[0][9])):
                        raise ValueError
                    return _dispatch(bpy.ops.object.axismeld_pc2_sample, (stamp, path, self.start, self.end))
                if _header(path, stamp[2][0]) != self._info:
                    raise ValueError(_STALE)
                _obj, mod = _subject(bpy.context, self._command)
                return _replace(self, bpy.context, mod, path, self._info,
                                self._command == REPLACE + '.options' and self.align_time)
        except Exception as exc:
            return _fail(self, context, exc)


class OBJECT_OT_axismeld_pc2_create(_Review, bpy.types.Operator):
    bl_idname = 'object.axismeld_pc2_create'
    bl_label = 'Create Local Mesh PC2'
    bl_options = {'INTERNAL'}
    _create = True

    start: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'}, update=_unconfirm)
    end: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'}, update=_unconfirm)
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    unsaved_ok: BoolProperty(options={'SKIP_SAVE'})


class OBJECT_OT_axismeld_pc2_replace(_Review, bpy.types.Operator):
    bl_idname = 'object.axismeld_pc2_replace'
    bl_label = 'Replace PC2 File Binding'
    bl_options = {'INTERNAL', 'UNDO'}
    _create = False

    align_time: BoolProperty(options={'SKIP_SAVE'}, update=_unconfirm)
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    unsaved_ok: BoolProperty(options={'SKIP_SAVE'})


class OBJECT_OT_axismeld_pc2_sample(bpy.types.Operator):
    bl_idname = 'object.axismeld_pc2_sample'
    bl_label = 'Write PC2 Samples'
    bl_options = {'INTERNAL', 'BLOCKING'}

    def invoke(self, context, event):
        global _ACTIVE
        payload = _receive()
        if not payload or len(payload) != 4 or _ACTIVE is not None:
            return {'CANCELLED'}
        self._stamp, self._path, self._first, self._end = payload
        self._next = self._first
        self._owned_time = self._stamp[1]
        self._stream = None
        self._tmp = None
        self.timer = None
        self.timer_elapsed = 0.0
        self._progress = False
        _ACTIVE = self
        try:
            self._coords = array('f', [0.0]) * (3 * self._stamp[2][0])
            self._stream = tempfile.NamedTemporaryFile(dir=self._path.parent, prefix='.pc2-',
                                                       suffix='.tmp', delete=False)
            self._tmp = Path(self._stream.name)
            self._file_id = os.fstat(self._stream.fileno())
            count = self._end - self._first + 1
            self._stream.write(_HEADER.pack(_MAGIC, 1, self._stamp[2][0], self._first, 1.0, count))
            wm = context.window_manager
            self.timer = wm.event_timer_add(0.02, window=context.window)
            wm.progress_begin(0, count)
            self._progress = True
            if not wm.modal_handler_add(self):
                raise RuntimeError
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self.cancel(context)
            return _fail(self, context, exc)

    def _restore(self):
        if self._owned_time == self._stamp[1]:
            return
        uid = self._stamp[0][4]
        scene = next((item for item in bpy.data.scenes if item.session_uid == uid), None)
        if not scene or _time(scene) != self._owned_time:
            raise ValueError(_STALE)
        frame, sub = self._stamp[1]
        scene.frame_set(frame, subframe=sub)
        if _time(scene) != (frame, sub):
            raise ValueError(_STALE)
        self._owned_time = self._stamp[1]

    def _step(self, context):
        source, _original_time, topology = self._stamp
        scene = context.scene
        command = source[0]
        _handlers()
        if (_time(scene) != self._owned_time or
                _source(context, command, *_subject(context, command)) != source):
            raise ValueError(_STALE)
        if _time(scene) != (self._next, 0.0):
            self._owned_time = (self._next, 0.0)
            scene.frame_set(self._next)
        graph = context.evaluated_depsgraph_get()
        obj, cache = _subject(context, command)
        if (_time(scene) != self._owned_time or _source(context, command, obj, cache) != source):
            raise ValueError(_STALE)
        mesh = obj.evaluated_get(graph).data
        if _topology(mesh) != topology:
            raise ValueError(_STALE)
        mesh.vertices.foreach_get('co', self._coords)
        if not all(map(isfinite, self._coords)):
            raise ValueError
        self._stream.write(self._coords)
        self._next += 1
        context.window_manager.progress_update(self._next - self._first)
        if self._next <= self._end:
            return False
        self._restore()
        if _capture(context, command) != self._stamp:
            raise ValueError(_STALE)
        self._stream.flush()
        os.fsync(self._stream.fileno())
        self._stream.close()
        path = _path(self._path, True)
        info = shelf_config._plain_stat(self._tmp)
        if not os.path.samestat(info, self._file_id) or info.st_size != _size(self._stamp, self._first, self._end):
            raise ValueError
        if os.name == 'nt':
            os.rename(self._tmp, path)  # Windows rename never replaces the destination.
            self._tmp = None
        else:
            os.link(self._tmp, path)
        return True

    def cancel(self, context):
        global _ACTIVE
        if _ACTIVE is not self:
            return
        try:
            self._restore()
        except Exception:
            self.report({'WARNING'}, _text(context, 'Original frame could not be restored',
                                          '未能恢复原始帧，请检查场景时间'))
        try:
            if self._stream:
                self._stream.close()
            if self._tmp and os.path.samestat(shelf_config._plain_stat(self._tmp), self._file_id):
                self._tmp.unlink()
        except Exception:
            self.report({'WARNING'}, _text(context, 'Could not remove the temporary PC2 file',
                                          '未能清理 PC2 临时文件'))
        finally:
            _ACTIVE = None
            if self.timer:
                context.window_manager.event_timer_remove(self.timer)
            if self._progress:
                context.window_manager.progress_end()

    def modal(self, context, event):
        if event.type == 'WINDOW_DEACTIVATE' or (event.type == 'ESC' and event.value == 'PRESS'):
            self.cancel(context)
            return {'CANCELLED'}
        if event.type != 'TIMER':
            return {'RUNNING_MODAL'}
        try:
            if not timer_advanced(self):
                return {'PASS_THROUGH'}
            source = menubar_runtime._from_token(context, self._stamp[0][1], True)
            if not source:
                raise ValueError(_STALE)
            with menubar_runtime._override(source):
                done = self._step(bpy.context)
            if not done:
                return {'PASS_THROUGH'}
        except Exception as exc:
            self.cancel(context)
            return _fail(self, context, exc)
        self.cancel(context)
        self.report({'INFO'}, _text(context, 'PC2 created', '已创建 PC2') + ' · ' + str(self._path))
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_pc2_file('INVOKE_DEFAULT', False, command=command)


classes = (OBJECT_OT_axismeld_pc2_file, OBJECT_OT_axismeld_pc2_create, OBJECT_OT_axismeld_pc2_replace,
           OBJECT_OT_axismeld_pc2_sample)
