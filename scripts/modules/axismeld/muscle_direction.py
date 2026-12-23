# SPDX-License-Identifier: GPL-2.0-or-later
"""Local tangent displacement on a separate mesh, with explicit direction links."""

from math import isfinite, pi
from uuid import uuid4

import bpy
from bpy.props import FloatProperty, StringProperty

from . import (context_view, curve_warp, layer_cleanup, menubar_runtime, muscle_bind,
               muscle_displace, namespace_io, wire_rest)
from .cleanup_selection import _text
from .translations import iface


CREATE = 'deform.make_muscle_direction'
CONNECT = 'deform.connect_muscle_direction'
DISCONNECT = 'deform.disconnect_muscle_direction'
ALL = 'deform.disconnect_all_muscle_directions'
DIRECTIONS = 'deform.select_muscle_directions'
COPIES = 'deform.select_direction_copies'
_LABELS = {
    CREATE: ('Create Tangent Direction Control', '创建切向滑移控制器'),
    CONNECT: ('Connect Tangent Direction on Copy', '连接副本切向滑移'),
    DISCONNECT: ('Disconnect Selected Tangent Direction', '断开选定滑移方向'),
    ALL: ('Disconnect All Directions on One Copy', '断开此副本的全部滑移方向'),
    DIRECTIONS: ('Select Connected Direction Controls', '选择关联滑移控制器'),
    COPIES: ('Select Connected Tangent Slide Copies', '选择关联切向滑移副本'),
}
COMMANDS = frozenset(_LABELS)
_SELECT = {DIRECTIONS, COPIES}
_TAG = '_axismeld_tangent_slide_v1'
_HASH = _TAG + '_structure'
_SLOTS = range(1, 5)
_NAMES = ('Direction', 'Inner Radius', 'Falloff Width', 'Strength')
_BAD = 'Use intact local direction controls and independent tangent slide copies'
_STALE = 'The mesh, direction or slot assignment changed. Reopen the command.'
_REASONS = {
    CONNECT: 'Select a direction control and one static mesh or tangent slide copy',
    DISCONNECT: 'Select a tangent slide copy and one of its direction controls',
    ALL: 'Select one tangent slide copy with connected controls',
    DIRECTIONS: 'Select tangent slide copies to find their direction controls',
    COPIES: 'Select direction controls to find their tangent slide copies',
}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, KeyError, IndexError,
           ValueError, MemoryError, OverflowError)


