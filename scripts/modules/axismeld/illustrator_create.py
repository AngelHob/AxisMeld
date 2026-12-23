# SPDX-FileCopyrightText: 2026 AxisMeld Contributors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create an editable curve or a beveled mesh per Illustrator 8 compound path."""

import math
import os
from pathlib import Path

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from mathutils import Vector

from .custom_axis import text
from .free_image_plane import local_input_stamp


_ERRORS = (ArithmeticError, AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OSError)
_TYPES = ('.ai', '.eps')


def _allowed(context):
    view = context.space_data
    scene, collection = context.scene, context.collection
    layer = context.view_layer.active_layer_collection
    return bool(
        os.name == 'nt' and context.mode == 'OBJECT' and context.area and context.area.type == 'VIEW_3D' and
        context.region and context.region.type == 'WINDOW' and context.region_data and
        not view.use_local_collections and scene.is_editable and not scene.library and not scene.override_library and
        collection and collection.is_editable and not collection.library and not collection.override_library and
        not collection.hide_viewport and not collection.hide_select and
        layer and layer.collection == collection and layer.visible_get())


def _stamp(context):
    from . import menubar_runtime
    if not _allowed(context):
        return None
    source = menubar_runtime.source_token(context)
    if not source:
        return None
    collection = context.collection
    if collection != context.scene.collection:
        if any(collection in scene.collection.children_recursive
               for scene in bpy.data.scenes if scene != context.scene):
            return None
        if any(obj.instance_collection and (obj.instance_collection == collection or
               collection in obj.instance_collection.children_recursive) for obj in bpy.data.objects):
            return None
    return (source, context.workspace.session_uid, context.space_data.as_pointer(),
            context.view_layer.active_layer_collection.as_pointer(), collection.session_uid,
            bool(context.space_data.local_view), context.scene.unit_settings.scale_length)


def _point_bounds(paths):
    # Include extrema rather than outer handles. The width control should measure
    # the drawn artwork even when the handles extend far outside it.
    lo = [math.inf, math.inf]
    hi = [-math.inf, -math.inf]
    for path in paths:
        for subpath in path.subpaths:
            for seg in subpath.segments:
                for axis in (0, 1):
                    a, d = seg[1][axis], seg[2][axis]
                    lo[axis] = min(a, d, lo[axis])
                    hi[axis] = max(a, d, hi[axis])
                    if seg[0] != 'B':
                        continue
                    b, c = seg[3][axis], seg[4][axis]
                    p, q, r = d - 3 * c + 3 * b - a, 2 * (a - 2 * b + c), b - a
                    if abs(p) <= 1.0e-12:
                        roots = (-r / q,) if abs(q) > 1.0e-12 else ()
                    else:
                        discr = q * q - 4 * p * r
                        if discr < 0:
                            continue
                        h = math.sqrt(discr)
                        roots = ((-q + h) / (2 * p), (-q - h) / (2 * p))
                    for t in roots:
                        if 0.0 < t < 1.0:
                            u = 1.0 - t
                            value = u**3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t**3 * d
                            lo[axis] = min(lo[axis], value)
                            hi[axis] = max(hi[axis], value)
    return lo, hi


def _closed(segments):
    return segments[0][1] == segments[-1][2]


def _add_spline(curve, subpath, origin, scale):
    def position(point):
        return Vector(((point[0] - origin[0]) * scale, (point[1] - origin[1]) * scale, 0.0))

    segments = subpath.segments
    closed = _closed(segments)
    count = len(segments) + int(not closed)
    if count < 2:
        raise ValueError('Degenerate contour')
    spline = curve.splines.new('BEZIER')
    spline.use_cyclic_u = closed
    points = spline.bezier_points
    points.add(count - 1)
    for i, point in enumerate(points):
        vertex = segments[i][1] if i < len(segments) else segments[-1][2]
        point.co = position(vertex)
        point.handle_left_type = point.handle_right_type = 'FREE'
        point.handle_left = point.co
        point.handle_right = point.co
        point.radius = 1.0
    for i, seg in enumerate(segments):
        left, right = points[i], points[(i + 1) % count]
        if seg[0] == 'B':
            left.handle_right = position(seg[3])
            right.handle_left = position(seg[4])
        else:
            left.handle_right = left.co.lerp(right.co, 1 / 3)
            right.handle_left = left.co.lerp(right.co, 1 / 3)


