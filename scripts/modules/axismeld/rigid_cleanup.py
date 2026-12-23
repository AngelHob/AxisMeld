# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed removal of native physics components, preserving scene membership."""

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import context_view, layer_cleanup, menubar_runtime, set_management
from .cleanup_selection import _text
from .translations import iface


BODIES = 'edit.clear_rigid_bodies'
LAYER_BODIES = 'edit.clear_layer_rigid_bodies'
LAYER_CONSTRAINTS = 'edit.clear_layer_rigid_constraints'
COMMANDS = frozenset((BODIES, LAYER_BODIES, LAYER_CONSTRAINTS))
_PAGE = 7
_WORLD = 'Use a local rigid body world with dedicated, unshared physics collections'
_CACHE = 'Requires one unbaked in-memory rigid body cache. Disk and external caches are protected'
_DEPENDENCY = 'Remove rigid body constraints first. Compound shapes and dependent objects are protected'
_SHARED = 'Shared, animated, instanced, linked or externally referenced targets are protected'
_STALE = 'The source or rigid body list changed. Reopen the command.'
_NONE = 'No matching visible selectable rigid body components in this scope'
_NATIVE = 'Native rigid body removal is unavailable'
_ERRORS = (AttributeError, IndexError, KeyError, MemoryError, OverflowError, ReferenceError,
           RuntimeError, TypeError, ValueError)


def _world(ctx, command):
    if command not in COMMANDS:
        raise ValueError(_NONE)
    reason = layer_cleanup._reason(ctx, layer_cleanup.CONSTRAINTS)
    if reason:
        raise ValueError(reason)
    if not bpy.app.build_options.bullet or bpy.app.is_job_running('RENDER'):
        raise ValueError(_NATIVE)
    world = ctx.scene.rigidbody_world
    constraints = command == LAYER_CONSTRAINTS
    if not world:
        raise ValueError(_NONE)
    current = world.constraints if constraints else world.collection
    if not current or not current.objects:
        raise ValueError(_NONE)
    if world.collection == world.constraints:
        raise ValueError(_WORLD)
    for group in (world.collection, world.constraints):
        if group and (not set_management.writable(group) or group.children or group.asset_data or
                      group.users - int(group.use_fake_user) != 1):
            raise ValueError(_WORLD)
    cache = world.point_cache
    if (not cache or len(cache.point_caches) != 1 or cache.is_baked or cache.is_baking or
            cache.use_disk_cache or cache.use_external):
        raise ValueError(_CACHE)
    if getattr(ctx.space_data, 'axismeld_hidden_roles', 0) & (8 if constraints else 4):
        raise ValueError(_NONE)
    if command == BODIES and not any(o.rigid_body for o in ctx.selected_objects):
        raise ValueError(_NONE)
    return world


def available(context, command):
    try:
        _world(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _STALE


def _settings(component):
    record = []
    for prop in component.bl_rna.properties:
        if prop.identifier == 'rna_type':
            continue
        value = getattr(component, prop.identifier)
        if prop.type == 'POINTER':
            value = value.session_uid if value else 0
        elif getattr(prop, 'is_array', False):
            value = tuple(value)
        elif prop.type == 'COLLECTION':
            raise ValueError(_SHARED)
        record.append((prop.identifier, value))
    return component.as_pointer(), tuple(record)


def _scope(ctx, command):
    world = _world(ctx, command)
    attr = 'rigid_body_constraint' if command == LAYER_CONSTRAINTS else 'rigid_body'
    selected = tuple(ctx.selected_objects) if command == BODIES else ()
    selectable = context_view.selectable(ctx)
    candidates = selected if command == BODIES else ctx.view_layer.objects
    objects = [obj for obj in candidates if getattr(obj, attr) and obj in selectable and
               obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data)]
    if not objects:
        raise ValueError(_NONE)
    objects.sort(key=lambda obj: (obj.name.casefold(), obj.name, obj.session_uid))
    cache = world.point_cache
    token = menubar_runtime.source_token(ctx)
    if not token:
        raise ValueError(_STALE)
    stamp = (command, token, ctx.scene.session_uid, ctx.workspace.session_uid,
             ctx.view_layer.as_pointer(), ctx.space_data.as_pointer(), ctx.scene.frame_current_final,
             ctx.active_object.session_uid if ctx.active_object else 0,
             tuple(o.session_uid for o in selected), world.as_pointer(), world.enabled,
             cache.as_pointer(), cache.frame_start, cache.frame_end, cache.frame_step,
             tuple((g.session_uid, g.name, tuple(o.session_uid for o in g.objects)) if g else ()
                   for g in (world.collection, world.constraints)),
             tuple((o.session_uid, o.name, _settings(getattr(o, attr))) for o in objects))
    return stamp, objects, world


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


