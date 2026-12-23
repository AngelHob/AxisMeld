# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mesh ghosts driven by native Action constraints at fixed integer frames."""

from math import isfinite

import bpy
from bpy.props import IntProperty, StringProperty
from mathutils import Euler, Matrix, Vector

from . import context_view, layer_cleanup, menubar_runtime
from .context_history import _text
from .translations import iface


CREATE = 'animation.create_snapshot'
OPTIONS = CREATE + '.options'
UPDATE = 'animation.update_snapshot'
TOGGLE = 'modify.snapshots'
COMMANDS = (CREATE, OPTIONS, UPDATE, TOGGLE)
_MARK = '_axismeld_action_snapshot_v1'
_PATHS = ('location', 'rotation_euler', 'scale')
_DEFAULT = (0.,) * 6 + (1.,) * 3
_LIMIT = 32
_SOURCE = 'Select one local mesh with a direct Euler transform action'
_TARGET = 'Select unchanged local mesh snapshots with matching evaluation states'
_ACTION = 'Use only direct location, Euler rotation or scale keys, with default unkeyed axes'
_RANGE = 'Use 2 to 32 samples, up to 2 million vertices and 4 million corners in total'
_STALE = 'Snapshot source or selection changed. Reopen the command.'
_MISMATCH = 'The native Action constraint could not reproduce the sampled transform'
_ERRORS = (AttributeError, IndexError, KeyError, RuntimeError, ReferenceError, TypeError, ValueError)


def _local(item):
    return item and item.is_editable and not item.library and not item.override_library


def _values(obj):
    return tuple(v for name in _PATHS for v in getattr(obj, name))


def _write(obj, values):
    obj.location, obj.rotation_euler, obj.scale = values[:3], values[3:6], values[6:]


def _curves(owner):
    act, slot = owner.action, owner.action_slot
    if (not _local(act) or not slot or slot.target_id_type != 'OBJECT' or
            len(act.layers) != 1 or len(act.layers[0].strips) != 1):
        raise ValueError(_ACTION)
    strip = act.layers[0].strips[0]
    bag = strip.channelbag(slot) if strip.type == 'KEYFRAME' else None
    if not bag or not 1 <= len(bag.fcurves) <= 9:
        raise ValueError(_ACTION)
    curves = {}
    for fc in bag.fcurves:
        if (fc.data_path not in _PATHS or not 0 <= fc.array_index < 3 or not fc.is_valid or
                fc.mute or (fc.group and fc.group.mute) or fc.modifiers or not fc.keyframe_points):
            raise ValueError(_ACTION)
        i = 3 * _PATHS.index(fc.data_path) + fc.array_index
        if i in curves:
            raise ValueError(_ACTION)
        curves[i] = fc
    return curves


def _sample(curves, frame):
    values = tuple(curves[i].evaluate(frame) if i in curves else v for i, v in enumerate(_DEFAULT))
    if not all(map(isfinite, values)) or min(map(abs, values[6:])) < 1e-7:
        raise ValueError(_MISMATCH)
    return values


def _receipt(obj, con):
    return repr((obj.name, obj.data.name, obj.rotation_mode, _values(obj), con.name,
                 con.action.name, con.action_slot.identifier, con.frame_start, con.mute))


def _inspect(obj, create):
    reason = _SOURCE if create else _TARGET
    if (obj.type != 'MESH' or not _local(obj) or not _local(obj.data) or obj.mode != 'OBJECT' or
            obj.rotation_mode not in {'XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX'} or
            obj.data.shape_keys or obj.data.animation_data or not obj.data.vertices or
            obj.parent or obj.modifiers or obj.rigid_body or obj.rigid_body_constraint or
            obj.instance_type != 'NONE' or any(obj.delta_location) or any(obj.delta_rotation_euler) or
            tuple(obj.delta_scale) != _DEFAULT[6:]):
        raise ValueError(reason)
    if create:
        owner = obj.animation_data
        if (not owner or owner.drivers or owner.nla_tracks or owner.use_tweak_mode or
                owner.action_blend_type != 'REPLACE' or owner.action_influence != 1.0 or
                obj.constraints or _MARK in obj):
            raise ValueError(reason)
    else:
        if (obj.animation_data or len(obj.constraints) != 1 or obj.users != 1 or
                not obj.hide_render or obj.display_type != 'WIRE' or _MARK not in obj or
                any(obj.lock_location) or any(obj.lock_rotation) or any(obj.lock_scale)):
            raise ValueError(reason)
        owner = obj.constraints[0]
        if (owner.type != 'ACTION' or not owner.action or not owner.action_slot or owner.target or
                not owner.use_eval_time or owner.eval_time != 0 or owner.mix_mode != 'REPLACE' or
                owner.owner_space != 'WORLD' or owner.influence != 1.0 or
                owner.frame_start != owner.frame_end or obj[_MARK] != _receipt(obj, owner)):
            raise ValueError(reason)
    curves = _curves(owner)
    if create and any(v != _DEFAULT[i] for i, v in enumerate(_values(obj)) if i not in curves):
        raise ValueError(_ACTION)
    return owner, curves


