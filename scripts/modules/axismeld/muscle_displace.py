# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent local normal displacement with segment or NURBS guides."""

from hashlib import blake2b
from math import isfinite
from uuid import uuid4

import bpy
from bpy.props import BoolProperty, FloatProperty, StringProperty

from . import context_view, curve_warp, layer_cleanup, menubar_runtime, muscle_bind, wire_rest
from .cleanup_selection import _text
from .translations import iface


CREATE = 'deform.create_muscle_displace'
CONNECT = 'deform.connect_muscle_displace'
DISCONNECT = 'deform.disconnect_muscle_displace'
CURVE = 'deform.connect_muscle_displace_curve'
UNCURVE = 'deform.disconnect_muscle_displace_curve'
ALL = 'deform.disconnect_all_muscle_displaces'
_LABELS = {
    CREATE: ('Create Displacement Segment', '创建位移线段控制器'),
    CONNECT: ('Connect Local Displacement on Copy', '连接副本局部位移'),
    DISCONNECT: ('Disconnect Selected Displacement Guide', '断开选定位移控制器'),
    CURVE: ('Drive Displacement Guide with NURBS', '连接 NURBS 位移引导线'),
    UNCURVE: ('Restore Displacement Segment', '断开曲线并恢复位移线段'),
    ALL: ('Disconnect All Guides on One Displacement Copy', '断开此位移副本的全部控制器'),
}
COMMANDS = frozenset(_LABELS)
_TAG = '_axismeld_displacement_v1'
_HASH = _TAG + '_structure'
_SLOTS = range(1, 5)
_PICK = 'Select a displacement guide and one static mesh or displacement copy'
_CURVE = 'Select a displacement segment and one independent open 3D NURBS without thickness'
_UNCURVE = 'Select a curve-driven displacement guide, optionally with its own curve'
_SINGLE = 'Select a displacement copy and one of its guides'
_ALL = 'Select one displacement copy with connected guides'
_BAD = 'Use intact, independent local displacement guides and copies'
_SHARED = 'All affected displacement copies must be visible, editable and in this scene only'
_STALE = 'The guide, geometry or connections changed. Reopen the command.'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, KeyError, IndexError,
           ValueError, MemoryError, OverflowError)


def _structure(tree):
    nodes = []
    for node in tree.nodes:
        flags = tuple(getattr(node, key, None) for key in (
            'operation', 'input_type', 'target_element', 'transform_space', 'component', 'use_clamp'))
        values = []
        for socket in node.inputs:
            if socket.is_linked or not socket.enabled or not hasattr(socket, 'default_value'):
                continue
            value = socket.default_value
            if socket.type == 'OBJECT' and value:
                raise ValueError(_BAD)
            if socket.type == 'VECTOR':
                value = tuple(value)
            values.append((socket.identifier, value))
        nodes.append((node.name, node.bl_idname, node.mute, flags, tuple(values)))
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name,
                    l.to_socket.identifier, l.is_muted) for l in tree.links)
    sockets = tuple((s.identifier, s.name, s.bl_socket_idname, s.in_out)
                    for s in tree.interface.items_tree if s.item_type == 'SOCKET')
    return blake2b(repr((nodes, links, sockets)).encode(), digest_size=20).hexdigest()