def _protect(ctx, objects, world, constraints):
    scene = ctx.scene
    groups = {g for g in (world.collection, world.constraints) if g}
    regular = set(scene.collection.children_recursive) | {scene.collection}
    if groups & regular:
        raise ValueError(_WORLD)
    members = set(objects)
    users = bpy.data.user_map(subset=members | groups)
    if any(users[g] != {scene} for g in groups):
        raise ValueError(_WORLD)
    bodies = set(world.collection.objects) if world.collection else set()
    joints = set(world.constraints.objects) if world.constraints else set()
    if (bodies & joints or not members.issubset(joints if constraints else bodies) or
            any(not o.rigid_body for o in bodies) or any(not o.rigid_body_constraint for o in joints)):
        raise ValueError(_WORLD)
    involved = bodies | joints
    if (not involved.issubset(scene.objects) or layer_cleanup._shared(ctx, involved) or
            any(not set_management.writable(o) or o.mode != 'OBJECT' for o in involved)):
        raise ValueError(_SHARED)
    if not constraints:
        for other in bpy.data.objects:
            joint = other.rigid_body_constraint
            if joint and (joint.object1 in members or joint.object2 in members):
                raise ValueError(_DEPENDENCY)
    for obj in objects:
        anim = obj.animation_data
        if (obj.asset_data or obj.is_evaluated or obj.is_instancer or obj.instance_collection or
                obj.users - int(obj.use_fake_user) < 2 or obj.parent or obj.constraints or
                (anim and (anim.action or anim.nla_tracks or anim.drivers or anim.use_tweak_mode))):
            raise ValueError(_SHARED)
        if constraints:
            con = obj.rigid_body_constraint
            if obj.rigid_body or any(o and o not in bodies for o in (con.object1, con.object2)):
                raise ValueError(_DEPENDENCY)
        elif obj.rigid_body_constraint or obj.rigid_body.collision_shape == 'COMPOUND':
            raise ValueError(_DEPENDENCY)
        for owner in users[obj]:
            if (layer_cleanup._reads_driver(owner, obj) or
                    layer_cleanup._reads_driver(getattr(owner, 'node_tree', None), obj)):
                raise ValueError(_SHARED)
            if owner == scene or owner in groups:
                continue
            if owner not in regular or owner.objects.get(obj.name) != obj:
                raise ValueError(_SHARED)


def _invoke_native(context, batch, constraints, execute):
    op = bpy.ops.rigidbody.constraint_remove if constraints else bpy.ops.rigidbody.objects_remove
    first = batch[0]
    with context.temp_override(object=first, active_object=first, selected_objects=batch,
                               selected_editable_objects=batch):
        if (context.object != first or context.active_object != first or
                tuple(context.selected_objects) != tuple(batch) or not op.poll()):
            raise ValueError(_NATIVE)
        if execute and 'FINISHED' not in op('EXEC_DEFAULT', False):
            raise ValueError(_NATIVE)


