# SPDX-License-Identifier: GPL-2.0-or-later
"""Two endpoint controls and native Stretch To deformation of a separate lattice copy."""

from math import isfinite
from uuid import uuid4

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, StringProperty
from mathutils import Vector

from . import (context_view, layer_cleanup, menubar_runtime, muscle_bind, muscle_keepout,
               muscle_spline, wire_rest)
from .cleanup_selection import _text
from .translations import iface


APPLY = 'deform.apply_muscle_stretch'
PARAMETERS = 'deform.set_muscle_parameters'
_LABELS = {
    APPLY: ('Create Two-End Stretch Lattice Copy', '创建双端拉伸晶格副本'),
    PARAMETERS: ('Set Stretch To Parameters on Copy', '设置副本的拉伸至约束参数'),
}
COMMANDS = frozenset(_LABELS)
_TAG = '_axismeld_stretch_v1'
_RIG = 'Select one intact local stretch lattice copy with independent static controls'
_LENGTH = 'Choose a world axis span of 0.001 to 1000 Blender units'
_VIEW = 'Enable mesh, empty and lattice display and selection'
_STALE = 'The stretch copy or its controls changed. Reopen the command.'
_ERRORS = (AttributeError, RuntimeError, ValueError, ReferenceError, TypeError,
           KeyError, IndexError, OverflowError, MemoryError)
_FIELDS = ('rest_length', 'volume', 'bulge')


def _chain(obj):
    if not obj or obj.type != 'MESH' or len(obj.modifiers) != 1:
        raise ValueError(_RIG)
    token = obj.get(_TAG)
    mod = obj.modifiers[0]
    if (not isinstance(token, str) or len(token) != 32 or obj.data.get(_TAG) != token or
            mod.type != 'LATTICE' or not mod.object or mod.object.type != 'LATTICE'):
        raise ValueError(_RIG)
    cage = mod.object
    if (cage.get(_TAG) != token + '.cage' or cage.data.get(_TAG) != token or
            len(cage.modifiers) != 1 or cage.modifiers[0].type != 'HOOK'):
        raise ValueError(_RIG)
    hook = cage.modifiers[0]
    drive = hook.object
    if (not drive or drive.type != 'EMPTY' or drive.get(_TAG) != token + '.drive' or
            len(drive.constraints) != 2 or tuple(hook.vertex_indices) != tuple(range(8))):
        raise ValueError(_RIG)
    follow, stretch = drive.constraints
    if follow.type != 'COPY_LOCATION' or stretch.type != 'STRETCH_TO':
        raise ValueError(_RIG)
    first, last = follow.target, stretch.target
    if (not first or not last or first.type != 'EMPTY' or last.type != 'EMPTY' or
            first.get(_TAG) != token + '.start' or last.get(_TAG) != token + '.end'):
        raise ValueError(_RIG)
    return cage, drive, first, last


def is_proxy(obj):
    try:
        _chain(obj)
        return True
    except _ERRORS:
        return False


def controls(obj):
    try:
        return _chain(obj)[2:]
    except _ERRORS:
        return ()


def _settings(stretch):
    return tuple(getattr(stretch, name) for name in _FIELDS)


def source_signature(ctx, obj, *, full=False):
    cage, drive, first, last = _chain(obj)
    follow, stretch = drive.constraints
    mod = obj.modifiers[0]
    hook = cage.modifiers[0]
    data = cage.data
    if (not wire_rest._static(obj) or obj.data.users != 1 or obj.rigid_body_constraint or
            not wire_rest._static(cage) or data.users != 1 or data.vertex_group or data.use_outside or
            (data.points_u, data.points_v, data.points_w) != (2, 2, 2) or
            any(getattr(data, 'interpolation_type_' + axis) != 'KEY_LINEAR' for axis in 'uvw') or
            any((Vector(p.co_deform) - Vector(p.co)).length > 1e-6 for p in data.points) or
            not mod.show_viewport or mod.strength != 1 or mod.vertex_group or
            not hook.show_viewport or hook.strength != 1 or hook.vertex_group or hook.subtarget or
            hook.falloff_type != 'NONE' or not wire_rest._local(drive) or drive.is_instancer or
            drive.mode != 'OBJECT' or drive.animation_data or drive.parent or
            drive.rigid_body or drive.rigid_body_constraint or
            not all(muscle_keepout._independent(p) for p in (first, last))):
        raise ValueError(_RIG)
    if (any(c.mute or not c.is_valid or c.influence != 1 or c.subtarget or
            c.owner_space != 'WORLD' or c.target_space != 'WORLD' for c in (follow, stretch)) or
            follow.use_offset or not (follow.use_x and follow.use_y and follow.use_z) or
            follow.invert_x or follow.invert_y or follow.invert_z or stretch.keep_axis != 'SWING_Y' or
            stretch.volume not in {'VOLUME_XZX', 'NO_VOLUME'} or stretch.use_bulge_min or
            not stretch.use_bulge_max or stretch.bulge_max != 4 or stretch.bulge_smooth != 0 or
            not 0.0001 <= stretch.rest_length <= 1000 or not 0 <= stretch.bulge <= 2 or
            (first.matrix_world.translation - last.matrix_world.translation).length < 1e-5):
        raise ValueError(_RIG)
    objects = (obj, cage, drive, first, last)
    if any(ctx.scene.objects.get(item.name) != item for item in objects):
        raise ValueError(_RIG)
    if full:
        if layer_cleanup._shared(ctx, set(objects)):
            raise ValueError(_RIG)
        users = bpy.data.user_map(subset={drive, cage})
        for item, owner in ((drive, cage), (cage, obj)):
            if any(user not in (owner, ctx.scene) and not isinstance(user, bpy.types.Collection)
                   for user in users[item]):
                raise ValueError(_RIG)
    return (obj[_TAG], tuple(muscle_bind._identity(o) for o in objects),
            mod.as_pointer(), hook.as_pointer(), tuple(map(tuple, hook.matrix_inverse)),
            follow.as_pointer(), stretch.as_pointer(), _settings(stretch))


