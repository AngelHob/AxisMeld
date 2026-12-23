# SPDX-License-Identifier: GPL-2.0-or-later
"""Editable, non-rendering capsule guides. No muscle solver or rig changes."""

from math import isfinite
from typing import NamedTuple

import bmesh
import bpy
from bpy.props import FloatProperty, StringProperty
from mathutils import Vector

from . import context_view, layer_cleanup, menubar_runtime, set_management
from .cleanup_selection import _text
from .translations import iface


MAKE = 'deform.make_capsule'
WITH_END = 'deform.make_capsule_with_end'
ADD_END = 'deform.add_capsule_end'
CYLINDERS = 'deform.capsule_cylinders'
_LABELS = {
    MAKE: ('Create Capsule Proxy', '创建胶囊代理'),
    WITH_END: ('Create Capsule Proxy with End Empty', '创建带末端空物体的胶囊代理'),
    ADD_END: ('Add End Empty to Capsule Proxy', '为胶囊代理添加末端空物体'),
    CYLINDERS: ('Create Static Cylinders from Capsule Proxies', '从胶囊代理生成静态圆柱'),
}
COMMANDS = frozenset(_LABELS)
_TAG = '_axismeld_capsule_v1'
_FIELDS = {'radius': ('Radius', 'NodeSocketFloat'), 'length': ('Length', 'NodeSocketFloat'),
           'endpoint': ('End Object', 'NodeSocketObject')}
_MIN, _MAX, _EPS = 0.0001, 100000.0, 0.00001
_SELECT = 'Select visible local capsule proxies with their original Geometry Nodes modifier'
_VIEW = 'Use Object Mode in a normal local scene viewport with Global Undo'
_END = 'Select one editable capsule proxy without an end object or animated inputs'
_BAD = 'Invalid capsule dimensions, endpoint or transform'
_STALE = 'The capsule source changed. Reopen the command.'
_ERRORS = (AttributeError, KeyError, IndexError, TypeError, ValueError, ReferenceError,
           RuntimeError, MemoryError, OverflowError)


class Parameters(NamedTuple):
    radius: float
    length: float
    end_local: tuple
    endpoint: object
    start: tuple
    end: tuple


def inputs(obj):
    """Return modifier and stable socket identifiers for getattr(modifier.properties.inputs, id).value."""
    try:
        if obj.type == 'MESH' and len(obj.modifiers) == 1:
            mod = obj.modifiers[0]
            if mod.type == 'NODES' and mod.node_group and mod.node_group.get(_TAG) == 1:
                tree = mod.node_group
                sockets = {s.identifier: s.bl_socket_idname for s in tree.interface.items_tree
                           if s.item_type == 'SOCKET' and s.in_out == 'INPUT'}
                ids = {k: tree[_TAG + '_' + k] for k in _FIELDS}
                if len(set(ids.values())) == 3 and all(
                        sockets.get(uid) == _FIELDS[k][1] and
                        hasattr(getattr(mod.properties.inputs, uid), 'value') for k, uid in ids.items()):
                    return mod, ids
    except _ERRORS:
        pass
    raise ValueError(_SELECT)


def is_capsule(obj):
    try:
        inputs(obj)
        return True
    except ValueError:
        return False


def parameters(obj):
    """Pass an evaluated object for animation. Radius and cap-center distance are local."""
    mod, ids = inputs(obj)
    radius, length, end_obj = (getattr(mod.properties.inputs, ids[k]).value
                               for k in ('radius', 'length', 'endpoint'))
    matrix = obj.matrix_world
    if (not _MIN * 0.999999 <= radius <= _MAX or not _MIN * 0.999999 <= length <= _MAX or
            not all(isfinite(v) for row in matrix for v in row) or not matrix.to_3x3().determinant()):
        raise ValueError(_BAD)
    vector = Vector((0, 0, length))
    if end_obj:
        if end_obj.original == obj.original:
            raise ValueError(_BAD)
        local = matrix.inverted() @ end_obj.matrix_world.translation
        if not isfinite(local.length):
            raise ValueError(_BAD)
        if local.length > _EPS:
            vector = local
    end = matrix @ vector
    if not all(map(isfinite, end)) or vector.length > _MAX:
        raise ValueError(_BAD)
    return Parameters(radius, vector.length, tuple(vector), end_obj, tuple(matrix.translation), tuple(end))


