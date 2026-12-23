# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Review the scene world switch or selected native rigid body constraints."""

import bpy
from bpy.props import BoolProperty, BoolVectorProperty, IntProperty, StringProperty

from . import context_view, layer_cleanup as layer, menubar_runtime
from . import rigid_cleanup as rigid, set_management, simulation_view as simulation
from .cleanup_selection import _text
from .translations import iface

WORLD = 'modify.rigid_bodies'
JOINTS = 'modify.dynamic_constraints'
COMMANDS = frozenset((WORLD, JOINTS))
_TITLES = {WORLD: ('Scene Rigid Body World', '场景刚体世界'),
           JOINTS: ('Selected Rigid Body Constraints', '所选刚体约束')}
_PICK = 'Select up to 32 visible rigid body constraints from the current world'
_WORLD = 'Use an existing local rigid body world with rigid bodies'
_ANIM = 'Animated, driven or protected rigid body switches cannot be changed'
_START = 'Return to the rigid body cache start frame or earlier'
_DEPENDENCY = 'Other simulations, shared physics collections or invalid endpoints are protected'
_BUSY = 'Stop rendering, baking, scrubbing and Auto Keying first'
_LIMIT = 32
_PAGE = 5


def _scope(ctx, command):
    reason = layer._reason(ctx, layer.PATHS)
    if reason:
        raise ValueError(reason)
    if (ctx.screen.is_scrubbing or ctx.tool_settings.use_keyframe_insert_auto or
            bpy.app.is_job_running('RENDER') or bpy.app.is_job_running('OBJECT_BAKE')):
        raise ValueError(_BUSY)
    scene = ctx.scene
    world = scene.rigidbody_world
    if (command not in COMMANDS or not bpy.app.build_options.bullet or not world or
            not world.collection or not world.collection.objects):
        raise ValueError(_WORLD)
    cache = world.point_cache
    if (not cache or len(cache.point_caches) != 1 or cache.is_baked or cache.is_baking or
            cache.use_external or cache.use_disk_cache):
        raise ValueError(rigid._CACHE)
    if scene.frame_current_final > cache.frame_start:
        raise ValueError(_START)
    if command == WORLD:
        if world.is_property_readonly('enabled'):
            raise ValueError(_ANIM)
        return world, ()
    selected = tuple(ctx.selected_objects)
    if (not world.constraints or not 1 <= len(selected) <= _LIMIT or ctx.active_object not in selected or
            getattr(ctx.space_data, 'axismeld_hidden_roles', 0) & 8 or
            any(not o.rigid_body_constraint or o.mode != 'OBJECT' or
                o.rigid_body_constraint.is_property_readonly('enabled') or
                world.constraints.objects.get(o.name) != o for o in selected)):
        raise ValueError(_PICK)
    return world, tuple(sorted(selected, key=lambda o: (o.name.casefold(), o.session_uid)))


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except rigid._ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _WORLD


def _animated(owner):
    ad = owner.animation_data
    return ad and (ad.action or ad.drivers or ad.nla_tracks or ad.use_tweak_mode or ad.action_tweak_storage)


