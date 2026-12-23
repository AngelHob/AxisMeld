# SPDX-License-Identifier: GPL-2.0-or-later
"""Freeze the evaluated points of one point cloud as an independent surface."""

from math import ceil, isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty

from . import menubar_runtime, set_management
from .cleanup_selection import _text
from .translations import iface


KEY = 'object.nparticle_to_polygons'
_MAX_POINTS = 32768
_WORK = 64000000
_SELECT = 'Select one visible local point cloud in Object Mode'
_LIMIT = 'Use a point cloud with 1 to 32,768 evaluated points'
_SCALE = 'Point coordinates or world scale exceed the safe conversion range'
_SIZE = 'Increase the radius or resolution to cover at least two voxels per radius'
_BUDGET = 'Reduce the resolution, radius or point count'
_STALE = 'Point cloud or frame changed. Reopen the command.'
_FAILED = 'Could not create a bounded surface from these points'
_ERRORS = (AttributeError, IndexError, KeyError, MemoryError, OverflowError, ReferenceError,
           RuntimeError, TypeError, ValueError)


def _source(ctx):
    if not getattr(bpy.app.build_options, 'openvdb', False):
        raise ValueError('OpenVDB is required for point cloud surfaces')
    scene, obj, view = ctx.scene, ctx.active_object, ctx.space_data
    prefs = ctx.preferences.edit
    if (ctx.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            not obj or obj.mode != 'OBJECT' or obj.type != 'POINTCLOUD' or obj.data.type != 'POINTS' or
            obj != ctx.view_layer.objects.active or tuple(ctx.selected_objects) != (obj,) or
            obj.hide_select or obj.display_type == 'BOUNDS' or obj.instance_type != 'NONE' or
            view.local_view or view.use_local_collections or not view.show_object_viewport_mesh or
            not view.show_object_select_mesh or not view.show_object_viewport_pointcloud or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=view) or
            ctx.screen.is_animation_playing or ctx.window_manager.is_interface_locked or
            not prefs.use_global_undo or not prefs.undo_steps or
            not all(set_management.writable(item) for item in (scene, obj, obj.data))):
        raise ValueError(_SELECT)
    graph = ctx.view_layer.depsgraph
    if (not graph or graph.mode != 'VIEWPORT' or
            graph.scene_eval.frame_current_final != scene.frame_current_final):
        raise ValueError(_STALE)
    evaluated = obj.evaluated_get(graph)
    if (not evaluated or not evaluated.is_evaluated or evaluated.original != obj or
            not evaluated.data or evaluated.data.type != 'POINTS'):
        raise ValueError(_SELECT)
    if not 0 < len(evaluated.data.points) <= _MAX_POINTS:
        raise ValueError(_LIMIT)
    return obj, evaluated


def available(context, command=KEY):
    if command != KEY:
        return False, _SELECT
    try:
        _source(context)
        return True, ''
    except ValueError as exc:
        return False, str(exc)
    except _ERRORS:
        return False, _SELECT


def _capture(ctx):
    import numpy as np

    obj, evaluated = _source(ctx)
    cloud = evaluated.data
    attr = cloud.attributes.get('position')
    if not attr or attr.domain != 'POINT' or attr.data_type != 'FLOAT_VECTOR':
        raise ValueError(_SELECT)
    raw = np.empty((len(cloud.points), 3), dtype=np.float32)
    attr.data.foreach_get('vector', raw.ravel())
    matrix = np.asarray(evaluated.matrix_world, dtype=np.float64)
    if not np.isfinite(raw).all() or not np.isfinite(matrix).all():
        raise ValueError(_SCALE)
    stamp = (ctx.workspace.session_uid, ctx.space_data.as_pointer(), ctx.scene.session_uid,
             ctx.scene.frame_current_final, obj.session_uid, obj.data.session_uid, obj.name,
             matrix.tobytes(), raw.tobytes())
    # Apply the linear transform before the translation, keeping distant origins out of the grid.
    points = raw @ matrix[:3, :3].T
    low, high = points.min(axis=0), points.max(axis=0)
    center = (low + high) * 0.5
    origin = center + matrix[:3, 3]
    diagonal = float(np.linalg.norm(high - low))
    if not isfinite(diagonal) or diagonal > 1e7 or np.abs(origin).max() > 1e7:
        raise ValueError(_SCALE)
    # Duplicates contribute identical spheres to the native distance field.
    unique = np.unique(points - center, axis=0)
    return stamp, unique, tuple(map(float, origin)), diagonal


