# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Clip grid or seeded UV paths onto a static mesh, producing editable GP strokes."""

from hashlib import sha256
from math import cos, isfinite, pi, sin
from random import Random

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty

from . import context_view, set_management, shape_bake
from .surface_ink import _text

_GRID = 'auto_paint.paint_grid'
_RANDOM = 'auto_paint.paint_random'
SUPPORTED = frozenset(k + s for k in (_GRID, _RANDOM) for s in ('', '.options'))
_MAX_TESTS = 8_000_000
_MAX_PIECES = 16_000
_ERRORS = (AttributeError, IndexError, KeyError, OverflowError, ReferenceError,
           RuntimeError, TypeError, ValueError, MemoryError)
_SELECT = 'Select one static UV mesh and an active Grease Pencil object in Object Mode'
_MATERIAL = 'Use a visible unlocked stroke-only material on the active Grease Pencil object'


def _pair(ctx):
    from .hotbox_generate import _view

    view, ink = ctx.space_data, ctx.active_object
    edit = ctx.preferences.edit
    if (not _view(ctx) or ctx.window.screen != ctx.screen or ctx.mode != 'OBJECT' or
            not edit.use_global_undo or not edit.undo_steps or not set_management.writable(ctx.scene) or
            view.local_view or view.use_local_collections or not view.show_object_viewport_mesh or
            not view.show_object_viewport_grease_pencil or not ink or ink.type != 'GREASEPENCIL'):
        return None
    pair = tuple(ctx.selected_objects)
    if len(pair) != 2 or ink not in pair:
        return None
    obj = pair[0] if pair[1] == ink else pair[1]
    if (obj.type != 'MESH' or obj.modifiers or obj.data.shape_keys or obj.data.animation_data or
            obj.parent or obj.constraints or obj.rigid_body or obj.animation_data or
            obj.display_type in {'BOUNDS', 'WIRE'} or not obj.data.uv_layers.active or
            not 1 <= len(obj.data.loops) - 2 * len(obj.data.polygons) <= 100000 or
            any(a.name.startswith('.hide_') for a in obj.data.attributes) or
            not isfinite(ctx.tool_settings.gpencil_surface_offset)):
        return None
    for ob in pair:
        if (ob.mode != 'OBJECT' or ob.is_evaluated or ob.hide_select or ob.instance_type != 'NONE' or
                not set_management.writable(ob) or not set_management.writable(ob.data) or
                not ob.visible_get(view_layer=ctx.view_layer, viewport=view) or context_view.camera_hidden(ctx, ob)):
            return None
    return obj, ink


def available(context, suffix, *, cache=None):
    try:
        if suffix.removeprefix('generate.') not in SUPPORTED:
            return False, 'Unknown Generate command'
        pair = _pair(context)
        if not pair:
            return False, _SELECT
        mat = pair[1].active_material
        style = mat.grease_pencil if mat else None
        if (not style or not set_management.writable(mat) or style.hide or style.lock or
                not style.show_stroke or style.show_fill or style.color[3] <= 0):
            return False, _MATERIAL
        return True, ''
    except _ERRORS:
        return False, _SELECT


def target(context, suffix, *, cache=None):
    try:
        if not available(context, suffix, cache=cache)[0]:
            return None
        obj, ink = _pair(context)
        mat = ink.active_material
        mesh = obj.data
        return (suffix.removeprefix('generate.'), context.window.as_pointer(), context.screen.session_uid,
                context.area.as_pointer(), context.space_data.as_pointer(), context.region.as_pointer(),
                context.workspace.session_uid, context.scene.session_uid, context.view_layer.as_pointer(),
                context.scene.frame_current_final, ink.session_uid, ink.data.session_uid, ink.name,
                ink.active_material_index, mat.session_uid, mat.name, tuple(mat.grease_pencil.color),
                obj.session_uid, mesh.session_uid, obj.name, tuple(map(tuple, obj.matrix_world)),
                mesh.uv_layers.active_index, mesh.uv_layers.active.name, len(mesh.vertices), len(mesh.loops),
                context.tool_settings.gpencil_surface_offset)
    except _ERRORS:
        return None


class _Issue(ValueError):
    pass


