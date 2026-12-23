# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Copy sample ranges between compatible, already bound PC2 files. No scene evaluation."""

from contextlib import ExitStack
from math import isclose, isfinite
import os
from pathlib import Path
import sys
import tempfile
from textwrap import wrap

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, StringProperty

from . import context_view, layer_cleanup, menubar_runtime, mesh_cache_create as pc2, shelf_config
from .context_history import _text
from .modal_timer import timer_advanced


from .cache_menu import APPEND, MERGE, TRIM, FRAME_REPLACE as REPLACE, EDIT_COMMANDS as COMMANDS

_ONE = 'Select one local mesh with a PC2 Mesh Cache in Scene / Frame mode'
_TWO = 'Select two compatible PC2 meshes. The active mesh supplies the base cache.'
_AXES = 'Use matching point order, axes and flip settings for both PC2 meshes'
_JOB = None


def _snapshot(context, command, *, full=False):
    if command not in COMMANDS or sys.byteorder != 'little' or pc2.array('f').itemsize != 4:
        raise ValueError('Unsupported PC2 operation')
    if pc2._ACTIVE is not None and (not full or pc2._ACTIVE is not _JOB):
        raise ValueError('PC2 file operation in progress')
    reason = layer_cleanup._reason(context, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    single = command.removesuffix('.options') == TRIM
    reason = _ONE if single else _TWO
    active = context.view_layer.objects.active
    selected = tuple(context.selected_objects)
    if not active or active != context.active_object or active not in selected or len(selected) != (1 if single else 2):
        raise ValueError(reason)
    rows = []
    for obj in (active, *(o for o in selected if o != active)):
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.is_instancer or obj.hide_select or
                not obj.data or obj.data.is_editmode or not obj.data.vertices or
                any(d.library or d.override_library or d.is_evaluated for d in (obj, obj.data)) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                context_view.camera_hidden(context, obj)):
            raise ValueError(reason)
        mods = [m for m in obj.modifiers if m.type not in pc2._DEFORM]
        if len(mods) != 1 or mods[0].type != 'MESH_CACHE':
            raise ValueError(reason)
        mod = mods[0]
        if (mod.cache_format != 'PC2' or not mod.filepath or mod.time_mode != 'FRAME' or
                mod.play_mode != 'SCENE' or not mod.show_viewport or mod.frame_scale <= 0 or
                (mod.filepath.startswith('//') and not bpy.data.is_saved)):
            raise ValueError(reason)
        rows.append((pc2._source(context, command, obj, mod), bpy.path.abspath(mod.filepath),
                     pc2._topology(obj.data) if full else (len(obj.data.vertices),)))
    if not single and (rows[0][2] != rows[1][2] or rows[0][0][11][6:9] != rows[1][0][11][6:9]):
        raise ValueError(_AXES)
    return command, pc2._time(context.scene), tuple(rows)


def available(context, command):
    try:
        _snapshot(context, command)
        return True, ''
    except ValueError as error:
        return False, str(error)
    except (AttributeError, ReferenceError, RuntimeError, TypeError):
        return False, 'PC2 source unavailable'


def target(context, command):
    try:
        return _snapshot(context, command)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return None


def _files(stamp):
    files = []
    for source, raw, topology in stamp[2]:
        path = pc2._path(raw, False)
        header = pc2._header(path, topology[0])
        scale, offset = source[11][4:6]
        start, step, count = header[:3]
        if (abs(start * scale - offset) > 1e-4 or
                abs((start + step * (count - 1)) * scale - offset - (count - 1)) > 1e-4 or
                not isclose(step * scale, 1.0, rel_tol=1e-6)):
            raise ValueError
        if files and (files[0][1][1] != step or header[3:5] == files[0][1][3:5]):
            raise ValueError
        files.append((path, header))
    return tuple(files)


def _index(header, frame):
    sample = (frame - header[0]) / header[1]
    return round(sample) if abs(sample - round(sample)) <= 1e-5 else -1


