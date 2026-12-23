# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pressure-profile tube copies and layer-local outside shrinkwrap."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, StringProperty
from mathutils import Vector

from . import context_view, distribution_copy, distribution_dynamics, ink_modifier
from . import layer_cleanup, menubar_runtime, set_management, stroke_convert
from .custom_axis import text


_QUALITY = 'mesh_quality_attributes'
_WRAP = 'make_collide'
DISPLAY = 'display.paint_effects_mesh_display'
SUPPORTED = frozenset((_QUALITY, _WRAP))
_TAG = '_axismeld_ink_tube_v1'
_TUBE = 'Select an independent stroke tube copy in Solid shading'
_DRAW = 'Select one plain Grease Pencil object or its editable tube copy'
_CAGE = 'Select one closed outward mesh and an active Grease Pencil with a visible unlocked layer'
_LIMIT = 1_000_000
_ERRORS = stroke_convert._ERRORS + (KeyError,)


def _uniform(matrix):
    cols = matrix.to_3x3().col
    scale = cols[0].length
    if (not 1e-7 < scale < 1e7 or not matrix.to_3x3().is_orthogonal_axis_vectors or
            any(abs(v.length - scale) > scale * 1e-5 for v in cols)):
        raise ValueError
    return scale


def _copy(obj):
    cu = obj.data
    return (obj.type == 'CURVE' and cu and cu.get(_TAG) is True and cu.users == 1 and
            obj.hide_render and obj.display_type in {'SOLID', 'WIRE'} and not obj.show_wire and
            not cu.animation_data and not cu.shape_keys and set_management.writable(cu) and
            cu.dimensions == '3D' and cu.bevel_mode == 'ROUND' and cu.fill_mode == 'FULL' and
            not cu.taper_object and not cu.bevel_object and not cu.extrude and not cu.offset and
            0.001 <= cu.bevel_depth <= 100 and 0 < len(cu.splines) <= 4096)


def _source(ctx, key):
    view, obj = ctx.space_data, ctx.active_object
    if (key not in (*SUPPORTED, DISPLAY) or layer_cleanup._reason(ctx, layer_cleanup.PATHS) or
            not obj or not ink_modifier._plain(obj) or context_view.camera_hidden(ctx, obj) or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=view)):
        raise ValueError
    selected = tuple(ctx.selected_objects)
    if key == _WRAP:
        if (obj.type != 'GREASEPENCIL' or obj not in selected or len(selected) != 2 or
                not view.show_object_viewport_mesh or not view.show_object_viewport_grease_pencil or
                obj.shader_effects or obj.data.animation_data or not set_management.writable(obj.data) or
                obj.data.users != 1):
            raise ValueError
        cage = next(o for o in selected if o != obj)
        if (cage.type != 'MESH' or not ink_modifier._plain(cage) or not set_management.writable(cage.data) or
                cage.data.animation_data or cage.data.shape_keys or cage.display_type == 'BOUNDS' or
                not 4 <= len(cage.data.polygons) <= 500000 or len(cage.data.loops) > 2000000 or
                len(cage.data.vertices) > _LIMIT or len(cage.data.edges) > 2000000 or
                context_view.camera_hidden(ctx, cage) or
                not cage.visible_get(view_layer=ctx.view_layer, viewport=view) or
                not cage.matrix_world.determinant() > 1e-10):
            raise ValueError
        layer = obj.data.layers.active
        if (not layer or not layer.name or layer.hide or layer.lock or layer.lock_frame or
                layer.parent_group or layer.parent or layer.opacity <= 0 or layer.viewlayer_render or
                not layer.matrix_local.is_identity or layer.mask_layers or
                sum(l.name == layer.name for l in obj.data.layers) != 1):
            raise ValueError
        frame = layer.current_frame()
        if not frame or not frame.drawing or len(frame.drawing.curve_offsets) < 2:
            raise ValueError
        return obj, cage
    if selected != (obj,) or not view.show_object_viewport_curve:
        raise ValueError
    if key == _QUALITY and obj.type == 'GREASEPENCIL' and stroke_convert._allowed(ctx, 'CURVE'):
        return obj, None
    if not _copy(obj) or (key == DISPLAY and view.shading.type != 'SOLID'):
        raise ValueError
    return obj, None