def _build(tree):
    tree.is_modifier = True
    socket = tree.interface.new_socket
    for side in ('INPUT', 'OUTPUT'):
        socket(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    for i in _SLOTS:
        socket(name=f'Direction {i}', in_out='INPUT', socket_type='NodeSocketObject')
        for name, low, default in zip(_NAMES[1:], (0.0, 0.0001, -100000.0), (0.25, 0.75, 0.1)):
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
        y = 320 - 740 * (i - 1)
        info = node('GeometryNodeObjectInfo', 1, y, transform_space='RELATIVE')
        info.inputs['As Instance'].default_value = False
        link(group[f'Direction {i}'], info.inputs['Object'])
        size = node('GeometryNodeAttributeDomainSize', 2, y - 410, component='MESH')
        link(info.outputs['Geometry'], size.inputs['Geometry'])
        present = scalar('GREATER_THAN', 3, y - 410, size.outputs['Edge Count'])
        axis = node('FunctionNodeTransformDirection', 2, y)
        axis.inputs['Direction'].default_value = (0, 0, 1)
        link(info.outputs['Transform'], axis.inputs['Transform'])
        d = vector('NORMALIZE', 3, y, axis.outputs['Direction'])
        projection = vector('PROJECT', 4, y, d, normal)
        tangent = vector('SUBTRACT', 5, y, d, projection)
        distance = vector('DISTANCE', 2, y - 210, position, info.outputs['Location'])
        inner = group[f'Inner Radius {i}']
        outer = scalar('ADD', 3, y - 200, inner, group[f'Falloff Width {i}'])
        weight = node('ShaderNodeMapRange', 4, y - 185, interpolation_type='SMOOTHSTEP')
        link(distance, weight.inputs['Value'])
        link(inner, weight.inputs['From Min'])
        link(outer, weight.inputs['From Max'])
        weight.inputs['To Min'].default_value = 1.0
        weight.inputs['To Max'].default_value = 0.0
        scale = scalar('MULTIPLY', 5, y - 450, present, group[f'Strength {i}'])
        scale = scalar('MULTIPLY', 6, y - 225, scale, weight.outputs[0])
        delta = vector('SCALE', 7, y, tangent, scale)
        total = delta if total is None else vector('ADD', 6 + i, y, total, delta)
    # All slots evaluate in the same original mesh field context.
    move = node('GeometryNodeSetPosition', 11, 700)
    link(group['Geometry'], move.inputs['Geometry'])
    link(total, move.inputs['Offset'])
    link(move.outputs['Geometry'], node('NodeGroupOutput', 12, 700).inputs['Geometry'])
    tree[_HASH] = muscle_displace._structure(tree)


def _role(obj):
    if not obj or obj.type != 'MESH':
        return ''
    tag = obj.get(_TAG)
    if isinstance(tag, str) and len(tag) == 34 and tag == obj.data.get(_TAG):
        return tag[:2]
    return ''


def is_control(obj):
    return _role(obj) == 'A.'


def is_copy(obj):
    return _role(obj) == 'M.'


def _inputs(obj, full=False):
    if not is_copy(obj) or len(obj.modifiers) != 1:
        raise ValueError(_BAD)
    mod = obj.modifiers[0]
    if mod.type != 'NODES' or not mod.node_group or mod.node_group.get(_TAG) != obj[_TAG]:
        raise ValueError(_BAD)
    tree = mod.node_group
    if len(tree.nodes) > 72 or (full and (
            not mod.show_viewport or tree.animation_data or tree.users != 1 or
            not wire_rest._local(tree) or tree.get(_HASH) != muscle_displace._structure(tree) or
            any(n.interpolation_type != 'SMOOTHSTEP' for n in tree.nodes
                if n.bl_idname == 'ShaderNodeMapRange'))):
        raise ValueError(_BAD)
    props = {s.name: getattr(mod.properties.inputs, s.identifier) for s in tree.interface.items_tree
             if s.item_type == 'SOCKET' and s.in_out == 'INPUT' and s.bl_socket_idname != 'NodeSocketGeometry'}
    return tuple(tuple(props[f'{name} {i}'] for name in _NAMES) for i in _SLOTS)


def controls(obj):
    try:
        return tuple(slot[0].value for slot in _inputs(obj) if is_control(slot[0].value))
    except _ERRORS:
        return ()


def _selection(ctx, command, selected):
    predicate = is_copy if command == DIRECTIONS else is_control
    excluded = context_view.pick_filter(ctx)
    return tuple(o for o in selected if predicate(o) and not o.hide_select and
                 not (excluded and excluded(o)))


def _select(ctx, command):
    snapshot = namespace_io.capture(ctx)
    source = {o for o in _selection(ctx, command, ctx.selected_objects) if o.session_uid in snapshot.pickable}
    if not source:
        return False
    if command == DIRECTIONS:
        targets = {p.session_uid for obj in source for p in controls(obj) if p.session_uid in snapshot.pickable}
    else:
        targets = {o.session_uid for o in ctx.view_layer.objects if o.session_uid in snapshot.pickable and
                   is_copy(o) and not source.isdisjoint(controls(o))}
    return bool(targets and namespace_io.select(ctx, snapshot, targets))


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
        cursor = tuple(ctx.scene.cursor.location)
        if not all(map(isfinite, cursor)):
            raise ValueError(_BAD)
        return stamp + (cursor,), (None, None, ())
    reason = _REASONS[command]
    chosen = tuple(ctx.selected_objects)
    if command in _SELECT:
        source = _selection(ctx, command, chosen)
        if not source:
            raise ValueError(reason)
        return stamp + (tuple(o.session_uid for o in source),), None
    if len(chosen) != (1 if command == ALL else 2) or ctx.active_object not in chosen:
        raise ValueError(reason)
    visible = context_view.selectable(ctx)
    if any(o not in visible or o.type != 'MESH' or
           not o.visible_get(view_layer=ctx.view_layer, viewport=view) for o in chosen):
        raise ValueError(reason)
    arrow = next((o for o in chosen if is_control(o)), None)
    obj = next((o for o in chosen if not is_control(o)), None)
    if not obj or not wire_rest._static(obj) or obj.rigid_body_constraint or (
            command != ALL and not arrow):
        raise ValueError(reason)
    stamp += (ctx.active_object.session_uid, muscle_bind._identity(obj),
              muscle_bind._mesh_stamp(obj.data, full))
    if command == CONNECT:
        if (not wire_rest._static(arrow) or arrow.modifiers or arrow.data.users != 1 or
                arrow.rigid_body_constraint or not arrow.data.edges):
            raise ValueError(_BAD)
        stamp += (muscle_bind._identity(arrow), arrow[_TAG])
        if not is_copy(obj):
            if (obj.modifiers or obj.data.asset_data or _TAG in obj or
                    not curve_warp._mesh_data_allowed(obj)):
                raise ValueError(reason)
            return stamp, (obj, arrow, ())
    if not is_copy(obj) or obj.data.users != 1 or (full and layer_cleanup._shared(ctx, {obj})):
        raise ValueError(reason)
    slots = _inputs(obj, full)
    links = tuple(row[0].value for row in slots)
    if any(p and not is_control(p) for p in links):
        raise ValueError(_BAD)
    stamp += (obj[_TAG], obj.modifiers[0].node_group.session_uid,
              tuple((p.session_uid, p.name) if p else () for p in links),
              tuple(tuple(field.value for field in row[1:]) for row in slots))
    if command == CONNECT:
        if arrow in links or None not in links:
            raise ValueError('Direction already connected or all four slots are in use')
        fields = slots[links.index(None)]
    else:
        fields = tuple(row[0] for row in slots if row[0].value and
                       (command == ALL or row[0].value == arrow))
        if not fields or (command == DISCONNECT and len(fields) != 1):
            raise ValueError(reason)
    if any(f.is_property_readonly('value') for f in fields):
        raise ValueError(_BAD)
    return stamp, (obj, arrow, fields)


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



def _new(ctx, source, values, length):
    arrow = source is None
    name = 'Slide Direction' if arrow else 'Tangent Slide Copy'
    token = ('A.' if arrow else 'M.') + uuid4().hex
    obj = tree = None
    mesh = bpy.data.meshes.new(name) if arrow else source.data.copy()
    try:
        mesh.use_fake_user = False
        mesh.name = name
        mesh[_TAG] = token
        if arrow:
            points = [(0, 0, 0), (0, 0, length)]
            points.extend((x * length, y * length, 0.75 * length)
                          for x, y in ((0.1, 0), (-0.1, 0), (0, 0.1), (0, -0.1)))
            mesh.from_pydata(points, [(0, 1), (1, 2), (1, 3), (1, 4), (1, 5)], [])
            mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        obj[_TAG] = token
        obj.hide_render = True
        if arrow:
            obj.location = ctx.scene.cursor.location
            obj.rotation_euler[1] = pi * 0.5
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


class OBJECT_OT_axismeld_muscle_direction(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_direction'
    bl_label = 'Tangent Slide Controls'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    length: FloatProperty(name='Arrow Length', subtype='DISTANCE', min=0.001, max=100000,
                          default=1.0, options={'SKIP_SAVE'})
    inner: FloatProperty(name='Inner Radius', subtype='DISTANCE', min=0.0, max=100000,
                         default=0.25, options={'SKIP_SAVE'})
    width: FloatProperty(name='Falloff Width', subtype='DISTANCE', min=0.0001, max=100000,
                         default=0.75, options={'SKIP_SAVE'})
    strength: FloatProperty(name='Strength', subtype='DISTANCE', min=-100000, max=100000,
                            default=0.1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        if self.command in _SELECT:
            return self.execute(context)
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, (obj, arrow, fields) = _scope(context, self.command, full=True)
            self._names = tuple(o.name for o in (obj, arrow) if o)
            self._new_copy = self.command == CONNECT and not fields
            self._linked = tuple(f.value.name for f in fields) if self.command == ALL else ()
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
            layout.prop(self, 'length', text=_text(context, 'Display Length', '箭头显示长度'))
            layout.label(text=_text(context, '3D cursor · Initially points along world X',
                                    '从 3D 游标沿世界 X 轴创建'))
            layout.label(text=_text(context, 'Move the origin and rotate local +Z to control sliding.',
                                    '移动控制器改变中心，旋转局部 +Z 改变滑移方向。'))
        elif self.command == CONNECT:
            if self._new_copy:
                layout.label(text=_text(context, 'Create a non-rendering copy at the original position.',
                                        '在原位创建不渲染的独立副本。'))
            else:
                layout.label(text=_text(context, 'Add to the first unused direction slot.',
                                        '使用首个空闲方向槽。'))
            layout.prop(self, 'inner', text=_text(context, 'Local Inner Radius', '局部内半径'))
            layout.prop(self, 'width', text=_text(context, 'Local Falloff Width', '局部衰减宽度'))
            layout.prop(self, 'strength', text=_text(context, 'Signed Slide Distance', '滑移距离（可负）'))
            layout.label(text=_text(context, 'Tangent offset only · Normal directions give no slide',
                                    '只沿切平面偏移 · 方向垂直表面时不滑移'), icon='INFO')
        else:
            for name in self._linked:
                layout.label(text=name, icon='MESH_DATA', translate=False)
            layout.label(text=_text(context, 'Clear links only. Keep the controls and numeric settings.',
                                    '仅解除引用，保留控制器和数值设置。'))

    def execute(self, context):
        try:
            if self.command in _SELECT:
                if available(context, self.command)[0] and _select(context, self.command):
                    return {'FINISHED'}
                self.report({'INFO'}, _text(context, 'No visible connected objects. Selection unchanged.',
                                            '没有可选的关联物体，保留当前选择。'))
                return {'CANCELLED'}
            source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
            self._token = ''
            if not source:
                return {'CANCELLED'}
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, (obj, arrow, fields) = _scope(ctx, self.command, full=True)
                if stamp != self._stamp or not all(map(isfinite, (self.length, self.inner, self.width, self.strength))):
                    raise ValueError(_STALE)
                if self.command == CONNECT and self.strength == 0:
                    raise ValueError('Use a nonzero slide distance')
                values = (arrow, self.inner, self.width, self.strength)
                if not fields:
                    _new(ctx, obj, values, self.length)
                elif self.command == CONNECT:
                    muscle_displace._write(obj, fields, values)
                else:
                    muscle_displace._write(obj, fields, (None,) * len(fields))
        except (muscle_displace._Incomplete, namespace_io.RollbackError):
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
    return bpy.ops.object.axismeld_muscle_direction('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_direction,)
