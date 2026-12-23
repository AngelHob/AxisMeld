# SPDX-License-Identifier: GPL-2.0-or-later
"""Group a session reference with its curve, or bake an axial Curve modifier mask."""

from array import array
from dataclasses import replace
from hashlib import sha256
from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty
from mathutils import Matrix

from . import wire_rest as wire


def _can(context, action):
    if not wire._eligible(context):
        return False
    obj = context.active_object
    rest = wire._records[obj.session_uid]
    mod = obj.modifiers[0]
    if action == 'GROUP':
        return bool(rest.reference and not rest.parent_uid)
    return (not mod.vertex_group and not mod.invert_vertex_group and mod.show_viewport and
            mod.object.data.use_deform_bounds and 1 < len(obj.data.vertices) <= 200000)


def _only_membership(scene, item):
    # scene_foreach_id visits one weak object link per view-layer Base, as well
    # as the scene's embedded root collection. Keep rejecting additional links
    # (e.g. a custom scene property or keying set pointing to this curve).
    bases = sum(item.name in layer.objects for layer in scene.view_layers)
    root = int(item.name in scene.collection.objects)
    return scene.user_of_id(item) == bases + root


def _pair(context, rest, *, obj=None):
    if obj is None:
        obj = context.active_object
    target = obj.modifiers[0].object
    ref = context.view_layer.objects.get(rest.reference[0])
    if (not ref or ref == target or ref.type != 'CURVE' or not ref.hide_render or
            wire._reference(ref) != rest.reference or
            not context.space_data.show_object_viewport_empty or
            not context.space_data.show_object_select_empty):
        raise ValueError('Show the unchanged reference and enable Empty visibility and selection')
    owners = bpy.data.user_map(subset={target, ref})
    for item in (target, ref):
        allowed = set(item.users_collection)
        if _only_membership(context.scene, item):
            allowed.add(context.scene)
        if item == target:
            allowed.add(obj)
        if (len(item.users_collection) != 1 or item.users_scene != (context.scene,) or
                not wire._local(item.users_collection[0]) or item.data.users != 1 or
                item.hide_select or item.parent or item.parent_type != 'OBJECT' or
                item.matrix_parent_inverse != Matrix.Identity(4) or
                not item.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                owners.get(item, set()) - allowed):
            raise ValueError('Use two visible independent curves without other dependencies')
    return target, ref


def _coordinates(obj):
    verts = obj.data.vertices
    values = array('f', [0]) * (3 * len(verts))
    verts.foreach_get('co', values)
    if any(v.hide for v in verts) or not all(map(isfinite, values)):
        raise ValueError('Reveal hidden mesh vertices and use finite coordinates')
    return values


def _snapshot(context, action):
    state = wire._snapshot(context)
    if not state or not _can(context, action):
        raise ValueError('Select the original local mesh with an unchanged session Curve modifier')
    if action == 'GROUP':
        _, ref = _pair(context, state[0])
        return state, ref.name
    obj = context.active_object
    return (state, tuple(map(tuple, obj.matrix_world)), sha256(_coordinates(obj)).digest())


def _group(context, rest, *, obj=None):
    if obj is None:
        obj = context.active_object
    target, ref = _pair(context, rest, obj=obj)
    layer = context.view_layer
    saved = tuple(item.matrix_world.copy() for item in (target, ref))
    parent = bpy.data.objects.new('Wire Controls', None)
    try:
        parent.empty_display_type = 'PLAIN_AXES'
        context.collection.objects.link(parent)
        layer.update()
        if not parent.visible_get(view_layer=layer, viewport=context.space_data):
            raise ValueError('The new parent would be hidden')
        for item in (target, ref):
            item.parent = parent
        layer.update()
        uid = parent.session_uid
        if (any(item.matrix_world != before or not wire._parent_ok(item, uid)
                for item, before in zip((target, ref), saved)) or
                not wire._curve(target, uid) or not wire._curve(ref, uid)):
            raise ValueError('Could not preserve both world transforms')
        wire._records[obj.session_uid] = replace(
            rest, parent_uid=uid, reference=wire._reference(ref, uid))
    except Exception:
        for item in (target, ref):
            if item.parent == parent:
                item.parent = None
        bpy.data.objects.remove(parent, do_unlink=True)
        layer.update()
        raise