def available(context, command, *, cache=None):
    key = command.removeprefix('generate.')
    try:
        _source(context, key)
        return True, ''
    except _ERRORS:
        return False, {_WRAP: _CAGE, DISPLAY: _TUBE}.get(key, _DRAW)


def state(context, command=DISPLAY):
    if command == DISPLAY and available(context, command)[0]:
        return 'checkbox', context.active_object.display_type == 'SOLID'
    return None


def _identity(obj):
    return (layer_cleanup._id(obj), layer_cleanup._id(obj.data), tuple(map(tuple, obj.matrix_world)))


def target(context, command, *, cache=None):
    key = command.removeprefix('generate.')
    try:
        obj, cage = _source(context, key)
        base = (key, menubar_runtime.source_token(context), context.scene.session_uid,
                context.workspace.session_uid, context.view_layer.as_pointer(), context.space_data.as_pointer(),
                context.scene.frame_current_final, _identity(obj))
        if cage:
            layer = obj.data.layers.active
            return base + (_identity(cage), layer.as_pointer(), layer.name, layer.current_frame().drawing.as_pointer())
        if obj.type == 'CURVE':
            return base + (obj.display_type, obj.data.bevel_resolution, obj.data.bevel_depth, obj.data.use_fill_caps)
        return base + (context.collection.session_uid, context.view_layer.active_layer_collection.as_pointer())
    except _ERRORS:
        return None


def _profiles(ctx, obj):
    source = stroke_convert._read(ctx, 'CURVE')
    evaluated = obj.evaluated_get(ctx.evaluated_depsgraph_get())
    radii = []
    for layer in evaluated.data.layers:
        if layer.hide or layer.opacity <= 0:
            continue
        frame = layer.current_frame()
        if not frame or not frame.drawing:
            continue
        scale = _uniform(evaluated.matrix_world @ layer.matrix_local)
        for stroke in frame.drawing.strokes:
            if stroke_convert._visible_style(evaluated, stroke):
                values = tuple(p.radius * scale for p in stroke.points)
                if not all(0 < r < 1e6 for r in values):
                    raise ValueError
                radii.append(values)
    if tuple(map(len, radii)) != tuple(len(row[-1]) for row in source[-1]):
        raise ValueError
    return source, tuple(radii)


def _capture(ctx, key):
    stamp = target(ctx, key)
    obj, cage = _source(ctx, key)
    selected = {obj, cage} if cage else {obj}
    if (not stamp or not selected.issubset(context_view.selectable(ctx)) or
            {o for o in ctx.view_layer.objects if o.select_get(view_layer=ctx.view_layer)} != selected or
            layer_cleanup._shared(ctx, selected)):
        raise ValueError
    if cage:
        distribution_dynamics._closed(cage.data)
        drawing = obj.data.layers.active.current_frame().drawing
        if not 1 <= len(drawing.strokes) <= 4096:
            raise ValueError
        rows = []
        total = 0
        for stroke in drawing.strokes:
            total += len(stroke.points)
            if (total > 32768 or stroke.curve_type != 1 or
                    not stroke_convert._visible_style(obj, stroke)):
                raise ValueError
            coords = tuple(tuple(p.position) for p in stroke.points)
            if not all(isfinite(x) for co in coords for x in co):
                raise ValueError
            rows.append(coords)
        return stamp, (distribution_copy._geometry(cage.data), tuple(rows)), total
    if obj.type == 'GREASEPENCIL':
        profiles = _profiles(ctx, obj)
        return stamp, profiles, sum(map(len, profiles[1]))
    rows, total = [], 0
    for spline in obj.data.splines:
        total += len(spline.points)
        if (spline.type != 'POLY' or spline.hide or total > 32768 or
                len(spline.points) < (3 if spline.use_cyclic_u else 2)):
            raise ValueError
        rows.append((spline.use_cyclic_u, tuple((tuple(p.co), p.radius) for p in spline.points)))
    return stamp, tuple(rows), total


