# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create a group of independent capsule proxies with one radius multiplier."""

import bpy
from bpy.props import StringProperty
from mathutils import Matrix, Vector

from . import menubar_runtime, muscle_capsule as capsule
from .cleanup_selection import _text
from .translations import iface


KEY = 'deform.muscle_master'
COMMANDS = frozenset((KEY,))
_FACTOR = 'Radius Scale'
_SELECT = 'Select two to 128 capsule proxies and enable Empty display and selection'
_RANGE = 'The selected capsules have no usable shared radius scale range'
_MATRIX = 'Use capsule transforms without shear and within the supported coordinate range'
_FAILED = 'Could not create the capsule copies and radius control'
_STALE = 'The capsule selection or view changed. Reopen the command.'
_TITLE = ('Create Capsule Copies with Radius Control', '创建带半径主控的胶囊副本')


def _scope(ctx, command):
    if command != KEY or not 2 <= len(ctx.selected_objects) <= 128:
        raise ValueError(_SELECT)
    stamp, items = capsule._scope(ctx, capsule.CYLINDERS)
    view = ctx.space_data
    if not (view.show_object_viewport_empty and view.show_object_select_empty and ctx.region_data):
        raise ValueError(_SELECT)
    right = ctx.region_data.view_rotation @ Vector((1, 0, 0))
    graph = ctx.view_layer.depsgraph
    inputs = []
    low, high = 0.1, 10.0
    left, rightmost = float('inf'), float('-inf')
    for obj, matrix, params in items:
        # Snapshot both the current endpoint and the independent fallback length.
        mod, ids = capsule.inputs(obj.evaluated_get(graph))
        length = getattr(mod.properties.inputs, ids['length']).value
        endpoint = tuple(params.endpoint.matrix_world.translation) if params.endpoint else None
        inputs.append((length, endpoint))
        if not capsule._MIN * 0.999999 <= length <= capsule._MAX:
            raise ValueError(_RANGE)
        low = max(low, capsule._MIN / params.radius)
        high = min(high, capsule._MAX / params.radius)
        rebuilt = Matrix.LocRotScale(*matrix.decompose())
        if any(abs(a - b) > 1e-5 * max(1.0, abs(a))
               for row, other in zip(matrix, rebuilt) for a, b in zip(row, other)):
            raise ValueError(_MATRIX)
        extent = params.radius * (matrix.to_3x3().transposed() @ right).length
        for point in (params.start, params.end):
            along = right.dot(Vector(point))
            left = min(left, along - extent)
            rightmost = max(rightmost, along + extent)
    low = min(low, 1.0)
    if high - low < 0.001 or not low <= 1.0 <= high:
        raise ValueError(_RANGE)
    span = rightmost - left
    if not 0.00001 < span < 1e8:
        raise ValueError(_MATRIX)
    return (stamp, tuple(right), tuple(inputs), low, high, span, rightmost), items


def available(context, command=KEY):
    try:
        _scope(context, command)
        return True, ''
    except capsule._ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _SELECT


def target(context, command=KEY):
    try:
        return _scope(context, command)[0]
    except capsule._ERRORS:
        return None


def _drive(obj, socket, master, radius, low, high):
    path = socket.path_from_id('value')
    if not path or socket.is_property_readonly('value') or obj.path_resolve(path) != radius:
        raise ValueError(_FAILED)
    curve = obj.animation_data_create().drivers.new(path, index=0)
    driver = curve.driver
    if len(curve.keyframe_points) != 2 or curve.modifiers or driver.variables:
        raise ValueError(_FAILED)
    driver.type = 'AVERAGE'
    variable = driver.variables.new()
    variable.type = 'SINGLE_PROP'
    source = variable.targets[0]
    source.id_type = 'OBJECT'
    source.id = master
    source.data_path = f'["{_FACTOR}"]'
    if source.id != master or master.path_resolve(source.data_path) != 1.0:
        raise ValueError(_FAILED)
    curve.extrapolation = 'CONSTANT'
    for point, scale in zip(curve.keyframe_points, (low, high)):
        point.co = scale, radius * scale
        point.interpolation = 'LINEAR'
    curve.update()
    obj.update_tag()


