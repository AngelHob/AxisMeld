# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Live point-cloud distribution, independent of the regular XY array."""

from hashlib import sha256
from math import isfinite

import bpy

from . import context_view, menubar_runtime, set_management, shape_bake
from .cleanup_selection import _text
from .commands import PRESET_NAME
from .translations import iface


KEY = 'mash.distribute_on_points'
_MAX = 4096
_BUDGET = 4_000_000
_SELECT = 'Select one local mesh and one local point cloud without modifiers or instancing'
_LIMIT = 'Use 1 to 4,096 points and at most 4 million mesh vertices, edges and corners across instances'
_RANGE = 'Use finite coordinates, nonsingular transforms and a mesh without shear'
_STALE = 'The mesh, point cloud or view changed. Reopen the command.'
_FAILED = 'Could not create the point cloud distribution'
_ERRORS = (AttributeError, IndexError, KeyError, MemoryError, OverflowError, ReferenceError,
           RuntimeError, TypeError, ValueError)


def _capture(ctx, key, *, full=False):
    from bl_ui.space_axismeld_layout import is_maya_panel

    view, layer, scene = ctx.space_data, ctx.view_layer, ctx.scene
    prefs = ctx.preferences.edit
    if (key != KEY or ctx.area.type != 'VIEW_3D' or ctx.region.type != 'WINDOW' or
            ctx.area.spaces.active != view or not is_maya_panel(ctx) or
            ctx.window_manager.keyconfigs.active.name != PRESET_NAME or ctx.mode != 'OBJECT' or
            ctx.screen.is_animation_playing or ctx.window_manager.is_interface_locked or
            not prefs.use_global_undo or not prefs.undo_steps or not set_management.writable(scene) or
            view.local_view or view.use_local_collections or not view.show_object_viewport_mesh or
            not view.show_object_select_mesh or not view.show_object_viewport_pointcloud or
            not view.show_object_select_pointcloud):
        raise ValueError(_SELECT)
    selected = tuple(ctx.selected_objects)
    if (len(selected) != 2 or {ob.type for ob in selected} != {'MESH', 'POINTCLOUD'} or
            ctx.active_object not in selected or layer.objects.active != ctx.active_object):
        raise ValueError(_SELECT)
    prototype, cloud = sorted(selected, key=lambda ob: ob.type)
    if (cloud.data.type != 'POINTS' or prototype.data.shape_keys or
            any(slot.link == 'OBJECT' for slot in prototype.material_slots)):
        raise ValueError(_SELECT)
    graph = layer.depsgraph
    if (not graph or graph.mode != 'VIEWPORT' or
            graph.scene_eval.frame_current_final != scene.frame_current_final):
        raise ValueError(_STALE)
    ids, sources = [], []
    for obj in (prototype, cloud):
        if (obj.mode != 'OBJECT' or obj.hide_select or obj.display_type == 'BOUNDS' or
                obj.is_evaluated or obj.instance_type != 'NONE' or obj.is_instancer or obj.modifiers or
                not obj.visible_get(view_layer=layer, viewport=view) or context_view.camera_hidden(ctx, obj) or
                not all(set_management.writable(item) for item in (obj, obj.data))):
            raise ValueError(_SELECT)
        evaluated = obj.evaluated_get(graph)
        if not evaluated or not evaluated.is_evaluated or evaluated.original != obj or not evaluated.data:
            raise ValueError(_STALE)
        matrix = evaluated.matrix_world
        values = tuple(v for row in matrix for v in row)
        linear = matrix.to_3x3()
        if (not all(isfinite(v) for v in values) or not linear.determinant() or
                (obj == prototype and not linear.is_orthogonal_axis_vectors)):
            raise ValueError(_RANGE)
        ids.append((obj.session_uid, obj.data.session_uid, obj.name, values))
        sources.append(evaluated)

    mesh, points = (ob.data for ob in sources)
    if not mesh.vertices or points.type != 'POINTS':
        raise ValueError(_SELECT)
    count = len(points.points)
    size = len(mesh.vertices), len(mesh.edges), len(mesh.loops)
    if not 1 <= count <= _MAX or count * sum(size) > _BUDGET:
        raise ValueError(_LIMIT)
    stamp = (key, ctx.workspace.session_uid, layer.as_pointer(), view.as_pointer(), scene.session_uid,
             scene.frame_current_final, ctx.active_object.session_uid, tuple(ids), size, count)
    if full:
        if any(obj not in ctx.selectable_objects for obj in selected):
            raise ValueError(_SELECT)
        stamp += (_geometry(*sources),)
    return stamp, prototype, cloud, count


def _geometry(prototype, cloud):
    import numpy as np

    mesh, data = prototype.data, cloud.data
    attr = data.attributes.get('position')
    if not attr or attr.domain != 'POINT' or attr.data_type != 'FLOAT_VECTOR':
        raise ValueError(_SELECT)
    digest = sha256()
    for obj, items, field in ((prototype, mesh.vertices, 'co'), (cloud, attr.data, 'vector')):
        coords = shape_bake._array(items, field, 3, 'float32')
        matrix = np.asarray(obj.matrix_world, dtype=np.float64)
        if not np.isfinite(coords).all():
            raise ValueError(_RANGE)
        digest.update(coords)
        # Bound the transformed coordinates without making a second full vertex array.
        center = np.zeros(3) if obj == prototype else matrix[:3, 3]
        extent = np.maximum(np.abs(coords.min(axis=0)), np.abs(coords.max(axis=0)))
        if (np.abs(matrix[:3, :3]) @ extent + np.abs(center)).max() > 1e7:
            raise ValueError(_RANGE)
    return digest.digest(), shape_bake._topology(mesh)


