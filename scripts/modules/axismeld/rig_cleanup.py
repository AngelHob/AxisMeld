# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Remove individually reviewed bindings, never their control objects or bones."""

import bpy
from bpy.props import BoolVectorProperty, IntProperty, StringProperty

from . import constraint_mute, context_view, layer_cleanup as layer, menubar_runtime
from . import rigid_cleanup, sculpt_cast, set_management
from .cleanup_selection import _text
from .translations import iface


IK = 'edit.clear_selected_ik'
CONTROLS = 'edit.clear_selected_controls'
SCULPT = 'edit.clear_selected_sculpt'
COMMANDS = frozenset((IK, CONTROLS, SCULPT))
_TITLES = {
    IK: ('Remove Selected Rig’s Empty-Target IK Constraints', '移除所选骨架的空物体目标 IK 约束'),
    CONTROLS: ('Remove Selected Rig’s Empty Copy Constraints', '移除所选骨架的空物体复制约束'),
    SCULPT: ('Remove Managed Sphere Cast Modifier', '移除受管球形投射修改器'),
}
_COPY = {'COPY_LOCATION', 'COPY_ROTATION', 'COPY_SCALE', 'COPY_TRANSFORMS'}
_RIG = 'Select one visible local static armature with active constraints targeting visible Empties'
_MESH = 'Select one static mesh with only a managed Sphere Cast and a visible controller'
_PROTECT = 'Shared, hidden, animated, linked or externally referenced controls and owners are protected'
_BONE = 'Use visible selectable bones with one constraint each and independent Empty targets'
_STALE = 'The source or control bindings changed. Reopen the command.'
_MAX = 32
_ERRORS = rigid_cleanup._ERRORS


def _simple(obj):
    return (obj.mode == 'OBJECT' and not obj.is_evaluated and not obj.hide_select and
            not obj.asset_data and not obj.parent and not obj.constraints and
            not obj.animation_data and not obj.rigid_body and not obj.rigid_body_constraint and
            not obj.is_instancer and not obj.instance_collection and not obj.motion_path and
            set_management.writable(obj))


def _owner(ctx, command):
    reason = layer._reason(ctx, layer.PATHS)
    if reason:
        raise ValueError(reason)
    obj, view = ctx.active_object, ctx.space_data
    message = _MESH if command == SCULPT else _RIG
    if (command not in COMMANDS or ctx.tool_settings.use_keyframe_insert_auto or
            ctx.screen.is_scrubbing or bpy.app.is_job_running('RENDER') or
            not obj or obj != ctx.view_layer.objects.active or tuple(ctx.selected_objects) != (obj,) or
            tuple(ctx.selected_editable_objects) != (obj,) or not _simple(obj) or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=view) or context_view.camera_hidden(ctx, obj) or
            not view.overlay.show_overlays or not view.overlay.show_extras or
            not view.show_object_viewport_empty or not view.show_object_select_empty or
            obj.type != ('MESH' if command == SCULPT else 'ARMATURE') or obj.display_type == 'BOUNDS' or
            obj.data.users != 1 or obj.data.is_editmode or obj.data.animation_data or obj.data.asset_data or
            not set_management.writable(obj.data)):
        raise ValueError(message)
    if command == SCULPT:
        if (obj.data.shape_keys or len(obj.modifiers) != 1 or
                not sculpt_cast.is_managed(obj, obj.modifiers[0])):
            raise ValueError(_MESH)
    elif (not obj.pose or obj.modifiers or not view.overlay.show_bones or
          not view.show_object_select_armature or obj.data.pose_position != 'POSE' or
          obj.pose.ik_solver != 'LEGACY'):
        raise ValueError(_RIG)
    return obj


def _matches(obj, command):
    if command == SCULPT:
        mod = obj.modifiers[0]
        yield '', mod, mod.object, None
        return
    for bone in obj.pose.bones:
        for con in bone.constraints:
            if not (con.type == 'IK' if command == IK else con.type in _COPY):
                continue
            ctrl = con.target
            if (not ctrl or ctrl.type != 'EMPTY' or con.subtarget or
                    not con.is_valid or con.mute or not con.influence > 0):
                continue
            yield bone.name, con, ctrl, getattr(con, 'pole_target', None)


def available(context, command):
    try:
        obj = _owner(context, command)
        if next(_matches(obj, command), None):
            return True, ''
        return False, _RIG
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _PROTECT