def _grid(count, origin, diagonal, radius, amount, threshold):
    if (not isfinite(radius) or not 0.0 < radius <= 1e6 or not 32 <= amount <= 96 or
            not 0.05 <= threshold <= 0.95):
        raise ValueError(_SCALE)
    size = (diagonal + 2.0 * radius) / amount
    sphere = radius / size
    if sphere < 2.0:
        raise ValueError(_SIZE)
    if count * ceil(2.0 * sphere + 6.0) ** 3 > _WORK:
        raise ValueError(_BUDGET)
    if max(map(abs, origin)) + diagonal + radius > size * 2**20:
        raise ValueError(_SCALE)
    return size, sphere


def _nodes(tree, amount, sphere, threshold):
    for direction in ('INPUT', 'OUTPUT'):
        tree.interface.new_socket(name='Geometry', in_out=direction, socket_type='NodeSocketGeometry')
    source = tree.nodes.new('NodeGroupInput')
    volume = tree.nodes.new('GeometryNodePointsToVolume')
    surface = tree.nodes.new('GeometryNodeVolumeToMesh')
    output = tree.nodes.new('NodeGroupOutput')
    # The native defaults are Amount and Grid. The normalized cloud's extended
    # diagonal is exactly 'amount', i.e. a voxel is one unit in temporary space.
    volume.inputs['Density'].default_value = 1.0
    volume.inputs['Voxel Amount'].default_value = amount
    volume.inputs['Radius'].default_value = sphere
    surface.inputs['Threshold'].default_value = threshold
    tree.links.new(source.outputs[0], volume.inputs['Points'])
    tree.links.new(volume.outputs['Volume'], surface.inputs['Volume'])
    tree.links.new(surface.outputs['Mesh'], output.inputs[0])


class _Incomplete(RuntimeError):
    pass


def _publish(ctx, points, origin, size, sphere, op):
    import numpy as np

    name = ctx.active_object.name + ' Surface ' + str(ctx.scene.frame_current)
    raw = temp = tree = mesh = result = None
    done = False
    try:
        raw = bpy.data.meshes.new('Point Surface Input')
        raw.vertices.add(len(points))
        raw.vertices.foreach_set('co', np.ascontiguousarray(points / size, dtype=np.float32).ravel())
        raw.update()
        tree = bpy.data.node_groups.new('Point Surface', 'GeometryNodeTree')
        _nodes(tree, op.amount, sphere, op.threshold)
        temp = bpy.data.objects.new('Point Surface Input', raw)
        temp.hide_render = True
        temp.modifiers.new('Surface', 'NODES').node_group = tree
        ctx.scene.collection.objects.link(temp)
        graph = ctx.evaluated_depsgraph_get()
        evaluated = temp.evaluated_get(graph)
        if not evaluated.is_evaluated or evaluated.original != temp:
            raise ValueError(_FAILED)
        data = evaluated.data
        if not data.polygons:
            raise ValueError(_FAILED)
        if len(data.polygons) > 500000 or len(data.vertices) > 600000 or len(data.loops) > 2000000:
            raise ValueError(_BUDGET)
        mesh = bpy.data.meshes.new_from_object(evaluated, preserve_all_data_layers=False)
        if not mesh or not mesh.polygons:
            raise ValueError(_FAILED)
        coords = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
        mesh.vertices.foreach_get('co', coords)
        if not np.isfinite(coords).all() or np.abs(coords).max() > op.amount + 4:
            raise ValueError(_FAILED)
        coords *= size
        mesh.vertices.foreach_set('co', coords)
        mesh.update()
        mesh.name = name
        result = bpy.data.objects.new(name, mesh)
        result.location = origin
        result.hide_render = not op.render_copy
        ctx.scene.collection.objects.link(result)
        done = True
    finally:
        # The source and its modifiers are never passed to any remove operation.
        failed = False
        for collection, item in ((bpy.data.objects, temp), (bpy.data.node_groups, tree),
                                 (bpy.data.meshes, raw), (bpy.data.objects, None if done else result),
                                 (bpy.data.meshes, None if done else mesh)):
            if item is None:
                continue
            try:
                if item is temp or item is result:
                    collection.remove(item, do_unlink=True)
                elif not item.users:
                    collection.remove(item)
                else:
                    failed = True
            except _ERRORS:
                failed = True
        if failed:
            raise _Incomplete