class _Import:
    def __init__(self, context):
        self.context = context
        self.selected = tuple(context.selected_objects)
        self.active = context.view_layer.objects.active
        self.objects = []
        self.data = []

    def link(self, name, data):
        obj = bpy.data.objects.new(name, data)
        self.objects.append(obj)
        self.context.collection.objects.link(obj)
        if self.context.space_data.local_view:
            obj.local_view_set(self.context.space_data, True)
        return obj

    def clear(self):
        for obj in reversed(self.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        for group, data in reversed(self.data):
            if not data.users:
                group.remove(data, do_unlink=False)
        for obj in self.selected:
            obj.select_set(True)
        self.context.view_layer.objects.active = self.active

    def create(self, op, paths):
        context = self.context
        bevel = op.output == 'BEVEL'
        lo, hi = _point_bounds(paths)
        origin = [(a + b) * 0.5 for a, b in zip(lo, hi)] if op.center else (0, 0)
        if op.width:
            if hi[0] - lo[0] <= 1.0e-10:
                raise ValueError('Artwork has no width')
            scale = op.width / (hi[0] - lo[0])
        else:
            scale = 0.0254 / (72 * context.scene.unit_settings.scale_length)
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError('Invalid artwork scale')
        name = Path(op.filepath).stem
        curves = []
        for path in paths:
            curve = bpy.data.curves.new(name, 'CURVE')
            self.data.append((bpy.data.curves, curve))
            curve.dimensions = '2D' if bevel else '3D'
            curve.resolution_u = op.resolution
            if bevel:
                curve.fill_mode = 'BOTH'
                curve.extrude = op.depth * 0.5
                curve.bevel_resolution = op.bevel_segments
                curve.bevel_depth = op.bevel
            for sub in path.subpaths:
                _add_spline(curve, sub, origin, scale)
            curves.append(self.link(name, curve))
        if bevel:
            # Evaluate all profiles as a group before modifying the scene again.
            depsgraph = context.evaluated_depsgraph_get()
            meshes = []
            for source in curves:
                evaluated = source.evaluated_get(depsgraph)
                mesh = bpy.data.meshes.new_from_object(evaluated, depsgraph=depsgraph)
                if mesh is None:
                    raise ValueError('No mesh')
                self.data.append((bpy.data.meshes, mesh))
                if not mesh.polygons:
                    raise ValueError('Empty bevel')
                meshes.append(mesh)
            for source in reversed(curves):
                self.objects.pop()
                bpy.data.objects.remove(source, do_unlink=True)
            curves.clear()
            for mesh in meshes:
                self.link(name, mesh)
            for index in reversed(range(len(meshes))):
                group, curve = self.data[index]
                group.remove(curve, do_unlink=False)
                del self.data[index]
        context.view_layer.update()
        for obj in self.selected:
            obj.select_set(False)
        for obj in self.objects:
            if not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data):
                raise ValueError('New objects are hidden')
            obj.select_set(True)
        context.view_layer.objects.active = self.objects[-1]