def _surface(obj):
    import numpy as np

    mesh = obj.data
    if len(mesh.vertices) > 300000 or len(mesh.edges) > 500000:
        raise _Issue(_text('Use a smaller mesh', '请使用更小的网格'))
    mesh.calc_loop_triangles()
    read = shape_bake._array
    corners = read(mesh.loop_triangles, 'loops', 3, 'int32')
    indices = read(mesh.loop_triangles, 'vertices', 3, 'int32')
    uv = read(mesh.uv_layers.active.uv, 'vector', 2, 'float32')[corners].astype('float64')
    positions = read(mesh.vertices, 'co', 3, 'float32')
    normals = read(mesh.vertex_normals, 'vector', 3, 'float32')
    matrix = np.asarray(obj.matrix_world.to_3x3(), dtype='float64')
    if (not len(uv) or len(uv) > 100000 or
            not all(np.isfinite(x).all() for x in (positions, normals, uv, matrix, obj.matrix_world)) or
            abs(np.linalg.det(matrix)) < 1e-12):
        raise _Issue(_text('Invalid surface or transform', '表面或变换无效'))
    stamp = tuple(sha256(x).digest() for x in (indices, uv, positions, normals))
    xyz = positions @ matrix.T
    normals = normals @ np.linalg.inv(matrix)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-20)
    size = float(np.ptp(xyz, axis=0).max())
    minimum = uv.min(axis=(0, 1))
    scale = uv.max(axis=(0, 1)) - minimum
    if not (scale > 0).all() or not 1e-6 <= size <= 1e7:
        raise _Issue(_text('Use a nonempty UV layout', '请使用有效的 UV 布局'))
    return stamp, size, ((uv - minimum) / scale, indices, xyz, normals)


def _lines(op):
    u, v = op.u, op.v
    if not op.scatter:
        for x in range(u):
            yield ((x + 0.5) / u, 0), ((x + 0.5) / u, 1)
        for y in range(v):
            yield (0, (y + 0.5) / v), (1, (y + 0.5) / v)
        return
    rng = Random(op.seed)
    for i in range(u):
        for j in range(v):
            angle = rng.random() * pi
            dx, dy = cos(angle) * op.length * 0.5, sin(angle) * op.length * 0.5
            x = i + 0.5 + rng.uniform(-0.5, 0.5) * op.jitter * (1 - 2 * abs(dx))
            y = j + 0.5 + rng.uniform(-0.5, 0.5) * op.jitter * (1 - 2 * abs(dy))
            yield ((x - dx) / u, (y - dy) / v), ((x + dx) / u, (y + dy) / v)


def _limit():
    return _Issue(_text('Reduce U/V counts or use a smaller mesh', '请减少 U/V 数量或使用更小的网格'))


def _paths(op, uv, indices, xyz, normals):
    import numpy as np

    if op.count() * len(uv) > _MAX_TESTS:
        raise _limit()
    a, b, c = uv.transpose(1, 0, 2)
    p, q = b - a, c - a
    det = p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]
    if (np.abs(det) < 1e-14).any():
        raise _Issue(_text('Unwrap all faces without collapsed UV triangles', '请展开全部面，避免 UV 三角形退化'))

    def weights(point):
        dx, dy = (point - a).T
        s = (dx * q[:, 1] - dy * q[:, 0]) / det
        t = (dy * p[:, 0] - dx * p[:, 1]) / det
        return np.column_stack((1 - s - t, s, t))

    def endpoint(i, w):
        ids = indices[i]
        normal = w @ normals[ids]
        co = w @ xyz[ids] + normal * (op.offset / max(float(np.linalg.norm(normal)), 1e-12))
        # Only a shared mesh edge with identical endpoint UVs may continue a path.
        key = tuple(sorted((int(ids[j]), *uv[i, j]) for j in range(3) if w[j] > 1e-8))
        return key, co

    result = []
    pieces = 0
    for start, end in _lines(op):
        # Each barycentric coordinate must stay nonnegative on the accepted interval.
        w = weights(start)
        slope = weights(end) - w
        roots = np.divide(-w, slope, out=np.zeros_like(w), where=slope != 0)
        lo = np.where(slope > 0, roots, 0).max(axis=1).clip(min=0)
        hi = np.where(slope < 0, roots, 1).min(axis=1).clip(max=1)
        valid = (hi - lo > 1e-9) & ~((slope == 0) & (w < -1e-10)).any(axis=1)
        hits = np.flatnonzero(valid)
        pieces += len(hits)
        if pieces > _MAX_PIECES:
            raise _limit()
        tails, seen = {}, set()
        for i in hits[np.argsort(lo[hits])]:
            left, x = endpoint(i, w[i] + slope[i] * lo[i])
            right, y = endpoint(i, w[i] + slope[i] * hi[i])
            if np.array_equal(x, y):
                continue
            # A path exactly along a shared edge may occur in both incident triangles.
            if len(left) <= 2 and len(right) <= 2 and len(set(left + right)) == 2:
                if (left, right) in seen:
                    continue
                seen.add((left, right))
            previous = tails.pop(left, None) if len(left) == 2 else None
            if previous and abs(previous[0] - lo[i]) <= 1e-8:
                path = previous[1]
                path.append(y)
            else:
                path = [x, y]
                result.append(path)
            if len(right) == 2:
                tails[right] = (hi[i], path)
    if not result:
        raise _Issue(_text('No path hits the UV islands', '没有路径命中 UV 岛'))
    return result


