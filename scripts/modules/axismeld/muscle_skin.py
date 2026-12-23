# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent native armature copies. No Muscle data or rig changes."""

from hashlib import blake2b
from math import isfinite
from struct import Struct

import bpy
from bpy.props import StringProperty

from . import context_view, curve_warp, layer_cleanup, menubar_runtime, muscle_bind as bind
from . import set_management, skin_weight_ops
from .cleanup_selection import _text
from .translations import iface


VOLUME = 'deform.muscle_preserve_volume'
DEFAULTS = 'deform.muscle_envelope_weights'
_LABELS = {
    VOLUME: ('Copy Skin with Preserve Volume', '保留骨骼权重建立保体积蒙皮副本'),
    DEFAULTS: ('Copy Skin with Bone Envelope Weights', '按骨骼包络赋权建立蒙皮副本'),
}
COMMANDS = frozenset(_LABELS)
_SELECT = 'Select one local mesh bound only by vertex groups to a visible armature'
_LINEAR = 'Use linear armature skinning with weighted deform bone groups'
_ENVELOPE = 'Use unlocked deform groups and rest bones without envelope multiplication'
_LIMIT = 'Too many bone evaluations or weight edits for this operation'
_UNCHANGED = 'No vertices covered or no change to the deform weights'
_STALE = 'The mesh, weights or armature changed. Reopen this command.'
_ERRORS = bind._ERRORS + (ArithmeticError,)


def _scope(ctx, command):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    obj = ctx.active_object
    if (command not in COMMANDS or not obj or obj.type != 'MESH' or
            obj != ctx.view_layer.objects.active or tuple(ctx.selected_objects) != (obj,) or
            len(obj.modifiers) != 1 or obj.modifiers[0].type != 'ARMATURE' or
            obj.animation_data or obj.constraints or obj.particle_systems or
            obj.rigid_body or obj.rigid_body_constraint or not curve_warp._mesh_data_allowed(obj)):
        raise ValueError(_SELECT)
    mesh, mod = obj.data, obj.modifiers[0]
    rig = mod.object
    if (not rig or rig.type != 'ARMATURE' or not mod.show_viewport or
            not mod.use_vertex_groups or mod.use_bone_envelopes or mod.vertex_group or
            mod.use_multi_modifier or (obj.parent and (obj.parent != rig or obj.parent_type != 'OBJECT')) or
            mesh.shape_keys or mesh.animation_data or mesh.is_editmode or
            not 0 < len(mesh.vertices) <= 65536 or not mesh.polygons or
            len(mesh.edges) > 262144 or len(mesh.loops) > 524288 or
            any(mesh.attributes.get(k) is not None for k in ('.hide_vert', '.hide_edge', '.hide_poly'))):
        raise ValueError(_SELECT)
    for item in (obj, rig):
        if (item.mode != 'OBJECT' or item.is_instancer or item.is_evaluated or item.data.users != 1 or
                item.asset_data or item.data.asset_data or not set_management.writable(item) or
                not set_management.writable(item.data) or not item.visible_get(
                    view_layer=ctx.view_layer, viewport=ctx.space_data) or context_view.camera_hidden(ctx, item)):
            raise ValueError(_SELECT)
    if obj not in context_view.selectable(ctx):
        raise ValueError(_SELECT)
    if command == VOLUME and mod.use_deform_preserve_volume:
        raise ValueError(_LINEAR)
    bones = tuple(b for b in rig.data.bones if b.use_deform)
    if not bones:
        raise ValueError(_SELECT)
    names = {b.name for b in bones}
    groups = tuple((g.name, g.lock_weight) for g in obj.vertex_groups)
    if command == DEFAULTS:
        if len(bones) * len(mesh.vertices) > 1_000_000:
            raise ValueError(_LIMIT)
        if (rig.data.animation_data or any(b.use_envelope_multiply for b in bones) or
                any(lock and name in names for name, lock in groups)):
            raise ValueError(_ENVELOPE)
    elif not any(name in names for name, _ in groups):
        raise ValueError(_LINEAR)
    if any(mesh.attributes.get(name) is not None for name in names):
        raise ValueError(_SELECT)
    stamp = (command, ctx.workspace.session_uid, ctx.scene.session_uid, ctx.view_layer.as_pointer(),
             ctx.space_data.as_pointer(), ctx.scene.frame_current_final, bind._identity(obj),
             bind._identity(rig), mod.as_pointer(), mod.persistent_uid, mod.name, mod.show_render,
             mod.use_deform_preserve_volume, mod.show_in_editmode, mod.show_on_cage,
             bool(obj.parent), tuple(tuple(row) for row in obj.matrix_parent_inverse),
             tuple(tuple(row) for row in obj.matrix_basis), obj.vertex_groups.active_index,
             groups, tuple(b.name for b in bones), bind._mesh_stamp(mesh, False))
    return stamp, obj, rig, bones


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


