# SPDX-License-Identifier: GPL-2.0-or-later
"""Native controller splines and independently rebindable lattice copies."""

from math import isfinite
from uuid import uuid4

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty, StringProperty
from mathutils import Matrix, Vector

from . import context_view, curve_warp, layer_cleanup, menubar_runtime, wire_rest
from .cleanup_selection import _text
from .translations import iface


CREATE = 'deform.create_muscle_spline'
APPLY = 'deform.apply_muscle_spline'
RESET = 'deform.reset_muscle_spline'
_LABELS = {
    CREATE: ('Create Spline with Empty Controls', '创建带空物体控制器的样条'),
    APPLY: ('Create Spline-Controlled Lattice Copy', '创建样条控制的晶格变形副本'),
    RESET: ('Rebind Lattice Copy at Current Controls', '按当前控制器重绑晶格副本'),
}
COMMANDS = frozenset(_LABELS)
_TAG = '_axismeld_spline_proxy'
_MESH = 'Select one local static mesh with faces and no modifiers or shape keys'
_RIG = 'Select one intact, unshared spline lattice copy with editable static controls'
_VIEW = 'Use a normal viewport with visible and selectable controls'
_STALE = 'The source or spline controls changed. Reopen the command.'
_ERRORS = (AttributeError, RuntimeError, ReferenceError, TypeError, KeyError, IndexError,
           ValueError, MemoryError, OverflowError)


def _matrix(obj):
    matrix = obj.matrix_world
    if (not all(isfinite(v) for row in matrix for v in row) or
            abs(matrix.to_3x3().determinant()) < 1e-12):
        raise ValueError(_RIG)
    return tuple(map(tuple, matrix))


def _hook(owner, target, indices, center):
    hook = owner.modifiers.new(target.name, 'HOOK')
    hook.object = target
    if owner.type == 'CURVE':
        hook.use_apply_on_spline = True
    hook.vertex_indices_set(indices)
    hook.center = center
    hook.falloff_type = 'NONE'
    hook.strength = 1.0
    hook.matrix_inverse = target.matrix_world.inverted() @ owner.matrix_world


def _rig(context, obj, full):
    tag = obj.get(_TAG)
    if (not isinstance(tag, str) or len(tag) != 32 or obj.data.users != 1 or
            len(obj.modifiers) != 1 or obj.modifiers[0].type != 'LATTICE'):
        raise ValueError(_RIG)
    deform = obj.modifiers[0]
    cage = deform.object
    if (not cage or cage.type != 'LATTICE' or not wire_rest._static(cage) or
            cage.get(_TAG) != tag or cage.data.users != 1 or
            not deform.show_viewport or deform.vertex_group or deform.strength != 1.0):
        raise ValueError(_RIG)
    data = cage.data
    count = data.points_w
    if (not 3 <= count <= 12 or len(cage.modifiers) != count or
            data.points_u != 2 or data.points_v != 2 or data.use_outside or data.vertex_group or
            any((Vector(p.co_deform) - Vector(p.co)).length > 1e-6 for p in data.points)):
        raise ValueError(_RIG)
    controls, settings, changes = [], [], []
    for i, hook in enumerate(cage.modifiers):
        if (hook.type != 'HOOK' or not hook.show_viewport or hook.vertex_group or hook.subtarget or
                hook.strength != 1.0 or hook.falloff_type != 'NONE' or
                tuple(hook.vertex_indices) != tuple(range(4*i, 4*i+4)) or
                hook.is_property_readonly('matrix_inverse')):
            raise ValueError(_RIG)
        control = hook.object
        if (not control or control.type != 'EMPTY' or control.get(_TAG) != f'{tag}.{i}' or
                not wire_rest._local(control) or control.parent or control.constraints or
                control.animation_data or control.is_instancer or control.mode != 'OBJECT'):
            raise ValueError(_RIG)
        controls.append(control)
        old = hook.matrix_inverse.copy()
        settings.append((hook.as_pointer(), control.session_uid, control.name, _matrix(control),
                         tuple(map(tuple, old))))
        new = control.matrix_world.inverted() @ cage.matrix_world
        if not all(isfinite(v) for row in new for v in row):
            raise ValueError(_RIG)
        if old != new:
            changes.append((hook, old, new))
    items = {obj, cage, *controls}
    if not items.issubset(context_view.selectable(context)):
        raise ValueError(_RIG)
    if full:
        if layer_cleanup._shared(context, items):
            raise ValueError(_RIG)
        users = bpy.data.user_map(subset={cage})[cage]
        if any(owner not in (obj, context.scene) and not isinstance(owner, bpy.types.Collection)
               for owner in users):
            raise ValueError(_RIG)
    if not changes:
        raise ValueError('The lattice controls are already at their bind pose')
    return (tag, cage.session_uid, cage.data.session_uid, cage.name, _matrix(cage),
            deform.as_pointer(), tuple(settings)), changes