def _create(ctx, origin, profiles, op):
    source, radii = profiles
    layer = ctx.view_layer
    data = obj = None
    try:
        data = bpy.data.curves.new(origin.name + ' Stroke Tubes', 'CURVE')
        data.dimensions = '3D'
        data.fill_mode = 'FULL'
        data.bevel_mode = 'ROUND'
        data.bevel_depth = op.factor
        data.bevel_resolution = op.resolution
        data.use_fill_caps = op.caps
        data[_TAG] = True
        for (_, _, cyclic, coords), sizes in zip(source[-1], radii, strict=True):
            spline = data.splines.new('POLY')
            spline.points.add(len(coords) - 1)
            for p, co, radius in zip(spline.points, coords, sizes, strict=True):
                p.co = (*co, 1.0)
                p.radius = radius
            spline.use_cyclic_u = cyclic
        obj = bpy.data.objects.new(data.name, data)
        obj.hide_render = True
        obj.display_type = 'SOLID'
        pos = Vector(source[-3])
        xs = [co[0] for row in source[-1] for co in row[-1]]
        pos.x += (max(xs) - min(xs)) * 1.1 + 2.5 * max(map(max, radii)) * max(1, op.factor)
        if not all(map(isfinite, pos)):
            raise ValueError
        obj.location = pos
        ctx.collection.objects.link(obj)
        layer.update()
        if (obj.users_scene != (ctx.scene,) or obj not in context_view.selectable(ctx) or
                not obj.visible_get(view_layer=layer, viewport=ctx.space_data) or not _copy(obj)):
            raise ValueError
        obj.select_set(True, view_layer=layer)
        origin.select_set(False, view_layer=layer)
        layer.objects.active = obj
        if layer.objects.active != obj or tuple(ctx.selected_objects) != (obj,):
            raise ValueError
    except Exception:
        try:
            if obj is not None:
                bpy.data.objects.remove(obj, do_unlink=True)
            if data is not None and not data.users:
                bpy.data.curves.remove(data)
            origin.select_set(True, view_layer=layer)
            layer.objects.active = origin
        except Exception:
            return _incomplete(op, ctx)
        raise
    return {'FINISHED'}


def _incomplete(op, ctx):
    op.report({'WARNING'}, text(ctx, 'Cleanup incomplete. Undo now.', '清理未完成，请立即撤销。'))
    return {'FINISHED'}


def _push(op, ctx, obj, cage):
    layer = obj.data.layers.active
    mod = None
    try:
        mod = obj.modifiers.new('Stroke Points Outside', 'GREASE_PENCIL_SHRINKWRAP')
        mod.tree_node_filter = layer.name
        mod.wrap_method = 'NEAREST_SURFACEPOINT'
        mod.wrap_mode = 'OUTSIDE'
        mod.offset = 0
        mod.smooth_factor = 0
        mod.target = cage
        if (mod.target != cage or mod.tree_node_filter != layer.name or
                mod.wrap_method != 'NEAREST_SURFACEPOINT' or mod.wrap_mode != 'OUTSIDE'):
            raise ValueError
    except Exception:
        try:
            if mod is not None:
                obj.modifiers.remove(mod)
        except Exception:
            return _incomplete(op, ctx)
        raise
    return {'FINISHED'}


def _change(op, ctx, obj):
    cu = obj.data
    old = (cu.bevel_resolution, cu.bevel_depth, cu.use_fill_caps)
    try:
        cu.bevel_resolution = op.resolution
        cu.bevel_depth = op.factor
        cu.use_fill_caps = op.caps
        if (cu.bevel_resolution, cu.bevel_depth, cu.use_fill_caps) != (op.resolution, op.factor, op.caps):
            raise ValueError
    except Exception:
        try:
            cu.bevel_resolution, cu.bevel_depth, cu.use_fill_caps = old
        except Exception:
            return _incomplete(op, ctx)
        raise
    return {'FINISHED'}