def _build(tree):
    tree.is_modifier = True
    tree[_TAG] = 1
    for side in ('INPUT', 'OUTPUT'):
        tree.interface.new_socket(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    ids = {}
    for key, (title, kind) in _FIELDS.items():
        socket = tree.interface.new_socket(name=title, in_out='INPUT', socket_type=kind)
        ids[key] = tree[_TAG + '_' + key] = socket.identifier
        if key != 'endpoint':
            socket.structure_type = 'SINGLE'
            socket.min_value, socket.max_value = _MIN, _MAX
            socket.default_value = 0.25 if key == 'radius' else 2.0
        if key == 'length':
            socket.description = 'Local cap center distance without a distinct endpoint'
        if key == 'endpoint':
            socket.description = 'Use the relative location of this object for direction and length'

    def node(kind, column, y):
        item = tree.nodes.new(kind)
        item.location = (210 * column, y)
        return item

    def positive(value, column, y, threshold=0.0):
        item = node('ShaderNodeMath', column, y)
        item.operation = 'GREATER_THAN'
        link(value, item.inputs[0])
        item.inputs[1].default_value = threshold
        return item.outputs[0]

    def length_of(value, column, y):
        item = node('ShaderNodeVectorMath', column, y)
        item.operation = 'LENGTH'
        link(value, item.inputs[0])
        return item.outputs['Value']

    link = tree.links.new
    group = node('NodeGroupInput', 0, 0).outputs
    sphere = node('GeometryNodeMeshUVSphere', 5, 560)
    sphere.inputs['Segments'].default_value = 24
    sphere.inputs['Rings'].default_value = 16
    link(group['Radius'], sphere.inputs['Radius'])
    xyz = node('ShaderNodeSeparateXYZ', 4, 220)
    link(node('GeometryNodeInputPosition', 3, 220).outputs[0], xyz.inputs[0])
    top = positive(xyz.outputs['Z'], 5, 220)

    info = node('GeometryNodeObjectInfo', 1, -320)
    info.transform_space = 'RELATIVE'
    link(group['End Object'], info.inputs['Object'])
    end = info.outputs['Location']
    manual = node('ShaderNodeCombineXYZ', 2, -70)
    link(group['Length'], manual.inputs['Z'])
    axis = node('GeometryNodeSwitch', 4, -190)
    axis.input_type = 'VECTOR'
    link(positive(length_of(end, 2, -360), 3, -360, _EPS), axis.inputs['Switch'])
    link(manual.outputs[0], axis.inputs['False'])
    link(end, axis.inputs['True'])

    offset = node('ShaderNodeCombineXYZ', 6, -80)
    link(length_of(axis.outputs[0], 5, -90), offset.inputs['Z'])
    extrusion = node('GeometryNodeExtrudeMesh', 7, 450)
    extrusion.mode = 'FACES'
    extrusion.inputs['Individual'].default_value = False
    link(sphere.outputs['Mesh'], extrusion.inputs['Mesh'])
    link(top, extrusion.inputs['Selection'])
    link(offset.outputs[0], extrusion.inputs['Offset'])
    align = node('FunctionNodeAlignRotationToVector', 7, -160)
    align.axis = 'Z'
    link(axis.outputs[0], align.inputs['Vector'])
    transform = node('GeometryNodeTransform', 8, 380)
    link(extrusion.outputs['Mesh'], transform.inputs['Geometry'])
    link(align.outputs['Rotation'], transform.inputs['Rotation'])
    link(transform.outputs['Geometry'], node('NodeGroupOutput', 9, 380).inputs['Geometry'])
    return ids


def _scope(ctx, command):
    if command not in COMMANDS:
        raise ValueError(_VIEW)
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    view = ctx.space_data
    if not view.show_object_viewport_mesh or not view.show_object_select_mesh:
        raise ValueError(_VIEW)
    if command in {WITH_END, ADD_END} and not (view.show_object_viewport_empty and view.show_object_select_empty):
        raise ValueError('Enable Empty display and selection first')
    stamp = (command, ctx.workspace.session_uid, ctx.scene.session_uid, ctx.view_layer.as_pointer(),
             view.as_pointer(), ctx.scene.frame_current_final)
    if command in {MAKE, WITH_END}:
        cursor = tuple(ctx.scene.cursor.location)
        if not all(map(isfinite, cursor)):
            raise ValueError(_BAD)
        return stamp + (cursor,), []
    selected = tuple(ctx.selected_objects)
    if not selected or ctx.active_object not in selected or len(selected) > 128:
        raise ValueError(_SELECT)
    visible = context_view.selectable(ctx)
    graph = ctx.view_layer.depsgraph
    records, items = [], []
    for obj in selected:
        mod, ids = inputs(obj)
        if (not mod.show_viewport or obj not in visible or not obj.visible_get(view_layer=ctx.view_layer, viewport=view)
                or not set_management.writable(obj) or obj.mode != 'OBJECT' or obj.is_instancer):
            raise ValueError(_SELECT)
        evaluated = obj.evaluated_get(graph)
        if not evaluated.is_evaluated or evaluated.original != obj:
            raise ValueError(_STALE)
        params = parameters(evaluated)
        end = params.endpoint
        if end and ctx.scene.objects.get(end.original.name) != end.original:
            raise ValueError(_BAD)
        if command == ADD_END:
            prop = getattr(mod.properties.inputs, ids['endpoint'])
            if (len(selected) != 1 or end or prop.value or prop.is_property_readonly('value') or
                    obj.animation_data or mod.node_group.animation_data or
                    not set_management.writable(mod.node_group) or len(obj.users_scene) != 1):
                raise ValueError(_END)
        matrix = evaluated.matrix_world.copy()
        records.append((obj.session_uid, obj.name, mod.as_pointer(), mod.node_group.session_uid,
                        tuple(ids.items()), tuple(v for row in matrix for v in row),
                        params.radius, params.length, params.end_local, end.original.session_uid if end else 0))
        items.append((obj, matrix, params))
    return stamp + (ctx.active_object.session_uid, tuple(records)), items


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _SELECT


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


def _cylinder(obj, matrix, params):
    direction = Vector(params.end_local)
    rotation = direction.to_track_quat('Z', 'Y').to_matrix()
    basis = matrix.to_3x3() @ rotation
    bm = bmesh.new()
    try:
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24,
                              radius1=params.radius, radius2=params.radius,
                              depth=params.length + 2 * params.radius, matrix=basis.to_4x4())
        if basis.determinant() < 0:
            bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
        if not bm.faces or any(not all(map(isfinite, v.co)) for v in bm.verts):
            raise ValueError(_BAD)
        bm.normal_update()
        bm.to_mesh(obj.data)
        obj.data.update()
    finally:
        bm.free()
    obj.location = matrix @ (direction * 0.5)


