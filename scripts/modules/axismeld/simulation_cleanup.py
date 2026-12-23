# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Remove reviewed independent simulation components on selected meshes only."""

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import context_view, layer_cleanup as layer, menubar_runtime, simulation_view as simulation
from .cleanup_selection import _text
from .translations import iface


CLOTH = 'edit.clear_selected_cloth'
COLLISION = 'edit.clear_selected_collision'
EMITTERS = 'edit.clear_selected_emitters'
SPH = 'edit.clear_selected_sph'
_PARTICLE_COMMANDS = {EMITTERS, SPH}
FLUID = 'edit.clear_selected_fluid_inputs'
_TYPES = {CLOTH: 'CLOTH', COLLISION: 'COLLISION', EMITTERS: 'PARTICLE_SYSTEM',
          SPH: 'PARTICLE_SYSTEM', FLUID: 'FLUID'}
COMMANDS = frozenset(_TYPES)
_TITLES = {
    CLOTH: ('Remove Selected Cloth Modifiers', '移除所选布料修改器'),
    COLLISION: ('Remove Selected Collision Modifiers', '移除所选碰撞修改器'),
    SPH: ('Remove Selected SPH Emitter Systems', '移除所选 SPH 发射系统'),
    EMITTERS: ('Remove Selected Emitter Systems', '移除所选发射粒子系统'),
    FLUID: ('Remove Selected Fluid Flows and Effectors', '移除所选流体源与效应器'),
}
_PICK = 'Select up to 32 visible local meshes, each with only the requested modifier'
_SHARED = 'Shared, linked, animated, instanced or externally referenced data is protected'
_DEP = 'Other simulations, fluid domains or external dependencies prevent safe removal'
_CACHE = 'Use one unbaked memory cache at or before the simulation start frame'
_SPH = 'Use a single local SPH fluid emitter without targets or instances'
_EMITTER = 'Use a single unedited independent emitter without instances or targets'
_FLOW = 'Only mesh flows and effectors without a fluid domain are supported'
_STALE = 'Selection, modifier or simulation state changed. Reopen the command.'
_PAGE = 5


def _scope(context, command):
    reason = layer._reason(context, layer.PATHS)
    if reason:
        raise ValueError(reason)
    if (context.screen.is_scrubbing or context.tool_settings.use_keyframe_insert_auto or
            bpy.app.is_job_running('RENDER') or bpy.app.is_job_running('OBJECT_BAKE')):
        raise ValueError('Stop rendering, baking, scrubbing and Auto Keying first')
    selected = tuple(context.selected_objects)
    if (command not in COMMANDS or not 1 <= len(selected) <= 32 or
            context.active_object not in selected or set(context.selected_editable_objects) != set(selected)):
        raise ValueError(_PICK)
    for obj in selected:
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.hide_select or obj.is_evaluated or
                len(obj.modifiers) != 1 or obj.modifiers[0].type != _TYPES[command] or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                context_view.camera_hidden(context, obj)):
            raise ValueError(_PICK)
        mod = obj.modifiers[0]
        if command == FLUID and mod.fluid_type not in {'FLOW', 'EFFECTOR'}:
            raise ValueError(_FLOW)
        if command == SPH and not simulation.sph_emitter(mod):
            raise ValueError(_SPH)
        if command == EMITTERS and (not mod.particle_system or not mod.particle_system.settings or
                                    mod.particle_system.settings.type != 'EMITTER'):
            raise ValueError(_EMITTER)
    return sorted(selected, key=lambda obj: (obj.name.casefold(), obj.session_uid))


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except simulation._ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _PICK


def _local(item):
    return (item.is_editable and not item.library and not item.override_library and
            not item.asset_data and not item.use_fake_user and not item.animation_data)


def _settings(block):
    """Freeze editable scalar settings without reading particle arrays or disk cache info."""
    result = []
    for prop in block.bl_rna.properties:
        if prop.is_readonly or prop.type not in {'BOOLEAN', 'INT', 'FLOAT', 'ENUM', 'STRING'}:
            continue
        value = getattr(block, prop.identifier)
        if getattr(prop, 'is_array', False):
            value = tuple(value)
        elif isinstance(value, set):
            value = tuple(sorted(value))
        result.append((prop.identifier, value))
    return block.as_pointer(), tuple(result)


