# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session rest shapes for a single native Curve modifier created by Deform Along Selected Curve."""

from dataclasses import dataclass, replace
from math import isfinite

import bpy
from bpy.app.handlers import persistent
from bpy.props import EnumProperty
from mathutils import Matrix


@dataclass(frozen=True)
class Rest:
    binding: tuple
    settings: tuple
    shape: tuple
    reference: tuple = ()
    parent_uid: int = 0


_records = {}


@persistent
def _clear(_):
    _records.clear()


def _local(item):
    return item and item.is_editable and not item.library and not item.override_library


def _parent_ok(obj, uid):
    parent = obj.parent
    if not uid:
        return not parent
    return (parent and parent.session_uid == uid and parent.type == 'EMPTY' and
            _local(parent) and not parent.parent and not parent.constraints and
            not parent.animation_data and parent.instance_type == 'NONE' and
            obj.parent_type == 'OBJECT' and obj.matrix_parent_inverse == Matrix.Identity(4) and
            abs(parent.matrix_world.determinant()) > 1e-9 and
            all(isfinite(x) for row in parent.matrix_world for x in row))


def _static(obj, parent_uid=0):
    return (_local(obj) and _local(obj.data) and obj.mode == 'OBJECT' and _parent_ok(obj, parent_uid) and
            not obj.constraints and not obj.animation_data and not obj.data.animation_data and
            not obj.data.shape_keys and obj.instance_type == 'NONE' and not obj.rigid_body)


def _curve(obj, parent_uid=0):
    if not obj or obj.type != 'CURVE' or not _static(obj, parent_uid) or obj.modifiers:
        return None
    data = obj.data
    if (len(data.splines) != 1 or data.dimensions != '3D' or data.taper_object or
            data.bevel_object or data.bevel_depth or data.extrude or data.offset):
        return None
    spline = data.splines[0]
    if (spline.type not in {'POLY', 'NURBS'} or spline.hide or spline.use_cyclic_u or
            spline.use_bezier_u or not 2 <= len(spline.points) <= 1024 or
            (spline.type == 'NURBS' and not 2 <= spline.order_u <= len(spline.points))):
        return None
    attributes = tuple((p.weight, p.radius, p.tilt) for p in spline.points)
    coords = tuple(tuple(p.co) for p in spline.points)
    matrix = tuple(map(tuple, obj.matrix_basis if parent_uid else obj.matrix_world))
    if (abs(obj.matrix_world.determinant()) < 1e-9 or
            any(p.hide for p in spline.points) or
            any(not isfinite(x) for row in (*attributes, *coords, *matrix) for x in row) or
            (spline.type == 'NURBS' and any(row[0] <= 0 for row in attributes))):
        return None
    settings = (spline.type, spline.order_u, spline.use_endpoint_u, spline.resolution_u,
                spline.tilt_interpolation, spline.radius_interpolation, data.resolution_u,
                data.twist_mode, data.twist_smooth, data.use_path, data.use_stretch,
                data.use_deform_bounds, data.use_radius, attributes)
    return settings, (coords, matrix)


def _binding(context, obj, mod):
    target = mod.object
    return (context.scene.session_uid, obj.session_uid, obj.data.session_uid,
            mod.as_pointer(), mod.persistent_uid, mod.name, mod.deform_axis,
            mod.vertex_group, mod.invert_vertex_group, mod.show_render, mod.show_viewport,
            target.session_uid, target.data.session_uid)


def remember(context, obj, mod):
    """Optional receipt only. An unsupported configuration must not change native creation."""
    try:
        if (not _static(obj) or len(obj.modifiers) != 1 or obj.data.users != 1 or
                not mod.object or obj.users_scene != (context.scene,) or
                mod.object.users_scene != (context.scene,)):
            return
        profile = _curve(mod.object)
        if profile:
            rest = Rest(_binding(context, obj, mod), *profile)
            _records.pop(obj.session_uid, None)
            _records[obj.session_uid] = rest
            if len(_records) > 64:
                _records.pop(next(iter(_records)))
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return


def _eligible(context, obj=None):
    if obj is None:
        obj = context.active_object
    view = context.space_data
    if (context.mode != 'OBJECT' or not obj or obj.type != 'MESH' or
            obj.session_uid not in _records or not _static(obj) or obj.data.users != 1 or
            len(obj.modifiers) != 1 or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or view.use_local_collections or not _local(context.scene)):
        return False
    mod = obj.modifiers[0]
    return (mod.type == 'CURVE' and mod.object and
            _binding(context, obj, mod) == _records[obj.session_uid].binding)


def _snapshot(context, obj=None):
    if obj is None:
        obj = context.active_object
        if obj != context.view_layer.objects.active:
            return None
    if not _eligible(context, obj):
        return None
    mod = obj.modifiers[0]
    target = mod.object
    rest = _records[obj.session_uid]
    layer = context.view_layer
    if (not obj.select_get(view_layer=layer) or
            not _local(context.collection) or
            any(item.users_scene != (context.scene,) or
                not item.visible_get(view_layer=layer, viewport=context.space_data)
                for item in (obj, target))):
        return None
    current = _curve(target, rest.parent_uid)
    if not current or current[0] != rest.settings:
        return None
    return (rest, current[1], obj.name, mod.name, target.name, context.collection.session_uid,
            layer.as_pointer(), tuple(map(tuple, target.matrix_world)))


