# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Current visible Grease Pencil centerlines, with native round bevel for polygon output."""

from functools import partial
from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from mathutils import Vector

from . import menubar_runtime, set_management
from .cleanup_selection import _text
from .stroke_convert_entries import MESH, CURVE


_ERRORS = (AttributeError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError,
           ArithmeticError, MemoryError)


def _allowed(ctx, target):
    obj, view = ctx.active_object, ctx.space_data
    layer, collection = ctx.view_layer.active_layer_collection, ctx.collection
    if (ctx.mode != 'OBJECT' or not obj or obj.type != 'GREASEPENCIL' or obj.mode != 'OBJECT' or
            getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or view.use_local_collections or
            not layer or not collection or layer.collection != collection or not layer.visible_get() or
            collection.hide_select or ctx.window_manager.is_interface_locked or ctx.screen.is_animation_playing or
            not ctx.preferences.edit.use_global_undo or not ctx.preferences.edit.undo_steps or
            tuple(ctx.selected_objects) != (obj,) or obj.hide_select or obj.parent or obj.constraints or
            obj.modifiers or obj.shader_effects or obj.is_instancer or obj.data.layer_groups or
            not 0 < len(obj.data.layers) <= 128 or
            not all(set_management.writable(x) for x in (ctx.scene, collection, obj, obj.data)) or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=view)):
        return False
    if target == 'MESH':
        return view.show_object_viewport_mesh and view.show_object_select_mesh
    if target == 'SURFACE':
        layer = obj.data.layers.active
        return bool(layer and not layer.hide and layer.opacity > 0 and
                    view.show_object_viewport_surf and view.show_object_select_surf)
    return view.show_object_viewport_curve and view.show_object_select_curve


def _visible_style(obj, stroke):
    if stroke.hide_stroke:
        return False
    if not obj.material_slots and stroke.material_index == 0:
        return True
    if not 0 <= stroke.material_index < len(obj.material_slots):
        raise ValueError
    mat = obj.material_slots[stroke.material_index].material
    style = mat.grease_pencil if mat else None
    if not style:
        raise ValueError
    if style.hide or not style.show_stroke or style.color[3] <= 0:
        return False
    if style.mode != 'LINE' or style.stroke_style != 'SOLID':
        raise ValueError
    return True


def _read(ctx, target):
    if not _allowed(ctx, target):
        raise ValueError
    obj = ctx.active_object
    evaluated = obj.evaluated_get(ctx.evaluated_depsgraph_get())
    matrix = evaluated.matrix_world.copy()
    origin = tuple(matrix.translation)
    matrix.translation = (0, 0, 0)
    if not all(map(isfinite, origin)) or not abs(matrix.determinant()) > 1e-12:
        raise ValueError
    active = obj.data.layers.active
    active_name = active.name if active else None
    # Read only this frame, including held drawings. Do not consult multi-frame edit selection.
    rows = []
    count = strokes = 0
    for layer in evaluated.data.layers:
        if target == 'SURFACE' and layer.name != active_name:
            continue
        if layer.hide or layer.opacity <= 0:
            continue
        frame = layer.current_frame()
        if not frame or not frame.drawing:
            continue
        if layer.parent or (layer.use_masks and layer.mask_layers):
            raise ValueError
        transform = matrix @ layer.matrix_local
        drawing = frame.drawing
        strokes += len(drawing.strokes)
        if strokes > 4096:
            raise ValueError
        for stroke in drawing.strokes:
            if not _visible_style(evaluated, stroke):
                continue
            n = len(stroke.points)
            count += n
            if target == 'SURFACE' and (rows or stroke.cyclic or n > 2048):
                raise ValueError
            # DNA_curves_types.h: CURVE_TYPE_POLY == 1. Refuse handles, dots and collapsed segments.
            if stroke.curve_type != 1 or n < (3 if stroke.cyclic else 2) or count > 32768:
                raise ValueError
            points = []
            for p in stroke.points:
                co = tuple(transform @ p.position)
                if (not all(map(isfinite, co)) or not p.opacity > 0 or not p.radius > 0 or
                        (points and points[-1] == co)):
                    raise ValueError
                points.append(co)
            if stroke.cyclic and points[0] == points[-1]:
                raise ValueError
            rows.append((layer.name, frame.frame_number, stroke.cyclic, tuple(points)))
    if not rows:
        raise ValueError
    return (target, ctx.workspace.session_uid, ctx.scene.session_uid, ctx.space_data.as_pointer(),
            ctx.view_layer.active_layer_collection.as_pointer(), ctx.collection.session_uid,
            ctx.scene.frame_current_final, obj.session_uid, obj.data.session_uid, obj.name,
            origin, active_name, tuple(rows))


