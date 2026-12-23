# SPDX-License-Identifier: GPL-2.0-or-later
"""Endpoint proximity drives signed local normal correction on a separate mesh."""

from math import isfinite
from uuid import uuid4

import bpy
from bpy.props import FloatProperty, StringProperty

from . import (context_view, curve_warp, layer_cleanup, menubar_runtime, muscle_bind,
               muscle_displace, wire_rest)
from .cleanup_selection import _text
from .translations import iface


CREATE = 'deform.create_muscle_collision'
CONNECT = 'deform.connect_muscle_collision'
DISCONNECT = 'deform.disconnect_muscle_collision'
ALL = 'deform.disconnect_all_muscle_collisions'
_LABELS = {
    CREATE: ('Create Proximity Guide', '创建接近修形引导线'),
    CONNECT: ('Connect Proximity Correction on Copy', '连接副本接近修形'),
    DISCONNECT: ('Disconnect Selected Proximity Guide', '断开选定接近修形引导线'),
    ALL: ('Disconnect All Proximity Guides on Copy', '断开此副本的全部接近修形'),
}
COMMANDS = frozenset(_LABELS)
_TAG = '_axismeld_contact_v1'
_HASH = _TAG + '_structure'
_SLOTS = range(1, 5)
_NAMES = ('Guide', 'Contact Distance', 'Radius', 'Strength')
_BAD = 'Use intact local proximity guides and independent correction copies'
_STALE = 'The pose, mesh, guide or slot assignment changed. Reopen the command.'
_REASONS = {
    CREATE: 'Select two independent empties or an armature with two connected pose bones selected',
    CONNECT: 'Select one proximity guide and one static mesh or correction copy',
    DISCONNECT: 'Select one correction copy and one of its proximity guides',
    ALL: 'Select one correction copy with connected guides',
}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, KeyError, IndexError,
           ValueError, MemoryError, OverflowError)


