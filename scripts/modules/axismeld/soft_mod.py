# SPDX-License-Identifier: GPL-2.0-or-later
"""Bind unhidden base vertices to a native, world-radius Hook controller."""

from array import array
from bisect import bisect_left
from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty
from mathutils import Vector


_LIMIT = 250_000


def _available(context):
    obj = context.active_object
    view = context.space_data
    if (context.mode not in {'OBJECT', 'EDIT_MESH'} or not obj or obj.type != 'MESH' or
            getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or view.use_local_collections or
            not view.show_object_viewport_empty or not view.show_object_select_empty or
            not view.overlay.show_overlays or not view.overlay.show_extras or
            not context.collection or not context.view_layer.active_layer_collection.is_visible or
            context.collection.hide_select or context.collection.hide_viewport or
            context.view_layer.objects.active != obj or tuple(context.selected_objects) != (obj,) or
            obj.hide_select or obj.constraints or obj.parent or obj.animation_data or obj.is_instancer or
            obj.data.users != 1 or obj.data.shape_keys or obj.data.animation_data or
            any(not x.is_editable or x.library or x.override_library
                for x in (context.scene, context.collection, obj, obj.data)) or
            any(m.type in {'MULTIRES', 'CLOTH', 'SOFT_BODY', 'FLUID', 'DYNAMIC_PAINT', 'PARTICLE_SYSTEM'}
                for m in obj.modifiers)):
        return False
    if context.mode == 'EDIT_MESH':
        return (context.edit_object == obj and tuple(context.objects_in_mode) == (obj,) and
                obj.data.total_vert_sel > 0 and bpy.ops.object.mode_set.poll())
    return 0 < len(obj.data.vertices) <= _LIMIT


def _points(obj, edit):
    if edit:
        import bmesh
        vertices = bmesh.from_edit_mesh(obj.data).verts
    else:
        vertices = obj.data.vertices
    if not 0 < len(vertices) <= _LIMIT:
        raise ValueError('Soft Modification supports 1 to 250000 base vertices')
    coords = array('f')
    hidden = bytearray()
    selection = bytearray()
    for v in vertices:
        coords.extend(v.co)
        hidden.append(v.hide)
        if edit:
            selection.append(v.select)
    return coords, hidden, selection


def _snapshot(context):
    if not _available(context):
        raise ValueError('Select one local, single-user mesh outside Local View')
    obj = context.active_object
    if (tuple(obj.users_scene) != (context.scene,) or any(
            context.collection == scene.collection or context.collection in tuple(scene.collection.children_recursive)
            for scene in bpy.data.scenes if scene != context.scene)):
        raise ValueError('Use a mesh and destination belonging to one scene')
    matrix = obj.matrix_world.copy()
    det = matrix.to_3x3().determinant()
    if not isfinite(det) or abs(det) < 1e-10:
        raise ValueError('The mesh needs an invertible world transform')
    edit = context.mode == 'EDIT_MESH'
    state = (context.scene.session_uid, context.view_layer.as_pointer(), context.collection.session_uid,
             context.view_layer.active_layer_collection.as_pointer(), obj.session_uid, obj.data.session_uid,
             edit, tuple(map(tuple, matrix)), tuple(context.scene.cursor.location),
             tuple((m.as_pointer(), m.type, m.name) for m in obj.modifiers))
    return state, _points(obj, edit)


def _box(points):
    it = iter(points)
    p = next(it, None)
    if p is None:
        raise ValueError('No unhidden vertices in the selection')
    low = list(p)
    high = list(p)
    for p in it:
        for i, x in enumerate(p):
            low[i] = min(low[i], x)
            high[i] = max(high[i], x)
    return Vector(low), Vector(high)