def available(context, command):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _SELECT


def _plan(ctx, command):
    stamp, obj, rig, bones = _scope(ctx, command)
    if layer_cleanup._shared(ctx, {obj, rig}):
        raise ValueError(_SELECT)
    mesh = obj.data
    stamp += (bind._mesh_stamp(mesh, True),)
    groups = {group.name: group.index for group in obj.vertex_groups}
    original_group_count = len(groups)
    deform = {groups[b.name] for b in bones if b.name in groups}
    defaults = command == DEFAULTS
    if defaults:
        if any(not all(map(isfinite, (*b.head_local, *b.tail_local, b.head_radius,
                                      b.tail_radius, b.envelope_distance))) for b in bones):
            raise ValueError(_ENVELOPE)
        stamp += (tuple((tuple(b.head_local), tuple(b.tail_local), b.head_radius,
                         b.tail_radius, b.envelope_distance) for b in bones),)
        to_rig = rig.matrix_world.inverted() @ obj.matrix_world
    digest = blake2b(digest_size=20)
    entry = Struct('<IIf')
    changes, added = {}, []
    count = covered = writes = 0
    active = None
    for vert in mesh.vertices:
        count += len(vert.groups)
        if count > 1_000_000:
            raise ValueError(_LIMIT)
        old = {}
        for link in vert.groups:
            if not 0 <= link.weight <= 1 or not 0 <= link.group < original_group_count:
                raise ValueError(_SELECT)
            digest.update(entry.pack(vert.index, link.group, link.weight))
            if link.group in deform:
                old[link.group] = link.weight
        if not defaults:
            if any(old.values()):
                covered += 1
                if active is None:
                    active = next(index for index, value in old.items() if value > 0)
            continue

        point = to_rig @ vert.co
        if not all(map(isfinite, point)):
            raise ValueError(_ENVELOPE)
        weights = {}
        for bone in bones:
            value = bone.evaluate_envelope(point)
            if not 0 <= value <= 1:
                raise ValueError(_ENVELOPE)
            if value:
                if bone.name not in groups:
                    groups[bone.name] = len(groups)
                    added.append(bone.name)
                weights[groups[bone.name]] = value
        if not weights:
            continue
        covered += 1
        if active is None:
            active = next(iter(weights))
        total = sum(weights.values())
        delta = {index: None for index in old.keys() - weights.keys()}
        delta.update((i, w / total) for i, w in weights.items()
                     if i not in old or abs(old[i] - w / total) > 1.0e-7)
        if delta:
            writes += len(delta)
            if writes > 131072:
                raise ValueError(_LIMIT)
            changes[vert.index] = delta
    if not covered or (defaults and not changes):
        raise ValueError(_UNCHANGED if defaults else _LINEAR)
    stamp += (digest.digest(), tuple(added), covered, len(changes))
    return stamp, obj, rig, added, active, changes

