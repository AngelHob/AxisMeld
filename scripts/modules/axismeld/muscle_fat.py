# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keep per-point gaps to a moving surface on an independent bound skin."""

from array import array
from math import isfinite
from uuid import uuid4

import bpy
from bpy.props import StringProperty

from . import context_view, menubar_runtime, muscle_bind as bind, muscle_rest as rest
from .cleanup_selection import _text
from .translations import iface


KEY = 'deform.muscle_bind_fat'
COMMANDS = (KEY,)
_TITLE = ('Copy Skin with Sliding Surface Gaps', '保留当前表面间距的滑动蒙皮副本')
_SCALE = 'Use a bound skin with uniform scale and no additional managed data'
_DISTANCE = 'The surface needs measurable gaps to the skin at the current pose'
_COUNTS = ('Point Count', 'Edge Count', 'Face Corner Count', 'Face Count')


def _plan(ctx, command, full=False):
    if command != KEY:
        raise ValueError(rest._PAIR)
    stamp, (skin, driver), _ = rest._plan(ctx, rest.REBIND, full=full)
    scale = skin.matrix_world.to_scale()
    if (min(scale) <= 1e-8 or max(scale) - min(scale) > 1e-6 * max(scale) or
            any(k != bind._TAG and k.startswith(('_axismeld_', '.axm_', 'axismeld_'))
                for k in skin.keys())):
        raise ValueError(_SCALE)
    return stamp, skin, driver


def target(context, command=KEY):
    try:
        return _plan(context, command)[0]
    except rest._ERRORS:
        return None


def available(context, command=KEY):
    try:
        _plan(context, command)
        return True, ''
    except rest._ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else rest._PAIR