def _guard(ctx, world, selected):
    scene = ctx.scene
    if scene.background_set or _animated(scene):
        raise ValueError(_ANIM)
    if world.collection == world.constraints:
        raise ValueError(_DEPENDENCY)
    groups = {g for g in (world.collection, world.constraints) if g}
    owners = bpy.data.user_map(subset=groups | {scene})
    for group in groups:
        if (not set_management.writable(group) or group.asset_data or group.children or
                group.users - int(group.use_fake_user) != 1 or owners[group] != {scene}):
            raise ValueError(rigid._WORLD)
    if any(layer._reads_driver(owner, scene) or layer._reads_driver(getattr(owner, 'node_tree', None), scene)
           for owner in owners[scene]):
        raise ValueError(_ANIM)

    bodies = set(world.collection.objects)
    joints = set(world.constraints.objects) if world.constraints else set()
    members = bodies | joints
    if (bodies & joints or not members.issubset(scene.objects) or layer._shared(ctx, members) or
            any(not o.rigid_body or o.rigid_body_constraint for o in bodies)):
        raise ValueError(_DEPENDENCY)
    for obj in members:
        if (obj.mode != 'OBJECT' or not set_management.writable(obj) or obj.is_evaluated or
                obj.is_instancer or obj.asset_data or _animated(obj)):
            raise ValueError(rigid._SHARED)
    for obj in joints:
        con = obj.rigid_body_constraint
        if (not con or obj.rigid_body or con.object1 not in bodies or con.object2 not in bodies or
                con.object1 == con.object2):
            raise ValueError(_DEPENDENCY)
    if selected:
        visible = context_view.selectable(ctx)
        if (not set(selected).issubset(visible) or
                set(selected) != {o for o in ctx.view_layer.objects if o.select_get(view_layer=ctx.view_layer)}):
            raise ValueError(_PICK)
        rigid._protect(ctx, selected, world, True)
    # The rigid cache is shared. Do not invalidate another simulator via a collider.
    for obj in scene.objects:
        if (obj.instance_collection or any(m.type in {'DYNAMIC_PAINT', 'SOFT_BODY', 'CLOTH', 'FLUID',
                                                       'PARTICLE_SYSTEM'} or (m.type == 'NODES' and m.bakes)
                                           for m in obj.modifiers)):
            raise ValueError(_DEPENDENCY)
    return bodies, joints


def _plan(ctx, command):
    world, selected = _scope(ctx, command)
    bodies, joints = _guard(ctx, world, selected)
    scene = ctx.scene
    cache = world.point_cache
    rows = tuple((o.name, o.rigid_body_constraint.object1.name, o.rigid_body_constraint.object2.name,
                  o.rigid_body_constraint.enabled) for o in selected)
    if command == WORLD:
        rows = ((scene.name, '', '', world.enabled),)
    stamp = (command, ctx.workspace.session_uid, ctx.view_layer.as_pointer(), ctx.space_data.as_pointer(),
             layer._id(scene), scene.frame_current_final, world.as_pointer(), world.enabled,
             layer._id(world.collection), layer._id(world.constraints), cache.as_pointer(),
             cache.frame_start, cache.frame_end, cache.frame_step, cache.is_outdated, cache.is_frame_skip,
             tuple((layer._id(o), o.rigid_body.as_pointer(), o.rigid_body.type, o.rigid_body.enabled)
                   for o in world.collection.objects),
             tuple((layer._id(o), rigid._settings(o.rigid_body_constraint))
                   for o in world.constraints.objects) if world.constraints else (),
             layer._id(ctx.active_object) if selected else (), tuple(layer._id(o) for o in selected))
    targets = tuple(o.rigid_body_constraint for o in selected) if selected else (world,)
    return stamp, rows, targets, (len(bodies), len(joints), world.enabled, cache.frame_start)


def _commit(op, ctx, changes):
    touched = []
    try:
        for setting, before, after in changes:
            if setting.enabled != before or setting.is_property_readonly('enabled'):
                raise ValueError
            touched.append((setting, before))
            setting.enabled = after
        if any(setting.enabled != after for setting, _, after in changes):
            raise ValueError
    except Exception:
        failed = False
        for setting, before in reversed(touched):
            try:
                setting.enabled = before
                failed |= setting.enabled != before
            except Exception:
                failed = True
        if failed:
            op.report({'ERROR'}, _text(ctx, 'Incomplete rollback. Undo this operation.',
                                      '开关未能完整恢复，请撤销本次操作。'))
            return {'FINISHED'}
        return op.reject(ctx)
    return {'FINISHED'}