def _build(tree):
    tree.is_modifier = True
    socket = tree.interface.new_socket
    for side in ('INPUT', 'OUTPUT'):
        socket(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    for i in _SLOTS:
        socket(name=f'Guide {i}', in_out='INPUT', socket_type='NodeSocketObject')
        for name, low, default in zip(_NAMES[1:], (0.0001, 0.0001, -100000.0), (0.25, 0.75, 0.1)):
            s = socket(name=f'{name} {i}', in_out='INPUT', socket_type='NodeSocketFloat')
            s.structure_type = 'SINGLE'
            s.min_value, s.max_value, s.default_value = low, 100000.0, default

    def node(kind, x, y, **settings):
        n = tree.nodes.new(kind)
        n.location = (220 * x, y)
        for k, v in settings.items():
            setattr(n, k, v)
        return n

    def vector(operation, x, y, a, b=None):
        n = node('ShaderNodeVectorMath', x, y, operation=operation)
        link(a, n.inputs[0])
        if b is not None:
            link(b, n.inputs['Scale'] if operation == 'SCALE' else n.inputs[1])
        return n.outputs['Value' if operation == 'DISTANCE' else 'Vector']

    def scalar(operation, x, y, a, b=None):
        n = node('ShaderNodeMath', x, y, operation=operation)
        link(a, n.inputs[0])
        if b is not None:
            link(b, n.inputs[1])
        else:
            n.inputs[1].default_value = 0.0
        return n.outputs[0]

    link = tree.links.new
    group = node('NodeGroupInput', 0, 660).outputs
    position = node('GeometryNodeInputPosition', 1, 720).outputs['Position']
    normal = node('GeometryNodeInputNormal', 3, 720).outputs['Normal']
    total = None
    for i in _SLOTS:
        y = 320 - 1100 * (i - 1)
        info = node('GeometryNodeObjectInfo', 1, y, transform_space='RELATIVE')
        info.inputs['As Instance'].default_value = False
        link(group[f'Guide {i}'], info.inputs['Object'])
        size = node('GeometryNodeAttributeDomainSize', 2, y - 410, component='MESH')
        link(info.outputs['Geometry'], size.inputs['Geometry'])
        present = scalar('GREATER_THAN', 3, y - 410, size.outputs['Edge Count'])
        ends = []
        for index in (0, 1):
            sample = node('GeometryNodeSampleIndex', 2, y - 630 - index * 250,
                          data_type='FLOAT_VECTOR', domain='POINT', clamp=False)
            link(info.outputs['Geometry'], sample.inputs['Geometry'])
            link(position, sample.inputs['Value'])
            sample.inputs['Index'].default_value = index
            ends.append(sample.outputs['Value'])
        distance = vector('DISTANCE', 3, y, *ends)
        summed = vector('ADD', 3, y - 680, *ends)
        half = node('ShaderNodeValue', 3, y - 925).outputs[0]
        half.default_value = 0.5
        mid = vector('SCALE', 4, y - 680, summed, half)
        radial = vector('DISTANCE', 5, y - 680, position, mid)
        scale = scalar('MULTIPLY', 6, y - 390, present, group[f'Strength {i}'])
        for j, (field, name) in enumerate(((distance, 'Contact Distance'), (radial, 'Radius'))):
            weight = node('ShaderNodeMapRange', 6, y - j * 680, interpolation_type='SMOOTHSTEP')
            link(field, weight.inputs['Value'])
            weight.inputs['From Min'].default_value = 0.0
            link(group[f'{name} {i}'], weight.inputs['From Max'])
            weight.inputs['To Min'].default_value = 1.0
            weight.inputs['To Max'].default_value = 0.0
            scale = scalar('MULTIPLY', 7 + j, y - j * 360, scale, weight.outputs[0])
        total = scale if total is None else scalar('ADD', 8 + i, y, total, scale)
    delta = vector('SCALE', 13, 710, normal, total)
    move = node('GeometryNodeSetPosition', 14, 710)
    link(group['Geometry'], move.inputs['Geometry'])
    link(delta, move.inputs['Offset'])
    link(move.outputs['Geometry'], node('NodeGroupOutput', 15, 710).inputs['Geometry'])
    tree[_HASH] = muscle_displace._structure(tree)


def _role(obj):
    if not obj or obj.type != 'MESH':
        return ''
    tag = obj.get(_TAG)
    if isinstance(tag, str) and len(tag) == 34 and tag == obj.data.get(_TAG):
        return tag[:2]
    return ''


def is_control(obj):
    return _role(obj) == 'G.'


def is_copy(obj):
    return _role(obj) == 'M.'


def _inputs(obj, full=False):
    if not is_copy(obj) or len(obj.modifiers) != 1:
        raise ValueError(_BAD)
    mod = obj.modifiers[0]
    if mod.type != 'NODES' or not mod.node_group or mod.node_group.get(_TAG) != obj[_TAG]:
        raise ValueError(_BAD)
    tree = mod.node_group
    if len(tree.nodes) > 96 or (full and (
            not mod.show_viewport or tree.animation_data or tree.users != 1 or
            not wire_rest._local(tree) or tree.get(_HASH) != muscle_displace._structure(tree) or
            any(n.interpolation_type != 'SMOOTHSTEP' for n in tree.nodes
                if n.bl_idname == 'ShaderNodeMapRange') or
            any(n.domain != 'POINT' or n.data_type != 'FLOAT_VECTOR' or n.clamp
                for n in tree.nodes if n.bl_idname == 'GeometryNodeSampleIndex') or
            any(n.outputs[0].default_value != 0.5 for n in tree.nodes if n.bl_idname == 'ShaderNodeValue'))):
        raise ValueError(_BAD)
    props = {s.name: getattr(mod.properties.inputs, s.identifier) for s in tree.interface.items_tree
             if s.item_type == 'SOCKET' and s.in_out == 'INPUT' and s.bl_socket_idname != 'NodeSocketGeometry'}
    return tuple(tuple(props[f'{name} {i}'] for name in _NAMES) for i in _SLOTS)


def controls(obj):
    try:
        return tuple(slot[0].value for slot in _inputs(obj) if is_control(slot[0].value))
    except _ERRORS:
        return ()



def _endpoints(ctx, selected, names=None):
    reason = _REASONS[CREATE]
    if any(not wire_rest._local(o) or o.mode != 'OBJECT' or o.parent or o.constraints or
           o.modifiers or o.instance_type != 'NONE' or o.rigid_body or o.rigid_body_constraint or
           (o.animation_data and o.animation_data.drivers) or
           not o.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) for o in selected):
        raise ValueError(reason)
    graph = ctx.view_layer.depsgraph
    if len(selected) == 2 and all(o.type == 'EMPTY' for o in selected):
        if names and any(names):
            raise ValueError(reason)
        ends = []
        for obj in selected:
            world = obj.evaluated_get(graph).matrix_world.copy()
            ends.append((obj, '', world, world.translation.copy()))
    elif len(selected) == 1 and selected[0].type == 'ARMATURE':
        rig = selected[0]
        if (not rig.pose or not wire_rest._local(rig.data) or rig.data.pose_position != 'POSE' or
                rig.data.animation_data or any(p.constraints for p in rig.pose.bones)):
            raise ValueError(reason)
        bones = ([rig.pose.bones.get(name) for name in names] if names else
                 [p for p in rig.pose.bones if p.select])
        if len(bones) != 2 or any(not p or p.hide or p.bone.hide_select or
                                  (p.bone.collections and not any(c.is_visible_effectively
                                                                  for c in p.bone.collections))
                                  for p in bones):
            raise ValueError(reason)
        parent, child = bones
        if parent.parent == child and names is None:
            parent, child = child, parent
        if child.parent != parent or not child.bone.use_connect:
            raise ValueError(reason)
        evaluated = rig.evaluated_get(graph)
        world = evaluated.matrix_world
        ends = []
        for bone, endpoint in ((parent, 'head'), (child, 'tail')):
            pose = evaluated.pose.bones[bone.name]
            ends.append((rig, bone.name, world @ pose.matrix, world @ getattr(pose, endpoint)))
    else:
        raise ValueError(reason)
    for _, _, matrix, point in ends:
        if (not all(map(isfinite, point)) or not all(isfinite(v) for row in matrix for v in row)
                or abs(matrix.determinant()) < 1e-10):
            raise ValueError(_BAD)
    return tuple(ends)