def _info(obj, snapshot):
    state, (coords, hidden, selection) = snapshot
    matrix = obj.matrix_world.copy()
    points = [(i, matrix @ Vector(coords[3*i:3*i+3])) for i, h in enumerate(hidden) if not h]
    if any(not all(map(isfinite, p)) for _, p in points):
        raise ValueError('Invalid vertex coordinates')
    low, high = _box(p for _, p in points)
    a, b = _box(p for i, p in points if selection[i]) if selection else (low, high)
    center = (a + b) * 0.5
    choices = {}
    for key, origin in (('BOUNDS', center), ('CURSOR', Vector(state[8]))):
        distances = array('d', sorted((p - origin).length for _, p in points))
        if not isfinite(distances[-1]):
            raise ValueError('Invalid world distances')
        choices[key] = origin, distances
    suggested = max(0.001, (high - low).length * 0.25, choices['BOUNDS'][1][0] * 2)
    return choices, suggested


def _mode(obj, target):
    if (bpy.context.active_object != obj or
            bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode=target) != {'FINISHED'} or
            obj.mode != target):
        raise RuntimeError('Cannot switch mesh mode')


def _bind(op, context, snapshot, center):
    obj = context.active_object
    layer = context.view_layer
    state, (coords, hidden, _selection) = snapshot
    edit = context.mode == 'EDIT_MESH'
    ids = tuple(i for i, h in enumerate(hidden) if not h)
    original = obj.modifiers.active
    control = hook = None
    try:
        if edit:
            _mode(obj, 'OBJECT')
            if _points(obj, False)[:2] != (coords, hidden):
                raise RuntimeError('Base vertex order or visibility changed while committing the edit')
        matrix = obj.matrix_world.copy()
        if tuple(map(tuple, matrix)) != state[7]:
            raise RuntimeError('Mesh transform changed')
        control = bpy.data.objects.new('Soft Modification', None)
        control.empty_display_type = 'PLAIN_AXES'
        control.empty_display_size = max(0.001, min(1000.0, op.radius * 0.15))
        control.parent = obj
        control.matrix_parent_inverse = matrix.inverted()
        control.location = center
        context.collection.objects.link(control)
        layer.update()
        if (tuple(control.users_scene) != (context.scene,) or
                not control.visible_get(view_layer=layer, viewport=context.space_data)):
            raise RuntimeError('The controller would not be visible')
        control.select_set(True, view_layer=layer)
        if not control.select_get(view_layer=layer):
            raise RuntimeError('The controller would not be selectable')
        inverse = control.matrix_world.inverted() @ matrix
        hook = obj.modifiers.new('Soft Modification', 'HOOK')
        hook.show_viewport = False
        hook.object = control
        hook.matrix_inverse = inverse
        hook.center = matrix.inverted() @ center
        hook.vertex_indices_set(ids)
        hook.falloff_type = op.falloff
        hook.falloff_radius = op.radius
        hook.use_falloff_uniform = True
        hook.strength = op.strength
        position = obj.modifiers.find(hook.name)
        if position > 0:
            obj.modifiers.move(position, 0)
        if (obj.modifiers[0] != hook or hook.object != control or
                tuple((m.as_pointer(), m.type, m.name) for m in obj.modifiers if m != hook) != state[9] or
                tuple(hook.vertex_indices) != ids or not hook.use_falloff_uniform or
                hook.falloff_radius != op.radius or hook.falloff_type != op.falloff):
            raise RuntimeError('Cannot safely bind the controller before the previous modifiers')
        rest = matrix.inverted() @ control.matrix_world @ hook.matrix_inverse
        if any(not abs(value - float(i == j)) <= 1e-5 for i, row in enumerate(rest)
               for j, value in enumerate(row)):
            raise RuntimeError('Insufficient precision for a neutral Hook bind')
        hook.show_viewport = True
        layer.update()
        if not control.visible_get(view_layer=layer, viewport=context.space_data):
            raise RuntimeError('Controller is no longer available')
        obj.select_set(False, view_layer=layer)
        layer.objects.active = control
        if layer.objects.active != control or not control.select_get(view_layer=layer):
            raise RuntimeError('Cannot activate the controller')
    except Exception as error:
        try:
            if hook is not None:
                obj.modifiers.remove(hook)
            if control is not None:
                bpy.data.objects.remove(control, do_unlink=True)
            if original is not None:
                obj.modifiers.active = original
            if obj.mode == 'OBJECT':
                obj.select_set(True, view_layer=layer)
                layer.objects.active = obj
                if edit:
                    _mode(obj, 'EDIT')
        except Exception as cleanup:
            op.report({'WARNING'}, f'Cleanup incomplete. Undo required: {cleanup}')
            return {'FINISHED'}
        op.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