def _copy(ctx, command, obj, rig, added, active, changes):
    name = 'Envelope Skin' if command == DEFAULTS else 'Volume Skin'
    copy = None
    mesh = obj.data.copy()
    try:
        mesh.use_fake_user = False
        mesh.name = name + ' · ' + obj.name
        copy = bpy.data.objects.new(mesh.name, mesh)
        copy.hide_render = True
        copy.parent = obj.parent
        copy.matrix_parent_inverse = obj.matrix_parent_inverse.copy()
        copy.matrix_basis = obj.matrix_basis.copy()
        if tuple(g.name for g in copy.vertex_groups) != tuple(g.name for g in obj.vertex_groups):
            raise ValueError(_STALE)
        for key in added:
            group = copy.vertex_groups.new(name=key)
            if group.name != key:
                raise ValueError(_ENVELOPE)
        if changes:
            skin_weight_ops._write(copy, None, changes)
        copy.vertex_groups.active_index = active
        source = obj.modifiers[0]
        mod = copy.modifiers.new(source.name, 'ARMATURE')
        mod.object = rig
        mod.use_vertex_groups = True
        mod.use_bone_envelopes = False
        mod.use_deform_preserve_volume = command == VOLUME or source.use_deform_preserve_volume
        mod.show_render = source.show_render
        mod.show_in_editmode = source.show_in_editmode
        mod.show_on_cage = source.show_on_cage
        ctx.scene.collection.objects.link(copy)
        ctx.view_layer.update()
        if (copy not in context_view.selectable(ctx) or mod.object != rig or
                any(not isfinite(x) or abs(x - y) > 1e-5 * max(1.0, abs(y))
                    for row, original in zip(copy.matrix_world, obj.matrix_world)
                    for x, y in zip(row, original))):
            raise ValueError(_STALE)
    except Exception:
        try:
            if copy is not None:
                bpy.data.objects.remove(copy, do_unlink=True)
            if mesh.users:
                raise RuntimeError
            bpy.data.meshes.remove(mesh)
        except Exception:
            raise bind._Incomplete
        raise


class OBJECT_OT_axismeld_muscle_skin(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_skin'
    bl_label = 'Armature Skin Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            self._stamp, obj, rig, added, _, changes = _plan(context, self.command)
            self._names = obj.name, rig.name
            self._counts = len(obj.data.vertices) - self._stamp[-2], len(added), len(changes)
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=480, title=_text(context, *_LABELS[self.command]),
            confirm_text=_text(context, 'Create Copy', '建立副本'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._names[0], icon='MESH_DATA', translate=False)
        layout.label(text=self._names[1], icon='ARMATURE_DATA', translate=False)
        layout.label(text=_text(context, 'Same rig and materials, separate mesh at source position. Render disabled.',
                                '原位建立独立网格，共用原骨架和材质，副本禁用渲染。'), translate=False)
        if self.command == VOLUME:
            layout.label(text=_text(context, 'Keep original weights and use dual quaternion skinning on the copy.',
                                    '保留原权重，副本改用双四元数保体积蒙皮。'), translate=False)
        else:
            outside, added, changed = self._counts
            layout.label(text=_text(context, 'Normalize rest envelope weights across deform bones on the copy.',
                                    '仅在副本按静置包络归一化变形骨骼组权重。'), translate=False)
            layout.label(text=_text(context, f'{changed} vertices changed · {added} new groups',
                                    f'调整 {changed} 个点 · 新增 {added} 个组'), translate=False)
            if outside:
                layout.label(text=_text(context, f'{outside} vertices outside envelopes keep their old weights.',
                                        f'包络外的 {outside} 个点保留原权重。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, obj, rig, added, active, changes = _plan(ctx, self.command)
                if stamp != self._stamp:
                    raise ValueError(_STALE)
                _copy(ctx, self.command, obj, rig, added, active, changes)
        except bind._Incomplete:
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
    return bpy.ops.object.axismeld_muscle_skin('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_muscle_skin,)