class CURVE_OT_axismeld_illustrator_object(bpy.types.Operator):
    bl_idname = 'curve.axismeld_illustrator_object'
    bl_label = 'Illustrator 8 Object'
    bl_options = {'INTERNAL', 'UNDO'}

    filepath: StringProperty(subtype='FILE_PATH', options={'SKIP_SAVE', 'HIDDEN'})
    filter_glob: StringProperty(default='*.ai;*.eps', options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(options={'SKIP_SAVE'})
    output: EnumProperty(items=(('CURVE', 'Curves', ''), ('BEVEL', 'Beveled Mesh', '')),
                         default='CURVE', options={'SKIP_SAVE'})
    width: FloatProperty(subtype='DISTANCE', min=0, max=1.0e5, default=0, options={'SKIP_SAVE'})
    center: BoolProperty(default=True, options={'SKIP_SAVE'})
    resolution: IntProperty(default=12, min=1, max=64, options={'SKIP_SAVE'})
    depth: FloatProperty(subtype='DISTANCE', default=0.01, min=0.0, max=10000.0, options={'SKIP_SAVE'})
    bevel: FloatProperty(subtype='DISTANCE', default=0.001, min=0.0, max=1000.0, options={'SKIP_SAVE'})
    bevel_segments: IntProperty(default=3, min=0, max=16, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _allowed(context)

    def invoke(self, context, event):
        self._stamp = _stamp(context)
        if not self._stamp:
            self.report({'WARNING'}, text(context, 'Choose an independent writable collection',
                                         '请选择独立可写的集合'))
            return {'CANCELLED'}
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def draw(self, context):
        layout = self.layout
        layout.label(text=text(context, 'Illustrator 8 paths (.ai, .eps)', 'Illustrator 8 路径（.ai、.eps）'),
                     translate=False, icon='CURVE_BEZCURVE')
        layout.prop(self, 'show_options', text=text(context, 'Options', '选项'), translate=False,
                    icon='TRIA_DOWN' if self.show_options else 'TRIA_RIGHT', emboss=False)
        if not self.show_options:
            return
        layout.use_property_split = True
        for key, en, zh in (
                ('output', 'Type', '类型'), ('center', 'Center Artwork', '图稿居中'),
                ('width', 'Width', '宽度'), ('resolution', 'Curve Resolution', '曲线分辨率')):
            layout.prop(self, key, text=text(context, en, zh), translate=False)
        if not self.width:
            layout.label(text=text(context, 'Original size (72 pt/in)', '使用图稿原尺寸（72 点/英寸）'),
                         translate=False)
        if self.output == 'BEVEL':
            for key, en, zh in (('depth', 'Extrude Depth', '挤出深度'), ('bevel', 'Bevel Radius', '倒角半径'),
                                ('bevel_segments', 'Bevel Resolution', '倒角分辨率')):
                layout.prop(self, key, text=text(context, en, zh), translate=False)
            layout.label(text=text(context, 'Closed outlines only', '倒角仅支持闭合轮廓'), translate=False)

    def execute(self, context):
        from . import menubar_runtime
        stamp = getattr(self, '_stamp', None)
        source = menubar_runtime._from_token(context, stamp[0], True) if stamp else None
        if source:
            with menubar_runtime._override(source):
                if _stamp(bpy.context) == stamp:
                    return self._read(bpy.context)
        self.report({'WARNING'}, text(context, 'The destination view or collection changed',
                                     '目标视图或集合已改变，请重新打开'))
        return {'CANCELLED'}

    def _read(self, context):
        from . import illustrator_paths
        bevel = self.output == 'BEVEL'
        space = context.space_data
        if not (space.show_object_viewport_mesh and space.show_object_select_mesh if bevel else
                space.show_object_viewport_curve and space.show_object_select_curve):
            self.report({'WARNING'}, text(context, 'Enable display and selection of the output type',
                                         '请在当前视图启用目标类型的显示和选择'))
            return {'CANCELLED'}
        try:
            before = local_input_stamp(self.filepath, _TYPES)
            with open(self.filepath, 'rb') as stream:
                paths = illustrator_paths.parse(stream.read(illustrator_paths.MAX_BYTES + 1))
            if before != local_input_stamp(self.filepath, _TYPES) or _stamp(context) != self._stamp:
                raise ValueError('Changed source')
        except illustrator_paths.IllustratorFormatError:
            self.report({'WARNING'}, text(context, 'Outline text, expand masks and save as Illustrator 8 AI or EPS',
                                         '请将文字转轮廓，展开蒙版并另存为 Illustrator 8 AI 或 EPS'))
            return {'CANCELLED'}
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Choose a local Illustrator 8 file with complete paths (16 MiB max)',
                                         '请选择包含完整路径的本地 Illustrator 8 文件（不超过 16 MiB）'))
            return {'CANCELLED'}
        contours = [sub.segments for path in paths for sub in path.subpaths]
        if bevel and not all(_closed(segments) for segments in contours):
            self.report({'WARNING'}, text(context, 'Use Curves for open paths, or close the contours first',
                                         '存在开放路径，请选择曲线输出或先闭合轮廓'))
            return {'CANCELLED'}
        estimate = sum(map(len, contours)) * self.resolution
        if bevel:
            estimate *= 4 + 2 * (self.bevel_segments + 1)
        if estimate > 4000000:
            self.report({'WARNING'}, text(context, 'Reduce curve or bevel resolution', '请降低曲线或倒角分辨率'))
            return {'CANCELLED'}
        operation = _Import(context)
        try:
            operation.create(self, paths)
        except _ERRORS:
            try:
                operation.clear()
            except _ERRORS:
                self.report({'ERROR'}, text(context, 'Incomplete cleanup. Undo this import.',
                                            '清理未完成，请撤销本次导入。'))
                return {'FINISHED'}
            self.report({'WARNING'}, text(context, 'No usable geometry. Check the outlines and dimensions.',
                                         '未生成可用几何体，请检查轮廓与尺寸。'))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {key: _allowed for key in ('object.create_illustrator', 'object.create_illustrator.options')}
classes = (CURVE_OT_axismeld_illustrator_object,)