def _visible(bone, arm):
    return (not bone.hide and not bone.bone.hide and not bone.bone.hide_select and
            not getattr(bone, "motion_path", None) and
            (any(group.is_visible_effectively for group in bone.bone.collections)
             if bone.bone.collections else not arm.collections.is_solo_active))


def _settings(item):
    # Ignore volatile evaluation times and solver errors, keep editable parameters only.
    fields = []
    for prop in item.bl_rna.properties:
        if prop.is_readonly or prop.type in {'POINTER', 'COLLECTION'}:
            continue
        value = getattr(item, prop.identifier)
        if getattr(prop, 'is_array', False):
            value = tuple(value)
        elif isinstance(value, set):
            value = tuple(sorted(value))
        fields.append((prop.identifier, value))
    return item.as_pointer(), tuple(fields)


def _binding(obj, name, item, ctrl, pole):
    if name:
        bone = obj.pose.bones[name]
        if (len(bone.constraints) != 1 or not _visible(bone, obj.data) or
                getattr(item, 'pole_subtarget', '') or getattr(item, 'space_object', None)):
            raise ValueError(_BONE)
        chain = []
        if item.type == 'IK':
            parent = bone if item.use_tail else bone.parent
            while parent and (not item.chain_count or len(chain) < item.chain_count):
                if not _visible(parent, obj.data):
                    raise ValueError(_BONE)
                chain.append((parent.name, parent.as_pointer()))
                parent = parent.parent
            if not chain:
                raise ValueError(_BONE)
        extra = constraint_mute._key(item), bone.as_pointer(), tuple(chain)
        group = ''
    else:
        group = item.vertex_group
        extra = item.persistent_uid, obj.vertex_groups[group].as_pointer()
    return (name, item.type, item.name, ctrl.name, pole.name if pole else '', group,
            layer._id(ctrl), layer._id(pole), extra, _settings(item))


def _scope(ctx, command):
    obj = _owner(ctx, command)
    token = menubar_runtime.source_token(ctx)
    if not token:
        raise ValueError(_STALE)
    rows, controls = [], set()
    for name, item, ctrl, pole in _matches(obj, command):
        if len(rows) >= _MAX:
            raise ValueError('Review at most 32 matching control bindings at once')
        for target_obj in (ctrl, pole):
            if target_obj is None:
                continue
            if (target_obj in controls or target_obj.type != 'EMPTY' or target_obj.data or
                    target_obj.modifiers or not _simple(target_obj) or
                    not target_obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or
                    context_view.camera_hidden(ctx, target_obj)):
                raise ValueError(_PROTECT)
            controls.add(target_obj)
        rows.append(_binding(obj, name, item, ctrl, pole))
    if not rows:
        raise ValueError(_STALE)
    return ((command, token, ctx.workspace.session_uid, layer._id(ctx.scene), ctx.scene.frame_current_final,
             ctx.space_data.as_pointer(), ctx.view_layer.as_pointer(), layer._id(obj), layer._id(obj.data),
             tuple(rows)), obj, controls)


def target(context, command):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


def _plan(ctx, command):
    stamp, obj, controls = _scope(ctx, command)
    involved = controls | {obj}
    if (not involved.issubset(context_view.selectable(ctx)) or layer._shared(ctx, involved) or
            any(o != obj and o.select_get(view_layer=ctx.view_layer) for o in ctx.view_layer.objects)):
        raise ValueError(_PROTECT)
    regular = {ctx.scene.collection, *ctx.scene.collection.children_recursive}
    users = bpy.data.user_map(subset=involved | {obj.data})
    if users[obj.data] - {obj}:
        raise ValueError(_PROTECT)
    for item in involved:
        if tuple(item.users_scene) != (ctx.scene,):
            raise ValueError(_PROTECT)
        for owner in users[item]:
            if (layer._reads_driver(owner, item) or
                    layer._reads_driver(getattr(owner, 'node_tree', None), item)):
                raise ValueError(_PROTECT)
            if owner == ctx.scene or (owner == obj and item in controls):
                continue
            if owner not in regular or owner.objects.get(item.name) != item:
                raise ValueError(_PROTECT)
    if command != SCULPT:
        # A second use on this rig is still one ID user. Reject it explicitly.
        for bone in obj.pose.bones:
            if bone.custom_shape in controls:
                raise ValueError(_PROTECT)
            for con in bone.constraints:
                if any(getattr(con, attr, None) in controls for attr in ('target', 'pole_target', 'space_object')):
                    if not any(row[0] == bone.name and row[2] == con.name for row in stamp[-1]):
                        raise ValueError(_PROTECT)
    return stamp, obj