class OBJECT_OT_axismeld_point_mesh(bpy.types.Operator):
    bl_idname = 'object.axismeld_point_mesh'
    bl_label = 'Point Cloud to Surface Mesh Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    radius: FloatProperty(subtype='DISTANCE', min=1e-6, max=1e6, default=0.1,
                          precision=5, options={'SKIP_SAVE'})
    amount: IntProperty(min=32, max=96, default=64, options={'SKIP_SAVE'})
    threshold: FloatProperty(min=0.05, max=0.95, default=0.5, options={'SKIP_SAVE'})
    render_copy: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, points, self._origin, self._diagonal = _capture(context)
            self._count = len(points)
            self.radius = max(1e-6, self._diagonal / 24.0) if self._diagonal else 0.1
            self._name = context.active_object.name
            self._frame = context.scene.frame_current_final
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _FAILED))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=_text(context, self.bl_label, '点云转表面网格副本'),
            confirm_text=_text(context, 'Create Copy', '创建副本'), translate=False)

    def check(self, context):
        return True

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._name, icon='POINTCLOUD_DATA', translate=False)
        frame, count = self._frame, self._count
        layout.label(text=_text(context, f'Frame {frame:g} · {count:,} distinct positions',
                                f'第 {frame:g} 帧 · {count:,} 个不同点位'), translate=False)
        layout.prop(self, 'radius', text=_text(context, 'Uniform World Radius', '统一世界半径'), translate=False)
        layout.prop(self, 'amount', text=_text(context, 'Diagonal Voxels', '对角线体素数'), translate=False)
        layout.prop(self, 'threshold', text=_text(context, 'Density Threshold', '密度阈值'), translate=False)
        layout.prop(self, 'render_copy', text=_text(context, 'Include Copy in Renders', '副本参与渲染'),
                    translate=False)
        layout.label(text=_text(context, 'Keep source. Static surface in the scene root.',
                                '保留原件，在场景根集合生成静态表面。'), icon='INFO', translate=False)
        layout.label(text=_text(context, 'Point positions only. No instances or materials.',
                                '只取点位，不复制实例、逐点属性或材质。'), translate=False)
        try:
            _grid(count, self._origin, self._diagonal, self.radius, self.amount, self.threshold)
        except ValueError as exc:
            layout.label(text=iface(str(exc)), icon='ERROR', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, points, origin, diagonal = _capture(ctx)
                if stamp != self._stamp:
                    raise ValueError(_STALE)
                size, sphere = _grid(len(points), origin, diagonal, self.radius, self.amount, self.threshold)
                _publish(ctx, points, origin, size, sphere, self)
        except _Incomplete:
            self.report({'ERROR'}, _text(context, 'Incomplete cleanup. Undo this operation.',
                                         '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _FAILED))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {KEY: lambda context: available(context)[0]}
classes = (OBJECT_OT_axismeld_point_mesh,)