def _scope(ctx, command, detailed=False):
    scene, view = ctx.scene, ctx.space_data
    create = command in {CREATE, OPTIONS}
    if (command not in COMMANDS or ctx.mode != 'OBJECT' or ctx.area.type != 'VIEW_3D' or
            ctx.region.type != 'WINDOW' or view.local_view or view.use_local_collections or
            not view.show_object_viewport_mesh or not _local(scene) or ctx.screen.is_animation_playing or
            ctx.window_manager.is_interface_locked or scene.is_nla_tweakmode or
            scene.render.frame_map_old != scene.render.frame_map_new or bpy.app.is_job_running('RENDER') or
            not ctx.preferences.edit.use_global_undo or not ctx.preferences.edit.undo_steps):
        raise ValueError('Use Object Mode in an editable 3D view with playback stopped and Undo enabled')
    objects = tuple(sorted(ctx.selected_objects, key=lambda ob: ob.session_uid))
    if (not 1 <= len(objects) <= (1 if create else _LIMIT) or
            (create and objects[0] != ctx.active_object)):
        raise ValueError(_SOURCE if create else _TARGET)
    rows = []
    for obj in objects:
        if (not obj.visible_get(view_layer=ctx.view_layer, viewport=view) or obj.hide_select or
                context_view.camera_hidden(ctx, obj)):
            raise ValueError(_SOURCE if create else _TARGET)
        owner, curves = _inspect(obj, create)
        rows.append((obj.session_uid, obj.name, obj.data.session_uid, obj.rotation_mode,
                     owner.action.session_uid, owner.action_slot_handle, owner.action.name,
                     tuple((i, len(fc.keyframe_points)) for i, fc in curves.items()),
                     len(obj.data.vertices), len(obj.data.loops),
                     None if create else owner.mute, obj.get(_MARK)))
    if not create and (len({r[-2] for r in rows}) != 1 or (command == UPDATE and not rows[0][-2])):
        raise ValueError(_TARGET if command == TOGGLE else 'Select paused mesh snapshots to refresh')
    if detailed:
        if layer_cleanup._shared(ctx, set(objects)):
            raise ValueError('Use objects in one scene, outside collection instances')
        if not create:
            users = bpy.data.user_map(subset=set(objects))
            for obj in objects:
                if len(obj.users_collection) != 1 or users.get(obj, set()) - {scene, *obj.users_collection}:
                    raise ValueError(_TARGET)
    bounds = ((scene.frame_preview_start, scene.frame_preview_end) if scene.use_preview_range else
              (scene.frame_start, scene.frame_end))
    return ((command, menubar_runtime.source_token(ctx), scene.session_uid, ctx.workspace.session_uid,
             bounds, tuple(rows)), objects)


def available(context, command=CREATE):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else (_SOURCE if command in {CREATE, OPTIONS} else _TARGET)


def target(context, command=CREATE):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


def enabled(context, command=TOGGLE):
    stamp = target(context, command)
    return bool(stamp and command == TOGGLE and not stamp[-1][0][-2])


def run(context, command=CREATE):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.anim.axismeld_animation_snapshots('INVOKE_DEFAULT', True, command=command)