def _scope(ctx, command, *, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    view = ctx.space_data
    if (command not in COMMANDS or not view.show_object_viewport_empty or not view.show_object_select_empty
            or not view.show_object_viewport_curve or not view.show_object_select_curve):
        raise ValueError(_VIEW)
    stamp = (command, ctx.workspace.session_uid, ctx.scene.session_uid, ctx.view_layer.as_pointer(),
             view.as_pointer(), ctx.scene.frame_current_final)
    if command == CREATE:
        location = tuple(ctx.scene.cursor.location)
        if not all(map(isfinite, location)):
            raise ValueError(_VIEW)
        return stamp + (location,), None
    obj = ctx.active_object
    if (not obj or obj.type != 'MESH' or obj != ctx.view_layer.objects.active or
            not wire_rest._static(obj) or tuple(ctx.selected_objects) != (obj,) or
            obj not in context_view.selectable(ctx) or not obj.visible_get(view_layer=ctx.view_layer, viewport=view)
            or not view.show_object_viewport_lattice or not view.show_object_select_lattice):
        raise ValueError(_MESH if command == APPLY else _RIG)
    stamp += (obj.session_uid, obj.data.session_uid, obj.name, _matrix(obj))
    if command == RESET:
        details, changes = _rig(ctx, obj, full)
        return stamp + details, changes
    if (obj.modifiers or not obj.data.polygons or not curve_warp._mesh_data_allowed(obj) or
            obj.data.asset_data or obj.rigid_body_constraint):
        raise ValueError(_MESH)
    bounds = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    low = Vector(tuple(min(c[k] for c in bounds) for k in range(3)))
    high = Vector(tuple(max(c[k] for c in bounds) for k in range(3)))
    extent = high - low
    if not all(map(isfinite, (*low, *high))) or not 1e-5 < max(extent) <= 1e6:
        raise ValueError(_MESH)
    return stamp + (tuple(low), tuple(high), len(obj.data.vertices), len(obj.data.polygons)), (
        (low + high) * 0.5, extent)


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _VIEW


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


class _Incomplete(RuntimeError):
    pass


def _reset(changes):
    try:
        for hook, _, matrix in changes:
            hook.matrix_inverse = matrix
            if hook.matrix_inverse != matrix:
                raise RuntimeError
    except _ERRORS:
        failed = False
        for hook, old, _ in reversed(changes):
            try:
                hook.matrix_inverse = old
                if hook.matrix_inverse != old:
                    failed = True
            except _ERRORS:
                failed = True
        if failed:
            raise _Incomplete
        raise


def _create(ctx, op, bounds):
    count = op.controls
    axis = 'XYZ'.index(op.axis) if op.axis != 'AUTO' else (
        max(range(3), key=lambda i: bounds[1][i]) if bounds else 0)
    direction = Vector(tuple(float(i == axis) for i in range(3)))
    length = bounds[1][axis] if bounds else op.length
    if not 1e-5 < length <= 1e6:
        raise ValueError('Choose an axis with a nonzero span')
    start = bounds[0] - direction * (length * 0.5) if bounds else ctx.scene.cursor.location.copy()
    tag = uuid4().hex
    objects, data = [], []

    def add(name, block=None, role=tag):
        item = bpy.data.objects.new(name, block)
        objects.append(item)
        item[_TAG] = role
        item.hide_render = True
        ctx.scene.collection.objects.link(item)
        return item

    try:
        curve = bpy.data.curves.new('Control Spline', 'CURVE')
        data.append((bpy.data.curves, curve))
        curve.dimensions = '3D'
        curve.resolution_u = 16
        spline = curve.splines.new('NURBS')
        spline.points.add(count - 1)
        spline.order_u = min(4, count)
        spline.use_endpoint_u = True
        guide = add('Control Spline', curve)
        guide.location = start
        guide.show_in_front = True
        controls = []
        for i, point in enumerate(spline.points):
            co = direction * (length * i / (count - 1))
            point.co = co
            point.weight = 1.0
            control = add(f'Spline Control {i + 1:02d}', role=f'{tag}.{i}')
            control.location = start + co
            control.empty_display_type = 'SPHERE'
            control.empty_display_size = max(0.0001, length / (count * 5))
            control.show_in_front = True
            controls.append(control)
        cage = None
        if bounds:
            center, size = bounds
            lattice = bpy.data.lattices.new('Spline Lattice')
            data.append((bpy.data.lattices, lattice))
            lattice.points_u = lattice.points_v = 2
            lattice.points_w = count
            cage = add('Spline Lattice', lattice)
            cage.location = center
            order = ((axis + 1) % 3, (axis + 2) % 3, axis)
            rotation = Matrix(tuple(tuple(float(row == col) for col in order) for row in range(3)))
            cage.rotation_euler = rotation.to_euler()
            span = Vector(lattice.points[-1].co) - Vector(lattice.points[0].co)
            cage.scale = tuple(max(size[j], length * 0.001) / span[i] for i, j in enumerate(order))
            mesh = ctx.active_object.data.copy()
            data.append((bpy.data.meshes, mesh))
            mesh.use_fake_user = False
            mesh.name = 'Spline Lattice Copy'
            result = add('Spline Lattice Copy', mesh)
            result.matrix_world = ctx.active_object.matrix_world.copy()
            deform = result.modifiers.new('Spline Lattice', 'LATTICE')
            deform.object = cage
        ctx.view_layer.update()
        if not set(objects).issubset(context_view.selectable(ctx)):
            raise ValueError(_VIEW)
        for i, control in enumerate(controls):
            _hook(guide, control, (i,), Vector(spline.points[i].co[:3]))
            if cage:
                section = tuple(range(i * 4, i * 4 + 4))
                _hook(cage, control, section, (0, 0, lattice.points[i * 4].co[2]))
    except Exception:
        failed = False
        for item in reversed(objects):
            try:
                bpy.data.objects.remove(item, do_unlink=True)
            except _ERRORS:
                failed = True
        for owner, block in reversed(data):
            try:
                if block.users == 0:
                    owner.remove(block)
                else:
                    failed = True
            except _ERRORS:
                failed = True
        if failed:
            raise _Incomplete
        raise



class OBJECT_OT_axismeld_muscle_spline(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_spline'
    bl_label = 'Spline Controls'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    controls: IntProperty(name='Controls', min=3, max=12, default=5, options={'SKIP_SAVE'})
    length: FloatProperty(name='Length', min=0.001, max=1e5, default=2.0,
                          subtype='DISTANCE', options={'SKIP_SAVE'})
    axis: EnumProperty(items=(('AUTO', 'Auto', ''), ('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', '')),
                       default='AUTO', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, payload = _scope(context, self.command, full=True)
            if self.command != CREATE:
                self._name = context.active_object.name
            if self.command == RESET:
                self._count = len(payload)
        except _ERRORS as exc:
            if isinstance(exc, ValueError):
                self.report({'WARNING'}, iface(str(exc)))
            return {'CANCELLED'}
        confirm = ('Rebind', '重绑') if self.command == RESET else ('Create', '创建')
        return context.window_manager.invoke_props_dialog(
            self, width=445, title=_text(context, *_LABELS[self.command]),
            confirm_text=_text(context, *confirm), translate=False)

    def draw(self, context):
        layout = self.layout
        if self.command != CREATE:
            layout.label(text=self._name, icon='MESH_DATA', translate=False)
        if self.command == RESET:
            layout.label(text=_text(context, 'Rebind changed lattice hooks to current controls',
                                    '将已改变的晶格钩挂重绑到当前控制器') + f' ({self._count})')
            layout.label(text=_text(context, 'The copy returns to its undeformed shape.',
                                    '副本将回到未变形状态。'), icon='ERROR')
            layout.label(text=_text(context, 'Controls and guide spline stay in place.',
                                    '控制器与引导样条保持原位。'))
            return
        layout.prop(self, 'controls', text=_text(context, 'Empty Controls', '空物体控制器'))
        layout.prop(self, 'axis', text=_text(context, 'World Axis', '世界轴'))
        if self.command == CREATE:
            layout.prop(self, 'length', text=_text(context, 'Length', '长度'))
            layout.label(text=_text(context, 'Start at 3D Cursor · Auto uses +X',
                                    '从 3D 游标开始 · 自动沿 +X'))
        else:
            layout.label(text=_text(context, 'Auto uses the longest world bounding box axis.',
                                    '自动沿世界包围盒最长轴。'))
            layout.label(text=_text(context, 'A new lattice copy overlaps the unchanged source.',
                                    '新晶格变形副本与原件重叠，保留原件。'))
        layout.label(text=_text(context, 'Move the empty controls · Viewport only, no simulation',
                                '移动空物体控制器调整形状 · 仅视区，不模拟肌肉'))

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                stamp, payload = _scope(bpy.context, self.command, full=True)
                if stamp != self._stamp:
                    raise ValueError(_STALE)
                if self.command == RESET:
                    _reset(payload)
                else:
                    _create(bpy.context, self, payload)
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
    return bpy.ops.object.axismeld_muscle_spline('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_spline,)