def _tube(ctx, curve, radius, resolution, caps):
    curve.bevel_mode = 'ROUND'
    curve.bevel_depth = radius
    curve.bevel_resolution = resolution
    curve.use_fill_caps = caps
    if curve.bevel_depth != radius:
        raise ValueError
    temp = bpy.data.objects.new(curve.name, curve)
    try:
        temp.hide_render = True
        ctx.collection.objects.link(temp)
        ctx.view_layer.update()
        graph = ctx.evaluated_depsgraph_get()
        return bpy.data.meshes.new_from_object(temp.evaluated_get(graph), depsgraph=graph)
    finally:
        bpy.data.objects.remove(temp, do_unlink=True)


def _publish(ctx, op, stamp):
    origin, active, all_rows = stamp[-3:]
    rows = [r for r in all_rows if not op.active_only or r[0] == active]
    mesh = op.target == 'MESH'
    if not rows:
        raise ValueError(_text(ctx, 'No visible strokes on the active layer.', '活动层没有可见笔画。'))
    if not isfinite(op.offset_x) or not isfinite(op.radius):
        raise ValueError
    obj, layer = ctx.active_object, ctx.view_layer
    name = obj.name + (' Tubes' if mesh else ' Strokes')
    curve = data = result = None
    done = False
    try:
        curve = bpy.data.curves.new(name, 'CURVE')
        curve.dimensions = '3D'
        for _, _, cyclic, points in rows:
            spline = curve.splines.new('POLY')
            spline.points.add(len(points) - 1)
            for p, co in zip(spline.points, points):
                p.co[:3] = co
                p.weight = 1.0
                p.radius = 1.0
            spline.use_cyclic_u = cyclic
        if mesh:
            data = _tube(ctx, curve, op.radius, op.resolution, op.caps)
            if (not data or not data.polygons or len(data.polygons) > 1_000_000 or
                    not all(isfinite(x) for v in data.vertices for x in v.co) or
                    not any(p.area > 0 for p in data.polygons)):
                raise ValueError
            data.name = name
        else:
            data = curve
        result = bpy.data.objects.new(name, data)
        result.hide_render = True
        location = Vector(origin)
        location.x += op.offset_x
        if not all(map(isfinite, location)):
            raise ValueError
        result.location = location
        ctx.collection.objects.link(result)
        layer.update()
        if (tuple(result.users_scene) != (ctx.scene,) or result not in ctx.selectable_objects or
                not result.visible_get(view_layer=layer, viewport=ctx.space_data) or
                result.matrix_world.translation != location):
            raise ValueError
        result.select_set(True, view_layer=layer)
        obj.select_set(False, view_layer=layer)
        layer.objects.active = result
        if layer.objects.active != result or tuple(ctx.selected_objects) != (result,):
            raise ValueError
        done = True
    finally:
        if not done:
            if result is not None:
                bpy.data.objects.remove(result, do_unlink=True)
            if mesh and data is not None and not data.users:
                bpy.data.meshes.remove(data)
            if layer.objects.get(obj.name) == obj:
                obj.select_set(True, view_layer=layer)
                layer.objects.active = obj
        if curve is not None and not curve.users:
            bpy.data.curves.remove(curve)


