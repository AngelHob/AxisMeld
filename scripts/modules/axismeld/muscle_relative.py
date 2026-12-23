# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Layer one managed Surface Deform delta over a matching Armature, on a new mesh."""

from uuid import uuid4

import bpy
from bpy.props import StringProperty

from . import (context_view, curve_warp, layer_cleanup, menubar_runtime, muscle_bind as bind,
               muscle_displace, wire_rest)
from .cleanup_selection import _text
from .translations import iface

SETUP = 'deform.muscle_relative_copy'
ON = 'deform.muscle_relative_on'
OFF = 'deform.muscle_relative_off'
_LABELS = {
    SETUP: ('Layer a Surface Offset on a Rigged Copy', '在骨架蒙皮副本上叠加表面偏移'),
    ON: ('Add Surface Offset to Armature Result', '在骨架结果上叠加表面偏移'),
    OFF: ('Use Surface Positions Alone', '仅使用表面变形位置'),
}
COMMANDS = frozenset(_LABELS)
_TAG = '_axismeld_relative_skin_v1'
_HASH = '_axismeld_relative_graph_v1'
_SOCKET = 'Relative Offset'
_ARM, _SKIN = 'Armature Mesh', 'Surface Skin'
_PICK = 'Select a bound surface skin and a mesh with one Armature modifier and the same local base mesh'
_COPY = 'Select one intact relative skin copy with the opposite setting'
_CHANGED = 'The source objects, matching mesh data or modifier settings changed'
_LOCAL = 'Use visible independent local meshes and keep their vertex and face order unchanged'
_NAMES = ('Point Count', 'Edge Count', 'Face Corner Count', 'Face Count')
_ERRORS = bind._ERRORS + (ArithmeticError,)