def _scope(ctx, command, *, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    view = ctx.space_data
    if not all(getattr(view, 'show_object_' + kind + '_' + family)
               for kind in ('viewport', 'select') for family in ('empty', 'mesh', 'lattice')):
        raise ValueError(_VIEW)
    obj = ctx.active_object
    if command == APPLY:
        stamp, _ = muscle_bind._scope(ctx, muscle_bind.SKIN, full=full)
        bounds = tuple(obj.matrix_world @ Vector(co) for co in obj.bound_box)
        low = Vector(tuple(min(p[i] for p in bounds) for i in range(3)))
        high = Vector(tuple(max(p[i] for p in bounds) for i in range(3)))
        size = high - low
        if not all(map(isfinite, (*low, *high))) or not any(0.001 <= v <= 1000 for v in size):
            raise ValueError(_LENGTH)
        return (command, stamp, tuple(low), tuple(high)), (obj, (low + high) * 0.5, size)
    if (command != PARAMETERS or not obj or ctx.view_layer.objects.active != obj or
            tuple(ctx.selected_objects) != (obj,)):
        raise ValueError(_RIG)
    signature = source_signature(ctx, obj, full=full)
    cage, drive, first, last = _chain(obj)
    stretch = drive.constraints[1]
    if (not {obj, cage, drive, first, last}.issubset(context_view.selectable(ctx)) or
            any(stretch.is_property_readonly(name) for name in _FIELDS)):
        raise ValueError(_RIG)
    stamp = (command, ctx.workspace.session_uid, ctx.scene.session_uid, ctx.view_layer.as_pointer(),
             view.as_pointer(), ctx.scene.frame_current_final, signature)
    return stamp, (obj, stretch, (first.matrix_world.translation - last.matrix_world.translation).length)


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _RIG


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


class _Incomplete(RuntimeError):
    pass


def _set(stretch, length, op):
    old = _settings(stretch)
    new = (length, 'VOLUME_XZX' if op.volume else 'NO_VOLUME', op.bulge)
    if old == new:
        return False
    try:
        for name, value in zip(_FIELDS, new):
            setattr(stretch, name, value)
        if _settings(stretch) != new:
            raise ValueError(_RIG)
    except _ERRORS:
        try:
            for name, value in zip(_FIELDS, old):
                setattr(stretch, name, value)
            if _settings(stretch) != old:
                raise RuntimeError
        except _ERRORS:
            raise _Incomplete
        raise
    return True


def _create(ctx, items, op):
    source, center, size = items
    axis = max(range(3), key=lambda i: size[i]) if op.axis == 'AUTO' else 'XYZ'.index(op.axis)
    direction = Vector(tuple(float(i == axis) for i in range(3)))
    length = size[axis]
    if not 0.001 <= length <= 1000:
        raise ValueError(_LENGTH)
    token = uuid4().hex
    objects, blocks = [], []

    def make(name, role, block=None):
        obj = bpy.data.objects.new(name, block)
        objects.append(obj)
        obj[_TAG] = token + role
        obj.hide_render = True
        ctx.scene.collection.objects.link(obj)
        return obj

    try:
        first = make('Stretch Start', '.start')
        last = make('Stretch End', '.end')
        drive = make('Stretch Driver', '.drive')
        first.location = center - direction * (length * 0.5)
        last.location = center + direction * (length * 0.5)
        for control in (first, last):
            control.show_in_front = True
            control.empty_display_type = 'SPHERE'
            control.empty_display_size = length * 0.05
        drive.empty_display_size = length * 0.015
        drive.location = first.location
        drive.rotation_euler = Vector((0, 1, 0)).rotation_difference(direction).to_euler()
        follow = drive.constraints.new('COPY_LOCATION')
        follow.target = first
        follow.owner_space = follow.target_space = 'WORLD'
        stretch = drive.constraints.new('STRETCH_TO')
        stretch.target = last
        stretch.owner_space = stretch.target_space = 'WORLD'
        stretch.keep_axis = 'SWING_Y'
        stretch.use_bulge_max = True
        stretch.bulge_max = 4
        stretch.bulge_smooth = 0
        _set(stretch, length, op)

        data = bpy.data.lattices.new('Stretch Lattice')
        blocks.append((bpy.data.lattices, data))
        data[_TAG] = token
        data.points_u = data.points_v = data.points_w = 2
        data.interpolation_type_u = data.interpolation_type_v = data.interpolation_type_w = 'KEY_LINEAR'
        cage = make('Stretch Lattice', '.cage', data)
        cage.location = center
        span = Vector(data.points[-1].co) - Vector(data.points[0].co)
        cage.scale = tuple(max(v * 1.001, length * 0.01, 0.001) / span[i] for i, v in enumerate(size))
        mesh = source.data.copy()
        blocks.append((bpy.data.meshes, mesh))
        mesh.use_fake_user = False
        mesh.name = 'Stretch Copy'
        mesh[_TAG] = token
        obj = make('Stretch Copy', '', mesh)
        obj.matrix_world = source.matrix_world.copy()
        mod = obj.modifiers.new('Stretch Lattice', 'LATTICE')
        mod.object = cage
        ctx.view_layer.update()
        if not set(objects).issubset(context_view.selectable(ctx)):
            raise ValueError(_VIEW)
        muscle_spline._hook(cage, drive, tuple(range(8)), (0, 0, 0))
        ctx.view_layer.update()
        source_signature(ctx, obj)
    except Exception:
        failed = False
        for obj in reversed(objects):
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except _ERRORS:
                failed = True
        for owner, block in reversed(blocks):
            try:
                if block.users:
                    raise RuntimeError
                owner.remove(block)
            except _ERRORS:
                failed = True
        if failed:
            raise _Incomplete
        raise



class OBJECT_OT_axismeld_muscle_stretch(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_stretch'
    bl_label = 'Stretch To Lattice Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axis: EnumProperty(items=(('AUTO', 'Auto', ''), ('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', '')),
                       default='AUTO', options={'SKIP_SAVE'})
    rest_length: FloatProperty(name='Original Length', subtype='DISTANCE', min=0.001,
                               max=1000, default=1, options={'SKIP_SAVE'})
    volume: BoolProperty(name='Maintain Volume XZ', default=True, options={'SKIP_SAVE'})
    bulge: FloatProperty(name='Volume Variation', min=0, max=2, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, (obj, item, value) = _scope(context, self.command, full=True)
            self._name = obj.name
            if self.command == PARAMETERS:
                self._driver = item.id_data.name
                self._distance = value
                self.rest_length = item.rest_length
                self.volume = item.volume == 'VOLUME_XZX'
                self.bulge = item.bulge
            else:
                self._size = tuple(value)
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _RIG))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=_text(context, *_LABELS[self.command]), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._name, icon='MESH_DATA', translate=False)
        if self.command == APPLY:
            layout.prop(self, 'axis', text=_text(context, 'World Axis', '世界轴'))
            axis = (max(range(3), key=lambda i: self._size[i]) if self.axis == 'AUTO'
                    else 'XYZ'.index(self.axis))
            layout.label(text=_text(context, 'Rest span in Blender units', '静止跨度（Blender 单位）')
                         + f' · {"XYZ"[axis]} · {self._size[axis]:.6g}', translate=False)
            if not 0.001 <= self._size[axis] <= 1000:
                layout.label(text=iface(_LENGTH), icon='ERROR')
            layout.label(text=_text(context, 'New overlapping viewport copy · Move the two sphere empties',
                                    '在原位创建仅视区显示的副本 · 移动两个球形空物体'))
        else:
            layout.label(text='Stretch To · ' + self._driver, translate=False)
            layout.label(text=_text(context, 'Current endpoint distance in Blender units',
                                    '当前端点距离（Blender 单位）') + f' · {self._distance:.6g}',
                         translate=False)
            layout.prop(self, 'rest_length', text=_text(context, 'Original Length', '静止长度'))
        layout.prop(self, 'volume', text=_text(context, 'Maintain Volume · Local XZ', '保持体积 · 局部 XZ'))
        row = layout.row()
        row.enabled = self.volume
        row.prop(self, 'bulge', text=_text(context, 'Volume Variation', '鼓胀系数'))
        layout.label(text=_text(context, 'Keep endpoints apart · Maximum area factor 4',
                                '请勿让端点重合 · 截面积补偿上限为 4 倍'), icon='INFO')

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, items = _scope(ctx, self.command, full=True)
                if stamp != self._stamp or not all(map(isfinite, (self.rest_length, self.bulge))):
                    raise ValueError(_STALE)
                if self.command == APPLY:
                    _create(ctx, items, self)
                elif not _set(items[1], self.rest_length, self):
                    return {'CANCELLED'}
        except _Incomplete:
            self.report({'WARNING'}, _text(context, 'Cleanup incomplete. Undo this operation.',
                                           '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _RIG))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_stretch('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_stretch,)