def _capture_graph(tree, driver, name):
    tree.is_modifier = True
    new = tree.interface.new_socket
    for side in ('INPUT', 'OUTPUT'):
        new(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    factor = new(name='Gap Scale', in_out='INPUT', socket_type='NodeSocketFloat')
    factor.structure_type = 'SINGLE'
    factor.min_value, factor.max_value, factor.default_value = 0.0, 4.0, 1.0

    def node(kind, x, y, **settings):
        n = tree.nodes.new(kind)
        n.location = (210 * x, y)
        for key, value in settings.items():
            setattr(n, key, value)
        return n

    link = tree.links.new
    group = node('NodeGroupInput', 0, 420).outputs
    info = node('GeometryNodeObjectInfo', 0, 100, transform_space='RELATIVE')
    info.inputs['Object'].default_value = driver
    info.inputs['As Instance'].default_value = False
    near = node('GeometryNodeProximity', 2, 100, target_element='FACES')
    link(info.outputs['Geometry'], near.inputs[0])
    store = node('GeometryNodeStoreNamedAttribute', 4, 420, data_type='FLOAT', domain='POINT')
    store.inputs['Name'].default_value = name
    link(group['Geometry'], store.inputs['Geometry'])
    link(near.outputs['Is Valid'], store.inputs['Selection'])
    link(near.outputs['Distance'], store.inputs['Value'])
    output = node('NodeGroupOutput', 10, 420).inputs['Geometry']
    link(store.outputs['Geometry'], output)
    return node, link, group, info.outputs['Geometry'], near, output, store


def _finish_graph(tree, parts, name, sizes):
    node, link, group, surface, near, output, store = parts
    tree.nodes.remove(store)
    base = group['Geometry']
    attr = node('GeometryNodeInputNamedAttribute', 2, -380, data_type='FLOAT')
    attr.inputs['Name'].default_value = name
    length = node('ShaderNodeMath', 4, -380, operation='MULTIPLY')
    link(attr.outputs['Attribute'], length.inputs[0])
    link(group['Gap Scale'], length.inputs[1])
    delta = node('ShaderNodeVectorMath', 3, 160, operation='SUBTRACT')
    link(node('GeometryNodeInputPosition', 2, 290).outputs[0], delta.inputs[0])
    link(near.outputs['Position'], delta.inputs[1])
    unit = node('ShaderNodeVectorMath', 4, 160, operation='NORMALIZE')
    link(delta.outputs[0], unit.inputs[0])
    offset = node('ShaderNodeVectorMath', 5, 160, operation='SCALE')
    link(unit.outputs[0], offset.inputs[0])
    link(length.outputs[0], offset.inputs['Scale'])

    def both(a, b, x, y):
        n = node('FunctionNodeBooleanMath', x, y, operation='AND')
        link(a, n.inputs[0])
        link(b, n.inputs[1])
        return n.outputs[0]

    nonzero = node('ShaderNodeMath', 4, -70, operation='GREATER_THAN')
    link(near.outputs['Distance'], nonzero.inputs[0])
    nonzero.inputs[1].default_value = 1e-8
    valid = both(near.outputs['Is Valid'], attr.outputs['Exists'], 5, -260)
    valid = both(valid, nonzero.outputs[0], 6, -100)
    move = node('GeometryNodeSetPosition', 7, 420)
    link(base, move.inputs['Geometry'])
    link(valid, move.inputs['Selection'])
    link(near.outputs['Position'], move.inputs['Position'])
    link(offset.outputs[0], move.inputs['Offset'])

    # Guard the whole operation before evaluating the proximity field.
    checks = []
    for i, geometry in enumerate((base, surface)):
        y = 2350 - 960 * i
        size = node('GeometryNodeAttributeDomainSize', 1, y, component='MESH')
        link(geometry, size.inputs['Geometry'])
        for j, (label, count) in enumerate(zip(_COUNTS, sizes[i])):
            same = node('FunctionNodeCompare', 2, y - 235 * j, data_type='INT', operation='EQUAL')
            link(size.outputs[label], same.inputs['A'])
            same.inputs['B'].default_value = count
            checks.append(same.outputs['Result'])
    for x in (3, 4, 5):
        checks = [both(a, b, x, 1860 - i * 300)
                  for i, (a, b) in enumerate(zip(checks[::2], checks[1::2]))]
    switch = node('GeometryNodeSwitch', 8, 580, input_type='GEOMETRY')
    link(checks[0], switch.inputs['Switch'])
    link(base, switch.inputs['False'])
    link(move.outputs['Geometry'], switch.inputs['True'])
    link(switch.outputs[0], output)


def _distances(ctx, obj, skin, driver, name):
    ctx.view_layer.update()
    graph = ctx.view_layer.depsgraph
    mesh = obj.evaluated_get(graph).data
    source = skin.evaluated_get(graph).data
    if rest._mesh(mesh) != rest._mesh(source):
        raise ValueError(bind._STALE)
    attr = mesh.attributes.get(name)
    if not attr or attr.domain != 'POINT' or attr.data_type != 'FLOAT':
        raise ValueError(_DISTANCE)
    values = array('f', [0]) * len(mesh.vertices)
    attr.data.foreach_get('value', values)
    if not all(isfinite(x) and x >= 0 for x in values) or max(values) <= 1e-8:
        raise ValueError(_DISTANCE)
    return values, (bind._mesh_stamp(mesh, False), bind._mesh_stamp(driver.evaluated_get(graph).data, False))


def _create(ctx, skin, driver):
    obj = tree = None
    mesh = skin.data.copy()
    try:
        mesh.use_fake_user = False
        obj = skin.copy()
        obj.use_fake_user = False
        obj.data = mesh
        if bind.driver(obj) != driver:
            raise ValueError(bind._STALE)
        del obj[bind._TAG]
        del mesh[bind._TAG]
        obj.name = mesh.name = 'Gap Skin · ' + skin.name
        obj.hide_render = True
        name = 'Rest Gap ' + uuid4().hex
        tree = bpy.data.node_groups.new('Sliding Surface Gaps', 'GeometryNodeTree')
        parts = _capture_graph(tree, driver, name)
        mod = obj.modifiers.new('Sliding Surface Gaps', 'NODES')
        mod.node_group = tree
        ctx.scene.collection.objects.link(obj)

        # Capture in exactly the same space, with the same nearest-face calculation as playback.
        values, sizes = _distances(ctx, obj, skin, driver, name)
        attr = mesh.attributes.new(name=name, type='FLOAT', domain='POINT')
        if attr.name != name:
            raise ValueError(bind._STALE)
        attr.data.foreach_set('value', values)
        mesh.update()
        _finish_graph(tree, parts, name, sizes)
        ctx.view_layer.update()
        if obj not in context_view.selectable(ctx):
            raise ValueError(bind._STALE)
        graph = ctx.view_layer.depsgraph
        result = obj.evaluated_get(graph).data
        original = skin.evaluated_get(graph).data
        if bind._mesh_stamp(result, False) != sizes[0]:
            raise ValueError(bind._STALE)
        # A default multiplier of one must start at the current evaluated shape.
        for a, b, gap in zip(result.vertices, original.vertices, values):
            error = (a.co - b.co).length
            if not isfinite(error) or error > 1e-5 * max(1.0, gap, b.co.length):
                raise ValueError(_DISTANCE)
        return obj.name
    except Exception as exc:
        incomplete = False
        if obj is not None:
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except rest._ERRORS:
                incomplete = True
        for owner, data in ((bpy.data.node_groups, tree), (bpy.data.meshes, mesh)):
            if data is not None:
                try:
                    if data.users:
                        incomplete = True
                    else:
                        owner.remove(data)
                except rest._ERRORS:
                    incomplete = True
        if incomplete:
            raise bind._Incomplete from exc
        raise ValueError(str(exc) if isinstance(exc, ValueError) else bind._FAILED) from exc


class OBJECT_OT_axismeld_muscle_fat(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_fat'
    bl_label = 'Copy Skin with Sliding Surface Gaps'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(default=KEY, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, skin, driver = _plan(context, self.command, full=True)
            self._names = skin.name, driver.name
            self._count = len(skin.data.vertices)
        except rest._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else bind._STALE))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=490, title=_text(context, *_TITLE),
            confirm_text=_text(context, 'Create Copy', '建立副本'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._names[0] + f' · {self._count}', icon='MESH_DATA', translate=False)
        layout.label(text=self._names[1], icon='MOD_MESHDEFORM', translate=False)
        layout.label(text=_text(context, 'Keep the original binding. The overlapping copy does not render.',
                                '保留原绑定，原位新建禁渲染副本。'), translate=False)
        layout.label(text=_text(context, 'Record each gap to the nearest face. Adjust Gap Scale on the copy.',
                                '逐点记录当前最近面间距，在副本上调整 Gap Scale。'), translate=False)
        layout.label(text=_text(context, 'Keep topology and transforms unchanged. Nearest faces can switch.',
                                '保留拓扑与物体变换。变形时最近面可能切换。'), translate=False)
        layout.label(text=_text(context, 'Crossings can reverse the offset. No collision prevention.',
                                '穿面时偏移可能反向，不提供防穿透。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, skin, driver = _plan(ctx, self.command, full=True)
                if stamp != self._stamp:
                    raise ValueError(bind._STALE)
                name = _create(ctx, skin, driver)
        except bind._Incomplete:
            self.report({'WARNING'}, _text(context, 'Cleanup incomplete. Undo this operation.',
                                           '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except rest._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else bind._STALE))
            return {'CANCELLED'}
        self.report({'INFO'}, name)
        return {'FINISHED'}


def run(context, command=KEY):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_fat('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {KEY: lambda context: available(context)[0]}
classes = (OBJECT_OT_axismeld_muscle_fat,)
