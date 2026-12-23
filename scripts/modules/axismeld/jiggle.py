# SPDX-License-Identifier: GPL-2.0-or-later
"""Create a native soft-body goal or enter Weight Paint for an existing goal group."""

from math import isfinite
from types import SimpleNamespace

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty

from . import deformer_paint, menubar_runtime, paint_reduce_weights as paint
from .cleanup_selection import _text
from .transfer_attributes import _topology
from .translations import iface


CREATE = 'deform.jiggle'
PAINT = 'deform.paint_jiggle'
_CALLS = {key + ('.options' if options else ''): (action, options)
          for key, action in ((CREATE, 'CREATE'), (PAINT, 'PAINT')) for options in (False, True)}
_DEFORM = {'SMOOTH', 'SIMPLE_DEFORM', 'CAST', 'WAVE', 'DISPLACE'}
_TRANSFORMS = {'location', 'scale', 'rotation_euler', 'rotation_quaternion', 'rotation_axis_angle',
               'delta_location', 'delta_scale', 'delta_rotation_euler', 'delta_rotation_quaternion'}
_MESH = 'Select one visible local mesh without shared data, physics or complex animation'
_GROUP = 'Use an enabled Soft Body with a dedicated, unlocked Goal vertex group'
_CACHE = 'Use a single unbaked memory cache for Soft Body'
_STALE = 'The mesh, frame, modifier or weight settings changed'


def _owner(context):
    obj = context.active_object
    view = context.space_data
    prefs = context.preferences.edit
    if (context.mode != 'OBJECT' or not obj or obj.mode != 'OBJECT' or obj.type != 'MESH' or
            not view or view.type != 'VIEW_3D' or view.local_view or obj.hide_select or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            not prefs.use_global_undo or not prefs.undo_steps or
            tuple(context.selected_objects) != (obj,) or tuple(context.selected_editable_objects) != (obj,) or
            obj != context.view_layer.objects.active or obj.display_type not in {'SOLID', 'TEXTURED'} or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            obj.parent or obj.constraints or obj.instance_type != 'NONE' or
            obj.rigid_body or obj.rigid_body_constraint or obj.particle_systems):
        raise ValueError(_MESH)
    mesh = obj.data
    if (not all(deformer_paint._local(item) for item in (context.scene, obj, mesh)) or
            mesh.users != 1 or mesh.is_editmode or mesh.animation_data or mesh.shape_keys or
            not mesh.polygons or (obj.vertex_groups and not obj.vertex_groups.active)):
        raise ValueError(_MESH)
    data = obj.animation_data
    if data and (data.drivers or data.nla_tracks or data.use_tweak_mode):
        raise ValueError(_MESH)
    return obj


def _motion(obj):
    data = obj.animation_data
    action = data and data.action
    if not action:
        return None
    if (not data.action_slot or len(action.layers) != 1 or len(action.layers[0].strips) != 1):
        raise ValueError(_MESH)
    strip = action.layers[0].strips[0]
    if strip.type != 'KEYFRAME':
        raise ValueError(_MESH)
    bag = next((bag for bag in strip.channelbags if bag.slot_handle == data.action_slot_handle), None)
    if not bag or any(fc.data_path not in _TRANSFORMS for fc in bag.fcurves):
        raise ValueError(_MESH)
    return action.session_uid, data.action_slot_handle