def _merge(stamp, files, weight):
    a, b = (info for _, info in files)
    start, step = min(a[0], b[0]), a[1]
    if not 0.0 <= weight <= 1.0 or step != b[1]:
        raise ValueError
    origins = []
    for info in (a, b):
        offset = (info[0] - start) / step
        if abs(offset - round(offset)) > 1e-5:
            raise ValueError
        origins.append(round(offset))
    x, y = origins
    stop_a, stop_b = x + a[2], y + b[2]
    count = max(stop_a, stop_b)
    stride = stamp[2][0][2][0] * 12
    size = pc2._HEADER.size + count * stride
    if size > pc2._LIMIT:
        raise ValueError
    bounds = sorted({x, y, stop_a, stop_b})
    chunks = []
    overlap = 0
    for left, right in zip(bounds, bounds[1:]):
        use_a = x <= left < stop_a
        use_b = y <= left < stop_b
        if not (use_a or use_b):
            raise ValueError
        length = (right - left) * stride
        if use_a:
            chunk = (0, pc2._HEADER.size + (left - x) * stride, length)
            if use_b:
                overlap += right - left
                chunk += (pc2._HEADER.size + (left - y) * stride, weight)
        else:
            chunk = (1, pc2._HEADER.size + (left - y) * stride, length)
        chunks.append(chunk)
    return tuple(chunks), count, size, start, start + (count - 1) * step, overlap


def _plan(stamp, files, first, last, weight=0.5):
    command, time, rows = stamp
    kind = command.removesuffix('.options')
    base = files[0][1]
    total = base[2]
    if kind == MERGE:
        return _merge(stamp, files, weight if command.endswith('.options') else 0.5)
    src = files[1][1] if kind == APPEND else base
    if kind == APPEND:
        default = (1, src[2])
    else:
        index = _index(base, sum(time))
        default = (index + 1, index + 1)
    if not command.endswith('.options'):
        first, last = default
    if not 1 <= first <= last <= src[2]:
        raise ValueError
    length = last - first + 1
    start = src[0] + src[1] * (first - 1)
    end = src[0] + src[1] * (last - 1)
    if kind == APPEND:
        spans = [(0, 0, total), (1, first - 1, length)]
    else:
        spans = [(0, 0, first - 1)]
        if kind == REPLACE:
            second = files[1][1]
            other = _index(second, start)
            if other < 0 or other + length > second[2]:
                raise ValueError
            spans.append((1, other, length))
        spans.append((0, last, total - last))
    count = sum(n for _, _, n in spans)
    stride = rows[0][2][0] * 12
    size = pc2._HEADER.size + count * stride
    if count < 1 or size > pc2._LIMIT:
        raise ValueError
    chunks = tuple((i, pc2._HEADER.size + a * stride, n * stride) for i, a, n in spans if n)
    return chunks, count, size, start, end


def _guard(context, stamp):
    if _snapshot(context, stamp[0], full=True) != stamp:
        raise ValueError(pc2._STALE)


class OBJECT_OT_axismeld_cache_edit_path(bpy.types.Operator):
    bl_idname = 'object.axismeld_cache_edit_path'
    bl_label = 'Save Edited PC2 Copy'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    filepath: StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(default='*.pc2', options={'HIDDEN', 'SKIP_SAVE'})
    filter_folder: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    relative_path: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            if not available(context, self.command)[0]:
                return {'CANCELLED'}
            self._stamp = _snapshot(context, self.command, full=True)
            self.filepath = ''
            context.window_manager.fileselect_add(self)
            return {'RUNNING_MODAL'}
        except Exception as exc:
            return pc2._fail(self, context, exc)

    def draw(self, context):
        self.layout.label(text=_text(context, 'Choose a new file to review the bound PC2 sources.',
                                     '选择新文件后读取已绑定的 PC2 文件头并预览。'), translate=False)
        for source, path, _ in self._stamp[2]:
            self.layout.label(text=source[6][2], translate=False)
            for line in wrap(path, 34):
                self.layout.label(text=line, translate=False)

    def execute(self, context):
        try:
            stamp = getattr(self, '_stamp', None)
            if not stamp or _JOB is not None:
                return {'CANCELLED'}
            self._stamp = None
            source = menubar_runtime._from_token(context, stamp[2][0][0][1], True)
            if not source:
                raise ValueError(pc2._STALE)
            with menubar_runtime._override(source):
                _guard(bpy.context, stamp)
                path = pc2._path(self.filepath, True)
                return pc2._dispatch(bpy.ops.object.axismeld_cache_edit_review, (stamp, path, _files(stamp)))
        except Exception as exc:
            return pc2._fail(self, context, exc)


