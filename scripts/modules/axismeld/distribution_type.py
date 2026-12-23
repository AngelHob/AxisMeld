# SPDX-License-Identifier: GPL-2.0-or-later
"""Live translation of evaluated text or curve mesh islands from a distribution."""

from array import array
from hashlib import blake2b
from math import isfinite

import bpy
from bpy.props import FloatProperty

from . import context_view, distribution_cache, distribution_deform as deform
from . import instance_distribution as grid, menubar_runtime, set_management
from .commands import PRESET_NAME
from .context_history import _identity, _text
from .translations import iface


KEY = 'mash.connect_type_svg'
COMMANDS = (KEY,)
_PAIR = 'Select one distribution and an active local text or filled curve in Object Mode'
_MESH = 'Use text or a curve with evaluated mesh faces and no modifiers'
_STALE = 'The sources, frame or geometry changed. Reopen the command.'
_ERRORS = deform._ERRORS


def _state(ctx, key):
    from bl_ui.space_axismeld_layout import is_maya_panel

    base, view = ctx.active_object, ctx.space_data
    pair = tuple(ctx.selected_objects)
    prefs = ctx.preferences.edit
    if (key != KEY or ctx.mode != 'OBJECT' or ctx.area.type != 'VIEW_3D' or
            ctx.region.type != 'WINDOW' or ctx.area.spaces.active != view or
            ctx.window_manager.keyconfigs.active.name != PRESET_NAME or not is_maya_panel(ctx) or
            ctx.window_manager.is_interface_locked or ctx.screen.is_animation_playing or
            view.local_view or view.use_local_collections or not view.show_object_viewport_mesh or
            not view.show_object_select_mesh or not prefs.use_global_undo or not prefs.undo_steps or
            not set_management.writable(ctx.scene) or len(pair) != 2 or base not in pair or
            base != ctx.view_layer.objects.active or base.type not in {'FONT', 'CURVE'} or
            set(ctx.selected_editable_objects) != set(pair)):
        raise ValueError(_PAIR)
    other = next(o for o in pair if o != base)
    if other.type != 'MESH' or not grid.is_distribution(other):
        raise ValueError(_PAIR)
    for obj in pair:
        if (obj.mode != 'OBJECT' or obj.instance_type != 'NONE' or obj.hide_select or
                obj.display_type == 'BOUNDS' or not all(set_management.writable(i) for i in (obj, obj.data)) or
                not obj.visible_get(view_layer=ctx.view_layer, viewport=view) or context_view.camera_hidden(ctx, obj)):
            raise ValueError(_PAIR)
    if base.modifiers:
        raise ValueError(_MESH)
    graph = ctx.view_layer.depsgraph
    if not graph or graph.mode != 'VIEWPORT':
        raise ValueError(_STALE)
    mod, ids = grid.inputs(other.evaluated_get(graph))
    sockets = mod.properties.inputs
    count = getattr(sockets, ids['columns']).value * getattr(sockets, ids['rows']).value
    extra, root = deform._distribution(ctx, other, count)
    evaluated = base.evaluated_get(graph)
    if not evaluated.is_evaluated or evaluated.original != base:
        raise ValueError(_STALE)
    geometry = evaluated.evaluated_geometry()
    mesh = geometry.mesh
    if not mesh or not mesh.polygons:
        raise ValueError(_MESH)
    size = len(mesh.vertices), len(mesh.edges), len(mesh.loops)
    if sum(size) > grid._BUDGET:
        raise ValueError('Simplify the evaluated text or curve mesh')
    stamp = (key, ctx.workspace.session_uid, ctx.view_layer.as_pointer(), view.as_pointer(),
             ctx.scene.session_uid, ctx.scene.frame_current_final, base.name, other.name,
             _identity(base), _identity(other), deform._matrix(evaluated), size, extra, count)
    return stamp, base, other, root, geometry


def target(context, key=KEY):
    try:
        return _state(context, key)[0]
    except _ERRORS:
        return None


def available(context, key=KEY):
    try:
        _state(context, key)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _PAIR