def target(context, key=KEY):
    try:
        return _capture(context, key)[0]
    except _ERRORS:
        return None


def available(context, key=KEY):
    try:
        _capture(context, key)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _SELECT


def _build(tree, prototype, cloud):
    tree.is_modifier = True
    for side in ('INPUT', 'OUTPUT'):
        tree.interface.new_socket(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    link = tree.links.new

    def node(kind, x, y):
        item = tree.nodes.new(kind)
        item.location = (x * 215, y)
        return item

    def source(obj, component, space, y):
        info = node('GeometryNodeObjectInfo', 0, y)
        info.transform_space = space
        info.inputs['Object'].default_value = obj
        info.inputs['As Instance'].default_value = False
        parts = node('GeometryNodeSeparateComponents', 1, y)
        link(info.outputs['Geometry'], parts.inputs['Geometry'])
        geometry = parts.outputs[component]
        size = node('GeometryNodeAttributeDomainSize', 2, y)
        size.component = obj.type
        link(geometry, size.inputs['Geometry'])
        return info.outputs, geometry, size.outputs

    def math(op, a, b, x, y):
        item = node('ShaderNodeMath', x, y)
        item.operation = op
        link(a, item.inputs[0])
        if isinstance(b, int):
            item.inputs[1].default_value = b
        else:
            link(b, item.inputs[1])
        return item.outputs[0]

    # The cloud supplies world positions. The mesh supplies local geometry and
    # its transform about its own origin, without adding the object's location.
    _, points, cloud_size = source(cloud, 'Point Cloud', 'RELATIVE', 680)
    transform, mesh, mesh_size = source(prototype, 'Mesh', 'ORIGINAL', -180)
    count = cloud_size['Point Count']
    total = math('ADD', mesh_size['Point Count'], mesh_size['Edge Count'], 3, -180)
    total = math('ADD', total, mesh_size['Face Corner Count'], 4, -180)
    cost = math('MULTIPLY', count, total, 5, 120)
    nonempty = math('GREATER_THAN', cost, 0, 6, 60)
    budget = math('LESS_THAN', cost, _BUDGET + 1, 6, 300)
    bounded = math('LESS_THAN', count, _MAX + 1, 6, 540)
    safe = math('MULTIPLY', math('MULTIPLY', nonempty, budget, 7, 180), bounded, 8, 380)
    gate = node('GeometryNodeSwitch', 9, 680)
    gate.input_type = 'GEOMETRY'
    link(safe, gate.inputs['Switch'])
    link(points, gate.inputs['True'])
    instances = node('GeometryNodeInstanceOnPoints', 10, 520)
    link(gate.outputs[0], instances.inputs['Points'])
    link(mesh, instances.inputs['Instance'])
    for field in ('Rotation', 'Scale'):
        link(transform[field], instances.inputs[field])
    link(instances.outputs['Instances'], node('NodeGroupOutput', 11, 520).inputs[0])


class _Incomplete(RuntimeError):
    pass


def _create(context, prototype, cloud):
    tree = mesh = root = None
    try:
        name = 'Point Cloud Instances · ' + prototype.name
        tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
        _build(tree, prototype, cloud)
        mesh = bpy.data.meshes.new(name)
        root = bpy.data.objects.new(name, mesh)
        mod = root.modifiers.new('Point Cloud Instances', 'NODES')
        mod.node_group = tree
        context.scene.collection.objects.link(root)
        root.update_tag()
    except Exception:
        incomplete = False
        for owner, item in ((bpy.data.objects, root), (bpy.data.meshes, mesh), (bpy.data.node_groups, tree)):
            if item is None:
                continue
            try:
                if item is root:
                    owner.remove(item, do_unlink=True)
                elif not item.users:
                    owner.remove(item)
                else:
                    incomplete = True
            except _ERRORS:
                incomplete = True
        if incomplete:
            raise _Incomplete
        raise


class OBJECT_OT_axismeld_cloud_instances(bpy.types.Operator):
    bl_idname = 'object.axismeld_cloud_instances'
    bl_label = 'Instance Mesh on Point Cloud'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def invoke(self, context, _event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, prototype, cloud, self._count = _capture(context, KEY, full=True)
            self._names = prototype.name, cloud.name
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _SELECT))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=_text(context, self.bl_label, '在点云上实例化网格'),
            confirm_text=_text(context, 'Create', '创建'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=_text(context, 'Prototype', '原型') + ' · ' + self._names[0],
                     icon='MESH_DATA', translate=False)
        layout.label(text=_text(context, 'Positions', '位置') + ' · ' + self._names[1],
                     icon='POINTCLOUD_DATA', translate=False)
        layout.label(text=_text(context, f'{self._count:,} instances · Use mesh rotation and scale',
                                f'{self._count:,} 个实例 · 使用网格旋转和缩放'), translate=False)
        layout.label(text=_text(context, 'New renderable root follows both sources. Selection stays unchanged.',
                                '新根物体参与渲染，实时引用两件原物体，保留选择。'), translate=False)
        layout.label(text=_text(context, 'Output pauses above 4,096 points or 4 million mesh elements.',
                                '超过 4,096 点或累计 400 万网格元素时暂停输出。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, prototype, cloud, _ = _capture(ctx, KEY, full=True)
                if stamp != self._stamp:
                    raise ValueError(_STALE)
                _create(ctx, prototype, cloud)
        except _Incomplete:
            self.report({'ERROR'}, _text(context, 'Incomplete cleanup. Undo this operation.',
                                         '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _FAILED))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_cloud_instances('INVOKE_DEFAULT', True)


classes = (OBJECT_OT_axismeld_cloud_instances,)
