# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Project selected legacy curve wires onto an isolated geometry-only mesh copy."""

from math import isfinite

import bpy
from bpy.props import BoolProperty

from . import menubar_runtime, object_retopology
from .cleanup_selection import _text


def _inputs(context):
    view, rv = context.space_data, context.region_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            not context.region or context.region.type != 'WINDOW' or not rv or rv.use_clip_planes or
            context.screen.is_animation_playing or not view.show_object_viewport_curve or
            not view.show_object_select_curve or context.scene.tool_settings.use_mesh_automerge):
        return None
    selected = tuple(context.selected_objects)
    if not 2 <= len(selected) <= 9 or context.view_layer.objects.active not in selected:
        return None
    meshes = [o for o in selected if o.type == 'MESH']
    if len(meshes) != 1 or not object_retopology.allowed(context, meshes[0]):
        return None
    target = meshes[0]
    curves = tuple(o for o in selected if o != target)
    for obj in selected:
        if (obj.mode != 'OBJECT' or obj.type not in {'MESH', 'CURVE'} or
                obj.instance_type != 'NONE' or obj.parent or obj.constraints or obj.hide_select or
                obj.modifiers or obj.data.shape_keys or
                any(not i.is_editable or i.library or i.override_library or i.animation_data for i in (obj, obj.data)) or
                not obj.visible_get(view_layer=context.view_layer, viewport=view)):
            return None
        if obj == target:
            continue
        data = obj.data
        if (data.dimensions != '3D' or not data.splines or data.bevel_object or data.bevel_depth or
                data.extrude or data.taper_object or data.offset or data.users != 1 or
                data.bevel_factor_start != 0 or data.bevel_factor_end != 1):
            return None
    return target, curves


def _projected(mesh, projection):
    points = []
    for v in mesh.vertices:
        x, y, z, w = projection @ v.co.to_4d()
        if not all(map(isfinite, (x, y, z, w))) or not -w < z < w:
            raise ValueError('Keep input geometry between the near and far clipping planes')
        points.append((x / w, y / w))
    return points


def _wire(curve, depsgraph, projection, remaining):
    total = 0
    for spline in curve.data.splines:
        points = spline.bezier_points if spline.type == 'BEZIER' else spline.points
        total += len(points) * (1 if spline.type == 'POLY' else max(1, spline.resolution_u))
        if (spline.hide or len(points) < 2 or total > remaining or
                (spline.type == 'NURBS' and len(points) < spline.order_u) or any(p.hide for p in points)):
            raise ValueError('Use simple visible curve splines within the sample limit')
    evaluated = curve.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        if not mesh or mesh.polygons or not mesh.edges or len(mesh.vertices) > remaining:
            raise ValueError('Expected evaluated wire curves with at most 4096 samples in total')
        points = _projected(mesh, projection @ curve.matrix_world)
        edges = tuple(tuple(edge.vertices) for edge in mesh.edges)
        if any(points[a] == points[b] for a, b in edges):
            raise ValueError('A curve segment collapses in the source view')
        return (curve.session_uid, curve.data.session_uid, tuple(map(tuple, curve.matrix_world)),
                edges, tuple(tuple(v.co) for v in mesh.vertices))
    finally:
        evaluated.to_mesh_clear()


def _capture(context):
    from .modeling_mesh_ops import _surface_snapshot
    pair = _inputs(context)
    if not pair:
        raise ValueError('Select one static mesh and one to eight visible 3D wire curves')
    target, curves = pair
    layer = context.view_layer
    if ({o for o in layer.objects if o.select_get(view_layer=layer)} != {target, *curves} or
            not {target, *curves}.issubset(context.selectable_objects) or
            any(o.mode == 'EDIT' for o in layer.objects)):
        raise ValueError('Unexpected hidden selection or another edit object')
    with context.temp_override(active_object=target):
        state, _ = _surface_snapshot(context)
    if not state:
        raise ValueError('Mesh exceeds the projection budget')
    rv = context.region_data
    projection = rv.perspective_matrix.copy()
    _projected(target.data, projection @ target.matrix_world)
    depsgraph = context.evaluated_depsgraph_get()
    wires, remaining = [], 4096
    for curve in curves:
        if not abs(curve.matrix_world.to_3x3().determinant()) > 1e-12:
            raise ValueError('Invalid curve transform')
        wire = _wire(curve, depsgraph, projection, remaining)
        wires.append(wire)
        remaining -= len(wire[-1])
    stamp = (state, tuple(wires), layer.objects.active.session_uid, context.space_data.as_pointer(),
             rv.view_perspective, tuple(map(tuple, projection)), context.region.width, context.region.height)
    return target, curves, stamp


