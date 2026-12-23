# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Single deform-bone vertex group tools. No Maya Muscle solver data is inferred."""

import bpy
from bpy.props import BoolProperty, FloatProperty, StringProperty

from . import context_view, hook_weight_options, layer_cleanup, menubar_runtime
from . import paint_reduce_weights as paint, set_management, shape_bake, skin_weight_ops, weight_io
from .cleanup_selection import _text
from .skin_weight_plan import plan_weights

_BASE = 'deform.muscle.'
PAINT = _BASE + 'paint_muscle_weights'
IO, MIRROR, TRANSFER, PRUNE = (_BASE + 'weighting.' + suffix for suffix in
                               ('load_save_weights', 'mirror_weights', 'transfer_weights', 'prune_weights'))
_TITLES = {
    PAINT: ('Paint Active Deform Bone Weights', '绘制活动变形骨骼组权重'),
    IO: ('Load or Save Active Deform Bone Weights', '读取或保存活动变形骨骼组权重'),
    MIRROR: ('Mirror Active Deform Bone Weights', '镜像活动变形骨骼组权重'),
    TRANSFER: ('Transfer Matching Deform Bone Weights', '传递同名变形骨骼组权重'),
    PRUNE: ('Prune Active Deform Bone Weights', '修剪活动变形骨骼组权重'),
}
_SELECT = 'Select one local armature mesh with an unlocked active deform bone group'
_PAIR = 'Select two meshes on the same armature with matching topology and deform bone group'
_SAFE = 'Disable mirroring, paint masks, Multi-Paint and Auto Normalize first'
_ERRORS = (AttributeError, ArithmeticError, IndexError, KeyError, MemoryError,
           OSError, ReferenceError, RuntimeError, TypeError, ValueError, RecursionError)


def _binding(ctx, obj, name=None):
    if (not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.is_evaluated or
            obj.hide_select or obj.is_instancer or not obj.visible_get(
                view_layer=ctx.view_layer, viewport=ctx.space_data) or context_view.camera_hidden(ctx, obj) or
            len(obj.modifiers) != 1 or obj.modifiers[0].type != 'ARMATURE'):
        raise ValueError(_SELECT)
    mesh = obj.data
    mod = obj.modifiers[0]
    rig = mod.object
    if (not rig or rig.type != 'ARMATURE' or rig.mode != 'OBJECT' or
            not mod.show_viewport or not mod.use_vertex_groups or
            (obj.parent and (obj.parent != rig or obj.parent_type != 'OBJECT')) or
            not all(set_management.writable(item) for item in (obj, mesh, rig, rig.data)) or
            mesh.users != 1 or mesh.is_editmode or mesh.shape_keys or obj.particle_systems or
            not mesh.polygons or not 0 < len(mesh.vertices) <= 65536 or
            len(mesh.edges) > 262144 or len(mesh.loops) > 524288 or
            any(mesh.attributes.get(k) is not None for k in ('.hide_vert', '.hide_edge', '.hide_poly'))):
        raise ValueError(_SELECT)
    group = obj.vertex_groups.active if name is None else obj.vertex_groups.get(name)
    bone = rig.data.bones.get(group.name) if group else None
    if (not bone or not bone.use_deform or mod.vertex_group == group.name or
            mesh.attributes.get(group.name) is not None or (name is None and group.lock_weight)):
        raise ValueError(_SELECT if name is None else _PAIR)
    return (obj.session_uid, mesh.session_uid, obj.name, mod.persistent_uid, mod.as_pointer(),
            rig.session_uid, rig.data.session_uid, rig.name, bone.as_pointer(), paint._group_id(group),
            group.lock_weight, mod.vertex_group, len(mesh.vertices))