def _goal(context, obj, options):
    if not obj.soft_body or not obj.modifiers:
        raise ValueError(_GROUP)
    mod = obj.modifiers[-1]
    if mod.type != 'SOFT_BODY' or not mod.show_viewport:
        raise ValueError(_GROUP)
    settings = mod.settings
    name = settings.vertex_group_goal
    if (not settings.use_goal or not name or not settings.goal_default or not settings.goal_spring or
            settings.goal_min >= settings.goal_max or
            name in {settings.vertex_group_mass, settings.vertex_group_spring} or
            any(other.type not in _DEFORM or other.vertex_group == name
                for other in obj.modifiers if other != mod)):
        raise ValueError(_GROUP)
    cache = mod.point_cache
    if (not cache or cache.is_baked or cache.is_baking or cache.use_disk_cache or
            cache.use_external or len(cache.point_caches) != 1):
        raise ValueError(_CACHE)
    group = deformer_paint._checked_group(context, obj, SimpleNamespace(vertex_group=name), options)
    state = (cache.as_pointer(), cache.frame_start, cache.frame_end, settings.goal_default,
             settings.goal_min, settings.goal_max, settings.goal_spring, settings.goal_friction)
    return group, state


def _inputs(context, action, options):
    obj = _owner(context)
    if action == 'PAINT':
        group, state = _goal(context, obj, options)
        return obj, group, state
    if (action != 'CREATE' or obj.soft_body or any(m.type not in _DEFORM for m in obj.modifiers)):
        raise ValueError(_MESH)
    return obj, None, ()


def available(context, command):
    try:
        _inputs(context, *_CALLS[command])
        return True, ''
    except ValueError as exc:
        return False, str(exc)
    except paint._ERRORS:
        return False, _MESH


def _new_name(obj):
    reserved = {g.name for g in obj.vertex_groups}
    reserved.update(attr.name for attr in obj.data.attributes)
    reserved.update(mod.vertex_group for mod in obj.modifiers)
    base = 'Jiggle Goal'
    name = base
    i = 1
    while name in reserved:
        name = f'{base}.{i:03d}'
        i += 1
    return name


def _snapshot(context, action, options):
    obj, group, state = _inputs(context, action, options)
    if tuple(obj.users_scene) != (context.scene,) or (group and not bpy.ops.paint.weight_paint_toggle.poll()):
        raise ValueError(_MESH)
    topo = _topology(obj.data)
    if topo is None:
        raise ValueError('Show all mesh components before using Soft Body')
    active = obj.vertex_groups.active
    current = obj.modifiers.active
    return (obj.name, group.name if group else _new_name(obj), action, context.scene.session_uid,
            context.scene.frame_current_final, context.workspace.session_uid, obj.session_uid,
            obj.data.session_uid, topo, _motion(obj), state,
            tuple((m.persistent_uid, m.as_pointer(), m.type, m.name, m.show_viewport)
                  for m in obj.modifiers),
            current.as_pointer() if current else 0, len(obj.vertex_groups),
            paint._group_id(group) if group else None, paint._group_id(active) if active else None, options)


def _create(context, operator, name):
    obj = context.active_object
    old_group = obj.vertex_groups.active
    old_mod = obj.modifiers.active
    group = mod = None
    try:
        mod = obj.modifiers.new('Jiggle Goal', 'SOFT_BODY')
        if not mod or obj.modifiers[-1] != mod:
            raise RuntimeError
        group = obj.vertex_groups.new(name=name)
        if group.name != name:
            raise RuntimeError
        n = len(obj.data.vertices)
        for first in range(0, n, 32768):
            group.add(list(range(first, min(first + 32768, n))), operator.weight, 'REPLACE')
        settings = mod.settings
        settings.use_goal = True
        settings.use_edges = False
        settings.goal_default = 1.0
        settings.goal_min = 0.0
        settings.goal_max = 1.0
        settings.goal_spring = operator.stiffness
        settings.goal_friction = operator.damping
        settings.effector_weights.gravity = 0.0
        settings.effector_weights.all = 0.0
        settings.vertex_group_goal = group.name
        if settings.vertex_group_goal != name:
            raise RuntimeError
        if old_group:
            obj.vertex_groups.active_index = old_group.index
        if old_mod:
            obj.modifiers.active = old_mod
        return {'FINISHED'}
    except (MemoryError, *paint._ERRORS):
        try:
            if mod is not None:
                obj.modifiers.remove(mod)
            if group is not None:
                obj.vertex_groups.remove(group)
            if old_group:
                obj.vertex_groups.active_index = old_group.index
            if old_mod:
                obj.modifiers.active = old_mod
        except paint._ERRORS:
            operator.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.',
                                            '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        operator.report({'WARNING'}, _text(context, 'Could not create a Soft Body goal', '未能创建软体目标'))
        return {'CANCELLED'}


