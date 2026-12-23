# SPDX-License-Identifier: GPL-2.0-or-later
"""Bake an independent protection curve into a session Curve modifier's vertex weights."""

import bpy
from bpy.props import FloatProperty, IntProperty

from . import wire_controls as controls, wire_rest as wire


def _holder(context):
    if not controls._can(context, 'MASK'):
        return None
    obj = context.active_object
    selected = tuple(context.selected_objects)
    if len(selected) != 2 or obj not in selected:
        return None
    holder = next(item for item in selected if item != obj)
    control = obj.modifiers[0].object
    rest = wire._records[obj.session_uid]
    if (holder.type != 'CURVE' or holder == control or holder.data == control.data or
            holder.hide_select or holder.parent or holder.modifiers or
            (rest.reference and holder.session_uid == rest.reference[1])):
        return None
    return holder


def _snapshot(context):
    holder = _holder(context)
    if not holder:
        raise ValueError('Select an independent holder and the active session mesh without a bound group')
    state = controls._snapshot(context, 'MASK')
    profile = wire._curve(holder)
    if (not profile or holder.users_scene != (context.scene,) or
            not holder.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        raise ValueError('Use a visible static open 3D Poly or NURBS curve as the holder')
    return state, holder.session_uid, holder.data.session_uid, holder.name, profile


def _world(obj, coords):
    import numpy as np
    matrix = np.asarray(obj.matrix_world, dtype=np.float64)
    world = np.asarray(coords, dtype=np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
    if not np.isfinite(world).all():
        raise ValueError('Invalid world coordinates')
    return world


def _line(obj, steps):
    import numpy as np
    spline = obj.data.splines[0]
    if spline.type == 'POLY':
        return _world(obj, [tuple(p.co[:3]) for p in spline.points])
    values = spline.axismeld_parameter_samples(mode='GRID', steps=steps)
    if len(values) != (steps + 1) * 5:
        raise ValueError('Cannot sample this NURBS curve')
    return _world(obj, np.asarray(values).reshape(-1, 5)[:, :3])


def _distances(points, line):
    """Minimize squared distances over segments without allocating points × segments."""
    import numpy as np
    nearest = np.full(len(points), np.inf)
    for a, b in zip(line, line[1:]):
        direction = b - a
        norm2 = direction.dot(direction)
        if not norm2 > 0:
            raise ValueError('Remove collapsed curve segments')
        delta = points - a
        t = np.einsum('ij,j->i', delta, direction) / norm2
        delta -= np.clip(t, 0.0, 1.0)[:, None] * direction
        np.minimum(nearest, np.einsum('ij,ij->i', delta, delta), out=nearest)
    return np.sqrt(nearest)


def _mask(obj, holder, steps, strength):
    import numpy as np
    control = _line(obj.modifiers[0].object, steps)
    guard = _line(holder, steps)
    if len(obj.data.vertices) * (len(control) + len(guard) - 2) > 12000000:
        raise ValueError('Reduce sample steps or mesh size to at most 12 million point-segment pairs')
    points = _world(obj, np.asarray(controls._coordinates(obj)).reshape(-1, 3))
    c = _distances(points, control)
    h = _distances(points, guard)
    total = c + h
    scale = max(np.ptp(control, axis=0).max(), np.ptp(guard, axis=0).max())
    if (not np.isfinite(total).all() or not (total > scale * 1e-8).all() or
            not 0.001 <= strength <= 0.999):
        raise ValueError('Cannot distinguish both curves at a mesh vertex')
    values = np.rint(4096 * (1.0 - strength * c / total)).clip(1, 4096).astype(np.int32)
    bins = {}
    for i, value in enumerate(values.tolist()):
        bins.setdefault(value, []).append(i)
    if len(bins) < 2:
        raise ValueError('No distinct protection weights. Reposition the holder or increase attenuation')
    return bins


class OBJECT_OT_axismeld_wire_holder(bpy.types.Operator):
    bl_idname = 'object.axismeld_wire_holder'
    bl_label = 'Bake Static Curve Protection Mask'
    bl_options = {'INTERNAL', 'UNDO'}

    strength: FloatProperty(name='Attenuation', subtype='FACTOR', min=0.001, max=0.999,
                            default=0.95, options={'SKIP_SAVE'})
    steps: IntProperty(name='NURBS Sample Steps', min=4, max=128, default=48, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _holder(context) is not None

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._state = _snapshot(context)
        except (ValueError, RuntimeError, ReferenceError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        self._nurbs = any(curve.data.splines[0].type == 'NURBS' for curve in (
            context.active_object.modifiers[0].object, _holder(context)))
        return context.window_manager.invoke_props_dialog(self, width=480)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        source = self._state[0][0]
        for en, zh, name in (('Mesh', '网格', source[2]), ('Control', '控制线', source[4]),
                             ('Holder', '保护线', self._state[3])):
            layout.label(text=_t(context, en, zh) + ' · ' + name, translate=False)
        layout.prop(self, 'strength', text=_t(context, 'Attenuation Near Holder', '靠近保护线的衰减'),
                    translate=False)
        if self._nurbs:
            layout.prop(self, 'steps', text=_t(context, 'NURBS Sample Steps', 'NURBS 采样段数'), translate=False)
        layout.label(text=_t(context, 'New static vertex group. Moving the holder will not update it.',
                             '新建静态顶点组，移动保护线不会自动更新。'), translate=False)
        layout.label(text=_t(context, 'Affects viewport and enabled render deformation.',
                             '影响视区和已启用的渲染变形。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            ctx = bpy.context
            try:
                if _snapshot(ctx) != self._state:
                    raise ValueError('Curve or mesh changed. Reopen the command.')
                bins = _mask(ctx.active_object, _holder(ctx), self.steps, self.strength)
                controls._assign(ctx, self._state[0][0][0], bins, name='Wire Holder Protection')
            except Exception as error:
                if error.__context__ is not None:
                    self.report({'WARNING'}, 'Curve control cleanup incomplete. Undo this operation.')
                    return {'FINISHED'}
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
        return {'FINISHED'}


def _allowed(context):
    return _holder(context) is not None


COMMAND_POLLS = {'deform.wire_holder': _allowed, 'deform.wire_holder.options': _allowed}
classes = (OBJECT_OT_axismeld_wire_holder,)