def _capture(ctx):
    ctx.evaluated_depsgraph_get()
    stamp, base, other, root, geometry = _state(ctx, KEY)
    mesh = geometry.mesh
    mode, count = stamp[-2][-1], stamp[-1]
    points = array('f', [0.0]) * (3 * count)
    distribution_cache._sample(root, mode, points)
    coords = deform._coordinates(mesh)
    edges = array('i', [0]) * (2 * len(mesh.edges))
    mesh.edges.foreach_get('vertices', edges)
    digest = blake2b(coords, digest_size=24)
    digest.update(edges)
    digest.update(points)

    # Count the same edge-connected components as Mesh Island, without touching the source.
    islands = len(mesh.vertices)
    parent = array('i', range(islands))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(0, len(edges), 2):
        a, b = find(edges[i]), find(edges[i + 1])
        if a != b:
            parent[b] = a
            islands -= 1
    return (stamp, digest.digest()), base, other, mode, count, islands


def _build(tree, base, other, mode, count, influence):
    tree.is_modifier = True
    for side in ('INPUT', 'OUTPUT'):
        tree.interface.new_socket(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    weight = tree.interface.new_socket(name='Influence', in_out='INPUT', socket_type='NodeSocketFloat')
    weight.structure_type = 'SINGLE'
    weight.min_value, weight.max_value, weight.default_value = 0.0, 1.0, influence
    link = tree.links.new

    def node(kind, x, y, **attrs):
        n = tree.nodes.new(kind)
        n.location = (220 * x, y)
        for name, value in attrs.items():
            setattr(n, name, value)
        return n

    def component(obj, name, y):
        info = node('GeometryNodeObjectInfo', 0, y, transform_space='RELATIVE')
        info.inputs['Object'].default_value = obj
        info.inputs['As Instance'].default_value = False
        split = node('GeometryNodeSeparateComponents', 1, y)
        link(info.outputs['Geometry'], split.inputs['Geometry'])
        return split.outputs[name]

    source = component(base, 'Mesh', 820)
    if mode == 'INSTANCES':
        instances = component(other, 'Instances', 420)
        points = node('GeometryNodeInstancesToPoints', 2, 420)
        link(instances, points.inputs['Instances'])
        verts = node('GeometryNodePointsToVertices', 3, 420)
        link(points.outputs['Points'], verts.inputs['Points'])
        samples = verts.outputs['Mesh']
    else:
        samples = component(other, 'Mesh', 420)

    size = node('GeometryNodeAttributeDomainSize', 4, 650, component='MESH')
    link(samples, size.inputs['Geometry'])
    islands = node('GeometryNodeInputMeshIsland', 3, 70).outputs
    valid = None
    for i, (value, expected) in enumerate(((size.outputs['Point Count'], count),
                                            (size.outputs['Edge Count'], 0),
                                            (islands['Island Count'], count))):
        same = node('FunctionNodeCompare', 5, 780 - 210 * i, data_type='INT', operation='EQUAL')
        link(value, same.inputs['A'])
        same.inputs['B'].default_value = expected
        if valid is None:
            valid = same.outputs[0]
        else:
            both = node('FunctionNodeBooleanMath', 5 + i, 780 - 120 * i, operation='AND')
            link(valid, both.inputs[0])
            link(same.outputs[0], both.inputs[1])
            valid = both.outputs[0]

    position = node('GeometryNodeInputPosition', 3, -170).outputs[0]
    index = islands['Island Index']
    sample = node('GeometryNodeSampleIndex', 5, 110, data_type='FLOAT_VECTOR', domain='POINT', clamp=False)
    link(samples, sample.inputs['Geometry'])
    link(position, sample.inputs['Value'])
    link(index, sample.inputs['Index'])

    def total(data_type, y, value=None):
        acc = node('GeometryNodeAccumulateField', 4, y, data_type=data_type, domain='POINT')
        link(index, acc.inputs[1])
        if value is not None:
            link(value, acc.inputs['Value'])
        else:
            acc.inputs['Value'].default_value = 1.0
        return acc.outputs['Total']

    center = node('ShaderNodeVectorMath', 5, -280, operation='DIVIDE')
    link(total('FLOAT_VECTOR', -230, position), center.inputs[0])
    link(total('FLOAT', -520), center.inputs[1])
    delta = node('ShaderNodeVectorMath', 6, 20, operation='SUBTRACT')
    link(sample.outputs['Value'], delta.inputs[0])
    link(center.outputs[0], delta.inputs[1])
    scale = node('ShaderNodeVectorMath', 7, 20, operation='SCALE')
    link(delta.outputs[0], scale.inputs[0])
    link(node('NodeGroupInput', 6, -280).outputs['Influence'], scale.inputs['Scale'])
    move = node('GeometryNodeSetPosition', 8, 540)
    link(source, move.inputs['Geometry'])
    link(valid, move.inputs['Selection'])
    link(scale.outputs[0], move.inputs['Offset'])
    link(move.outputs['Geometry'], node('NodeGroupOutput', 9, 540).inputs['Geometry'])


def _publish(op, ctx, base, other, mode, count):
    tree = obj = mesh = None
    try:
        name = base.name + ' · Islands'
        tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
        _build(tree, base, other, mode, count, op.influence)
        mesh = bpy.data.meshes.new(name)
        obj = bpy.data.objects.new(name, mesh)
        obj.hide_render = True
        obj.matrix_world = base.matrix_world.copy()
        obj.modifiers.new('Distribution Islands', 'NODES').node_group = tree
        ctx.scene.collection.objects.link(obj)
    except _ERRORS:
        try:
            if obj is not None:
                bpy.data.objects.remove(obj, do_unlink=True)
            if mesh is not None:
                bpy.data.meshes.remove(mesh)
            if tree is not None:
                bpy.data.node_groups.remove(tree)
        except _ERRORS:
            op.report({'ERROR'}, _text(ctx, 'Incomplete rollback. Undo this operation.', '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        op.report({'WARNING'}, _text(ctx, 'Could not link mesh islands', '无法连接网格岛'))
        return {'CANCELLED'}
    return {'FINISHED'}


class OBJECT_OT_axismeld_distribution_type(bpy.types.Operator):
    bl_idname = 'object.axismeld_distribution_type'
    bl_label = 'Drive Text / Curve Mesh Islands from Distribution'
    bl_options = {'INTERNAL', 'UNDO'}

    influence: FloatProperty(default=1.0, min=0.0, max=1.0, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, base, other, self._mode, self._count, islands = _capture(context)
            if islands != self._count:
                self.report({'WARNING'}, _text(context, 'Match mesh islands and distribution points',
                                              '网格岛数须等于分布点数') + f' ({islands} / {self._count})')
                return {'CANCELLED'}
            self._names = base.name, other.name
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _PAIR))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=520)

    def draw(self, context):
        ui = self.layout
        ui.label(text=' ← '.join(self._names), translate=False)
        ui.label(text=_text(context, 'Mesh islands in vertex order, not characters. Parts may separate.',
                            '按顶点序匹配网格岛，不按字符。离散笔画、孔和盖面可能分离。'),
                 icon='ERROR', translate=False)
        ui.label(text=_text(context, 'Translate island centers only. Changed order may remap islands.',
                            '只平移各岛顶点均值中心，改变点序可能重新配对。'), translate=False)
        mode = (_text(context, 'Instances', '实例') if self._mode == 'INSTANCES'
                else _text(context, 'Points Only', '仅点'))
        ui.label(text=f'{mode} × {self._count} · ' + _text(context, 'Count mismatch disables translation.',
                                                          '数量不符时暂停平移。'), translate=False)
        ui.prop(self, 'influence', text=_text(context, 'Influence', '影响'), slider=True, translate=False)
        ui.label(text=_text(context, 'Live mesh copy, rendering off. Sources stay visible.',
                            '新建实时网格副本，关闭渲染。两源保持可见。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if source and isfinite(self.influence):
            try:
                with menubar_runtime._override(source):
                    ctx = bpy.context
                    stamp, base, other, mode, count, islands = _capture(ctx)
                    if stamp == self._stamp and islands == count:
                        return _publish(self, ctx, base, other, mode, count)
            except _ERRORS:
                pass
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_distribution_type('INVOKE_DEFAULT', True)


classes = (OBJECT_OT_axismeld_distribution_type,)