def _reset(self, context):
    self.confirmed = False


class OBJECT_OT_axismeld_cache_edit_review(bpy.types.Operator):
    bl_idname = 'object.axismeld_cache_edit_review'
    bl_label = 'Review PC2 Copy'
    bl_options = {'INTERNAL'}

    first: IntProperty(min=1, default=1, options={'SKIP_SAVE'}, update=_reset)
    last: IntProperty(min=1, default=1, options={'SKIP_SAVE'}, update=_reset)
    weight: FloatProperty(min=0.0, max=1.0, default=0.5, subtype='FACTOR',
                          options={'SKIP_SAVE'}, update=_reset)
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    unsaved_ok: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        payload = pc2._receive()
        if not payload or payload[0][0] not in COMMANDS:
            return {'CANCELLED'}
        self._stamp, self._dest, self._files = payload
        self._kind = self._stamp[0].removesuffix('.options')
        if self._kind == MERGE:
            self.weight = 0.5
            title = _text(context, 'Merge A and B by sample time · New PC2', '按采样时间合并 A 与 B · 新 PC2')
        elif self._kind == APPEND:
            self.first, self.last = 1, self._files[1][1][2]
            title = _text(context, 'Append B after A · New PC2', '将 B 紧接到 A 末尾 · 新 PC2')
        else:
            self.first = self.last = max(1, _index(self._files[0][1], sum(self._stamp[1])) + 1)
            title = (_text(context, 'Trim A and close the gap · New PC2', '修剪 A，后续样本前移 · 新 PC2')
                     if self._kind == TRIM else
                     _text(context, 'Replace A with B at matching times · New PC2', '用 B 同帧样本替换 A · 新 PC2'))
        self.confirmed = self.unsaved_ok = False
        self._unsaved = not bpy.data.is_saved or bpy.data.is_dirty
        return context.window_manager.invoke_props_dialog(self, title=title, translate=False, width=590)

    def draw(self, context):
        layout = self.layout
        for tag, row, (path, info) in zip('AB', self._stamp[2], self._files):
            start, step, count = info[:3]
            layout.label(text=f'{tag} · {row[0][6][2]} · {count:,} × {step:g} · {start:g} – {start + (count-1)*step:g}',
                         translate=False)
            for line in wrap(str(path), 58):
                layout.label(text=line, translate=False)
        if self._kind != MERGE and self._stamp[0].endswith('.options'):
            source = 'B' if self._kind == APPEND else 'A'
            layout.label(text=source + _text(context, ' · Sample numbers (from 1)', ' · 样本序号（从 1 开始）'),
                         translate=False)
            row = layout.row(align=True)
            row.prop(self, 'first', text=_text(context, 'First', '起始'), translate=False)
            row.prop(self, 'last', text=_text(context, 'Last', '结束'), translate=False)
        try:
            plan = _plan(self._stamp, self._files, self.first, self.last, self.weight)
            _, count, size, start, end = plan[:5]
        except ValueError:
            if self._kind == MERGE:
                layout.label(text=_text(context, 'Align samples without gaps. Output must be under 2 GiB.',
                                        '样本须对齐且无空档，结果须小于 2 GiB。'), icon='ERROR', translate=False)
                return
            layout.label(text=_text(context, 'Choose matching samples and leave a nonempty result under 2 GiB.',
                                    '请选择匹配的样本，结果不能为空且须小于 2 GiB。'),
                         icon='ERROR', translate=False)
            return
        base = self._files[0][1]
        if self._kind == MERGE:
            overlap = plan[5]
            layout.label(text=f'{start:g} – {end:g} · {count:,} · {size/1048576:.2f} MiB',
                         icon='FILE_TICK', translate=False)
            if overlap:
                if self._stamp[0].endswith('.options'):
                    layout.prop(self, 'weight', text=_text(context, 'B Weight in Overlap', '重叠区 B 权重'),
                                slider=True, translate=False)
                weight = self.weight if self._stamp[0].endswith('.options') else 0.5
                layout.label(text=_text(context, 'Shared samples', '重叠样本') +
                             f' · {overlap:,} · A {1-weight:.1%} + B {weight:.1%}', translate=False)
            else:
                layout.label(text=_text(context, 'Adjacent ranges. No blending needed.',
                                        '两段首尾相接，无需混合。'), translate=False)
        else:
            layout.label(text=f'{start:g} – {end:g}  →  {count:,} · {base[0]:g} – {base[0]+(count-1)*base[1]:g} · {size/1048576:.2f} MiB',
                         icon='FILE_TICK', translate=False)
        for line in wrap(str(self._dest), 58):
            layout.label(text=line, translate=False)
        layout.label(text=_text(context, 'No rebinding. Undo will not remove the copy.',
                                '不更改绑定。撤销不会移除新文件。'), translate=False)
        if self._unsaved:
            layout.prop(self, 'unsaved_ok', text=_text(context, 'Continue with unsaved changes',
                                                       '场景未保存，仍继续'), translate=False)
        layout.prop(self, 'confirmed', text=_text(context, 'Point order and local space match. Write new PC2.',
                                                  '确认点序与局部空间相符，另存新 PC2。'), translate=False)

    def execute(self, context):
        try:
            if (not getattr(self, '_stamp', None) or not self.confirmed or _JOB is not None or
                    ((self._unsaved or not bpy.data.is_saved or bpy.data.is_dirty) and not self.unsaved_ok)):
                return {'CANCELLED'}
            stamp, self._stamp = self._stamp, None
            plan = _plan(stamp, self._files, self.first, self.last, self.weight)
            source = menubar_runtime._from_token(context, stamp[2][0][0][1], True)
            if not source:
                raise ValueError(pc2._STALE)
            with menubar_runtime._override(source):
                return pc2._dispatch(bpy.ops.object.axismeld_cache_edit_copy, (stamp, self._dest, self._files, plan))
        except Exception as exc:
            return pc2._fail(self, context, exc)


