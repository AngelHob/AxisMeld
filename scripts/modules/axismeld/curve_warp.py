# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Align a centered mesh copy to a separate, editable native Curve path."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty
from mathutils import Matrix, Vector

from . import menubar_runtime, wire_rest


def _targets(context):
    obj = context.active_object
    view = context.space_data
    selected = context.selected_objects
    if (not obj or context.screen.is_animation_playing or not context.preferences.edit.use_global_undo or
            not context.preferences.edit.undo_steps or context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            len(selected) != 2 or obj not in selected or obj.type != 'MESH'):
        return None
    path = next(item for item in selected if item != obj)
    layer = context.view_layer.active_layer_collection
    collection = layer.collection
    if (path.type != 'CURVE' or not context.scene.is_editable or view.use_local_collections or
            not layer.visible_get() or not collection.is_editable or
            collection.library or collection.override_library or collection.hide_select or
            not 3 <= len(obj.data.vertices) <= 65536 or not 3 <= len(obj.data.loops) <= 262144 or
            len(obj.data.edges) > 262144 or len(path.data.splines) != 1):
        return None
    for item in (obj, path):
        basis = item.matrix_world.to_3x3()
        if (not wire_rest._static(item) or item.modifiers or not basis.is_orthogonal_axis_vectors or
                any(s <= 1e-6 or s >= 1e6 for s in basis.to_scale()) or
                any(not isfinite(v) for row in item.matrix_world for v in row) or
                not basis.determinant() > 0 or not item.visible_get(view_layer=context.view_layer, viewport=view)):
            return None
    spline = path.data.splines[0]
    if (spline.type not in {'POLY', 'BEZIER', 'NURBS'} or spline.use_cyclic_u or
            not 2 <= len(_points(spline)) <= 1024 or
            (spline.type == 'NURBS' and not spline.use_endpoint_u)):
        return None
    return obj, path


def _points(spline):
    return spline.bezier_points if spline.type == 'BEZIER' else spline.points


def _profile(path):
    data = path.data
    spline = data.splines[0]
    if spline.type != 'BEZIER':
        return wire_rest._curve(path)
    if (spline.hide or data.dimensions != '3D' or data.taper_object or data.bevel_object or
            data.bevel_depth or data.extrude or data.offset or any(p.hide for p in spline.bezier_points)):
        return None
    controls = tuple((*p.co, *p.handle_left, *p.handle_right, p.tilt, p.radius)
                     for p in spline.bezier_points)
    if any(not isfinite(v) for point in controls for v in point):
        return None
    return (spline.type, controls, tuple((p.handle_left_type, p.handle_right_type) for p in spline.bezier_points),
            data.resolution_u, spline.resolution_u, spline.tilt_interpolation, data.twist_mode, data.twist_smooth,
            tuple(map(tuple, path.matrix_world)))


def _mesh_data_allowed(obj):
    # A geometry preview must not acquire ownership of a source's tracked component sets.
    return (all(slot.link == 'DATA' for slot in obj.material_slots) and
            not any(a.name.startswith('.axm_') for a in obj.data.attributes) and
            not any(k.startswith(('_axismeld_', '.axm_', 'axismeld_')) for k in obj.data.keys()))


def _scale(obj):
    return Matrix.Diagonal((*obj.matrix_world.to_scale(), 1.0))


def _snapshot(context):
    pair = _targets(context)
    if not pair:
        return None
    obj, path = pair
    data = obj.data
    profile = _profile(path)
    if not profile or path.data.bevel_factor_start != 0 or path.data.bevel_factor_end != 1:
        return None
    spline = path.data.splines[0]
    scale = _scale(path)
    coords = [scale @ Vector(p.co[:3]) for p in _points(spline)]
    directions = [b - a for a, b in zip(coords, coords[1:])]
    if (any(not 1e-6 < d.length < 1e7 for d in directions) or
            any(a.normalized().dot(b.normalized()) < -0.99999 for a, b in zip(directions, directions[1:]))):
        return None
    length = spline.calc_length()
    if not 1e-6 < length < 1e7:
        return None
    if (any(v.hide or not all(map(isfinite, v.co)) for v in data.vertices) or
            any(e.hide or e.is_loose for e in data.edges) or
            any(f.hide or not f.area > 1e-12 for f in data.polygons)):
        return None
    space = _scale(obj)
    vertices = tuple(tuple(space @ v.co) for v in data.vertices)
    faces = tuple(tuple(f.vertices) for f in data.polygons)
    if len({i for face in faces for i in face}) != len(vertices):
        return None
    lo = Vector(tuple(min(v[k] for v in vertices) for k in range(3)))
    hi = Vector(tuple(max(v[k] for v in vertices) for k in range(3)))
    extents = hi - lo
    if not 1e-6 < max(extents) < 1e7:
        return None
    stamp = (context.scene.session_uid, context.view_layer.as_pointer(),
             context.view_layer.active_layer_collection.as_pointer(), obj.session_uid, data.session_uid,
             path.session_uid, path.data.session_uid, tuple(map(tuple, obj.matrix_world)), profile)
    return stamp, vertices, faces, tuple((hi + lo) * 0.5), tuple(extents), _mesh_data_allowed(obj)


class _PathTooShort(ValueError):
    pass