class GREASE_PENCIL_OT_axismeld_ink_tubes(bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_ink_tubes'
    bl_label = 'Stroke Tube Copies'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    resolution: IntProperty(default=4, min=0, max=32, options={'SKIP_SAVE'})
    factor: FloatProperty(default=1, min=0.001, max=100, precision=3, options={'SKIP_SAVE'})
    caps: BoolProperty(default=True, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin:
            return {'CANCELLED'}
        try:
            self._capture = _capture(context, self.command)
            obj, cage = _source(context, self.command)
            if self.command == DISPLAY:
                obj.display_type = 'SOLID' if obj.display_type == 'WIRE' else 'WIRE'
                return {'FINISHED'}
            self._name = obj.name
            self._new = obj.type == 'GREASEPENCIL'
            if cage:
                self._layer = obj.data.layers.active.name
                self._cage = cage.name
                title = text(context, 'Push Stroke Points Outside Mesh', '将笔画点推至网格外侧')
                confirm = text(context, 'Add Shrinkwrap', '添加收缩包裹')
            else:
                if not self._new:
                    cu = obj.data
                    self.resolution, self.factor, self.caps = cu.bevel_resolution, cu.bevel_depth, cu.use_fill_caps
                title = text(context, 'Stroke Tube Copy Settings', '笔画圆管副本设置')
                confirm = text(context, 'Create Copy', '创建副本') if self._new else text(context, 'Apply', '应用')
            return context.window_manager.invoke_props_dialog(
                self, title=title, confirm_text=confirm, width=485, translate=False)
        except _ERRORS:
            msg = (text(context, 'Use a closed outward mesh and visible poly strokes.',
                        '请使用法向朝外的单壳封闭网格和可见的折线笔画。') if self.command == _WRAP else
                   text(context, 'Use visible solid poly strokes with uniform scale or an independent tube copy.',
                        '请使用均匀缩放的可见实线折线笔画或独立圆管副本。'))
            self.report({'WARNING'}, msg)
            return {'CANCELLED'}

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._name, translate=False)
        if self.command == _WRAP:
            ui.label(text=self._layer + ' → ' + self._cage, translate=False)
            ui.label(text=text(context, 'Nearest surface normals push interior points out.',
                               '根据最近表面的法向将内部笔画点推出。'), translate=False)
            ui.label(text=text(context, 'Affects the active layer across frames and in renders.',
                               '作用于活动层的各帧和渲染。可移除修改器恢复。'), translate=False)
            ui.label(text=text(context, 'No dynamics. Segments and stroke width can still intersect.',
                               '无动力学模拟，线段和笔宽仍可能穿透。'), icon='INFO', translate=False)
            return
        sides = 4 + 2 * self.resolution
        ui.prop(self, 'resolution', text=text(context, 'Bevel Resolution', '倒角分辨率'), translate=False)
        ui.label(text=text(context, f'{sides} sides per ring', f'截面边数 {sides}'), translate=False)
        ui.prop(self, 'factor', text=text(context, 'Radius Multiplier', '半径倍率'), translate=False)
        ui.prop(self, 'caps', text=text(context, 'Cap Open Strokes', '开放笔画封口'), translate=False)
        if self._new:
            ui.label(text=text(context, 'Current frame · Editable curve copy beside source (+X), no materials.',
                               '当前帧可编辑曲线副本，放在原件的世界 +X 侧，不复制材质。'), translate=False)
        ui.label(text=text(context, 'Per-point radii. Excluded from final render.',
                           '保留逐点半径，副本不参与最终渲染。'), icon='INFO', translate=False)
        if self._capture[-1] * sides > _LIMIT:
            ui.label(text=text(context, 'Reduce the resolution to stay under one million ring vertices.',
                               '请降低分辨率，使截面顶点总数不超过 100 万。'), icon='ERROR', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not source or self.command not in SUPPORTED or self.command != self._capture[0][0]:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if self._capture != _capture(ctx, self.command):
                    raise ValueError
                obj, cage = _source(ctx, self.command)
                if cage:
                    return _push(self, ctx, obj, cage)
                if not isfinite(self.factor) or self._capture[-1] * (4 + 2 * self.resolution) > _LIMIT:
                    raise ValueError
                if self._new:
                    return _create(ctx, obj, self._capture[1], self)
                return _change(self, ctx, obj)
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Source changed or stroke operation failed.',
                                         '来源已变或笔画操作失败。'))
            return {'CANCELLED'}


def run(context, command, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    key = command.removeprefix('generate.')
    stamp = target(context, key)
    if not stamp:
        return {'CANCELLED'}

    def apply(ctx, _token):
        if target(ctx, key) != stamp:
            return {'CANCELLED'}
        return bpy.ops.grease_pencil.axismeld_ink_tubes('INVOKE_DEFAULT', True, command=key)

    return _after_hotbox_release(context, apply, defer=key != DISPLAY)


COMMAND_POLLS = {key: (lambda context, k=key: available(context, k)[0])
                 for key in (DISPLAY, 'generate.' + _QUALITY, 'generate.' + _WRAP)}
classes = (GREASE_PENCIL_OT_axismeld_ink_tubes,)