class OBJECT_OT_axismeld_cache_edit_copy(bpy.types.Operator):
    bl_idname = 'object.axismeld_cache_edit_copy'
    bl_label = 'Write PC2 Copy'
    bl_options = {'INTERNAL', 'BLOCKING'}

    def invoke(self, context, event):
        global _JOB
        payload = pc2._receive()
        if not payload or len(payload) != 4 or pc2._ACTIVE is not None:
            return {'CANCELLED'}
        self._stamp, self._dest, self._files, plan = payload
        self._chunks, count, self._size = plan[:3]
        self._stack = ExitStack()
        _JOB = pc2._ACTIVE = self
        try:
            _guard(context, self._stamp)
            if _files(self._stamp) != self._files:
                raise ValueError
            self._inputs = []
            for path, info in self._files:
                handle = self._stack.enter_context(path.open('rb'))
                self._inputs.append(handle)
                self._same(handle, info)
            path = pc2._path(self._dest, True)
            out = tempfile.NamedTemporaryFile(dir=path.parent, prefix='.pc2-', suffix='.tmp', delete=False)
            self._out = self._stack.enter_context(out)
            self._identity = os.fstat(out.fileno())
            self._temp = Path(out.name)
            start, step = self._files[0][1][:2]
            if self._stamp[0].removesuffix('.options') == MERGE:
                start = plan[3]
            out.write(pc2._HEADER.pack(pc2._MAGIC, 1, self._stamp[2][0][2][0], start, step, count))
            self._cursor = self._remaining = 0
            wm = context.window_manager
            self.timer = wm.event_timer_add(0.02, window=context.window)
            self.timer_elapsed = 0.0
            self._stack.callback(wm.event_timer_remove, self.timer)
            wm.progress_begin(0, 100)
            self._stack.callback(wm.progress_end)
            if not wm.modal_handler_add(self):
                raise RuntimeError
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self.cancel(context)
            return pc2._fail(self, context, exc)

    @staticmethod
    def _same(stream, info):
        s = os.fstat(stream.fileno())
        if (s.st_dev, s.st_ino, s.st_mtime_ns, s.st_size) != info[3:]:
            raise ValueError

    def _copy(self, context):
        if not self._remaining:
            chunk = self._chunks[self._cursor]
            i, offset, self._remaining = chunk[:3]
            self._cursor += 1
            self._reader = self._inputs[i]
            self._reader.seek(offset)
            self._weight = None
            if len(chunk) == 5:
                self._inputs[1].seek(chunk[3])
                self._weight = chunk[4]
        size = min(self._remaining, 2 ** 21)
        block = self._reader.read(size)
        if len(block) != size or not all(map(isfinite, memoryview(block).cast('f'))):
            raise ValueError
        if self._weight is not None:
            import numpy as np
            other = self._inputs[1].read(size)
            if len(other) != size:
                raise ValueError
            b = np.frombuffer(other, dtype='<f4')
            if not np.isfinite(b).all():
                raise ValueError
            if self._weight == 1.0:
                block = other
            elif self._weight:
                a = np.frombuffer(block, dtype='<f4')
                blend = a.astype('d') * (1.0 - self._weight) + b.astype('d') * self._weight
                result = blend.astype('<f4')
                if not np.isfinite(result).all():
                    raise ValueError
                block = result.tobytes()
        if self._out.write(block) != size:
            raise OSError
        self._remaining -= size
        context.window_manager.progress_update(100 * self._out.tell() / self._size)
        if self._remaining or self._cursor < len(self._chunks):
            return False
        self._out.flush()
        os.fsync(self._out.fileno())
        self._out.close()
        _guard(context, self._stamp)
        for handle, (_, info) in zip(self._inputs, self._files):
            self._same(handle, info)
        if _files(self._stamp) != self._files:
            raise ValueError
        dest = pc2._path(self._dest, True)
        stat = shelf_config._plain_stat(self._temp)
        if not os.path.samestat(stat, self._identity) or stat.st_size != self._size:
            raise ValueError
        if os.name == 'nt':
            os.rename(self._temp, dest)
            self._temp = None
        else:
            os.link(self._temp, dest)
        return True

    def cancel(self, context):
        global _JOB
        if _JOB is not self:
            return
        _JOB = None
        if pc2._ACTIVE is self:
            pc2._ACTIVE = None
        try:
            try:
                self._stack.close()
            finally:
                if getattr(self, '_temp', None) and os.path.samestat(
                        shelf_config._plain_stat(self._temp), self._identity):
                    self._temp.unlink()
        except Exception:
            self.report({'WARNING'}, _text(context, 'PC2 temporary cleanup incomplete',
                                          'PC2 临时文件清理不完整'))

    def modal(self, context, event):
        if event.type == 'WINDOW_DEACTIVATE' or (event.type == 'ESC' and event.value == 'PRESS'):
            self.cancel(context)
            return {'CANCELLED'}
        if event.type != 'TIMER':
            return {'RUNNING_MODAL'}
        try:
            if not timer_advanced(self):
                return {'PASS_THROUGH'}
            source = menubar_runtime._from_token(context, self._stamp[2][0][0][1], True)
            if not source:
                raise ValueError(pc2._STALE)
            with menubar_runtime._override(source):
                if not self._copy(bpy.context):
                    return {'PASS_THROUGH'}
        except Exception as exc:
            self.cancel(context)
            return pc2._fail(self, context, exc)
        self.cancel(context)
        self.report({'INFO'}, _text(context, 'Saved PC2 copy', '已另存 PC2 副本') + ' · ' + str(self._dest))
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_cache_edit_path('INVOKE_DEFAULT', False, command=command)


classes = (OBJECT_OT_axismeld_cache_edit_path, OBJECT_OT_axismeld_cache_edit_review, OBJECT_OT_axismeld_cache_edit_copy)