def _end_stamp(ends):
    return tuple((muscle_bind._identity(o), bone, tuple(map(tuple, matrix)), tuple(point))
                 for o, bone, matrix, point in ends)


def _guide(ctx, guide):
    if (not is_control(guide) or not wire_rest._static(guide) or guide.data.users != 1 or
            len(guide.data.vertices) != 2 or len(guide.data.edges) != 1 or
            len(guide.modifiers) != 2 or guide.rigid_body_constraint):
        raise ValueError(_BAD)
    hooks = tuple(guide.modifiers)
    if any(h.type != 'HOOK' or not h.object or not h.show_viewport or h.strength != 1.0 or
           h.falloff_type != 'NONE' or h.vertex_group or tuple(h.vertex_indices) != (i,)
           for i, h in enumerate(hooks)):
        raise ValueError(_BAD)
    owners = tuple(dict.fromkeys(h.object for h in hooks))
    ends = _endpoints(ctx, owners, tuple(h.subtarget for h in hooks))
    evaluated = guide.evaluated_get(ctx.view_layer.depsgraph)
    positions = tuple(evaluated.matrix_world @ v.co for v in evaluated.data.vertices)
    if len(positions) != 2 or not all(isfinite(v) for point in positions for v in point):
        raise ValueError(_BAD)
    rest = tuple(tuple(v.co) for v in guide.data.vertices)
    return (muscle_bind._identity(guide), guide[_TAG], rest, _end_stamp(ends),
            tuple(tuple(map(tuple, h.matrix_inverse)) for h in hooks), tuple(map(tuple, positions)))