def _plan(context, command):
    stamp, objects, world = _scope(context, command)
    constraints = command == LAYER_CONSTRAINTS
    _protect(context, objects, world, constraints)
    batches = [[o] for o in objects] if constraints else [objects]
    for batch in batches:
        _invoke_native(context, batch, constraints, False)
    return stamp, objects, batches


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_rigid_cleanup('INVOKE_DEFAULT', True, command=command)


def _remove(operator, ctx, objects, batches, constraints):
    attr = 'rigid_body_constraint' if constraints else 'rigid_body'
    world = ctx.scene.rigidbody_world
    collection = world.constraints if constraints else world.collection
    try:
        for batch in batches:
            _invoke_native(ctx, batch, constraints, True)
            if any(getattr(obj, attr) or collection.objects.get(obj.name) for obj in batch):
                raise ValueError(_NATIVE)
        return {'FINISHED'}
    except _ERRORS:
        # The native removal frees component data. Never dereference a captured component here.
        try:
            if all(getattr(o, attr) and collection.objects.get(o.name) == o for o in objects):
                operator.report({'WARNING'}, iface(_NATIVE))
                return {'CANCELLED'}
        except _ERRORS:
            pass
        operator.report({'WARNING'}, _text(ctx, 'Removal incomplete. Undo this operation.',
                                         '未能完整移除，请撤销本次操作。'))
        return {'FINISHED'}


class OBJECT_OT_axismeld_rigid_cleanup(bpy.types.Operator):
    bl_idname = 'object.axismeld_rigid_cleanup'
    bl_label = 'Review Rigid Body Components'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})
    confirm: BoolProperty(default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, objects, _ = _plan(context, self.command)
            self._names = tuple(o.name for o in objects)
            self._scene = context.scene.name
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        self.confirm = False
        self.page = 1
        title = (_text(context, 'Remove Rigid Body Constraints', '移除刚体约束')
                 if self.command == LAYER_CONSTRAINTS else
                 _text(context, 'Remove Rigid Body Components', '移除刚体组件'))
        return context.window_manager.invoke_props_dialog(
            self, width=520, title=title, confirm_text=_text(context, 'Remove', '移除'), translate=False)

    def draw(self, context):
        layout = self.layout
        scope = (_text(context, 'Visible selectable objects in this layer, including unselected',
                       '本视图层可见可选物体，含未选中项') if self.command != BODIES else
                 _text(context, 'Visible selectable objects in the selection', '选区内可见可选物体'))
        layout.label(text=f'{scope} · {len(self._names)}', icon='ERROR', translate=False)
        pages = (len(self._names) + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页') + f' (1–{pages})', translate=False)
        start = (min(self.page, pages) - 1) * _PAGE
        col = layout.box().column(align=True)
        for name in self._names[start:start + _PAGE]:
            col.label(text=name, icon='OBJECT_DATA', translate=False)
        layout.label(text=self._scene, icon='SCENE_DATA', translate=False)
        layout.label(text=_text(context, 'Remove settings and physics collection membership.',
                                '移除组件设置及其物理专用集合成员关系。'), translate=False)
        layout.label(text=_text(context, 'Keep objects and scene links. All view layers are affected.',
                                '保留物体与原场景链接，影响本场景所有视图层。'), translate=False)
        layout.label(text=_text(context, 'The entire rigid body world must resimulate. Motion may change.',
                                '整个刚体世界需重新模拟，其他物体的运动可能改变。'), translate=False)
        layout.prop(self, 'confirm', text=_text(context, 'Remove components on all listed objects',
                                               '移除清单内全部物体的对应组件'), translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or not self.confirm or self.command != stamp[0]:
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, stamp[1], True)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                try:
                    actual, objects, batches = _plan(ctx, self.command)
                except _ERRORS as exc:
                    self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
                    return {'CANCELLED'}
                if stamp == actual and ctx.scene.name == self._scene:
                    return _remove(self, ctx, objects, batches, self.command == LAYER_CONSTRAINTS)
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_rigid_cleanup,)