def _frames(op):
    if op.step < 1 or op.end <= op.start:
        raise ValueError(_RANGE)
    frames = range(op.start, op.end + 1, op.step)
    verts, loops = op._stamp[-1][0][8:10]
    if not (2 <= len(frames) <= _LIMIT and len(frames) * verts <= 2000000 and len(frames) * loops <= 4000000):
        raise ValueError(_RANGE)
    return frames


def _match(ctx, records):
    ctx.view_layer.update()
    graph = ctx.evaluated_depsgraph_get()
    for obj, values in records:
        actual = obj.evaluated_get(graph).matrix_world
        expected = Matrix.LocRotScale(Vector(values[:3]), Euler(values[3:6], obj.rotation_mode), Vector(values[6:]))
        if any(not isfinite(a) or abs(a - b) > 1e-5 * max(1., abs(b))
               for row, reference in zip(actual, expected) for a, b in zip(row, reference)):
            raise ValueError(_MISMATCH)


def _create(ctx, source, frames):
    owner, curves = _inspect(source, True)
    samples = [(f, _sample(curves, f)) for f in frames]
    if len({values for _, values in samples}) == 1:
        raise ValueError('All samples have the same transform. Change the interval or step')
    collection = mesh = None
    records = []
    try:
        collection = bpy.data.collections.new('Animation Snapshots')
        mesh = bpy.data.meshes.new_from_object(source)
        mesh.materials.clear()
        for frame, values in samples:
            obj = bpy.data.objects.new(f'Snapshot {frame} · {source.name}', mesh)
            records.append((obj, values))
            obj.display_type = 'WIRE'
            obj.hide_render = True
            obj.rotation_mode = source.rotation_mode
            _write(obj, values)
            collection.objects.link(obj)
            con = obj.constraints.new('ACTION')
            con.use_eval_time = True
            con.action = owner.action
            con.action_slot = owner.action_slot
            con.mix_mode = 'REPLACE'
            con.frame_start = con.frame_end = frame
            con.eval_time = 0.0
            if (con.action_slot != owner.action_slot or con.frame_start != frame or
                    con.frame_end != frame or con.owner_space != 'WORLD' or con.mix_mode != 'REPLACE'):
                raise ValueError(_MISMATCH)
            obj[_MARK] = _receipt(obj, con)
        ctx.scene.collection.children.link(collection)
        _match(ctx, records)
        if any(not obj.constraints[0].is_valid for obj, _ in records):
            raise ValueError(_MISMATCH)
    except Exception:
        incomplete = False
        for obj, _ in reversed(records):
            try:
                if obj.users > 1 or (obj.users and tuple(obj.users_collection) != (collection,)):
                    incomplete = True
                    continue
                bpy.data.objects.remove(obj, do_unlink=True)
            except _ERRORS:
                incomplete = True
        try:
            if collection:
                if collection.objects or collection.children or collection.users > 1:
                    incomplete = True
                else:
                    bpy.data.collections.remove(collection)
            if mesh:
                if mesh.users:
                    incomplete = True
                else:
                    bpy.data.meshes.remove(mesh)
        except _ERRORS:
            incomplete = True
        if incomplete:
            raise _RollbackError
        raise


class _RollbackError(Exception):
    pass


def _adjust(ctx, command, objects):
    before = []
    records = []
    for obj in objects:
        con, curves = _inspect(obj, False)
        before.append((obj, con, _values(obj), con.mute, obj[_MARK]))
        records.append((obj, _sample(curves, con.frame_start)))
    if command == UPDATE and all(_values(obj) == values for obj, values in records):
        raise ValueError('Selected snapshots are already up to date')
    # Do not freeze an invalid, disabled or unevaluated constraint.
    if not before[0][3]:
        if any(not con.is_valid for _, con, *_ in before):
            raise ValueError(_MISMATCH)
        _match(ctx, records)
    try:
        for (obj, con, _, muted, _), (_, values) in zip(before, records):
            _write(obj, values)
            if command == TOGGLE:
                con.mute = not muted
            obj[_MARK] = _receipt(obj, con)
        _match(ctx, records)
        if any(not con.mute and not con.is_valid for _, con, *_ in before):
            raise ValueError(_MISMATCH)
    except Exception:
        incomplete = False
        for obj, con, old, muted, receipt in reversed(before):
            try:
                _write(obj, old)
                con.mute = muted
                obj[_MARK] = receipt
            except _ERRORS:
                incomplete = True
        if incomplete:
            raise _RollbackError
        raise