def _scope(ctx, command, *, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    view = ctx.space_data
    if command not in COMMANDS or not view.show_object_viewport_mesh or not view.show_object_select_mesh:
        raise ValueError(_BAD)
    stamp = (command, ctx.scene.session_uid, ctx.workspace.session_uid, ctx.view_layer.as_pointer(),
             view.as_pointer(), ctx.scene.frame_current_final)
    chosen = tuple(ctx.selected_objects)
    reason = _REASONS[command]
    if (len(chosen) not in (1, 2) or ctx.active_object not in chosen or
            (command != CREATE and len(chosen) != (1 if command == ALL else 2))):
        raise ValueError(reason)
    visible = context_view.selectable(ctx)
    if any(o not in visible or not o.visible_get(view_layer=ctx.view_layer, viewport=view)
           for o in chosen):
        raise ValueError(reason)
    stamp += (ctx.active_object.session_uid,)
    if command == CREATE:
        ends = _endpoints(ctx, chosen)
        if (ends[0][3] - ends[1][3]).length < 0.0001:
            raise ValueError('Move the endpoints apart before creating a proximity guide')
        return stamp + (_end_stamp(ends),), (None, None, ends)
    guide = next((o for o in chosen if is_control(o)), None)
    obj = next((o for o in chosen if not is_control(o)), None)
    if (not obj or obj.type != 'MESH' or not wire_rest._static(obj) or obj.rigid_body_constraint or
            (command != ALL and not guide)):
        raise ValueError(reason)
    stamp += (muscle_bind._identity(obj), muscle_bind._mesh_stamp(obj.data, full))
    if command == CONNECT:
        stamp += (_guide(ctx, guide),)
        if not is_copy(obj):
            if (obj.modifiers or obj.data.asset_data or _TAG in obj or
                    not curve_warp._mesh_data_allowed(obj)):
                raise ValueError(reason)
            return stamp, (obj, guide, ())
    if not is_copy(obj) or obj.data.users != 1 or (full and layer_cleanup._shared(ctx, {obj})):
        raise ValueError(reason)
    slots = _inputs(obj, full)
    links = tuple(row[0].value for row in slots)
    if any(p and not is_control(p) for p in links):
        raise ValueError(_BAD)
    stamp += (obj[_TAG], obj.modifiers[0].node_group.session_uid,
              tuple((p.session_uid, p.name, p[_TAG]) if p else () for p in links),
              tuple(tuple(field.value for field in row[1:]) for row in slots))
    if command == CONNECT:
        if guide in links or None not in links:
            raise ValueError('Guide already connected or all four proximity slots are in use')
        if full:
            stamp += (tuple(_guide(ctx, p) for p in links if p),)
        fields = slots[links.index(None)]
    else:
        fields = tuple(row[0] for row in slots if row[0].value and
                       (command == ALL or row[0].value == guide))
        if not fields or (command == DISCONNECT and len(fields) != 1):
            raise ValueError(reason)
    if any(f.is_property_readonly('value') for f in fields):
        raise ValueError(_BAD)
    return stamp, (obj, guide, fields)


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


def _new(ctx, source, values, ends):
    guide = source is None
    name = 'Proximity Guide' if guide else 'Proximity Correction Copy'
    token = ('G.' if guide else 'M.') + uuid4().hex
    obj = tree = None
    mesh = bpy.data.meshes.new(name) if guide else source.data.copy()
    try:
        mesh.use_fake_user = False
        mesh.name = name
        mesh[_TAG] = token
        if guide:
            center = (ends[0][3] + ends[1][3]) * 0.5
            points = [e[3] - center for e in ends]
            mesh.from_pydata(points, [(0, 1)], [])
            mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        obj[_TAG] = token
        obj.hide_render = True
        if guide:
            obj.location = center
            obj.display_type = 'WIRE'
            obj.show_in_front = True
        else:
            obj.matrix_world = source.matrix_world.copy()
            tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
            tree[_TAG] = token
            _build(tree)
            mod = obj.modifiers.new(name, 'NODES')
            mod.node_group = tree
            for field, value in zip(_inputs(obj)[0], values, strict=True):
                field.value = value
                if field.value != value:
                    raise ValueError(_BAD)
        ctx.scene.collection.objects.link(obj)
        obj.update_tag()
        ctx.view_layer.update()
        if guide:
            for i, (owner, bone, matrix, _) in enumerate(ends):
                hook = obj.modifiers.new(f'Endpoint {i + 1}', 'HOOK')
                hook.object = owner
                if bone:
                    hook.subtarget = bone
                hook.vertex_indices_set((i,))
                hook.falloff_type = 'NONE'
                hook.strength = 1.0
                hook.center = points[i]
                hook.matrix_inverse = matrix.inverted() @ obj.matrix_world
            obj.update_tag()
            ctx.view_layer.update()
            _guide(ctx, obj)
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
            raise muscle_displace._Incomplete
        raise



def _labels(ends):
    return tuple(f'{owner.name} / {bone}' if bone else owner.name for owner, bone, _, _ in ends)


class OBJECT_OT_axismeld_muscle_collision(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_collision'
    bl_label = 'Endpoint Proximity Correction'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    contact: FloatProperty(name='Contact Distance', subtype='DISTANCE', min=0.0001, max=100000,
                           default=1.0, options={'SKIP_SAVE'})
    radius: FloatProperty(name='Radius', subtype='DISTANCE', min=0.0001, max=100000,
                          default=0.5, options={'SKIP_SAVE'})
    strength: FloatProperty(name='Strength', subtype='DISTANCE', min=-100000, max=100000,
                            default=0.1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, (obj, guide, fields) = _scope(context, self.command, full=True)
            self._names = tuple(o.name for o in (obj, guide) if o)
            self._new_copy = self.command == CONNECT and not fields
            self._linked = tuple(f.value.name for f in fields) if self.command == ALL else ()
            if self.command == CREATE:
                self._names = _labels(fields)
                self._bones = bool(fields[0][1])
                self._distance = (fields[0][3] - fields[1][3]).length
            elif self.command == CONNECT:
                self._names += tuple(f'{h.object.name} / {h.subtarget}' if h.subtarget else h.object.name
                                     for h in guide.modifiers)
                inverse = obj.matrix_world.inverted()
                evaluated = guide.evaluated_get(context.view_layer.depsgraph)
                local = inverse @ evaluated.matrix_world
                points = [local @ v.co for v in evaluated.data.vertices]
                self._distance = (points[0] - points[1]).length
                a, b = guide.data.vertices
                self.contact = (local.to_3x3() @ (a.co - b.co)).length
                self.radius = self.contact * 0.5
                self.strength = self.contact * 0.1
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=455, title=_text(context, *_LABELS[self.command]), translate=False)

    def draw(self, context):
        layout = self.layout
        for name in self._names:
            layout.label(text=name, translate=False)
        if self.command == CREATE:
            if self._bones:
                layout.label(text=_text(context, 'Parent head and child tail', '父骨头部与子骨尾部'))
            layout.label(text=_text(context, 'World distance', '世界端距') + f'  {self._distance:.6g}',
                         translate=False)
            layout.label(text=_text(context, 'Create a non-rendering hooked guide only.',
                                    '只创建跟随两端的引导线，不参与渲染。'))
        elif self.command == CONNECT:
            if self._new_copy:
                layout.label(text=_text(context, 'Create a non-rendering copy at the original position.',
                                        '在原位创建不渲染的独立副本。'))
            else:
                layout.label(text=_text(context, 'Use the first free proximity slot.', '使用首个空闲接近修形槽。'))
            layout.label(text=_text(context, 'Current local distance', '当前局部端距') +
                         f'  {self._distance:.6g}', translate=False)
            layout.prop(self, 'contact', text=_text(context, 'Contact Distance', '接近阈值'))
            layout.prop(self, 'radius', text=_text(context, 'Radius around Midpoint', '中点作用半径'))
            layout.prop(self, 'strength', text=_text(context, 'Signed Normal Offset', '法线偏移（可负）'))
            layout.label(text=_text(context, 'Local units · Proximity only, no collision detection.',
                                    '均按副本局部单位 · 仅按接近程度修形，不检测穿透。'), icon='INFO')
            if self._distance >= self.contact:
                layout.label(text=_text(context, 'Outside contact range. Move endpoints closer to deform.',
                                        '当前未达阈值，两端靠近后才会变形。'))
        else:
            for name in self._linked:
                layout.label(text=name, icon='MESH_DATA', translate=False)
            layout.label(text=_text(context, 'Clear links only. Keep guides and numeric settings.',
                                    '仅断开引用，保留引导线与数值设置。'))

    def execute(self, context):
        try:
            source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
            self._token = ''
            if not source:
                return {'CANCELLED'}
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, (obj, guide, fields) = _scope(ctx, self.command, full=True)
                if stamp != self._stamp:
                    raise ValueError(_STALE)
                values = (guide, self.contact, self.radius, self.strength)
                if self.command == CREATE:
                    _new(ctx, None, (), fields)
                elif self.command == CONNECT:
                    if self.strength == 0 or not all(map(isfinite, values[1:])):
                        raise ValueError('Use finite distances and a nonzero normal offset')
                    if fields:
                        muscle_displace._write(obj, fields, values)
                    else:
                        _new(ctx, obj, values, ())
                else:
                    muscle_displace._write(obj, fields, (None,) * len(fields))
        except muscle_displace._Incomplete:
            self.report({'WARNING'}, _text(context, 'Recovery incomplete. Undo this operation.',
                                           '恢复未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) and len(exc.args) == 1 else _STALE))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_collision('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_collision,)