def _component(obj, mod, frame, command):
    if mod.type == 'COLLISION':
        if not obj.collision or not obj.collision.use:
            raise ValueError(_PICK)
        return '', _settings(obj.collision)

    if mod.type == 'FLUID':
        if mod.fluid_type == 'FLOW':
            part = mod.flow_settings
            if (not part or part.flow_source != 'MESH' or part.particle_system or
                    part.use_texture or part.noise_texture):
                raise ValueError(_FLOW)
        else:
            part = mod.effector_settings
            if not part:
                raise ValueError(_FLOW)
        return mod.fluid_type, _settings(part)

    state, reason = simulation._system(mod, frame)
    if reason:
        raise ValueError(_CACHE if reason != simulation._PARTICLE else _EMITTER)
    if mod.type == 'CLOTH':
        cache = mod.point_cache
        settings = mod.settings
        if (not mod.collision_settings or mod.collision_settings.collection or
                settings.effector_weights.collection or settings.rest_shape_key):
            raise ValueError(_DEP)
        extra = _settings(settings), _settings(mod.collision_settings)
        label = ''
    else:
        system = mod.particle_system
        settings = system.settings
        cache = system.point_cache
        if (len(obj.particle_systems) != 1 or obj.particle_systems[0] != system or
                not _local(settings) or settings.users != 1 or system.targets or
                settings.type != 'EMITTER' or
                (not simulation.sph_emitter(mod) if command == SPH else settings.physics_type not in {'NEWTON', 'NO'}) or
                settings.instance_object or settings.instance_collection or
                settings.render_type in {'OBJECT', 'COLLECTION'} or settings.effector_weights.collection or
                any(field and field.type != 'NONE' for field in (settings.force_field_1, settings.force_field_2))):
            raise ValueError(_SPH if command == SPH else _EMITTER)
        extra = layer._id(settings), _settings(settings), _settings(system)
        if command == SPH:
            extra += (_settings(settings.fluid),)
        label = system.name + ' · ' + settings.name
    if len(cache.point_caches) != 1 or cache.filepath not in {'', '//'}:
        raise ValueError(_CACHE)
    return label, (state, extra, cache.frame_step, cache.name)


def _scope_stamp(context, command):
    objects = _scope(context, command)
    token = menubar_runtime.source_token(context)
    if not token:
        raise ValueError(_STALE)
    rows = []
    for obj in objects:
        mod = obj.modifiers[0]
        if (not _local(obj) or not _local(obj.data) or obj.data.users != 1 or obj.data.shape_keys or
                obj.parent or obj.constraints or obj.instance_collection or obj.is_instancer or
                obj.rigid_body or obj.rigid_body_constraint or obj.data.is_editmode or
                (obj.particle_systems and command not in _PARTICLE_COMMANDS) or
                (obj.field and obj.field.type != 'NONE')):
            raise ValueError(_SHARED)
        label, settings = _component(obj, mod, context.scene.frame_current_final, command)
        rows.append((obj.name, mod.name, label, layer._id(obj), layer._id(obj.data),
                     mod.as_pointer(), mod.persistent_uid, mod.show_viewport, mod.show_render, settings))
    return (command, token, layer._id(context.scene), context.scene.frame_current_final,
            context.view_layer.as_pointer(), context.space_data.as_pointer(), context.workspace.session_uid,
            context.active_object.session_uid, tuple(rows)), objects


def target(context, command):
    try:
        return _scope_stamp(context, command)[0]
    except simulation._ERRORS:
        return None