def _cut(context, work, target, curves, through):
    layer = context.view_layer
    active = layer.objects.active
    selection_mode = tuple(context.tool_settings.mesh_select_mode)
    try:
        for obj in (target, *curves):
            obj.select_set(False, view_layer=layer)
        work.select_set(True, view_layer=layer)
        layer.objects.active = work
        if (context.active_object != work or context.object != work or
                tuple(context.selected_objects) != (work,) or
                bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT') != {'FINISHED'}):
            raise RuntimeError('Cannot isolate the projection copy for editing')
        layer.update()
        if context.edit_object != work or tuple(context.objects_in_mode) != (work,):
            raise RuntimeError('Expected exactly one editable projection copy')
        with context.temp_override(selected_objects=list(curves)):
            if bpy.ops.mesh.knife_project('EXEC_DEFAULT', False, cut_through=through) != {'FINISHED'}:
                raise RuntimeError('Knife Project did not finish')
    finally:
        if work.mode == 'EDIT':
            if (context.edit_object != work or tuple(context.objects_in_mode) != (work,) or
                    bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT') != {'FINISHED'}):
                raise RuntimeError('Cannot leave the projection copy safely')
        if tuple(context.tool_settings.mesh_select_mode) != selection_mode:
            context.tool_settings.mesh_select_mode = selection_mode
        work.select_set(False, view_layer=layer)
        for obj in (target, *curves):
            obj.select_set(True, view_layer=layer)
        layer.objects.active = active
        layer.update()


def _publish(context, target, curves, through, stamp):
    coords, polygons = object_retopology._geometry(target.data)
    mesh = bpy.data.meshes.new('Knife - ' + target.name)
    work = None
    published = False
    collection = context.collection
    try:
        mesh.from_pydata(coords, [], polygons)
        mesh.update()
        work = bpy.data.objects.new(mesh.name, mesh)
        work.matrix_world = target.matrix_world.copy()
        work.hide_render = True
        work.display_type = 'WIRE'
        work.show_all_edges = True
        collection.objects.link(work)
        context.view_layer.update()
        if (not work.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                tuple(work.users_scene) != (context.scene,) or work not in context.selectable_objects or
                any(abs(a - b) > 1e-5 * max(1.0, abs(b)) for row, source in
                    zip(work.matrix_world, target.matrix_world) for a, b in zip(row, source))):
            raise ValueError('Cannot create an independent visible copy in the active collection')
        _cut(context, work, target, curves, through)
        if len(mesh.polygons) <= len(polygons):
            raise ValueError('Projection did not split a face')
        object_retopology._geometry(mesh)
        if (work.data != mesh or mesh.users != 1 or tuple(work.users_collection) != (collection,) or
                _capture(context)[2] != stamp):
            raise ValueError('Projection source or result ownership changed')
        published = True
    finally:
        if not published:
            if work:
                if (work.mode != 'OBJECT' or work.data != mesh or work.users > 1 or
                        tuple(work.users_collection) not in ((), (collection,))):
                    raise RuntimeError('Projection copy retained because it is still edited or in use')
                bpy.data.objects.remove(work, do_unlink=True)
            if not mesh.users:
                bpy.data.meshes.remove(mesh, do_unlink=False)


class CURVE_OT_axismeld_split_projected_copy(bpy.types.Operator):
    bl_idname = 'curve.axismeld_split_projected_copy'
    bl_label = 'Split Mesh with Projected Curve on Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    cut_through: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _inputs(context) is not None

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            target, curves, self._stamp = _capture(context)
        except (ValueError, RuntimeError, ReferenceError, TypeError, ArithmeticError, MemoryError) as error:
            self.report({'WARNING'}, str(error) or 'Cannot capture projection')
            return {'CANCELLED'}
        self._target = target.name
        self._count = len(curves)
        self._view = context.region_data.view_perspective
        return context.window_manager.invoke_props_dialog(
            self, width=425, title=_text(context, 'Knife Project on Copy', '在副本上投影切割'),
            confirm_text=_text(context, 'Cut Copy', '切割副本'), translate=False)

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._target, icon='MESH_DATA', translate=False)
        mode = {'ORTHO': _text(context, 'Orthographic', '正交'),
                'PERSP': _text(context, 'Perspective', '透视'),
                'CAMERA': _text(context, 'Camera', '相机')}[self._view]
        ui.label(text=f"{mode} · {self._count} " + _text(context, 'curve(s)', '条曲线'),
                 icon='CURVE_DATA', translate=False)
        if self.show_options:
            ui.prop(self, 'cut_through', text=_text(context, 'Cut Through', '切穿背面'), translate=False)
        else:
            ui.label(text=_text(context, 'Visible target faces only', '仅切割目标的可见面'), translate=False)
        ui.label(text=_text(context, 'Overlaid wire copy · Geometry only · Render disabled',
                            '原位线框副本 · 仅几何 · 不参与渲染'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                target, curves, stamp = _capture(context)
                if stamp != self._stamp:
                    raise ValueError('Selection, geometry or projection view changed')
                _publish(context, target, curves, self.show_options and self.cut_through, stamp)
        except (ValueError, RuntimeError, ReferenceError, TypeError, ArithmeticError, MemoryError) as error:
            self.report({'WARNING'}, str(error) or 'Cannot complete Knife Project on a copy')
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (CURVE_OT_axismeld_split_projected_copy,)