def _build(tree, size):
    tree.is_modifier = True
    new = tree.interface.new_socket
    for side in ('INPUT', 'OUTPUT'):
        new(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    for label in (_ARM, _SKIN):
        new(name=label, in_out='INPUT', socket_type='NodeSocketObject')
    relative = new(name=_SOCKET, in_out='INPUT', socket_type='NodeSocketBool')
    relative.structure_type = 'SINGLE'
    relative.default_value = True
    link = tree.links.new

    def node(kind, x, y, **kwargs):
        n = tree.nodes.new(kind)
        n.location = (230 * x, y)
        for name, value in kwargs.items():
            setattr(n, name, value)
        return n

    source = node('NodeGroupInput', 0, 200).outputs
    base = source['Geometry']
    index = node('GeometryNodeInputIndex', 1, -580).outputs[0]
    pos = node('GeometryNodeInputPosition', 1, -720).outputs[0]
    shapes, points = [base], []
    for i, label in enumerate((_ARM, _SKIN)):
        info = node('GeometryNodeObjectInfo', 1, 480 - i * 520, transform_space='ORIGINAL')
        link(source[label], info.inputs['Object'])
        info.inputs['As Instance'].default_value = False
        geometry = info.outputs['Geometry']
        shapes.append(geometry)
        sample = node('GeometryNodeSampleIndex', 2, 80 - i * 450, domain='POINT',
                      data_type='FLOAT_VECTOR', clamp=False)
        link(geometry, sample.inputs['Geometry'])
        link(index, sample.inputs['Index'])
        link(pos, sample.inputs['Value'])
        points.append(sample.outputs['Value'])

    delta = node('ShaderNodeVectorMath', 3, -420, operation='SUBTRACT')
    link(points[1], delta.inputs[0])
    link(pos, delta.inputs[1])
    add = node('ShaderNodeVectorMath', 4, -160, operation='ADD')
    link(points[0], add.inputs[0])
    link(delta.outputs['Vector'], add.inputs[1])
    choose = node('GeometryNodeSwitch', 5, -180, input_type='VECTOR')
    link(source[_SOCKET], choose.inputs['Switch'])
    link(points[1], choose.inputs['False'])
    link(add.outputs['Vector'], choose.inputs['True'])

    # Invalid or removed sources must never collapse the preview onto the origin.
    groups = []
    for i, shape in enumerate(shapes):
        top = 3200 - i * 940
        domain = node('GeometryNodeAttributeDomainSize', 2, top, component='MESH')
        link(shape, domain.inputs['Geometry'])
        conditions = []
        for j, (name, count) in enumerate(zip(_NAMES, size)):
            compare = node('FunctionNodeCompare', 3, top - j * 220, data_type='INT', operation='EQUAL')
            link(domain.outputs[name], compare.inputs['A'])
            compare.inputs['B'].default_value = count
            conditions.append(compare.outputs[0])
        current = conditions.pop(0)
        for j, condition in enumerate(conditions):
            both = node('FunctionNodeBooleanMath', 4, top - j * 215, operation='AND')
            link(current, both.inputs[0])
            link(condition, both.inputs[1])
            current = both.outputs[0]
        groups.append(current)
    valid = groups.pop(0)
    for i, group in enumerate(groups):
        both = node('FunctionNodeBooleanMath', 5, 1700 - i * 350, operation='AND')
        link(valid, both.inputs[0])
        link(group, both.inputs[1])
        valid = both.outputs[0]
    result = node('GeometryNodeSetPosition', 6, 300)
    link(base, result.inputs['Geometry'])
    link(valid, result.inputs['Selection'])
    link(choose.outputs['Output'], result.inputs['Position'])
    link(result.outputs['Geometry'], node('NodeGroupOutput', 7, 300).inputs['Geometry'])
    tree[_HASH] = muscle_displace._structure(tree)


def _sockets(obj, full):
    token = obj.get(_TAG)
    if (not isinstance(token, str) or len(token) != 32 or token != obj.data.get(_TAG) or
            len(obj.modifiers) != 1 or obj.constraints or obj.animation_data or obj.data.animation_data or
            obj.data.shape_keys or obj.rigid_body or obj.rigid_body_constraint):
        raise ValueError(_COPY)
    mod = obj.modifiers[0]
    if mod.type != 'NODES' or not mod.show_viewport:
        raise ValueError(_COPY)
    tree = mod.node_group
    if (not wire_rest._local(tree) or tree.users != 1 or tree.animation_data or tree.get(_TAG) != token or
            len(tree.nodes) > 64 or (full and tree.get(_HASH) != muscle_displace._structure(tree))):
        raise ValueError(_COPY)
    inputs = {s.name: getattr(mod.properties.inputs, s.identifier)
              for s in tree.interface.items_tree if s.item_type == 'SOCKET' and s.in_out == 'INPUT' and
              s.bl_socket_idname != 'NodeSocketGeometry'}
    if set(inputs) != {_SOCKET, _ARM, _SKIN} or inputs[_SOCKET].is_property_readonly('value'):
        raise ValueError(_COPY)
    return inputs


def _plan(ctx, command, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    selected = tuple(ctx.selected_objects)
    setup = command == SETUP
    error = _PICK if setup else _COPY
    if (reason or command not in COMMANDS or len(selected) != (2 if setup else 1) or
            ctx.active_object not in selected or ctx.active_object != ctx.view_layer.objects.active or
            any(o.type != 'MESH' for o in selected)):
        raise ValueError(reason or error)
    output = None if setup else ctx.active_object
    flag = None
    if setup:
        skin = next((o for o in selected if bind.is_skin(o)), None)
        arm = next((o for o in selected if o != skin), None)
    else:
        sockets = _sockets(output, full)
        flag = sockets[_SOCKET]
        arm, skin = sockets[_ARM].value, sockets[_SKIN].value
        if flag.value == (command == ON) or output.parent != arm or output.parent_type != 'OBJECT':
            raise ValueError(error)
    if (not arm or not skin or arm == skin or arm.type != 'MESH' or skin.type != 'MESH' or
            len(arm.modifiers) != 1 or arm.modifiers[0].type != 'ARMATURE' or
            not curve_warp._mesh_data_allowed(arm) or not wire_rest._static(skin)):
        raise ValueError(error)
    rigmod = arm.modifiers[0]
    rig = rigmod.object
    driver = bind.driver(skin)
    surface = bind._binding(skin)
    if (not rig or rig.type != 'ARMATURE' or not rigmod.show_viewport or not rigmod.use_vertex_groups or
            not bind.is_proxy(driver) or not surface.show_viewport or surface.vertex_group or
            surface.use_sparse_bind or surface.invert_vertex_group or surface.strength != 1.0 or
            arm.data.shape_keys or arm.data.animation_data or arm.rigid_body or
            (arm.parent and (arm.parent != rig or arm.parent_type != 'OBJECT'))):
        raise ValueError(error)
    meshes = (arm, skin) if setup else (arm, skin, output)
    if (len(set(meshes)) != len(meshes) or any(o.mode != 'OBJECT' or not wire_rest._local(o) or
            not wire_rest._local(o.data) or o.data.users != 1 or o.asset_data or o.data.asset_data or
            o.is_instancer or ctx.view_layer.objects.get(o.name) != o for o in meshes)):
        raise ValueError(_LOCAL)
    size = bind._mesh_stamp(arm.data, False)
    if (size[0] > 1_000_000 or size[2] > 4_000_000 or
            any(bind._mesh_stamp(o.data, False) != size for o in meshes[1:])):
        raise ValueError(error)
    stamp = (command, ctx.scene.session_uid, ctx.workspace.session_uid, ctx.view_layer.as_pointer(),
             ctx.space_data.as_pointer(), ctx.scene.frame_current_final, ctx.active_object.session_uid,
             tuple(bind._identity(o) for o in (*meshes, rig, driver)), rigmod.as_pointer(),
             surface.as_pointer(), flag.value if flag is not None else None, size)
    if full:
        if (not set(selected).issubset(context_view.selectable(ctx)) or layer_cleanup._shared(ctx, set(meshes)) or
                any(o.select_get(view_layer=ctx.view_layer) and o not in selected for o in ctx.view_layer.objects)):
            raise ValueError(_LOCAL)
        original = bind._mesh_stamp(arm.data, True)
        if any(bind._mesh_stamp(o.data, True) != original for o in meshes[1:]):
            raise ValueError(_LOCAL)
        graph = ctx.view_layer.depsgraph
        evaluated = tuple(bind._mesh_stamp(o.evaluated_get(graph).data, True) for o in meshes[:2])
        if any(value[0] != size for value in evaluated):
            raise ValueError(_CHANGED)
        stamp += (original, evaluated)
    return stamp, (arm, skin, output, flag)


def available(context, command):
    try:
        _plan(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _CHANGED


def target(context, command):
    try:
        return _plan(context, command)[0]
    except _ERRORS:
        return None


def _create(ctx, arm, skin):
    name = 'Relative Surface · ' + arm.name
    token = uuid4().hex
    mesh = obj = tree = None
    try:
        mesh = arm.data.copy()
        mesh.use_fake_user = False
        mesh.name = name
        obj = bpy.data.objects.new(name, mesh)
        obj.parent = arm
        obj.hide_render = True
        tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
        obj[_TAG] = mesh[_TAG] = tree[_TAG] = token
        _build(tree, bind._mesh_stamp(mesh, False))
        mod = obj.modifiers.new('Relative Surface', 'NODES')
        mod.node_group = tree
        fields = _sockets(obj, False)
        for key, value in ((_ARM, arm), (_SKIN, skin), (_SOCKET, True)):
            fields[key].value = value
            if fields[key].value != value:
                raise ValueError(_CHANGED)
        ctx.scene.collection.objects.link(obj)
        obj.update_tag()
        ctx.view_layer.update()
        if obj not in context_view.selectable(ctx):
            raise ValueError(_LOCAL)
    except Exception as exc:
        failed = False
        if obj is not None:
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except _ERRORS:
                failed = True
        for pool, item in ((bpy.data.node_groups, tree), (bpy.data.meshes, mesh)):
            if item is not None:
                try:
                    if item.users:
                        raise RuntimeError
                    pool.remove(item)
                except _ERRORS:
                    failed = True
        if failed:
            raise bind._Incomplete from exc
        raise ValueError(_CHANGED) from exc


def _set(obj, field, value):
    before = field.value
    try:
        field.value = value
        obj.update_tag()
        if field.value != value:
            raise ValueError(_CHANGED)
    except _ERRORS:
        try:
            field.value = before
            obj.update_tag()
            if field.value != before:
                raise bind._Incomplete
        except _ERRORS as exc:
            raise bind._Incomplete from exc
        raise


class OBJECT_OT_axismeld_muscle_relative(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_relative'
    bl_label = 'Relative Surface Offset'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, (arm, skin, obj, _) = _plan(context, self.command, True)
            self._names = arm.name, skin.name, obj.name if obj else ''
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _CHANGED))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=495, title=_text(context, *_LABELS[self.command]), translate=False)

    def draw(self, context):
        arm, skin, output = self._names
        layout = self.layout
        layout.label(text=arm, icon='MOD_ARMATURE', translate=False)
        layout.label(text=skin, icon='MOD_MESHDEFORM', translate=False)
        if output:
            layout.label(text=output, icon='GEOMETRY_NODES', translate=False)
        else:
            layout.label(text=_text(context, 'Create one non-rendering child of the rigged mesh. Keep both inputs.',
                                    '在骨架蒙皮下创建禁渲染副本，保留两个输入。'), translate=False)
        if self.command == OFF:
            layout.label(text=_text(context, 'Use only the surface positions in local space.',
                                    '仅使用表面蒙皮的局部点位置。'), translate=False)
        else:
            layout.label(text=_text(context, 'Add the local offset from the base mesh to each posed vertex.',
                                    '把表面相对底网的局部偏移加到骨架变形后的每个点。'), translate=False)
        layout.label(text=_text(context, 'Keep both base meshes and vertex order unchanged.',
                                '请勿更改底网和点序。数量相同的换序无法实时识别。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, (arm, skin, obj, flag) = _plan(ctx, self.command, True)
                if stamp != self._stamp:
                    raise ValueError(_CHANGED)
                if self.command == SETUP:
                    _create(ctx, arm, skin)
                else:
                    _set(obj, flag, self.command == ON)
        except bind._Incomplete:
            self.report({'WARNING'}, _text(context, 'Cleanup incomplete. Undo this operation.',
                                           '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _CHANGED))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_relative('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda ctx, command=key: available(ctx, command)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_relative,)