def _create(context, snapshot, axis, flip, keep_length):
    _stamp, vertices, faces, center, extents, keep_data = snapshot
    obj, path = _targets(context)
    layer = context.view_layer
    collection = layer.active_layer_collection.collection
    mesh = curve = guide = result = None
    try:
        mid = Vector(center)
        if keep_data:
            mesh = obj.data.copy()
            mesh.name = 'Curve Warp'
            mesh.transform(Matrix.Translation(-mid) @ _scale(obj))
        else:
            mesh = bpy.data.meshes.new('Curve Warp')
            mesh.from_pydata([Vector(v) - mid for v in vertices], [], faces)
        mesh.update()
        curve = path.data.copy()
        curve.name = 'Curve Warp Guide'
        spline = curve.splines[0]
        size = path.matrix_world.to_scale()
        if spline.type == 'BEZIER' and max(size) - min(size) > 1e-6:
            # Transform the original cubic handles too, without automatic re-fitting.
            for point in spline.bezier_points:
                point.handle_left_type = point.handle_right_type = 'FREE'
        curve.transform(_scale(path))
        length = spline.calc_length()
        if not 1e-6 < length < 1e7:
            raise ValueError
        if keep_length and extents['XYZ'.index(axis)] > length + 1e-6:
            raise _PathTooShort
        curve.use_path = True
        curve.use_deform_bounds = True
        curve.use_stretch = not keep_length
        curve.use_radius = False
        guide = bpy.data.objects.new('Curve Warp Guide', curve)
        result = bpy.data.objects.new('Curve Warp', mesh)
        for item in (guide, result):
            item.hide_render = True
            item.matrix_world = path.matrix_world.normalized()
            collection.objects.link(item)
        guide.display_type = 'WIRE'
        guide.show_in_front = True
        modifier = result.modifiers.new('Curve Warp', 'CURVE')
        modifier.object = guide
        modifier.deform_axis = ('NEG_' if flip else 'POS_') + axis
        layer.update()
        if any(not item.visible_get(view_layer=layer, viewport=context.space_data) or
               item not in context.selectable_objects for item in (guide, result)):
            raise ValueError
        evaluated = result.evaluated_get(context.evaluated_depsgraph_get()).data
        if (len(evaluated.vertices) != len(vertices) or
                any(not all(map(isfinite, v.co)) for v in evaluated.vertices) or
                any(not f.area > 1e-12 for f in evaluated.polygons)):
            raise ValueError
    except Exception:
        for item in (result, guide):
            if item is not None:
                bpy.data.objects.remove(item, do_unlink=True)
        if mesh is not None and not mesh.users:
            bpy.data.meshes.remove(mesh)
        if curve is not None and not curve.users:
            bpy.data.curves.remove(curve)
        raise


class CURVE_OT_axismeld_curve_warp_copy(bpy.types.Operator):
    bl_idname = 'curve.axismeld_curve_warp_copy'
    bl_label = 'Curve Warp on Copies'
    bl_options = {'INTERNAL', 'UNDO'}

    axis: EnumProperty(items=(('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', '')), options={'SKIP_SAVE'})
    flip: BoolProperty(options={'SKIP_SAVE'})
    keep_length: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(_targets(context))

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        self._source = menubar_runtime.source_token(context)
        self._initial = _snapshot(context)
        if not self._source or not self._initial:
            self.report({'WARNING'}, _t(context, 'Use valid faces and an open 3D poly, Bezier or endpoint NURBS path',
                                        '请使用有效网格面和单条开放的三维折线、贝塞尔或端点 NURBS 路径'))
            return {'CANCELLED'}
        if not self.properties.is_property_set('axis'):
            self.axis = 'XYZ'[max(range(3), key=self._initial[-2].__getitem__)]
        self._names = tuple(item.name for item in _targets(context))
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=_t(context, self.bl_label, '曲线扭曲副本'), translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.label(text=self._names[0], icon='MESH_DATA', translate=False)
        layout.label(text=self._names[1], icon='CURVE_DATA', translate=False)
        layout.prop(self, 'axis', text=_t(context, 'Mesh Axis', '网格局部轴'), expand=True, translate=False)
        layout.prop(self, 'flip', text=_t(context, 'Flip Axis', '翻转轴向'), translate=False)
        layout.prop(self, 'keep_length', text=_t(context, 'Keep Axial Length', '保持轴向长度'), translate=False)
        layout.label(text=_t(context, 'Centered geometry and editable guide copies. Viewport only.',
                             '生成居中的几何副本和可编辑路径副本，仅在视图区显示。'), translate=False)
        if self._initial[-1]:
            layout.label(text=_t(context, 'Keep mesh attributes and materials. Subdivide long faces first.',
                                 '保留网格属性和材质。长面请先细分。'), translate=False)
        else:
            layout.label(text=_t(context, 'Tracked mesh or object material override. Geometry only.',
                                 '含追踪数据或物体材质覆盖，仅复制几何。'), icon='INFO', translate=False)

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            snapshot = _snapshot(bpy.context)
            if not snapshot or snapshot != self._initial:
                self.report({'WARNING'}, _t(context, 'Selection or geometry changed', '选择或几何已变化'))
                return {'CANCELLED'}
            extent = snapshot[-2]['XYZ'.index(self.axis)]
            if extent <= 1e-6:
                self.report({'WARNING'}, _t(context, 'Choose a non-flat axis that fits the path',
                                            '请选有长度的轴，保持长度时网格不能比路径长'))
                return {'CANCELLED'}
            try:
                _create(bpy.context, snapshot, self.axis, self.flip, self.keep_length)
            except _PathTooShort:
                self.report({'WARNING'}, _t(context, 'Mesh axis is longer than the guide', '网格轴向长度超过路径长度'))
                return {'CANCELLED'}
            except (RuntimeError, ValueError, ReferenceError, TypeError, AttributeError, OverflowError):
                self.report({'WARNING'}, _t(context, 'Could not create a valid curve warp preview',
                                            '无法创建有效的曲线扭曲预览'))
                return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {'deform.curve_warp': lambda context: bool(_targets(context))}
classes = (CURVE_OT_axismeld_curve_warp_copy,)