def _build(tree, guide):
    tree.is_modifier = True
    new = tree.interface.new_socket
    for side in ('INPUT', 'OUTPUT'):
        new(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    if guide:
        new(name='Curve', in_out='INPUT', socket_type='NodeSocketObject')
    else:
        for i in _SLOTS:
            new(name=f'Guide {i}', in_out='INPUT', socket_type='NodeSocketObject')
            for name, low, value in (('Radius', 0.0001, 1.0), ('Amplitude', -100000, 0.1)):
                socket = new(name=f'{name} {i}', in_out='INPUT', socket_type='NodeSocketFloat')
                socket.structure_type = 'SINGLE'
                socket.min_value, socket.max_value, socket.default_value = low, 100000, value

    def node(kind, x, y, **settings):
        n = tree.nodes.new(kind)
        n.location = (220 * x, y)
        for name, value in settings.items():
            setattr(n, name, value)
        return n

    def math(op, x, y, a, b):
        n = node('ShaderNodeMath', x, y, operation=op)
        for index, item in enumerate((a, b)):
            if isinstance(item, int):
                n.inputs[index].default_value = item
            else:
                link(item, n.inputs[index])
        return n.outputs[0]

    def geometry(name, y):
        info = node('GeometryNodeObjectInfo', 1, y, transform_space='RELATIVE')
        info.inputs['As Instance'].default_value = False
        link(group[name], info.inputs['Object'])
        return info.outputs['Geometry']

    link = tree.links.new
    group = node('NodeGroupInput', 0, 0).outputs
    if guide:
        edges = node('GeometryNodeCurveToMesh', 2, -50)
        link(geometry('Curve', -50), edges.inputs['Curve'])
        size = node('GeometryNodeAttributeDomainSize', 3, -50, component='MESH')
        link(edges.outputs['Mesh'], size.inputs['Geometry'])
        switch = node('GeometryNodeSwitch', 4, 150, input_type='GEOMETRY')
        link(math('GREATER_THAN', 3, 220, size.outputs['Edge Count'], 0), switch.inputs['Switch'])
        link(group['Geometry'], switch.inputs['False'])
        link(edges.outputs['Mesh'], switch.inputs['True'])
        result = switch.outputs[0]
        at = 5
    else:
        amount = None
        for i in _SLOTS:
            y = 380 - i * 390
            near = node('GeometryNodeProximity', 2, y, target_element='EDGES')
            link(geometry(f'Guide {i}', y), near.inputs[0])
            ratio = math('DIVIDE', 3, y, near.outputs['Distance'], group[f'Radius {i}'])
            weight = math('MAXIMUM', 5, y, math('SUBTRACT', 4, y, 1, ratio), 0)
            squared = math('MULTIPLY', 6, y, weight, weight)
            delta = math('MULTIPLY', 7, y, squared, group[f'Amplitude {i}'])
            delta = math('MULTIPLY', 8, y, delta, near.outputs['Is Valid'])
            amount = delta if amount is None else math('ADD', 8 + i, y, amount, delta)
        offset = node('ShaderNodeVectorMath', 13, 40, operation='SCALE')
        link(node('GeometryNodeInputNormal', 12, 50).outputs['Normal'], offset.inputs[0])
        link(amount, offset.inputs['Scale'])
        move = node('GeometryNodeSetPosition', 14, 200)
        link(group['Geometry'], move.inputs['Geometry'])
        link(offset.outputs[0], move.inputs['Offset'])
        result = move.outputs['Geometry']
        at = 15
    link(result, node('NodeGroupOutput', at, 200).inputs['Geometry'])
    tree[_HASH] = _structure(tree)


def _role(obj):
    if not obj or obj.type != 'MESH':
        return ''
    tag = obj.get(_TAG)
    if isinstance(tag, str) and len(tag) == 34 and tag == obj.data.get(_TAG):
        return tag[:2]
    return ''


def _inputs(obj, full):
    if (not _role(obj) or not wire_rest._static(obj) or obj.data.users != 1 or
            obj.rigid_body_constraint or len(obj.modifiers) != 1):
        raise ValueError(_BAD)
    mod = obj.modifiers[0]
    if mod.type != 'NODES' or not mod.show_viewport or not mod.node_group:
        raise ValueError(_BAD)
    tree = mod.node_group
    if (not wire_rest._local(tree) or tree.get(_TAG) != obj[_TAG] or tree.animation_data or
            tree.users != 1 or len(tree.nodes) > 60 or (full and tree.get(_HASH) != _structure(tree))):
        raise ValueError(_BAD)
    props = {s.name: getattr(mod.properties.inputs, s.identifier) for s in tree.interface.items_tree
             if s.item_type == 'SOCKET' and s.in_out == 'INPUT' and s.bl_socket_idname != 'NodeSocketGeometry'}
    if any(field.is_property_readonly('value') for field in props.values()):
        raise ValueError(_BAD)
    return props


def _curve_stamp(curve):
    state = wire_rest._curve(curve)
    if not state or state[0][0] != 'NURBS' or curve.data.users != 1 or len(set(state[1][0])) < 2:
        raise ValueError(_CURVE)
    return muscle_bind._identity(curve), state


def _guide_stamp(obj, full):
    if _role(obj) != 'G.' or len(obj.data.vertices) != 2 or len(obj.data.edges) != 1:
        raise ValueError(_BAD)
    props = _inputs(obj, full)
    curve = props['Curve'].value
    coords = tuple(tuple(p.co) for p in obj.data.vertices)
    if coords[0] == coords[1] or not all(isfinite(x) for co in coords for x in co):
        raise ValueError(_BAD)
    return (muscle_bind._identity(obj), obj[_TAG], obj.modifiers[0].node_group.session_uid,
            coords, _curve_stamp(curve) if curve else ())


def _slots(props):
    return tuple(props[f'Guide {i}'].value for i in _SLOTS)


def _copy_stamp(obj, props, full):
    return (muscle_bind._identity(obj), obj[_TAG], obj.modifiers[0].node_group.session_uid,
            muscle_bind._mesh_stamp(obj.data, full),
            tuple((o.session_uid, o.name) if o else () for o in _slots(props)),
            tuple((props[f'Radius {i}'].value, props[f'Amplitude {i}'].value) for i in _SLOTS))


def _affected(ctx, guide, visible):
    rows = []
    owners = bpy.data.user_map(subset={guide})[guide]
    # Also read the actual modifier inputs. The copy may be outside this view layer.
    for obj in bpy.data.objects:
        if _role(obj) == 'D.' and obj not in owners:
            for mod in obj.modifiers:
                if mod.type != 'NODES' or not mod.node_group:
                    continue
                for socket in mod.node_group.interface.items_tree:
                    if (socket.item_type == 'SOCKET' and socket.in_out == 'INPUT' and
                            socket.bl_socket_idname == 'NodeSocketObject' and
                            getattr(mod.properties.inputs, socket.identifier).value == guide):
                        owners.add(obj)
                        break
    for owner in owners:
        if owner == ctx.scene or isinstance(owner, bpy.types.Collection):
            continue
        if not isinstance(owner, bpy.types.Object) or _role(owner) != 'D.' or owner not in visible:
            raise ValueError(_SHARED)
        props = _inputs(owner, True)
        if guide not in _slots(props) or not owner.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data):
            raise ValueError(_SHARED)
        rows.append(_copy_stamp(owner, props, True))
    if len(rows) > 12:
        raise ValueError('At most twelve affected copies can be reviewed at once')
    if layer_cleanup._shared(ctx, {guide, *owners.intersection(visible)}):
        raise ValueError(_SHARED)
    return tuple(sorted(rows))