def _weights(obj, position, width, strength):
    mod = obj.modifiers[0]
    # Same axis and coordinate space as init_curve_deform. This is a static bounds
    # percentage even when the native path is not stretched to fit the mesh.
    axis = 'XYZ'.index(mod.deform_axis[-1])
    row = (mod.object.matrix_world.inverted() @ obj.matrix_world)[axis]
    direction = -1 if mod.deform_axis.startswith('NEG') else 1
    coords = [direction * (row.xyz.dot(v.co) + row.w) for v in obj.data.vertices]
    low, high = min(coords), max(coords)
    if not all(map(isfinite, coords)) or high - low <= 1e-6:
        raise ValueError('The mesh has no usable extent along the deformation axis')
    bins = {}
    for i, x in enumerate(coords):
        distance = abs((x - low) / (high - low) - position)
        # Strictly positive weights keep every vertex in the modifier bounds.
        value = max(1, round(4096 * (1 - strength * max(0.0, 1 - distance / width))))
        bins.setdefault(value, []).append(i)
    if len(bins) < 2:
        raise ValueError('Choose a center and range that produce different weights on the mesh')
    return bins


def _assign(context, rest, bins, *, name='Wire Axial Falloff'):
    obj = context.active_object
    mod = obj.modifiers[0]
    groups = obj.vertex_groups
    active = groups.active_index
    group = groups.new(name=name)
    try:
        for weight, indices in bins.items():
            group.add(indices, weight / 4096, 'REPLACE')
        if len(groups) > 1:
            groups.active_index = active
        mod.vertex_group = group.name
        if mod.vertex_group != group.name:
            raise ValueError('Cannot bind the new vertex group')
        wire._records[obj.session_uid] = replace(rest, binding=wire._binding(context, obj, mod))
    except Exception:
        mod.vertex_group = ''
        groups.remove(group)
        if groups:
            groups.active_index = active
        raise
    return group.name


class OBJECT_OT_axismeld_wire_controls(bpy.types.Operator):
    bl_idname = 'object.axismeld_wire_controls'
    bl_label = 'Curve Deform Controls'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('GROUP', 'Group Curves', ''), ('MASK', 'Axial Falloff', '')),
                         options={'SKIP_SAVE', 'HIDDEN'})
    position: FloatProperty(name='Axis Position', subtype='FACTOR', min=0, max=1,
                            default=0.0, options={'SKIP_SAVE'})
    width: FloatProperty(name='Half Width', subtype='FACTOR', min=0.001, max=1,
                         default=0.5, options={'SKIP_SAVE'})
    strength: FloatProperty(name='Attenuation', subtype='FACTOR', min=0.001, max=0.999,
                            default=0.75, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(wire._eligible(context))

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        self._action = self.action
        try:
            self._state = _snapshot(context, self.action)
        except (ValueError, RuntimeError, ReferenceError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=460)

    def draw(self, context):
        layout = self.layout
        state = self._state[0]
        layout.label(text=state[2] + ' / ' + state[3] + ' / ' + state[4], translate=False)
        if self.action == 'GROUP':
            layout.label(text=self._state[1], translate=False)
            layout.label(text='Parent both curves to a new Empty without moving them')
            layout.label(text='Only the control curve drives the mesh')
        else:
            layout.label(text='New static vertex group along the mesh extent in curve space')
            layout.label(text='Affects viewport and enabled render deformation. No live locator.')
            for prop in ('position', 'width', 'strength'):
                layout.prop(self, prop)
        layout.label(text='Reference, reset and detach remain available in this session')

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source or self.action != getattr(self, '_action', None):
            return {'CANCELLED'}
        with runtime._override(source):
            try:
                ctx = bpy.context
                if _snapshot(ctx, self.action) != self._state:
                    raise ValueError('Curve or mesh changed. Reopen the command.')
                rest = self._state[0][0]
                if self.action == 'GROUP':
                    _group(ctx, rest)
                else:
                    bins = _weights(ctx.active_object, self.position, self.width, self.strength)
                    _assign(ctx, rest, bins)
            except Exception as error:
                if error.__context__ is not None:
                    self.report({'WARNING'}, 'Curve control cleanup incomplete. Undo this operation.')
                    return {'FINISHED'}
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
        self.report({'INFO'}, 'Session binding updated. Reference, reset and detach use the original mesh.')
        return {'FINISHED'}


COMMAND_POLLS = {
    'deform.wire_parent': lambda context: _can(context, 'GROUP'),
    'deform.wire_falloff': lambda context: _can(context, 'MASK'),
    'deform.wire_falloff.options': lambda context: _can(context, 'MASK'),
}
classes = (OBJECT_OT_axismeld_wire_controls,)