class _Incomplete(RuntimeError):
    pass


def _create(ctx, obj, ink, paths, radius):
    import numpy as np

    coords = np.asarray([point for path in paths for point in path], dtype='float32')
    if not np.isfinite(coords).all() or not isfinite(radius) or radius <= 0:
        raise ValueError
    data = result = None
    try:
        name = obj.name + ' Auto Strokes'
        data = bpy.data.grease_pencils.new(name)
        result = bpy.data.objects.new(name, data)
        result.location = obj.matrix_world.translation
        result.hide_render = True
        data.materials.append(ink.active_material)
        layer = data.layers.new('Auto Strokes', set_active=True)
        drawing = layer.frames.new(ctx.scene.frame_current).drawing
        drawing.add_strokes([len(path) for path in paths])
        for key, value in (('radius', radius), ('opacity', 1.0)):
            attr = drawing.attributes.get(key)
            if attr is None:
                attr = drawing.attributes.new(key, 'FLOAT', 'POINT')
            attr.data.foreach_set('value', np.full(len(coords), value, dtype='float32'))
        drawing.attributes['position'].data.foreach_set('vector', coords.ravel())
        drawing.tag_positions_changed()
        data.update_tag()
        ctx.scene.collection.objects.link(result)
        ctx.view_layer.update()
        if (not result.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or
                context_view.camera_hidden(ctx, result)):
            raise _Issue(_text('New strokes would be hidden here', '当前视区会隐藏新笔触'))
    except Exception:
        try:
            if result is not None:
                bpy.data.objects.remove(result, do_unlink=True)
            if data is not None:
                if data.users:
                    raise _Incomplete
                bpy.data.grease_pencils.remove(data)
        except _ERRORS as exc:
            raise _Incomplete from exc
        raise