def _remove(op, ctx, obj, rows):
    try:
        for name, kind, item_name, *_ in rows:
            items = obj.pose.bones[name].constraints if name else obj.modifiers
            item = items.get(item_name)
            if not item or item.type != kind:
                raise ValueError(_STALE)
            items.remove(item)
            if items:
                raise RuntimeError
    except Exception:
        try:
            if all((obj.pose.bones[row[0]].constraints if row[0] else obj.modifiers).get(row[2])
                   for row in rows):
                op.report({'WARNING'}, iface(_STALE))
                return {'CANCELLED'}
        except _ERRORS:
            pass
        op.report({'WARNING'}, _text(ctx, 'Incomplete removal. Undo this operation.',
                                     '移除未完成，请撤销本次操作。'))
    return {'FINISHED'}


def _label(layout, title, value):
    for offset in range(0, len(value), 26):
        layout.label(text=(title + ' · ' if not offset else '    ') + value[offset:offset + 26],
                     translate=False)


class POSE_OT_axismeld_rig_cleanup(bpy.types.Operator):
    bl_idname = 'pose.axismeld_rig_cleanup'
    bl_label = 'Review Rig Bindings'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(min=1, max=_MAX, default=1, options={'SKIP_SAVE'})
    approved: BoolVectorProperty(size=_MAX, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, _ = _plan(context, self.command)
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _PROTECT))
            return {'CANCELLED'}
        self.approved = (False,) * _MAX
        self.page = 1
        return context.window_manager.invoke_props_dialog(
            self, width=560, title=_text(context, *_TITLES[self.command]),
            confirm_text=_text(context, 'Remove', '移除'), translate=False)

    def check(self, context):
        last = len(self._stamp[-1])
        if self.page > last:
            self.page = last
        return True

    def draw(self, context):
        layout = self.layout
        rows = self._stamp[-1]
        index = min(self.page, len(rows)) - 1
        name, kind, item, ctrl, pole, group = rows[index][:6]
        if len(rows) > 1:
            layout.prop(self, 'page', text=_text(context, 'Binding', '绑定') + f' (1–{len(rows)})',
                        translate=False)
        col = layout.box().column(align=True)
        _label(col, _text(context, 'Owner', '所属物体'), self._stamp[7][2])
        if name:
            _label(col, _text(context, 'Bone', '骨骼'), name)
        _label(col, _text(context, 'Type', '类型'), kind)
        title = _text(context, 'Constraint', '约束') if name else _text(context, 'Modifier', '修改器')
        _label(col, title, item)
        _label(col, _text(context, 'Target', '目标'), ctrl)
        if pole:
            _label(col, _text(context, 'Pole', '极向目标'), pole)
        if group:
            _label(col, _text(context, 'Keep Group', '保留权重组'), group)
        warning = (_text(context, 'Pose and rendering may change. Keep all bones and target objects.',
                         '姿态和渲染可能改变。保留所有骨骼与目标物体。') if name else
                   _text(context, 'Cast deformation will be lost. Keep the original mesh and controller.',
                         '移除球形投射变形。保留原网格与控制物体。'))
        layout.label(text=warning, icon='ERROR', translate=False)
        layout.prop(self, 'approved', index=index, text=_text(
            context, 'I confirm removal of this binding', '确认解除这项绑定'), translate=False)
        if len(rows) > 1:
            checked = sum(self.approved[:len(rows)])
            layout.label(text=_text(context, f'Confirm every page to remove the full list ({checked}/{len(rows)})',
                                    f'须逐页确认后才会移除清单中全部绑定（{checked}/{len(rows)}）'), translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or stamp[0] != self.command or not all(self.approved[:len(stamp[-1])]):
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, stamp[1], True)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                try:
                    actual, obj = _plan(ctx, self.command)
                    if stamp == actual:
                        return _remove(self, ctx, obj, stamp[-1])
                except _ERRORS as exc:
                    self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _PROTECT))
                    return {'CANCELLED'}
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.pose.axismeld_rig_cleanup('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (POSE_OT_axismeld_rig_cleanup,)