def _plan(context, command):
    stamp, objects = _scope_stamp(context, command)
    selected, scene = set(objects), context.scene
    if (not selected.issubset(context_view.selectable(context)) or
            selected != {o for o in context.view_layer.objects if o.select_get(view_layer=context.view_layer)}):
        raise ValueError(_PICK)
    if layer._shared(context, selected):
        raise ValueError(_SHARED)
    if scene.rigidbody_world or scene.background_set or any(s.background_set == scene for s in bpy.data.scenes):
        raise ValueError(_DEP)
    for obj in scene.objects:
        if obj in selected:
            continue
        if (obj.instance_collection or obj.particle_systems or
                any(m.type in {'SOFT_BODY', 'DYNAMIC_PAINT', 'FLUID', 'CLOTH', 'PARTICLE_SYSTEM',
                               'OCEAN', 'MESH_CACHE', 'MESH_SEQUENCE_CACHE', 'NODES'}
                    for m in obj.modifiers)):
            raise ValueError(_DEP)
    regular = {scene.collection, *scene.collection.children_recursive}
    subset = selected | {o.data for o in objects}
    if command in _PARTICLE_COMMANDS:
        subset.update(o.particle_systems[0].settings for o in objects)
    users = bpy.data.user_map(subset=subset)
    for obj in objects:
        if users[obj.data] - {obj}:
            raise ValueError(_SHARED)
        if command in _PARTICLE_COMMANDS and users[obj.particle_systems[0].settings] - {obj}:
            raise ValueError(_SHARED)
        for owner in users[obj]:
            if (layer._reads_driver(owner, obj) or
                    layer._reads_driver(getattr(owner, 'node_tree', None), obj)):
                raise ValueError(_SHARED)
            if owner == scene:
                continue
            if owner not in regular or owner.objects.get(obj.name) != obj:
                raise ValueError(_SHARED)
    return stamp, objects


def _remove(operator, ctx, objects):
    try:
        for obj in objects:
            obj.modifiers.remove(obj.modifiers[0])
            if obj.modifiers or obj.particle_systems or (operator.command == COLLISION and
                                                        obj.collision and obj.collision.use):
                raise RuntimeError
    except Exception:
        # Native component pointers are invalid after removal. Never reconstruct settings by hand.
        try:
            if all(len(o.modifiers) == 1 and o.modifiers[0].type == _TYPES[operator.command]
                   for o in objects):
                operator.report({'WARNING'}, iface(_STALE))
                return {'CANCELLED'}
        except Exception:
            pass
        operator.report({'WARNING'}, _text(ctx, 'Incomplete removal. Undo this operation.',
                                           '未能完整移除，请撤销本次操作。'))
    return {'FINISHED'}


class OBJECT_OT_axismeld_simulation_cleanup(bpy.types.Operator):
    bl_idname = 'object.axismeld_simulation_cleanup'
    bl_label = 'Review Selected Simulation Components'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(min=1, max=7, default=1, options={'SKIP_SAVE'})
    confirm: BoolProperty(default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp = _plan(context, self.command)[0]
        except simulation._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        self.confirm = False
        self.page = 1
        return context.window_manager.invoke_props_dialog(
            self, width=580, title=_text(context, *_TITLES[self.command]),
            confirm_text=_text(context, 'Remove', '移除'), translate=False)

    def draw(self, context):
        layout = self.layout
        rows = self._stamp[-1]
        layout.label(text=self._stamp[2][2] + ' · ' + _text(
            context, f'{len(rows)} selected meshes', f'所选 {len(rows)} 个网格'), icon='ERROR', translate=False)
        pages = (len(rows) + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页') + f' (1–{pages})', translate=False)
        start = (min(self.page, pages) - 1) * _PAGE
        for name, modifier, detail, *_ in rows[start:start + _PAGE]:
            col = layout.box().column(align=True)
            col.label(text=name, icon='OBJECT_DATA', translate=False)
            col.label(text=modifier, icon='MODIFIER', translate=False)
            if detail:
                col.label(text=detail, translate=False)
        layout.label(text=_text(context, 'Keep objects and meshes. Affects all view layers and rendering.',
                                '保留物体和网格。影响本场景所有视图层和渲染。'), translate=False)
        if self.command in {CLOTH, EMITTERS, SPH}:
            layout.label(text=_text(context, 'Temporary simulation results may need recalculation after Undo.',
                                    '撤销后，临时模拟结果可能需要重新计算。'), translate=False)
        if self.command in _PARTICLE_COMMANDS:
            layout.label(text=_text(context, 'Unused particle settings may disappear on file reload.',
                                    '失去用户的粒子设置可能在重开文件后消失。'), translate=False)
        layout.prop(self, 'confirm', text=_text(context, 'Remove the listed components on all pages',
                                               '确认移除所有页中列出的组件'), translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not self.confirm or not stamp or self.command != stamp[0]:
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, stamp[1], True)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                try:
                    actual, objects = _plan(ctx, self.command)
                except simulation._ERRORS as exc:
                    self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
                    return {'CANCELLED'}
                if actual == stamp:
                    return _remove(self, ctx, objects)
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_simulation_cleanup('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_simulation_cleanup,)