class _Incomplete(RuntimeError):
    pass


def _publish(ctx, op, items):
    objects, meshes, groups = [], [], []
    binding = None

    def new_object(name, *, empty=False):
        mesh = None
        if not empty:
            mesh = bpy.data.meshes.new(name)
            meshes.append(mesh)
        obj = bpy.data.objects.new(name, mesh)
        objects.append(obj)
        obj.hide_render = True
        obj.display_type = 'WIRE'
        return obj

    try:
        if op.command == CYLINDERS:
            for original, matrix, params in items:
                _cylinder(new_object(original.name + ' Cylinder'), matrix, params)
        else:
            if op.command == ADD_END:
                proxy, _, params = items[0]
                location, radius = params.end, params.radius
                mod, ids = inputs(proxy)
            else:
                if not all(isfinite(n) and n > 0 for n in (op.radius, op.length)):
                    raise ValueError(_BAD)
                proxy = new_object('Capsule Proxy')
                proxy.location = ctx.scene.cursor.location
                location = proxy.location + Vector((0, 0, op.length))
                radius = op.radius
                tree = bpy.data.node_groups.new('Capsule Proxy', 'GeometryNodeTree')
                groups.append(tree)
                ids = _build(tree)
                mod = proxy.modifiers.new('Capsule Proxy', 'NODES')
                mod.node_group = tree
                for key in ('radius', 'length'):
                    getattr(mod.properties.inputs, ids[key]).value = getattr(op, key)
            if op.command != MAKE:
                empty = new_object(proxy.name + ' End', empty=True)
                empty.location = location
                empty.empty_display_type = 'SPHERE'
                empty.empty_display_size = max(0.001, radius * 0.4)
                empty.show_in_front = True
                binding = getattr(mod.properties.inputs, ids['endpoint'])
                if binding.value:
                    binding = None
                    raise ValueError(_STALE)
                binding.value = empty
                if binding.value != empty:
                    raise RuntimeError
            proxy.update_tag()
        for obj in objects:
            ctx.scene.collection.objects.link(obj)
    except _ERRORS:
        incomplete = False
        if binding is not None:
            try:
                if binding.value:
                    binding.value = None
                if binding.value:
                    incomplete = True
            except _ERRORS:
                incomplete = True
        for owner, created in ((bpy.data.objects, objects), (bpy.data.meshes, meshes),
                               (bpy.data.node_groups, groups)):
            for obj in reversed(created):
                try:
                    if created is objects:
                        owner.remove(obj, do_unlink=True)
                    elif not obj.users:
                        owner.remove(obj)
                    else:
                        incomplete = True
                except _ERRORS:
                    incomplete = True
        if incomplete:
            raise _Incomplete
        raise


