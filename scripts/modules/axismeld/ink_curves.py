# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native curve sampling and Grease Pencil radius profiles for Generate."""

from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty

from . import auto_strokes, context_view, set_management, stroke_convert, wire_rest
from .surface_ink import _text

_ATTACH = 'curve_utilities.attach_brush_to_curves'
_PROFILE = 'curve_utilities.make_pressure_curve'
_OPTIONS = _PROFILE + '.options'
SUPPORTED = frozenset((_ATTACH, _PROFILE, _OPTIONS))
_ERRORS = auto_strokes._ERRORS + (ArithmeticError,)
_CURVES = 'Select open static curves and an active Grease Pencil with a solid stroke material'
_SINGLE = 'Select one static Grease Pencil with a single open stroke on one layer and frame'
_LIMIT = 32768


def _visible(ctx, obj):
    return (obj.mode == 'OBJECT' and not obj.is_evaluated and not obj.hide_select and
            set_management.writable(obj) and set_management.writable(obj.data) and
            obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) and
            not context_view.camera_hidden(ctx, obj))


def _style(mat):
    style = mat.grease_pencil if mat else None
    return (style and set_management.writable(mat) and not style.hide and not style.lock and
            style.show_stroke and not style.show_fill and style.color[3] > 0 and
            style.mode == 'LINE' and style.stroke_style == 'SOLID')


def _inputs(ctx, suffix):
    from .hotbox_generate import _view

    obj, view = ctx.active_object, ctx.space_data
    prefs = ctx.preferences.edit
    if (suffix not in SUPPORTED or not _view(ctx) or ctx.mode != 'OBJECT' or
            not prefs.use_global_undo or not prefs.undo_steps or ctx.window.screen != ctx.screen or
            view.local_view or view.use_local_collections or not view.show_object_viewport_grease_pencil or
            not set_management.writable(ctx.scene) or not obj or obj.type != 'GREASEPENCIL' or
            not _visible(ctx, obj)):
        return None
    selected = tuple(ctx.selected_objects)
    if suffix == _ATTACH:
        if (not 2 <= len(selected) <= 33 or obj not in selected or not _style(obj.active_material) or
                not view.show_object_viewport_curve):
            return None
        sources = tuple(o for o in selected if o != obj)
        budget = 0
        for ob in sources:
            if (ob.type != 'CURVE' or not _visible(ctx, ob) or not wire_rest._static(ob) or
                    ob.modifiers or ob.display_type == 'BOUNDS'):
                return None
            cu = ob.data
            if (not cu.splines or len(cu.splines) > 256 or cu.bevel_object or cu.taper_object or
                    cu.bevel_depth or cu.extrude or cu.offset):
                return None
            for spline in cu.splines:
                n = len(spline.bezier_points) if spline.type == 'BEZIER' else len(spline.points)
                if (spline.hide or spline.use_cyclic_u or n < 2 or
                        (spline.type == 'NURBS' and not 2 <= spline.order_u <= n)):
                    return None
                budget += n * (1 if spline.type == 'POLY' else max(1, spline.resolution_u, cu.resolution_u))
                if budget > _LIMIT * 2:
                    return None
        return obj.active_material, sources

    data = obj.data
    if (selected != (obj,) or obj.users_scene != (ctx.scene,) or data.users != 1 or
            obj.modifiers or obj.shader_effects or obj.parent or obj.constraints or obj.is_instancer or
            obj.animation_data or data.animation_data or data.layer_groups or len(data.layers) != 1):
        return None
    layer = data.layers.active
    if (not layer or layer.hide or layer.lock or layer.lock_frame or layer.opacity <= 0 or
            layer.parent or layer.viewlayer_render or layer.mask_layers or len(layer.frames) != 1):
        return None
    frame = layer.current_frame()
    drawing = frame.drawing if frame else None
    if (not drawing or frame.frame_number != ctx.scene.frame_current or drawing.user_count != 1 or
            len(drawing.strokes) != 1):
        return None
    stroke = drawing.strokes[0]
    if (stroke.cyclic or stroke.curve_type != 1 or not 2 <= len(stroke.points) <= _LIMIT or
            not stroke_convert._visible_style(obj, stroke)):
        return None
    if obj.material_slots:
        mat = obj.material_slots[stroke.material_index].material
        if not _style(mat):
            return None
    else:
        mat = None
    return mat, ()


def available(context, suffix, *, cache=None):
    key = suffix.removeprefix('generate.')
    try:
        if _inputs(context, key):
            return True, ''
    except _ERRORS:
        pass
    return False, _CURVES if key == _ATTACH else _SINGLE