class GREASE_PENCIL_OT_axismeld_stroke_convert(bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_stroke_convert'
    bl_label = 'Convert Grease Pencil Strokes'
    bl_options = {'INTERNAL', 'UNDO'}

    target: EnumProperty(items=(('MESH', 'Tube Mesh', ''), ('CURVE', 'Poly Curve', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    active_only: BoolProperty(default=False, options={'SKIP_SAVE'})
    offset_x: FloatProperty(default=0, subtype='DISTANCE', unit='LENGTH', options={'SKIP_SAVE'})
    radius: FloatProperty(default=0.01, min=0.000001, max=1000, subtype='DISTANCE', unit='LENGTH',
                          precision=6, options={'SKIP_SAVE'})
    resolution: IntProperty(default=2, min=0, max=6, options={'SKIP_SAVE'})
    caps: BoolProperty(default=True, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._stamp = _read(context, self.target)
        except _ERRORS:
            return self._invalid(context)
        return context.window_manager.invoke_props_dialog(
            self, width=410, translate=False,
            title=(_text(context, 'Grease Pencil Strokes to Tube Mesh', '蜡笔笔画转管状网格') if self.target == 'MESH'
                   else _text(context, 'Grease Pencil Strokes to Poly Curve', '蜡笔笔画转折线曲线')))

    def draw(self, context):
        ui = self.layout
        ui.label(text=_text(context, 'Current frame · visible polylines only', '当前帧 · 仅可见折线笔画'), translate=False)
        ui.prop(self, 'active_only', text=_text(context, 'Active Layer Only', '仅活动层'), translate=False)
        ui.prop(self, 'offset_x', text=_text(context, 'World X Offset', '世界 X 偏移'), translate=False)
        if self.target == 'MESH':
            ui.prop(self, 'radius', text=_text(context, 'Constant Radius', '固定半径'), translate=False)
            ui.prop(self, 'resolution', text=_text(context, 'Bevel Resolution', '倒角分辨率'), translate=False)
            ui.prop(self, 'caps', text=_text(context, 'Cap Open Ends', '封闭开放端'), translate=False)
        ui.label(text=_text(context, 'Keep source. No materials or animation on the copy.',
                            '保留原件，副本不带材质或动画。'), icon='INFO', translate=False)
        ui.label(text=_text(context, 'Copy excluded from renders. Zero offset may overlap.',
                            '副本不参与渲染，零偏移可能重叠。'), translate=False)

    def _invalid(self, ctx):
        self.report({'WARNING'}, _text(ctx, 'Use visible, unmasked solid Grease Pencil polylines on simple layers.',
                                      '请使用普通图层上可见、无蒙版的蜡笔实线折线笔画。'))
        return {'CANCELLED'}

    def execute(self, context):
        try:
            if not self.show_options:
                _publish(context, self, _read(context, self.target))
                return {'FINISHED'}
            source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
            self._source = ''
            if not source:
                return {'CANCELLED'}
            with menubar_runtime._override(source):
                ctx = bpy.context
                current = _read(ctx, self.target)
                if current != self._stamp:
                    self.report({'WARNING'}, _text(ctx, 'Inputs changed. Reopen the options.',
                                                 '输入已改变，请重新打开选项。'))
                    return {'CANCELLED'}
                _publish(ctx, self, current)
            return {'FINISHED'}
        except _ERRORS as exc:
            if isinstance(exc, ValueError) and str(exc):
                self.report({'WARNING'}, str(exc))
                return {'CANCELLED'}
            return self._invalid(context)


COMMAND_POLLS = {key + suffix: partial(_allowed, target=target)
                 for key, target in ((MESH, 'MESH'), (CURVE, 'CURVE')) for suffix in ('', '.options')}
classes = (GREASE_PENCIL_OT_axismeld_stroke_convert,)