class OBJECT_OT_axismeld_soft_mod(bpy.types.Operator):
    bl_idname = 'object.axismeld_soft_mod'
    bl_label = 'Soft Modification Controller'
    bl_options = {'INTERNAL', 'UNDO'}

    center: EnumProperty(items=(('BOUNDS', 'Bounds', ''), ('CURSOR', '3D Cursor', '')),
                         default='BOUNDS', options={'SKIP_SAVE'})
    radius: FloatProperty(subtype='DISTANCE', default=1.0, min=1e-6, max=1e8,
                          precision=5, options={'SKIP_SAVE'})
    falloff: EnumProperty(items=(('SMOOTH', 'Smooth', ''), ('LINEAR', 'Linear', ''),
                                 ('SHARP', 'Sharp', ''), ('SPHERE', 'Sphere', '')),
                          default='SMOOTH', options={'SKIP_SAVE'})
    strength: FloatProperty(subtype='FACTOR', default=1, min=0.001, max=1, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _available(context)

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._state = _snapshot(context)
            self._centers, suggested = _info(context.active_object, self._state)
        except (ValueError, RuntimeError, ArithmeticError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        if not self.properties.is_property_set('radius'):
            self.radius = suggested
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, self.bl_label, '软修改控制器'), width=440, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        row = layout.row(align=True)
        label = (_t(context, 'Selected Bounds', '选中点包围盒中心') if self._state[0][6] else
                 _t(context, 'Visible Bounds', '未隐藏点包围盒中心'))
        row.prop_enum(self, 'center', 'BOUNDS', text=label, translate=False)
        row.prop_enum(self, 'center', 'CURSOR', text=_t(context, '3D Cursor', '三维游标'), translate=False)
        layout.prop(self, 'radius', text=_t(context, 'World Radius', '世界半径'), translate=False)
        layout.prop(self, 'strength', text=_t(context, 'Strength', '强度'), translate=False)
        layout.prop(self, 'falloff', text=_t(context, 'Falloff', '衰减'), translate=False)
        distances = self._centers[self.center][1]
        count = bisect_left(distances, self.radius)
        layout.label(text=_t(context, f'Bind {len(distances)} unhidden base vertices, {count} inside radius',
                             f'绑定 {len(distances)} 个未隐藏基础点，半径内 {count} 个'),
                     icon='INFO' if count else 'ERROR', translate=False)
        layout.label(text=_t(context, 'Hook runs before existing modifiers. No initial displacement.',
                             '在已有修改器前添加钩挂，初始不移动顶点。'), translate=False)
        layout.label(text=_t(context, 'Confirm to enter Object Mode and select the Empty controller.',
                             '确认后进入物体模式并选中空物体控制器。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            try:
                if _snapshot(bpy.context) != self._state:
                    raise ValueError('Source, selection or destination changed. Reopen Soft Modification')
                center, distances = self._centers[self.center]
                if not isfinite(self.radius) or not isfinite(self.strength) or self.radius <= distances[0]:
                    raise ValueError('Increase the radius to include an unhidden vertex')
                return _bind(self, bpy.context, self._state, center)
            except (ValueError, RuntimeError, ArithmeticError, ReferenceError) as error:
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}


COMMAND_POLLS = {'deform.soft_mod': _available, 'deform.soft_mod.options': _available}
classes = (OBJECT_OT_axismeld_soft_mod,)