def _subject(ctx, key):
    if key not in _TITLES or layer_cleanup._reason(ctx, layer_cleanup.PATHS):
        raise ValueError(_SELECT)
    obj = ctx.active_object
    selected = tuple(ctx.selected_objects)
    if (not obj or obj != ctx.view_layer.objects.active or obj not in selected or
            len(selected) != (2 if key == TRANSFER else 1)):
        raise ValueError(_PAIR if key == TRANSFER else _SELECT)
    active = _binding(ctx, obj)
    other = None
    if key == TRANSFER:
        other = next(o for o in selected if o != obj)
        source = _binding(ctx, other, obj.vertex_groups.active.name)
        if source[5] != active[5] or source[-1] != active[-1]:
            raise ValueError(_PAIR)
    else:
        source = None
    if key == PAINT:
        ts, mesh = ctx.tool_settings, obj.data
        if (ts.use_multipaint or ts.use_auto_normalize or ts.use_lock_relative or
                (ts.weight_paint and ts.weight_paint.use_group_restrict) or
                mesh.use_paint_mask or mesh.use_paint_mask_vertex or
                mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z or
                obj.display_type not in {'SOLID', 'TEXTURED'} or
                not bpy.ops.paint.weight_paint_toggle.poll()):
            raise ValueError(_SAFE)
    if key == MIRROR and not hook_weight_options._available(hook_weight_options.MIRROR, ctx):
        raise ValueError(_SELECT)
    stamp = (key, ctx.window.as_pointer(), ctx.workspace.session_uid, ctx.scene.session_uid,
             ctx.view_layer.as_pointer(), ctx.space_data.as_pointer(), active, source)
    return obj, other, stamp


def target(context, key):
    try:
        return _subject(context, key)[2]
    except _ERRORS:
        return None


def available(context, key):
    try:
        _subject(context, key)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _SELECT


def _capture(ctx, key):
    obj, other, stamp = _subject(ctx, key)
    objects = {obj, other} if other else {obj}
    if (layer_cleanup._shared(ctx, objects) or
            any(o.users_scene != (ctx.scene,) or sum(len(v.groups) for v in o.data.vertices) > 1000000
                for o in objects)):
        raise ValueError
    group = obj.vertex_groups.active
    geometry = weight_io._geometry(obj.data)
    weights = weight_io._weights(obj, group)
    incoming = None
    if other:
        if shape_bake._topology(other.data) != shape_bake._topology(obj.data):
            raise ValueError
        incoming = weight_io._weights(other, other.vertex_groups[group.name])
        if not any(v is not None and v > 0 for v in incoming):
            raise ValueError
    if key == MIRROR and not any(v is not None and v > 0 for v in weights):
        raise ValueError
    pruning = None
    if key == PRUNE:
        bones = obj.modifiers[0].object.data.bones
        deform = frozenset(g.index for g in obj.vertex_groups if (b := bones.get(g.name)) and b.use_deform)
        vertices, _ = skin_weight_ops._snapshot(ctx)
        pruning = (deform, vertices)
    return obj, other, (stamp, geometry, weights, incoming, pruning)


def _apply(ctx, op, obj, state):
    _, geometry, before, values, pruning = state
    group = obj.vertex_groups.active
    if op.command == PAINT:
        identity = paint._group_id(group)
        return paint._enter(ctx, op, (identity, identity, False))
    if op.command == MIRROR:
        return bpy.ops.object.vertex_group_mirror(
            'EXEC_DEFAULT', False, mirror_weights=True, flip_group_names=False,
            all_groups=False, use_topology=op.topology)
    if op.command == IO:
        path = weight_io._path(op.filepath)
        if not op.load:
            weight_io._write(path, group.name, geometry, before)
            return {'FINISHED'}
        name, values = weight_io._read(path, len(before), geometry)
        if name != group.name:
            raise ValueError
    if op.command == PRUNE:
        deform, vertices = pruning
        plan = plan_weights(vertices, deform, deform - {group.index}, operation='PRUNE',
                            threshold=op.threshold, keep_strongest=True, normalize_after=False)
        values = list(before)
        for index, changes in plan['changes'].items():
            if set(changes) != {group.index}:
                raise ValueError
            values[index] = changes[group.index]
        values = tuple(values)
    elif not op.replace:
        raise ValueError
    if not values or values == before:
        op.report({'INFO'}, _text(ctx, 'No weights changed', '权重未改变'))
        return {'CANCELLED'}
    if not weight_io._apply(obj, group.name, values, True):
        op.report({'ERROR'}, _text(ctx, 'Incomplete rollback. Undo this operation.',
                                    '回滚未完成，请撤销本次操作。'))
    return {'FINISHED'}