class CURVE_OT_axismeld_auto_strokes(bpy.types.Operator):
    bl_idname = 'curve.axismeld_auto_strokes'
    bl_label = 'Generate Surface Strokes'
    bl_options = {'INTERNAL', 'UNDO'}

    scatter: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})
    show_options: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})
    u: IntProperty(min=1, max=32, default=6, options={'SKIP_SAVE'})
    v: IntProperty(min=1, max=32, default=6, options={'SKIP_SAVE'})
    seed: IntProperty(min=0, max=2147483647, default=1, options={'SKIP_SAVE'})
    jitter: FloatProperty(min=0.0, max=1.0, default=1.0, options={'SKIP_SAVE'})
    length: FloatProperty(min=0.01, max=1.0, default=0.65, options={'SKIP_SAVE'})
    radius: FloatProperty(min=1e-7, subtype='DISTANCE', precision=6, options={'SKIP_SAVE'})
    offset: FloatProperty(subtype='DISTANCE', precision=6, options={'SKIP_SAVE'})

    def suffix(self):
        return (_RANDOM if self.scatter else _GRID) + ('.options' if self.show_options else '')

    def count(self):
        return self.u * self.v if self.scatter else self.u + self.v

    def invoke(self, context, event):
        self._source = target(context, self.suffix())
        if not self._source or context.window.modal_operators:
            return {'CANCELLED'}
        try:
            obj, ink = _pair(context)
            self._shape, size, arrays = _surface(obj)
            self._triangles = len(arrays[0])
            self._names = obj.name, obj.data.uv_layers.active.name, ink.active_material.name
            self._frame = context.scene.frame_current
            self.radius = max(1e-7, size * 0.002)
            self.offset = context.tool_settings.gpencil_surface_offset
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc) if isinstance(exc, _Issue) else
                        _text('Cannot read the UV surface', '无法读取 UV 表面'))
            return {'CANCELLED'}
        title = (_text('Random Surface Strokes', '表面随机蜡笔笔触') if self.scatter else
                 _text('Grid Surface Strokes', '表面网格蜡笔笔触'))
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=title, confirm_text=_text('Create Strokes', '创建笔触'), translate=False)

    def check(self, context):
        return True

    def draw(self, context):
        layout = self.layout
        obj, uv, mat = self._names
        layout.label(text=f'{obj} · {uv}', icon='MESH_DATA', translate=False)
        layout.label(text=mat, icon='MATERIAL', translate=False)
        if self.show_options:
            row = layout.row(align=True)
            row.prop(self, 'u', text='U', translate=False)
            row.prop(self, 'v', text='V', translate=False)
            if self.scatter:
                layout.prop(self, 'seed', text=_text('Seed', '种子'), translate=False)
                layout.prop(self, 'jitter', text=_text('Random Offset', '随机偏移'), translate=False)
                layout.prop(self, 'length', text=_text('Length in Cells', '长度（格）'), translate=False)
            layout.prop(self, 'radius', text=_text('Radius', '半径'), translate=False)
            layout.prop(self, 'offset', text=_text('Normal Offset', '法线偏移'), translate=False)
        else:
            seed = _text(f' · Seed {self.seed}', f' · 种子 {self.seed}') if self.scatter else ''
            layout.label(text=f'U {self.u} · V {self.v}{seed} · ' +
                         _text(f'Radius {self.radius:g} · Offset {self.offset:g} BU',
                               f'半径 {self.radius:g} · 偏移 {self.offset:g} BU'), translate=False)
        count = self.count()
        layout.label(text=_text(f'Frame {self._frame} · {count} paths × {self._triangles} triangles',
                                f'第 {self._frame} 帧 · {count} 条路径 × {self._triangles} 个三角面'), translate=False)
        if count * self._triangles > _MAX_TESTS:
            layout.label(text=str(_limit()), icon='ERROR', translate=False)
        else:
            layout.label(text=_text('Split at UV seams. Overlapping islands each receive strokes.',
                                    '沿 UV 缝分段，重叠岛分别生成。'), translate=False)
        layout.label(text=_text('New object · Shared material · Excluded from rendering',
                                '新蜡笔物体 · 共用材质 · 不参与渲染'), icon='INFO', translate=False)

    def execute(self, context):
        source = getattr(self, '_source', None)
        self._source = None
        try:
            if not source or target(context, self.suffix()) != source:
                raise _Issue(_text('Stroke source changed', '笔触来源已改变'))
            obj, ink = _pair(context)
            stamp, _, arrays = _surface(obj)
            if stamp != self._shape:
                raise _Issue(_text('Mesh or UV layout changed', '网格或 UV 布局已改变'))
            paths = _paths(self, *arrays)
            _create(context, obj, ink, paths, self.radius)
        except _Incomplete:
            self.report({'ERROR'}, _text('Incomplete cleanup. Undo this operation.', '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc) if isinstance(exc, _Issue) else
                        _text('Could not create surface strokes', '未能创建表面笔触'))
            return {'CANCELLED'}
        self.report({'INFO'}, _text(f'Created {len(paths)} strokes', f'已创建 {len(paths)} 条笔触'))
        return {'FINISHED'}


def run(context, suffix, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    suffix = suffix.removeprefix('generate.')
    source = target(context, suffix, cache=cache)
    if not source:
        return {'CANCELLED'}

    def open_dialog(ctx, _token):
        if target(ctx, suffix) != source:
            return {'CANCELLED'}
        return bpy.ops.curve.axismeld_auto_strokes('INVOKE_DEFAULT', scatter=suffix.startswith(_RANDOM),
                                              show_options=suffix.endswith('.options'))

    return _after_hotbox_release(context, open_dialog, defer=True)


classes = (CURVE_OT_axismeld_auto_strokes,)