def _id(ob):
    return (ob.session_uid, ob.data.session_uid, ob.name, tuple(map(tuple, ob.matrix_world)))


def target(context, suffix, *, cache=None):
    key = suffix.removeprefix('generate.')
    try:
        inputs = _inputs(context, key)
        if not inputs:
            return None
        mat, sources = inputs
        obj = context.active_object
        layer = obj.data.layers.active
        return (key, context.window.as_pointer(), context.screen.session_uid, context.workspace.session_uid,
                context.area.as_pointer(), context.region.as_pointer(), context.space_data.as_pointer(),
                context.scene.session_uid, context.view_layer.as_pointer(), context.scene.frame_current_final,
                _id(obj), obj.active_material_index, (mat.session_uid, mat.name) if mat else None,
                tuple(_id(ob) for ob in sources), None if sources else
                (layer.name, layer.as_pointer(), layer.current_frame().drawing.as_pointer()))
    except _ERRORS:
        return None


def _chains(mesh, matrix, count, remaining):
    n = len(mesh.vertices)
    if not 2 <= n <= remaining or mesh.polygons or len(mesh.edges) != n - count:
        raise ValueError
    links = [[] for _ in range(n)]
    for edge in mesh.edges:
        i, j = edge.vertices
        links[i].append(j)
        links[j].append(i)
    if any(len(row) not in {1, 2} for row in links):
        raise ValueError
    paths, used = [], set()
    for first, row in enumerate(links):
        if first in used or len(row) != 1:
            continue
        path = []
        prev, index = None, first
        while index is not None:
            if index in used:
                raise ValueError
            used.add(index)
            point = tuple(matrix @ mesh.vertices[index].co)
            if not all(map(isfinite, point)) or (path and path[-1] == point):
                raise ValueError
            path.append(point)
            prev, index = index, next((i for i in links[index] if i != prev), None)
        if path[0] == path[-1]:
            raise ValueError
        paths.append(tuple(path))
    if len(used) != n or len(paths) != count:
        raise ValueError
    return paths


def _sample(ctx, sources):
    graph = ctx.evaluated_depsgraph_get()
    origin = sources[0].matrix_world.translation.copy()
    paths, remaining = [], _LIMIT
    for ob in sources:
        for spline in ob.data.splines:
            points = spline.bezier_points if spline.type == 'BEZIER' else spline.points
            if any(p.hide for p in points):
                raise ValueError
        matrix = ob.matrix_world.copy()
        matrix.translation = matrix.translation - origin
        if not abs(matrix.determinant()) > 1e-12:
            raise ValueError
        evaluated = ob.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        try:
            paths.extend(_chains(mesh, matrix, len(ob.data.splines), remaining))
            remaining -= len(mesh.vertices)
        finally:
            evaluated.to_mesh_clear()
    return tuple(paths)


def _radii(obj):
    drawing = obj.data.layers.active.current_frame().drawing
    values = tuple(p.radius for p in drawing.strokes[0].points)
    if not all(isfinite(x) and 0 <= x <= 100 for x in values) or not max(values):
        raise ValueError
    return values


def _profile(obj, values, count):
    maximum = max(values)
    mod = obj.modifiers.new('Stroke Radius Profile', 'GREASE_PENCIL_THICKNESS')
    try:
        mod.show_render = False
        mod.tree_node_filter = obj.data.layers.active.name
        mod.use_uniform_thickness = True
        mod.thickness = maximum
        mod.use_custom_curve = True
        mod.open_influence_panel = True
        mapping = mod.custom_curve
        mapping.initialize()
        points = mapping.curves[0].points
        if len(points) != 2:
            raise ValueError
        points[0].location = (0, values[0] / maximum)
        points[1].location = (1, values[-1] / maximum)
        for i in range(1, count - 1):
            t = i / (count - 1)
            x = t * (len(values) - 1)
            j = int(x)
            y = values[j] + (values[j + 1] - values[j]) * (x - j)
            points.new(t, y / maximum)
        for point in points:
            point.handle_type = 'VECTOR'
        if not any(p.location[1] > 0 for p in points):
            raise ValueError
        mapping.update()
        obj.update_tag()
    except Exception:
        try:
            obj.modifiers.remove(mod)
        except _ERRORS as exc:
            raise auto_strokes._Incomplete from exc
        raise