class OBJECT_OT_axismeld_muscle_weight(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_weight'
    bl_label = 'Active Deform Bone Weights'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    threshold: FloatProperty(min=0, max=1, default=0.01, precision=4, options={'SKIP_SAVE'})
    topology: BoolProperty(options={'SKIP_SAVE'})
    load: BoolProperty(options={'SKIP_SAVE'})
    filepath: StringProperty(subtype='FILE_PATH', options={'SKIP_SAVE'})
    replace: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            obj, other, self._state = _capture(context, self.command)
            self._names = (obj.name, obj.modifiers[0].object.name, obj.vertex_groups.active.name,
                           other.name if other else '')
            self.load = self.replace = self.topology = False
            self.filepath = ''
            self._last = (self.load, self.filepath)
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Check the deform group, mesh and indexed topology',
                                           '请检查变形骨骼组、网格和索引拓扑'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=_text(context, *_TITLES[self.command]),
            confirm_text=_text(context, 'Confirm', '确认'), translate=False)

    def check(self, context):
        current = (self.load, self.filepath)
        if current != self._last:
            self.replace = False
            self._last = current
        return True

    def draw(self, context):
        layout = self.layout
        name, rig, group, other = self._names
        layout.label(text=(other + ' → ' if other else '') + name, icon='MESH_DATA', translate=False)
        layout.label(text=rig + ' / ' + group, icon='GROUP_BONE', translate=False)
        if self.command == IO:
            layout.prop(self, 'load', text=_text(context, 'Load instead of save', '改为读取'), translate=False)
            layout.prop(self, 'filepath', text=_text(context, 'Absolute path', '绝对路径'), translate=False)
            if not self.load:
                layout.label(text=_text(context, 'New .axweights.json only. File creation cannot be undone.',
                                        '只写入新的 .axweights.json 文件，写文件不可撤销。'),
                             icon='INFO', translate=False)
                return
            layout.label(text=_text(context, 'Same name, local coordinates and topology required.',
                                    '仅接受同名、局部坐标和索引拓扑一致的文件。'), translate=False)
        elif self.command == PAINT:
            layout.label(text=_text(context, 'Enter Weight Paint with the current group.',
                                    '使用当前活动组进入权重绘制。'), translate=False)
        elif self.command == MIRROR:
            layout.prop(self, 'topology', text=_text(context, 'Use topology instead of local X',
                                                       '使用拓扑配对代替局部 X 镜像'), translate=False)
            layout.label(text=_text(context, 'Swap pairs within this group. Skip unmatched vertices.',
                                    '只在本组内交换成对权重，跳过未配对点。'), translate=False)
        elif self.command == PRUNE:
            layout.prop(self, 'threshold', text=_text(context, 'Remove below', '移除低于此值的权重'),
                        translate=False)
            layout.label(text=_text(context, 'Keep the last positive bone influence.',
                                    '保留最后一个正权重的骨骼影响。'), translate=False)
        if self.command == TRANSFER or (self.command == IO and self.load):
            layout.prop(self, 'replace', text=_text(context, 'Replace this group, removing missing members',
                                                      '替换该组并移除来源中缺少的成员'), translate=False)
        layout.label(text=_text(context, 'Affects all uses of this group. No automatic normalization.',
                                '影响该组的全部使用者，不自动归一化。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source:
            return {'CANCELLED'}
        if (self.command == TRANSFER or (self.command == IO and self.load)) and not self.replace:
            self.report({'WARNING'}, _text(context, 'Confirm replacement of the active group first',
                                           '请先明确确认替换活动组'))
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                obj, _, state = _capture(bpy.context, self.command)
                if self._state != state:
                    raise ValueError
                return _apply(bpy.context, self, obj, state)
        except FileExistsError:
            self.report({'WARNING'}, _text(context, 'Choose a new file. Overwrite is disabled.',
                                           '请选择新文件，不覆盖已有文件。'))
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Check the original group, mesh and local weight file',
                                           '请检查原活动组、网格和本地权重文件'))
        return {'CANCELLED'}


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_weight('INVOKE_DEFAULT', True, command=key)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in _TITLES}
classes = (OBJECT_OT_axismeld_muscle_weight,)