class ANIM_OT_axismeld_animation_snapshots(bpy.types.Operator):
    bl_idname = 'anim.axismeld_animation_snapshots'
    bl_label = 'Mesh Action Snapshots'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    start: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'})
    end: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'})
    step: IntProperty(min=1, max=2097148, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, _ = _scope(context, self.command, True)
            if self.command in {CREATE, OPTIONS}:
                self.start, self.end = self._stamp[-2]
                self.step = max(1, (self.end - self.start + 9) // 10)
                title = ('Create Mesh Action Snapshots', '创建网格动作快照')
            elif self.command == UPDATE:
                title = ('Refresh Paused Snapshots', '更新暂停的快照')
            elif self._stamp[-1][0][-2]:
                title = ('Resume Selected Snapshots', '恢复所选快照求值')
            else:
                title = ('Pause Selected Snapshots', '暂停所选快照求值')
            return context.window_manager.invoke_props_dialog(
                self, width=500, title=_text(context, *title), translate=False)
        except _ERRORS as exc:
            return self._reject(exc)

    def check(self, context):
        return True

    def draw(self, context):
        layout = self.layout
        rows = self._stamp[-1]
        if self.command in {CREATE, OPTIONS}:
            layout.label(text=f'{rows[0][1]}   ·   {rows[0][6]}', icon='ACTION', translate=False)
            row = layout.row(align=True)
            for prop, en, zh in (('start', 'Start', '开始'), ('end', 'End', '结束'), ('step', 'Step', '步长')):
                row.prop(self, prop, text=_text(context, en, zh), translate=False)
            try:
                frames = _frames(self)
                layout.label(text=f'{len(frames)} × {rows[0][8]}  ·  {frames[0]} → {frames[-1]}',
                             icon='MESH_DATA', translate=False)
            except ValueError as exc:
                layout.label(text=iface(str(exc)), icon='ERROR', translate=False)
            layout.label(text=_text(context, 'Each copy adds an Action user and follows changes to its keys.',
                                    '每个快照增加一个动作用户。编辑原动作的键会联动快照。'),
                         icon='INFO', translate=False)
            layout.label(text=_text(context, 'Copies share a new wire mesh. Rendering is off.',
                                    '各帧共用新网格，线框显示，不参与渲染。'), translate=False)
            layout.label(text=_text(context, 'Remove copies in the Outliner under Animation Snapshots.',
                                    '移除时在大纲的 Animation Snapshots 集合下选择副本并删除。'), translate=False)
        else:
            layout.label(text=f'{len(rows)}  ·  {rows[0][1]}' + (' …' if len(rows) > 1 else ''),
                         icon='CON_ACTION', translate=False)
            if self.command == UPDATE:
                en, zh = 'Refresh poses from the linked Action and stay paused.', '从关联动作更新各帧姿态，保持暂停。'
            elif rows[0][-2]:
                en, zh = 'Follow changes to linked Action keys again.', '恢复联动，按关联动作的最新关键帧求值。'
            else:
                en, zh = 'Freeze each sampled pose and mute its Action constraint.', '保留各自帧的姿态并静音动作约束。'
            layout.label(text=_text(context, en, zh), translate=False)

    def _reject(self, exc):
        self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
        return {'CANCELLED'}

    def execute(self, context):
        try:
            stamp, objects = _scope(context, self.command, True)
            if stamp != getattr(self, '_stamp', None):
                raise ValueError(_STALE)
            if self.command in {CREATE, OPTIONS}:
                _create(context, objects[0], _frames(self))
            else:
                _adjust(context, self.command, objects)
            return {'FINISHED'}
        except _RollbackError:
            self.report({'ERROR'}, iface('Snapshot rollback incomplete. Undo this operation'))
            return {'FINISHED'}
        except _ERRORS as exc:
            return self._reject(exc)


COMMAND_POLLS = {key: (lambda context, command=key: available(context, command)[0]) for key in COMMANDS}
classes = (ANIM_OT_axismeld_animation_snapshots,)