def _scope(ctx, command, *, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    view = ctx.space_data
    if command not in COMMANDS or not view.show_object_viewport_mesh or not view.show_object_select_mesh:
        raise ValueError(_BAD)
    stamp = (command, ctx.scene.session_uid, ctx.workspace.session_uid, ctx.view_layer.as_pointer(),
             view.as_pointer(), ctx.scene.frame_current_final)
    if command == CREATE:
        location = tuple(ctx.scene.cursor.location)
        if not all(map(isfinite, location)):
            raise ValueError(_BAD)
        return stamp + (location,), (None, None, (), ())
    chosen = tuple(ctx.selected_objects)
    visible = context_view.selectable(ctx)
    reason = {CONNECT: _PICK, DISCONNECT: _SINGLE, ALL: _ALL, CURVE: _CURVE, UNCURVE: _UNCURVE}[command]
    if (not 1 <= len(chosen) <= 2 or ctx.active_object not in chosen or
            any(o not in visible or not o.visible_get(view_layer=ctx.view_layer, viewport=view) for o in chosen)):
        raise ValueError(reason)
    stamp += (ctx.active_object.session_uid, tuple(o.session_uid for o in chosen))
    guide = next((o for o in chosen if _role(o) == 'G.'), None)
    other = next((o for o in chosen if o != guide), None)
    if command in {CURVE, UNCURVE}:
        if not guide:
            raise ValueError(reason)
        field = _inputs(guide, full)['Curve']
        old = field.value
        if not old:
            stamp += (_guide_stamp(guide, full),)
        elif old.type != 'CURVE':
            raise ValueError(_BAD)
        if command == CURVE:
            if old or not other:
                raise ValueError(reason)
            stamp += (_curve_stamp(other),)
        else:
            if not old or (other and old != other):
                raise ValueError(reason)
            stamp += (muscle_bind._identity(old),)
        affected = _affected(ctx, guide, visible) if full else ()
        return stamp + (guide[_TAG], muscle_bind._identity(guide), guide.modifiers[0].node_group.session_uid,
                        affected), (guide, other or old, (field,), affected)
    if command == ALL:
        if guide or len(chosen) != 1:
            raise ValueError(reason)
    elif not guide or not other:
        raise ValueError(reason)
    if not other or other.type != 'MESH':
        raise ValueError(reason)
    if command == CONNECT:
        stamp += (_guide_stamp(guide, full),)
        if not _role(other):
            if (other.modifiers or not wire_rest._static(other) or other.rigid_body_constraint or
                    other.data.asset_data or _TAG in other or not curve_warp._mesh_data_allowed(other)):
                raise ValueError(_PICK)
            return stamp + (muscle_bind._identity(other), muscle_bind._mesh_stamp(other.data, full)), (
                other, guide, (), ())
    if _role(other) != 'D.' or (full and layer_cleanup._shared(ctx, {other})):
        raise ValueError(reason)
    props = _inputs(other, full)
    slots = _slots(props)
    stamp += (_copy_stamp(other, props, full),)
    if command == CONNECT:
        if guide in slots or None not in slots:
            raise ValueError('The guide is already connected or all four slots are in use')
        index = slots.index(None) + 1
        fields = tuple(props[f'{name} {index}'] for name in ('Guide', 'Radius', 'Amplitude'))
    else:
        if any(item and _role(item) != 'G.' for item in slots):
            raise ValueError(_BAD)
        fields = tuple(props[f'Guide {i}'] for i, item in enumerate(slots, 1)
                       if item and (command == ALL or item == guide))
        if not fields or (command == DISCONNECT and len(fields) != 1):
            raise ValueError(reason)
    return stamp, (other, guide, fields, ())


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _BAD


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


class _Incomplete(RuntimeError):
    pass


def _write(owner, fields, values):
    old = tuple(field.value for field in fields)
    try:
        for field, value in zip(fields, values, strict=True):
            field.value = value
            if field.value != value:
                raise ValueError(_BAD)
        owner.update_tag()
    except Exception:
        failed = False
        for field, previous in zip(fields, old):
            try:
                field.value = previous
                if field.value != previous:
                    failed = True
            except _ERRORS:
                failed = True
        try:
            owner.update_tag()
        except _ERRORS:
            failed = True
        if failed:
            raise _Incomplete
        raise


def _new(ctx, source, guide, op):
    segment = source is None
    name = 'Displacement Segment' if segment else 'Displacement Copy'
    token = ('G.' if segment else 'D.') + uuid4().hex
    obj = tree = None
    mesh = bpy.data.meshes.new(name) if segment else source.data.copy()
    try:
        mesh.use_fake_user = False
        mesh.name = name
        mesh[_TAG] = token
        if segment:
            z = op.length * 0.5
            mesh.from_pydata([(0, 0, -z), (0, 0, z)], [(0, 1)], [])
            mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        obj[_TAG] = token
        obj.hide_render = True
        if segment:
            obj.location = ctx.scene.cursor.location
            obj.display_type = 'WIRE'
            obj.show_in_front = True
        else:
            obj.matrix_world = source.matrix_world.copy()
        tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
        tree[_TAG] = token
        _build(tree, segment)
        mod = obj.modifiers.new(name, 'NODES')
        mod.node_group = tree
        if not segment:
            props = _inputs(obj, False)
            for key, value in (('Guide 1', guide), ('Radius 1', op.radius), ('Amplitude 1', op.amplitude)):
                props[key].value = value
                if props[key].value != value:
                    raise ValueError(_BAD)
        ctx.scene.collection.objects.link(obj)
        obj.update_tag()
        ctx.view_layer.update()
        if obj not in context_view.selectable(ctx):
            raise ValueError(_BAD)
    except Exception:
        failed = False
        if obj is not None:
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except _ERRORS:
                failed = True
        for owner, block in ((bpy.data.node_groups, tree), (bpy.data.meshes, mesh)):
            if block is not None:
                try:
                    if block.users:
                        raise RuntimeError
                    owner.remove(block)
                except _ERRORS:
                    failed = True
        if failed:
            raise _Incomplete
        raise


class OBJECT_OT_axismeld_muscle_displace(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_displace'
    bl_label = 'Local Displacement Guides'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    length: FloatProperty(name='Length', subtype='DISTANCE', min=0.001, max=100000,
                          default=1, options={'SKIP_SAVE'})
    radius: FloatProperty(name='Radius', subtype='DISTANCE', min=0.0001, max=100000,
                          default=1, options={'SKIP_SAVE'})
    amplitude: FloatProperty(name='Amplitude', subtype='DISTANCE', min=-100000, max=100000,
                             default=0.1, options={'SKIP_SAVE'})
    include_copies: BoolProperty(default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, (owner, other, fields, affected) = _scope(context, self.command, full=True)
            self._names = tuple(o.name for o in (owner, other) if o)
            self._count = len(fields)
            self._affected = tuple(row[0][1] for row in affected)
            self._unplug = tuple(field.value.name for field in fields) if self.command == ALL else ()
            self.include_copies = False
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _BAD))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=_text(context, *_LABELS[self.command]), translate=False)

    def draw(self, context):
        layout = self.layout
        for name in self._names:
            layout.label(text=name, translate=False)
        if self.command == CREATE:
            layout.prop(self, 'length', text=_text(context, 'Segment Length', '线段长度'))
            layout.label(text=_text(context, 'Centered at 3D cursor · World Z · Viewport only',
                                    '以 3D 游标为中心 · 世界 Z 轴 · 仅视区'))
        elif self.command == CONNECT:
            if not self._count:
                layout.label(text=_text(context, 'Create a non-rendering copy at the original position.',
                                        '在原位建立不渲染的独立位移副本。'))
            else:
                layout.label(text=_text(context, 'Set the first empty slot on this copy.',
                                        '设置此副本的第一个空位。'))
            layout.prop(self, 'radius', text=_text(context, 'Local Radius', '局部作用半径'))
            layout.prop(self, 'amplitude', text=_text(context, 'Normal Amplitude', '法线位移振幅'))
            layout.label(text=_text(context, 'Only existing vertices within the radius move.',
                                    '仅影响半径内的已有顶点，不细分网格。'), icon='INFO')
        elif self.command in {CURVE, UNCURVE}:
            if self.command == CURVE:
                layout.label(text=_text(context, 'Use the curve in world space instead of the segment.',
                                        '以曲线的世界位置取代线段。'))
            else:
                layout.label(text=_text(context, 'Keep the curve and restore the original segment.',
                                        '保留曲线，恢复原线段。'))
            layout.label(text=_text(context, 'Affected copies', '受影响的副本')
                         + f' ({len(self._affected)})', translate=False)
            for name in self._affected:
                layout.label(text=name, icon='MESH_DATA', translate=False)
            if self._affected:
                layout.prop(self, 'include_copies', text=_text(
                    context, 'Also update these unselected copies', '同意同时更新上述未选副本'))
        else:
            for name in self._unplug:
                layout.label(text=name, icon='MESH_DATA', translate=False)
            layout.label(text=_text(context, 'Clear references only. Keep all objects and slot settings.',
                                    '仅断开引用，保留物体、半径和振幅。'))

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, (owner, other, fields, affected) = _scope(ctx, self.command, full=True)
                if stamp != self._stamp or not all(map(isfinite, (self.length, self.radius, self.amplitude))):
                    raise ValueError(_STALE)
                if affected and not self.include_copies:
                    raise ValueError('Confirm the affected displacement copies first')
                if self.command == CONNECT and self.amplitude == 0.0:
                    raise ValueError('Use a nonzero displacement amplitude')
                if not fields:
                    _new(ctx, owner, other, self)
                elif self.command == CONNECT:
                    _write(owner, fields, (other, self.radius, self.amplitude))
                elif self.command == CURVE:
                    _write(owner, fields, (other,))
                else:
                    _write(owner, fields, (None,) * len(fields))
        except _Incomplete:
            self.report({'WARNING'}, _text(context, 'Cleanup incomplete. Undo this operation.',
                                           '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_displace('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_displace,)