class OBJECT_OT_axismeld_muscle_capsule(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_capsule'
    bl_label = 'Capsule Proxy'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    radius: FloatProperty(default=0.25, min=_MIN, max=_MAX, precision=4,
                          subtype='DISTANCE', options={'SKIP_SAVE'})
    length: FloatProperty(default=2.0, min=_MIN, max=_MAX, precision=4,
                          subtype='DISTANCE', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, items = _scope(context, self.command)
            self._names = tuple(row[0].name for row in items)
        except _ERRORS:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=430, title=_text(context, *_LABELS[self.command]),
            confirm_text=_text(context, 'Create', '创建'), translate=False)

    def draw(self, context):
        layout = self.layout
        if self.command in {MAKE, WITH_END}:
            layout.label(text=_text(context, '3D Cursor · Local +Z · Edit in Geometry Nodes modifier',
                                    '3D 游标处 · 局部 +Z · 可在几何节点修改器中调整'), translate=False)
            layout.prop(self, 'radius', text=_text(context, 'Radius', '半径'), translate=False)
            layout.prop(self, 'length', text=_text(context, 'Cap Center Distance', '端盖中心距'), translate=False)
        else:
            layout.label(text=f'{len(self._names)} · {self._names[0]}', icon='MESH_DATA', translate=False)
        if self.command in {WITH_END, ADD_END}:
            layout.label(text=_text(context, 'Move the new Empty to set direction and length.',
                                    '移动新增的空物体以控制方向与长度。'), translate=False)
            layout.label(text=_text(context, 'At the start point, use the fallback length along +Z.',
                                    '末端与起点重合时使用 +Z 方向的备用长度。'), translate=False)
        if self.command == CYLINDERS:
            layout.label(text=_text(context, 'Current frame · Full height including both caps',
                                    '当前帧静态副本 · 全高含两端半球'), translate=False)
        layout.label(text=_text(context, 'Non-rendering guides only. No rig or muscle simulation.',
                                '仅创建不参与渲染的代理，不绑定、不模拟肌肉。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                stamp, items = _scope(bpy.context, self.command)
                if stamp != self._stamp:
                    raise ValueError(_STALE)
                _publish(bpy.context, self, items)
        except _Incomplete:
            self.report({'WARNING'}, _text(context, 'Cleanup incomplete. Undo this operation.',
                                           '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _BAD))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_capsule('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_capsule,)