class OBJECT_OT_axismeld_rigid_view(bpy.types.Operator):
    bl_idname = 'object.axismeld_rigid_view'
    bl_label = 'Rigid Body Evaluation'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    flags: BoolVectorProperty(size=_LIMIT, options={'SKIP_SAVE'}, update=simulation._reset)
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    def reject(self, context):
        self.report({'WARNING'}, _text(context, 'Rigid body world, selection or cache changed. Reopen the command.',
                                       '刚体世界、选择或缓存变化，请重新打开。'))
        return {'CANCELLED'}

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin:
            return self.reject(context)
        try:
            self._stamp, self._rows, _, self._info = _plan(context, self.command)
        except rigid._ERRORS as exc:
            if isinstance(exc, ValueError) and str(exc):
                self.report({'WARNING'}, iface(str(exc)))
                return {'CANCELLED'}
            return self.reject(context)
        self.flags = tuple(row[3] for row in self._rows) + (False,) * (_LIMIT - len(self._rows))
        self._pages = (len(self._rows) + _PAGE - 1) // _PAGE
        self._scene = context.scene.name
        self.page, self.confirmed = 1, False
        return context.window_manager.invoke_props_dialog(
            self, width=550, title=_text(context, *_TITLES[self.command]),
            confirm_text=_text(context, 'Apply', '应用'), translate=False)

    def check(self, context):
        self.page = min(self.page, self._pages)
        return True

    def draw(self, context):
        layout = self.layout
        n, m, enabled, start = self._info
        layout.label(text=self._scene + ' · ' +
                     _text(context, f'{n} bodies · {m} constraints · Start {start}',
                           f'{n} 个刚体 · {m} 个约束 · 起始帧 {start}'), translate=False)
        if self.command == WORLD:
            layout.label(text=_text(context, 'Whole scene, including hidden and unselected bodies.',
                                    '整个场景，包括隐藏和未选中的刚体。'), translate=False)
        else:
            layout.label(text=_text(context, 'Only checked constraints will be enabled. Others listed will be disabled.',
                                    '清单中勾选的约束将启用，未勾选的将停用。'), translate=False)
            if not enabled:
                layout.label(text=_text(context, 'World disabled. Constraint switches take effect when enabled.',
                                        '刚体世界当前停用，启用世界后约束才会生效。'), translate=False, icon='INFO')
        layout.label(text=_text(context, 'Saved with the file. Motion and rendering can change in every view layer.',
                                '随工程保存，可能影响所有视图层的运动和渲染。'), translate=False, icon='ERROR')
        layout.label(text=_text(context, 'Undo restores switches. In-memory simulation may need recalculation.',
                                '可撤销开关更改，内存模拟可能需要重算。'), translate=False)
        if self._pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页码') + f' / {self._pages}', translate=False)
        first = (min(self.page, self._pages) - 1) * _PAGE
        for i in range(first, min(first + _PAGE, len(self._rows))):
            name, a, b, old = self._rows[i]
            row = layout.row(align=True)
            row.prop(self, 'flags', index=i, text=name if a else _text(context, 'Enable World', '启用刚体世界'),
                     translate=False)
            row.label(text=_text(context, 'Was on', '原开启') if old else _text(context, 'Was off', '原关闭'),
                      translate=False)
            if a:
                layout.label(text=f'{a} ↔ {b}', translate=False)
        count = sum(self.flags[i] != row[3] for i, row in enumerate(self._rows))
        if count:
            layout.prop(self, 'confirmed', text=_text(context, f'Confirm {count} changes',
                                                      f'确认更改 {count} 项'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not source or not self.confirmed or not hasattr(self, '_stamp'):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, rows, targets, info = _plan(ctx, self.command)
                if stamp != self._stamp or rows != self._rows or info != self._info:
                    return self.reject(ctx)
                changes = [(targets[i], row[3], self.flags[i]) for i, row in enumerate(rows)
                           if self.flags[i] != row[3]]
                return _commit(self, ctx, changes) if changes else {'CANCELLED'}
        except rigid._ERRORS:
            return self.reject(context)


COMMAND_POLLS = {key: (lambda context, command=key: available(context, command)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_rigid_view,)