def _create(ctx, name, stamp, items):
    _, axis, settings, low, high, span, outer = stamp
    right = Vector(axis)
    offset = right * (span * 1.25)
    objects, meshes, groups = [], [], []

    def add(title, mesh=None):
        obj = bpy.data.objects.new(title, mesh)
        objects.append(obj)
        obj.hide_render = True
        obj.display_type = 'WIRE'
        return obj

    try:
        master = add(name)
        master.empty_display_type = 'CIRCLE'
        master.empty_display_size = min(10.0, max(0.01, span * 0.08))
        master.show_in_front = True
        master.location = Vector(items[0][2].start) + offset
        master.location += right * (outer - right.dot(Vector(items[0][2].start)) + span * 0.2)
        master[_FACTOR] = 1.0
        master.id_properties_ui(_FACTOR).update(
            min=low, max=high, soft_min=low, soft_max=min(2.0, high),
            default=1.0, description='Multiplier for the local radii of the capsule copies')

        for (original, matrix, params), (length, endpoint) in zip(items, settings):
            mesh = bpy.data.meshes.new('Controlled Capsule')
            meshes.append(mesh)
            obj = add(original.name + ' Controlled', mesh)
            obj.rotation_mode = 'QUATERNION'
            obj.location, obj.rotation_quaternion, obj.scale = matrix.decompose()
            obj.location += offset
            tree = bpy.data.node_groups.new('Controlled Capsule', 'GeometryNodeTree')
            groups.append(tree)
            ids = capsule._build(tree)
            mod = obj.modifiers.new('Capsule Proxy', 'NODES')
            mod.node_group = tree
            inputs = mod.properties.inputs
            radius = getattr(inputs, ids['radius'])
            radius.value = params.radius
            getattr(inputs, ids['length']).value = length
            if endpoint is not None:
                end = add(obj.name + ' End')
                end.location = Vector(endpoint) + offset
                end.empty_display_type = 'SPHERE'
                end.empty_display_size = max(0.001, params.radius * 0.4)
                end.show_in_front = True
                socket = getattr(inputs, ids['endpoint'])
                socket.value = end
                if socket.value != end:
                    raise ValueError(_FAILED)
            _drive(obj, radius, master, params.radius, low, high)

        for obj in objects:
            ctx.scene.collection.objects.link(obj)
        return master.name
    except Exception:
        incomplete = False
        for owner, created in ((bpy.data.objects, objects), (bpy.data.node_groups, groups),
                               (bpy.data.meshes, meshes)):
            for item in reversed(created):
                try:
                    if created is objects:
                        owner.remove(item, do_unlink=True)
                    elif not item.users:
                        owner.remove(item)
                    else:
                        incomplete = True
                except capsule._ERRORS:
                    incomplete = True
        if incomplete:
            raise capsule._Incomplete
        raise ValueError(_FAILED)


class OBJECT_OT_axismeld_muscle_master(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_master'
    bl_label = 'Create Capsule Copies with Radius Control'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    control_name: StringProperty(default='Capsule Master', maxlen=64, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, items = _scope(context, self.command)
            self._count = len(items)
            self._ends = sum(bool(p.endpoint) for _, _, p in items)
        except capsule._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _SELECT))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=510, title=_text(context, *_TITLE),
            confirm_text=_text(context, 'Create', '创建'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'control_name', text=_text(context, 'New Empty', '新主控空物体'), translate=False)
        layout.label(text=_text(context, f'{self._count} copies · {self._ends} separate endpoints',
                                f'{self._count} 个胶囊副本 · {self._ends} 个独立末端'), translate=False)
        layout.label(text=_text(context, 'Current frame, to the right. No source animation or binding is copied.',
                                '当前帧向右排开，不复制源动画或绑定。'), translate=False)
        layout.label(text=_text(context, 'New Empty → Custom Properties → Radius Scale',
                                '新主控空物体 → 自定义属性 → Radius Scale'), translate=False)
        low, high = self._stamp[3:5]
        layout.label(text=_text(context, 'Local radius multiplier', '局部半径倍率') +
                     f'  {low:.5g} – {high:.5g}', translate=False)
        layout.label(text=_text(context, 'Non-rendering guides. No muscle simulation.',
                                '仅创建不渲染的代理，不模拟肌肉。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        name = self.control_name.strip()
        if not source or not name:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                stamp, items = _scope(bpy.context, self.command)
                if stamp != self._stamp:
                    raise ValueError(_STALE)
                actual = _create(bpy.context, name, stamp, items)
        except capsule._Incomplete:
            self.report({'ERROR'}, _text(context, 'Cleanup incomplete. Undo this operation.',
                                         '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except capsule._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _FAILED))
            return {'CANCELLED'}
        self.report({'INFO'}, actual + ' · ' + _FACTOR)
        return {'FINISHED'}


def run(context, command=KEY):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_master('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {KEY: lambda context: available(context, KEY)[0]}
classes = (OBJECT_OT_axismeld_muscle_master,)