def _at_rest(current, rest):
    points, matrix = current
    return points == rest[0] and all(
        abs(a - b) <= 1e-6 * max(1.0, abs(b))
        for row, saved in zip(matrix, rest[1]) for a, b in zip(row, saved))


def _reference(obj, parent_uid=0):
    return (obj.name, obj.session_uid, obj.data.session_uid, _curve(obj, parent_uid))


def _apply(context, action, state, *, obj=None):
    if obj is None:
        obj = context.active_object
    mod = obj.modifiers[0]
    old = mod.object
    rest = state[0]
    if action == 'REMOVE':
        mod.object = None
        return
    layer = context.view_layer
    if action == 'SHOW' and rest.reference:
        ref = layer.objects.get(rest.reference[0])
        if (not ref or ref.type != 'CURVE' or ref.hide_select or not ref.hide_render or
                _reference(ref, rest.parent_uid) != rest.reference or
                not ref.visible_get(view_layer=layer, viewport=context.space_data)):
            raise ValueError('Reference changed or hidden. Manage it in the Outliner.')
        ref.select_set(True, view_layer=layer)
        if not ref.select_get(view_layer=layer):
            raise ValueError('Reference is not selectable in this collection')
        return

    data = copy = None
    try:
        data = old.data.copy()
        data.use_fake_user = False
        data.name = 'Wire Reference' if action == 'SHOW' else 'Reset Wire'
        points, matrix = rest.shape
        for p, xyz in zip(data.splines[0].points, points):
            p.co = xyz
        copy = bpy.data.objects.new(data.name, data)
        copy.hide_render = True
        copy.display_type = 'WIRE'
        copy.show_in_front = action == 'SHOW'
        context.collection.objects.link(copy)
        expected = Matrix(matrix)
        if rest.parent_uid:
            copy.parent = old.parent
            copy.matrix_basis = expected
            expected = old.parent.matrix_world @ expected
        else:
            copy.matrix_world = expected
        layer.update()
        if (not copy.visible_get(view_layer=layer, viewport=context.space_data) or
                any(abs(a - b) > 1e-5 * max(1.0, abs(b))
                    for row, saved in zip(copy.matrix_world, expected) for a, b in zip(row, saved))):
            raise ValueError('Cannot place a visible curve in the current collection')
        if action == 'SHOW':
            copy.select_set(True, view_layer=layer)
            if not copy.select_get(view_layer=layer):
                raise ValueError('Reference is not selectable in this collection')
            updated = replace(rest, reference=_reference(copy, rest.parent_uid))
        else:
            mod.object = copy
            if mod.object != copy:
                raise ValueError('Cannot change the Curve modifier target')
            updated = replace(rest, binding=_binding(context, obj, mod))
        _records[obj.session_uid] = updated
    except Exception:
        if copy and mod.object == copy:
            mod.object = old
        if copy:
            bpy.data.objects.remove(copy, do_unlink=True)
        if data and not data.users:
            bpy.data.curves.remove(data)
        raise


class OBJECT_OT_axismeld_wire_rest(bpy.types.Operator):
    bl_idname = 'object.axismeld_wire_rest'
    bl_label = 'Curve Deform Target'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('SHOW', 'Show Reference', ''), ('RESET', 'Reset on a Copy', ''),
                                ('REMOVE', 'Detach Target', '')), options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        if _clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(_clear)

    @classmethod
    def unregister(cls):
        _clear(None)
        if _clear in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.remove(_clear)

    @classmethod
    def poll(cls, context):
        return bool(_eligible(context))

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        self._state = _snapshot(context)
        self._action = self.action
        if not self._source or not self._state:
            self.report({'WARNING'}, 'Select the original local mesh with its unchanged static wire setup')
            return {'CANCELLED'}
        if self.action == 'SHOW':
            return self.execute(context)
        if self.action == 'RESET' and _at_rest(self._state[1], self._state[0].shape):
            self.report({'INFO'}, 'Curve already matches the recorded rest shape')
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        for name in self._state[2:5]:
            self.layout.label(text=name, translate=False)
        if self.action == 'RESET':
            self.layout.label(text='Retarget this modifier to a new non-rendering rest curve')
        else:
            self.layout.label(text='Clear the curve target and keep the modifier')
        self.layout.label(text='Existing curves remain unchanged')

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source or self.action != getattr(self, '_action', None):
            return {'CANCELLED'}
        with runtime._override(source):
            if _snapshot(bpy.context) != self._state:
                self.report({'WARNING'}, 'Curve or source changed. Reopen the command.')
                return {'CANCELLED'}
            try:
                _apply(bpy.context, self.action, self._state)
            except Exception as error:
                if error.__context__ is not None:
                    self.report({'WARNING'}, 'Curve cleanup incomplete. Undo this operation.')
                    return {'FINISHED'}
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_wire_rest,)
