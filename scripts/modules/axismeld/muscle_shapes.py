# SPDX-License-Identifier: GPL-2.0-or-later
"""Build a spindle stretch rig or drive a separate corrective copy by endpoint distance."""

from math import cos, isfinite, pi, sin
from types import SimpleNamespace

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from mathutils import Matrix, Vector

from . import context_view, layer_cleanup, menubar_runtime, muscle_bind
from . import muscle_stretch as stretch, transfer_attributes, wire_rest
from .cleanup_selection import _text
from .translations import iface


BUILD = 'deform.muscle_builder'
SHAPES = 'deform.custom_muscle_shapes'
_LABELS = {
    BUILD: ('Build a Two-End Spindle Muscle', '创建双端梭形肌腹'),
    SHAPES: ('Distance-Driven Corrective Shape Copy', '端点距离驱动修形副本'),
}
COMMANDS = frozenset(_LABELS)
_PICK = 'Select one or two static shape meshes and an active two-end stretch copy'
_MATCH = 'Use matching indexed topology, visible components and different local coordinates'
_FAILURE = 'Could not create the muscle copy'
_ERRORS = stretch._ERRORS + (ArithmeticError,)


def _scope(ctx, command, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    view = ctx.space_data
    if not all(getattr(view, 'show_object_' + kind + '_' + family)
               for kind in ('viewport', 'select') for family in ('empty', 'mesh', 'lattice')):
        raise ValueError(stretch._VIEW)
    stamp = (command, ctx.workspace.session_uid, ctx.scene.session_uid, ctx.view_layer.as_pointer(),
             view.as_pointer(), ctx.scene.frame_current_final)
    if command == BUILD:
        center = tuple(ctx.scene.cursor.location)
        if not all(map(isfinite, center)):
            raise ValueError(stretch._LENGTH)
        return stamp + (center,), (Vector(center),)
    base, selected = ctx.active_object, tuple(ctx.selected_objects)
    if (command != SHAPES or len(selected) not in (2, 3) or base not in selected or
            base != ctx.view_layer.objects.active or not stretch.is_proxy(base)):
        raise ValueError(_PICK)
    targets = sorted((o for o in selected if o != base), key=lambda o: o.name)
    chain = stretch.source_signature(ctx, base, full=full)
    cage, drive, start, end = stretch._chain(base)
    if (not set((*selected, cage, drive, start, end)).issubset(context_view.selectable(ctx)) or
            any(o.type != 'MESH' or o.modifiers or o.rigid_body_constraint or
                not wire_rest._static(o) or o.data.users != 1 for o in targets) or
            (full and layer_cleanup._shared(ctx, set(targets)))):
        raise ValueError(_PICK)
    state = tuple((muscle_bind._identity(o), muscle_bind._mesh_stamp(o.data, full))
                  for o in (base, *targets))
    if full:
        topo = transfer_attributes._topology(base.data)
        if (not topo or any(transfer_attributes._topology(o.data) != topo for o in targets) or
                len({s[1][1] for s in state}) != len(state)):
            raise ValueError(_MATCH)
    elif any(s[1] != state[0][1] for s in state):
        raise ValueError(_MATCH)
    return stamp + (chain, state), (base, targets, cage, drive, start, end)


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _PICK


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


def _build(ctx, op, center):
    # Cyclic permutation keeps the cross-section right-handed on all three axes.
    axis = 'XYZ'.index(op.axis)
    rings, sides = 2 * op.segments, 16

    def point(t, x, y):
        co = [0.0] * 3
        co[axis] = op.length * (t - 0.5)
        co[(axis + 1) % 3] = x
        co[(axis + 2) % 3] = y
        return tuple(co)

    verts = [point(0, 0, 0)]
    faces = []
    for i in range(1, rings):
        t = i / rings
        radius = op.radius * sin(pi * t) ** op.profile
        for j in range(sides):
            angle = 2 * pi * j / sides
            verts.append(point(t, radius * cos(angle), radius * sin(angle)))
    top = len(verts)
    verts.append(point(1, 0, 0))
    for j in range(sides):
        a, b = 1 + j, 1 + (j + 1) % sides
        faces.append((0, b, a))
        for i in range(rings - 2):
            faces.append((a, b, b + sides, a + sides))
            a, b = a + sides, b + sides
        faces.append((a, b, top))

    data = bpy.data.meshes.new('Spindle Rest')
    try:
        data.from_pydata(verts, [], faces, shade_flat=False)
        data.update()
        size = Vector((2 * op.radius,) * 3)
        size[axis] = op.length
        source = SimpleNamespace(data=data, matrix_world=Matrix.Translation(center))
        stretch._create(ctx, (source, center, size), op)
    finally:
        try:
            bpy.data.meshes.remove(data)
        except _ERRORS:
            raise stretch._Incomplete


def _corrective(obj, goal, start, end, rest, ratio):
    block = obj.shape_key_add(name=goal.name, from_mix=False)
    block.points.foreach_set('co', deform_coords(goal.data))
    keys = obj.data.shape_keys
    curve = keys.animation_data_create().drivers.new(block.path_from_id('value'), index=0)
    driver = curve.driver
    if len(curve.keyframe_points) != 2 or curve.modifiers or driver.variables:
        raise ValueError(_FAILURE)
    driver.type = 'AVERAGE'
    var = driver.variables.new()
    var.type = 'LOC_DIFF'
    for ref, endpoint in zip(var.targets, (start, end)):
        ref.id = endpoint
        ref.transform_space = 'WORLD_SPACE'
    curve.extrapolation = 'CONSTANT'
    for point, coords in zip(curve.keyframe_points, sorted(((rest, 0.0), (rest * ratio, 1.0)))):
        point.co = coords
        point.interpolation = 'LINEAR'
    curve.update()
    keys.update_tag()


def deform_coords(mesh):
    from array import array
    coords = array('f', [0]) * (3 * len(mesh.vertices))
    mesh.vertices.foreach_get('co', coords)
    return coords


def _shapes(ctx, op, base, targets, cage, drive, start, end):
    objects, blocks = [], []
    try:
        # Sharing the original cage or driver would invalidate the managed chain.
        driver = drive.copy()
        objects.append(driver)
        del driver[stretch._TAG]
        driver.name = 'Corrective Driver'
        driver.use_fake_user = False
        driver.hide_render = True
        driver.hide_select = True
        data = cage.data.copy()
        blocks.append((bpy.data.lattices, data))
        data.use_fake_user = False
        del data[stretch._TAG]
        lattice = bpy.data.objects.new('Corrective Lattice', data)
        objects.append(lattice)
        lattice.matrix_world = cage.matrix_world.copy()
        lattice.hide_render = True
        lattice.hide_select = True
        hook = lattice.modifiers.new('Corrective Hook', 'HOOK')
        hook.object = driver
        hook.vertex_indices_set(tuple(range(8)))
        hook.falloff_type = 'NONE'
        hook.strength = 1.0
        hook.center = cage.modifiers[0].center
        hook.matrix_inverse = cage.modifiers[0].matrix_inverse.copy()

        mesh = base.data.copy()
        blocks.append((bpy.data.meshes, mesh))
        mesh.use_fake_user = False
        del mesh[stretch._TAG]
        obj = bpy.data.objects.new('Corrective Muscle', mesh)
        objects.append(obj)
        obj.matrix_world = base.matrix_world.copy()
        obj.hide_render = True
        obj.shape_key_add(name='Basis', from_mix=False)
        rest = drive.constraints[1].rest_length
        for i, goal in enumerate(targets):
            ratio = op.short_ratio if (i == 0) == op.short_first else op.long_ratio
            _corrective(obj, goal, start, end, rest, ratio)
        obj.modifiers.new('Corrective Stretch', 'LATTICE').object = lattice
        for item in objects:
            ctx.scene.collection.objects.link(item)
        ctx.view_layer.update()
        if obj not in context_view.selectable(ctx):
            raise ValueError(_FAILURE)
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
            raise stretch._Incomplete
        raise


class OBJECT_OT_axismeld_muscle_shapes(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_shapes'
    bl_label = 'Two-End Muscle Shapes'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axis: EnumProperty(items=(('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', '')),
                       default='Y', options={'SKIP_SAVE'})
    length: FloatProperty(min=0.001, max=1000, default=2, subtype='DISTANCE', options={'SKIP_SAVE'})
    radius: FloatProperty(min=0.001, max=500, default=0.3, subtype='DISTANCE', options={'SKIP_SAVE'})
    profile: FloatProperty(min=0.5, max=2, default=1.0, options={'SKIP_SAVE'})
    segments: IntProperty(min=2, max=32, default=8, options={'SKIP_SAVE'})
    volume: BoolProperty(default=True, options={'SKIP_SAVE'})
    bulge: FloatProperty(min=0, max=2, default=1, options={'SKIP_SAVE'})
    short_first: BoolProperty(default=True, options={'SKIP_SAVE'})
    short_ratio: FloatProperty(min=0.1, max=0.98, default=0.6, options={'SKIP_SAVE'})
    long_ratio: FloatProperty(min=1.02, max=4.0, default=1.5, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, items = _scope(context, self.command, True)
            if self.command == SHAPES:
                base, targets, _, drive, start, end = items
                self._names = tuple(t.name for t in targets)
                self._base = base.name
                self._controls = (start.name, end.name)
                self._rest = drive.constraints[1].rest_length
                self._length = (start.matrix_world.translation - end.matrix_world.translation).length
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _PICK))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=505, title=_text(context, *_LABELS[self.command]), translate=False)

    def draw(self, context):
        ui = self.layout

        def prop(key, en, zh, **kwargs):
            ui.prop(self, key, text=_text(context, en, zh), translate=False, **kwargs)

        def label(en, zh, info=''):
            ui.label(text=_text(context, en, zh) + info, translate=False)

        if self.command == BUILD:
            label('At cursor, world axis. Separate stretch rig, rendering off.',
                  '以游标为中心沿世界轴创建独立拉伸控制器和肌腹，关闭渲染。')
            prop('axis', 'Axis', '轴向', expand=True)
            prop('length', 'Rest Length', '静止长度')
            prop('radius', 'Middle Radius', '中段半径')
            prop('segments', 'Segments per Half', '每半段分段数')
            prop('profile', 'Taper Exponent', '收尖指数')
            prop('volume', 'Volume Compensation', '体积补偿')
            if self.volume:
                prop('bulge', 'Bulge', '膨胀')
            return
        ui.label(text=self._base, icon='MESH_DATA', translate=False)
        ui.label(text=' ↔ '.join(self._controls), translate=False)
        label('Current / rest distance', '当前距离 / 静止长度', f'   {self._length:g} / {self._rest:g}')
        prop('short_first', 'First shape is compression', '首个目标用于收缩')
        for i, name in enumerate(self._names):
            short = (i == 0) == self.short_first
            ratio = self.short_ratio if short else self.long_ratio
            label('Compression' if short else 'Stretch', '收缩' if short else '拉伸', ' · ' + name)
            prop('short_ratio' if short else 'long_ratio', 'Full-weight length ratio', '满权重长度比')
            weight = min(1.0, max(0.0, (self._length / self._rest - 1) / (ratio - 1)))
            label('Full distance / current weight', '满权重距离 / 当前权重',
                  f'   {self._rest * ratio:g} / {weight:.3f}')
        label('Local point order before stretch. Only the endpoints stay linked.',
              '按局部点序复制拉伸前形状，仅端点保持关联。')
        label('Overlapping copy, rendering off. Hide the original to compare.',
              '新副本原位重叠，关闭渲染。可隐藏原件对比。')

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, items = _scope(ctx, self.command, True)
                if stamp != self._stamp or not all(map(isfinite, (
                        self.length, self.radius, self.profile, self.bulge, self.short_ratio, self.long_ratio))):
                    raise ValueError(stretch._STALE)
                if self.command == BUILD:
                    _build(ctx, self, *items)
                else:
                    _shapes(ctx, self, *items)
        except stretch._Incomplete:
            self.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.',
                                       '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _FAILURE))
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_shapes('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_shapes,)