class GREASE_PENCIL_OT_axismeld_ink_curves(bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_ink_curves'
    bl_label = 'Grease Pencil Curve Utilities'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('ATTACH', 'Strokes', ''), ('PROFILE', 'Radius', ''),
                                ('OPTIONS', 'Radius Options', '')), options={'HIDDEN', 'SKIP_SAVE'})
    radius: FloatProperty(min=1e-7, precision=6, subtype='DISTANCE', options={'SKIP_SAVE'})
    controls: IntProperty(min=2, max=16, default=6, options={'SKIP_SAVE'})

    def suffix(self):
        return {'ATTACH': _ATTACH, 'PROFILE': _PROFILE, 'OPTIONS': _OPTIONS}[self.action]

    def invoke(self, context, event):
        self._source = target(context, self.suffix())
        if not self._source or context.window.modal_operators:
            return {'CANCELLED'}
        try:
            mat, sources = _inputs(context, self.suffix())
            if sources:
                title = _text('Create Strokes from Curves', '沿曲线创建蜡笔笔画')
                self._values = _sample(context, sources)
                self._name = mat.name
                self._count = sum(map(len, self._values))
                extent = max(max(axis) - min(axis) for axis in
                             zip(*(pt for path in self._values for pt in path)))
                self.radius = max(1e-7, extent * 0.002)
            else:
                title = _text('Create Stroke Radius Profile', '创建笔画半径曲线')
                self._values = _radii(context.active_object)
                self._name = context.active_object.name
                self.controls = min(6, len(self._values))
        except _ERRORS:
            self.report({'WARNING'}, _text('Cannot sample this curve or stroke', '无法采样当前曲线或笔画'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=450, title=title, confirm_text=_text('Create', '创建'), translate=False)

    def draw(self, context):
        layout = self.layout
        n = len(self._values)
        if self.action == 'ATTACH':
            layout.label(text=self._name, icon='MATERIAL', translate=False)
            layout.label(text=_text(f'{n} strokes · {self._count} sampled points',
                                    f'{n} 条笔画 · {self._count} 个采样点'), translate=False)
            layout.prop(self, 'radius', text=_text('Radius', '半径'), translate=False)
            layout.label(text=_text('New object at this frame · Shared material · No render',
                                    '当前帧新建物体 · 共用材质 · 不参与渲染'), icon='INFO', translate=False)
        else:
            layout.label(text=self._name, icon='MODIFIER', translate=False)
            if self.action == 'OPTIONS':
                layout.prop(self, 'controls', text=_text('Control Points', '控制点数'), translate=False)
            else:
                layout.label(text=_text(f'{n} radii → {self.controls} control points',
                                        f'{n} 个半径值 → {self.controls} 个控制点'), translate=False)
            layout.label(text=_text('Approximate by point order. Keep the original radii.',
                                    '按点序近似原半径，保留底层数据。'), translate=False)
            layout.label(text=_text('Edit in Thickness → Influence. Viewport only.',
                                    '可在厚度修改器的影响面板编辑，仅用于视口。'), translate=False)
            layout.label(text=_text('Also affects future strokes on this layer.',
                                    '以后在该层新增的笔画也会受影响。'), icon='INFO', translate=False)

    def execute(self, context):
        source = getattr(self, '_source', None)
        self._source = None
        if not source or target(context, self.suffix()) != source:
            self.report({'WARNING'}, _text('Stroke source changed', '笔画来源已改变'))
            return {'CANCELLED'}
        try:
            _, sources = _inputs(context, self.suffix())
            obj = context.active_object
            values = _sample(context, sources) if sources else _radii(obj)
            if values != self._values:
                raise ValueError
            if sources:
                auto_strokes._create(context, sources[0], obj, values, self.radius)
            else:
                _profile(obj, values, self.controls)
        except auto_strokes._Incomplete:
            self.report({'ERROR'}, _text('Incomplete cleanup. Undo this operation.', '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS:
            self.report({'WARNING'}, _text('Source changed or curve creation failed', '来源已变化或曲线创建失败'))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, suffix, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    key = suffix.removeprefix('generate.')
    source = target(context, key, cache=cache)
    if not source:
        return {'CANCELLED'}

    def open_dialog(ctx, _token):
        if target(ctx, key) != source:
            return {'CANCELLED'}
        action = {_ATTACH: 'ATTACH', _PROFILE: 'PROFILE', _OPTIONS: 'OPTIONS'}[key]
        return bpy.ops.grease_pencil.axismeld_ink_curves('INVOKE_DEFAULT', action=action)

    return _after_hotbox_release(context, open_dialog, defer=True)


classes = (GREASE_PENCIL_OT_axismeld_ink_curves,)