class OBJECT_OT_axismeld_jiggle(bpy.types.Operator):
    bl_idname = 'object.axismeld_jiggle'
    bl_label = 'Soft Body Goal'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('CREATE', 'Create', ''), ('PAINT', 'Paint', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    weight: FloatProperty(default=0.7, min=0.0, max=1.0, options={'SKIP_SAVE'})
    stiffness: FloatProperty(default=0.5, min=0.001, max=0.999, options={'SKIP_SAVE'})
    damping: FloatProperty(default=0.5, min=0.0, max=50.0, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._target = _snapshot(context, self.action, self.show_options)
        except paint._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _MESH))
            return {'CANCELLED'}
        if self.action == 'CREATE':
            if not self.show_options:
                self.weight, self.stiffness, self.damping = 0.7, 0.5, 0.5
            title = _text(context, 'Create Soft Body Goal', '创建软体目标弹性')
            accept = _text(context, 'Create', '创建')
        else:
            title = _text(context, 'Paint Soft Body Goal Weights', '绘制软体目标权重')
            accept = _text(context, 'Enter Weight Paint', '进入权重绘制')
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=title, confirm_text=accept, translate=False)

    def draw(self, context):
        layout = self.layout
        obj, name = self._target[:2]
        layout.label(text=obj, icon='MESH_DATA', translate=False)
        layout.label(text=name, icon='GROUP_VERTEX', translate=False)
        if self.action == 'CREATE':
            layout.label(text=_text(context, 'Add a Soft Body and a new group for all vertices.',
                                    '新增软体修改器和覆盖全部顶点的新组。'), translate=False)
            if self.show_options:
                layout.prop(self, 'weight', text=_text(context, 'Initial Goal Weight', '初始目标权重'), translate=False)
                layout.prop(self, 'stiffness', text=_text(context, 'Stiffness', '刚度'), translate=False)
                layout.prop(self, 'damping', text=_text(context, 'Damping', '阻尼'), translate=False)
            else:
                layout.label(text=_text(context, 'Weight 0.7 · Stiffness 0.5 · Damping 0.5',
                                        '权重 0.7 · 刚度 0.5 · 阻尼 0.5'), translate=False)
            layout.label(text=_text(context, 'No edge springs, gravity or force fields on this modifier.',
                                    '新修改器关闭边弹簧、重力和力场影响。'), translate=False)
        else:
            if self.show_options:
                layout.label(text=_text(context, 'Open Tool Settings', '同时打开工具设置'), translate=False)
            layout.label(text=_text(context, 'Painting affects all uses of this group.',
                                    '绘制会影响此组的所有用途。'), translate=False)
        layout.label(text=_text(context, 'Higher Soft Body goal weights follow the target more closely.',
                                '软体目标权重越高，跟随越紧。'), icon='INFO', translate=False)
        layout.label(text=_text(context, 'After weight or motion edits, replay from the simulation start.',
                                '改权重或运动后，可能需从模拟起始帧顺播重算。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if source:
            try:
                with menubar_runtime._override(source):
                    ctx = bpy.context
                    state = _snapshot(ctx, self.action, self.show_options)
                    if state == self._target:
                        self._source = ''
                        if self.action == 'PAINT':
                            return paint._enter(ctx, self, state)
                        if all(map(isfinite, (self.weight, self.stiffness, self.damping))):
                            return _create(ctx, self, state[1])
            except paint._ERRORS:
                pass
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


COMMAND_POLLS = {key: (lambda context, command=key: available(context, command)[0]) for key in _CALLS}
classes = (OBJECT_OT_axismeld_jiggle,)
