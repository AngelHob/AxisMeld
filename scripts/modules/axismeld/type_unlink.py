# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Unlink reviewed, independent objects from one scene. Never remove their IDs."""

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import context_view, layer_cleanup as layer, layer_delete, menubar_runtime
from .layer_empty import _editable


CAMERAS = 'edit.unlink_layer_cameras'
LIGHTS = 'edit.unlink_layer_lights'
IMAGES = 'edit.unlink_layer_image_planes'
SOUNDS = 'edit.unlink_layer_sounds'
JOINTS = 'edit.unlink_layer_joints'
STROKES = 'edit.unlink_layer_strokes'
_TYPES = {
    CAMERAS: ('CAMERA', '摄影机', 'Cameras'),
    LIGHTS: ('LIGHT', '灯光', 'Lights'),
    IMAGES: ('EMPTY', '图像空物体', 'Image Empties'),
    SOUNDS: ('SPEAKER', '扬声器', 'Speakers'),
    JOINTS: ('ARMATURE', '独立静态骨架', 'Independent Static Armatures'),
    STROKES: ('GREASEPENCIL', '静态蜡笔物体', 'Static Grease Pencil Objects'),
}
COMMANDS = frozenset(_TYPES)
_PAGE = 6
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError, IndexError)
_STALE = ('来源、选择或清单已变化，请重新打开', 'Source, selection or list changed. Reopen the command.')


def _busy(context, command):
    return command == JOINTS and (context.screen.is_scrubbing or bpy.app.is_job_running('RENDER'))


def target(context, command):
    # A menu is not a request for a scene audit. Bind the source and type only.
    try:
        if command not in COMMANDS or layer._reason(context, layer.PATHS) or _busy(context, command):
            return None
        return (command, menubar_runtime.source_token(context), context.workspace.session_uid,
                context.scene.session_uid, context.view_layer.name, context.space_data.as_pointer(),
                context.region_data.as_pointer())
    except _ERRORS:
        return None


def available(context, command):
    try:
        if command in COMMANDS:
            if _busy(context, command):
                return False, 'Stop scrubbing or rendering before unlinking armatures'
            reason = layer._reason(context, layer.PATHS)
            return not reason, reason
    except _ERRORS:
        pass
    return False, 'Source view layer is unavailable'


def _cameras():
    cameras = {scene.camera for scene in bpy.data.scenes}
    cameras.update(marker.camera for scene in bpy.data.scenes for marker in scene.timeline_markers)
    cameras.update(space.camera for screen in bpy.data.screens for area in screen.areas
                   for space in area.spaces if space.type == 'VIEW_3D')
    return cameras


def _animated(item):
    data = getattr(item, 'animation_data', None)
    return bool(data and (data.action or data.drivers or data.nla_tracks or
                          data.use_tweak_mode or data.action_tweak_storage))


def _protected(obj, command, cameras):
    if obj in cameras:
        return ('场景、标记或视区摄影机', 'Scene, marker or viewport camera')
    if obj.parent or obj.constraints or obj.rigid_body or obj.rigid_body_constraint:
        return ('父级、约束或刚体', 'Parent, constraint or rigid body')
    if obj.modifiers or obj.particle_systems or obj.motion_path or obj.is_instancer:
        return ('修改器、粒子、路径或实例', 'Modifier, particles, path or instance')
    if (not _editable(obj) or obj.use_extra_user or obj.is_property_readonly('use_fake_user') or
            obj.users - int(obj.use_fake_user) != 1):
        return ('物体共享或受保护', 'Shared or protected object')
    data = obj.data
    if (not data or not _editable(data) or data.asset_data or data.use_extra_user or
            data.users - int(data.use_fake_user) != 1):
        return ('数据缺失、共享或只读', 'Missing, shared or read-only data')
    if (_animated(obj) or _animated(data) or _animated(getattr(data, 'node_tree', None)) or
            getattr(data, 'shape_keys', None)):
        return ('动画、驱动或形态键', 'Animation, driver or shape keys')
    if command == IMAGES and data.source not in {'FILE', 'GENERATED'}:
        return ('非静态图像', 'Non-static image')
    if command == STROKES:
        if any(item.lock or item.hide or item.parent or len(item.frames) > 1 for item in data.layers):
            return ('蜡笔层受保护或有动画', 'Protected or animated drawing layers')
        if len({frame.frame_number for item in data.layers for frame in item.frames}) > 1:
            return ('多个绘制帧', 'Multiple drawing frames')
    return ()


def _audit(context, objects):
    scene, current = context.scene, context.view_layer
    candidates = set(objects)
    tree = layer_delete._rows(current)
    root = scene.collection
    memberships = {}
    # One pass over direct membership, including the embedded master collection.
    for collection in (root, *tree):
        for obj in collection.objects:
            if obj in candidates:
                memberships[obj] = collection if obj not in memberships else None
    paths = layer_delete._paths(context, set(memberships.values()) - {None}, tree)
    references = bpy.data.user_map(subset=candidates | {o.data for o in objects if o.data})
    other_selected = set()
    base_counts = dict.fromkeys(objects, 1)
    for view_layer in scene.view_layers:
        if view_layer == current:
            continue
        active = view_layer.objects.active
        for obj in candidates.intersection(view_layer.objects):
            base_counts[obj] += 1
            if obj == active or obj.select_get(view_layer=view_layer):
                other_selected.add(obj)
    return memberships, paths, references, other_selected, base_counts


def _usage(context, obj, collection, audit):
    _memberships, paths, references, other_selected, counts = audit
    scene = context.scene
    if obj in other_selected:
        return ('其它视图层正在选择或激活', 'Selected or active in another layer')
    if not collection or not paths.get(collection):
        return ('集合共享、受保护或多路径', 'Shared, protected or ambiguous collection')
    if references[obj] - {scene, collection} or references[obj.data] - {obj}:
        return ('有子级或其它数据引用', 'Child or other data reference')
    # Each Base is a weak scene reference. The master collection is embedded in the scene.
    # user_map collapses references by ID, so count uses within those owners as well.
    master = collection == scene.collection
    if (scene.user_of_id(obj) != counts[obj] + int(master) or
            (not master and collection.user_of_id(obj) != 1) or
            obj.user_of_id(obj.data) != 1):
        return ('场景、集合或数据有额外引用', 'Additional scene, collection or data use')
    return ()


def _armature(context, obj):
    """Review the whole armature. Even one protected child vetoes its owner."""
    from .rig_cleanup import _visible
    view, arm, pose = context.space_data, obj.data, obj.pose
    if (not view.show_object_viewport_armature or not view.show_object_select_armature or
            not view.overlay.show_overlays or not view.overlay.show_bones or obj.display_type == 'BOUNDS'):
        return ('视区未显示骨骼或禁止选择', 'Bones hidden or not selectable in this viewport'), ()
    if (arm.is_editmode or arm.pose_position != 'POSE' or not arm.bones or not pose or
            len(arm.bones) != len(pose.bones) or pose.ik_solver != 'LEGACY'):
        return ('空骨架、姿态不可用或特殊求解器', 'Empty armature, unavailable pose or custom solver'), ()
    signature = []
    for channel in pose.bones:
        bone = channel.bone
        if (not bone or bone.id_data != arm or channel.name != bone.name or
                not _visible(channel, arm)):
            return ('骨骼隐藏、禁选、有运动路径或数据不完整',
                    'Hidden, unselectable or incomplete bone, or motion path'), ()
        if channel.constraints or channel.custom_shape or channel.custom_shape_transform:
            return ('骨骼约束或自定义控制形状', 'Bone constraint or custom control shape'), ()
        if bone.bbone_custom_handle_start or bone.bbone_custom_handle_end:
            return ('自定义柔性骨骼手柄', 'Custom B-Bone handles'), ()
        if (any(channel.lock_location) or any(channel.lock_rotation) or channel.lock_rotation_w or
                any(channel.lock_scale) or channel.lock_ik_x or channel.lock_ik_y or channel.lock_ik_z or
                not channel.matrix_basis.is_identity):
            return ('骨骼有锁定或已有姿态偏移', 'Locked bone or existing pose offset'), ()
        signature.append((bone.as_pointer(), channel.as_pointer(), bone.name,
                          bone.parent.name if bone.parent else '', bone.use_connect, bone.use_deform,
                          tuple(bone.head_local), tuple(bone.tail_local),
                          tuple(tuple(row) for row in bone.matrix_local),
                          tuple(group.name for group in bone.collections)))
    return (), tuple(signature)


def _plan(context, command):
    source = target(context, command)
    if not source:
        return None, (), ()
    objects = tuple(o for o in context.view_layer.objects if o.type == _TYPES[command][0] and
                    (command != IMAGES or o.empty_display_type == 'IMAGE'))
    if not objects:
        return None, (), ()
    audit = _audit(context, objects)
    selectable = context_view.selectable(context)
    shared = layer._shared(context, set(objects))
    cameras = _cameras() if command == CAMERAS else set()
    active = context.view_layer.objects.active
    targets, rows, details = [], [], []
    for obj in objects:
        collection = audit[0].get(obj)
        selected = obj.select_get(view_layer=context.view_layer)
        skip = layer._skip(context, obj, layer.PATHS, selectable, shared, audit[2][obj])
        bones = ()
        if not skip and command == JOINTS and audit[2][obj] - {context.scene, collection}:
            # A skin, constraint or other consumer may live outside this view layer.
            skip = ('骨架有关联物体或外部引用', 'Armature has dependent objects or external references')
        if not skip and command == IMAGES and not context.space_data.axismeld_show_image_empties:
            skip = ('视区已隐藏图像空物体', 'Image empties hidden in this viewport')
        if not skip:
            skip = _protected(obj, command, cameras) or _usage(context, obj, collection, audit)
        if not skip and command == JOINTS:
            try:
                skip, bones = _armature(context, obj)
            except _ERRORS:
                skip = ('无法确认全部骨骼状态', 'Cannot confirm all bone states')
        if not skip:
            targets.append((obj, collection, obj.use_fake_user, selected, obj == active))
        rows.append((obj.name_full, collection.name_full if collection else '', selected,
                     obj == active, skip))
        details.append((layer._id(obj), layer._id(obj.data), layer._id(collection),
                        obj.users, obj.use_fake_user, obj.data.users if obj.data else 0, bones))
    rows.sort(key=lambda row: (bool(row[4]), row[0].casefold(), row[0]))
    stamp = (source, context.scene.frame_current, context.scene.frame_subframe,
             layer._id(active), tuple(details), tuple(rows))
    return stamp, targets, tuple(rows)


def _apply(operator, context, targets):
    # No operator-wide selection override. RNA unlink removes one collection link and
    # preserves the Object ID. Protect every ID before releasing the first real user.
    attempted = []
    try:
        for obj, _collection, fake, _selected, _active in targets:
            if not fake:
                obj.use_fake_user = True
            if not obj.use_fake_user or obj.users != 2:
                raise ValueError
        for entry in targets:
            obj, collection = entry[:2]
            attempted.append(entry)
            collection.objects.unlink(obj)
            if obj.users != 1 or not obj.use_fake_user:
                raise ValueError
        return {'FINISHED'}
    except _ERRORS:
        restore_undo = False
        for obj, collection, _fake, selected, active in reversed(attempted):
            try:
                if obj.name not in collection.objects:
                    # Re-linking cannot guarantee original order or per-link settings.
                    restore_undo = True
                    collection.objects.link(obj)
                    if selected:
                        obj.select_set(True, view_layer=context.view_layer)
                    if active:
                        context.view_layer.objects.active = obj
            except _ERRORS:
                restore_undo = True
        for obj, collection, fake, _selected, _active in targets:
            try:
                if not fake and obj.use_fake_user and obj.name in collection.objects:
                    obj.use_fake_user = False
                if obj.use_fake_user != fake or obj.users != 1 + int(fake):
                    restore_undo = True
            except _ERRORS:
                restore_undo = True
        if restore_undo:
            operator.report({'WARNING'}, layer._text(context, '操作中断，请撤销以恢复完整归属和顺序',
                                                      'Interrupted. Undo to restore membership and order.'))
            return {'FINISHED'}
        operator.report({'WARNING'}, layer._text(context, *_STALE))
        return {'CANCELLED'}


class OBJECT_OT_axismeld_type_unlink(bpy.types.Operator):
    bl_idname = 'object.axismeld_type_unlink'
    bl_label = 'Remove Objects from Scene'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    confirmed: BoolProperty(default=False, options={'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._source = menubar_runtime.source_token(context)
            if not menubar_runtime._from_token(context, self._source, True):
                return {'CANCELLED'}
            self._signature, objects, self._rows = _plan(context, self.command)
            if not self._rows:
                self.report({'INFO'}, layer._text(context, '当前视图层没有此类物体',
                                                  'No objects of this type in this view layer'))
                return {'CANCELLED'}
            self._count = len(objects)
            self._name = context.scene.name + ' / ' + context.view_layer.name
            self.page = 1
            self.confirmed = False
            _type, zh, en = _TYPES[self.command]
            return context.window_manager.invoke_props_dialog(
                self, width=630, translate=False,
                title=layer._text(context, f'从场景移出{zh}', f'Remove {en} from Scene'),
                confirm_text=layer._text(context, '移出', 'Remove') if objects
                else layer._text(context, '关闭', 'Close'))
        except _ERRORS:
            self.report({'WARNING'}, layer._text(context, *_STALE))
            return {'CANCELLED'}

    def draw(self, context):
        layout = self.layout
        text = layer._text
        total = len(self._rows)
        pages = (total + _PAGE - 1) // _PAGE
        page = min(self.page, pages)
        layout.label(text=self._name, icon='RENDERLAYERS', translate=False)
        layout.label(text=text(context, '移出后影响同场景所有视图层及渲染。启用物体伪用户以保留数据。',
                               'Affects all layers and rendering in this scene. Fake User keeps object data.'),
                     icon='ERROR', translate=False)
        layout.label(text=text(context, '包括未选物体。移出的物体退出选择，若为活动项则清空活动项。',
                               'Includes unselected objects. Removed objects lose selection and active status.'),
                     translate=False)
        if self.command == JOINTS:
            layout.label(text=text(context, '只移出完整骨架，保留全部骨骼。任一骨骼受保护则跳过整架。',
                                   'Keep all bones. One protected bone skips the entire armature.'),
                         icon='ARMATURE_DATA', translate=False)
        header = layout.row()
        skip = total - self._count
        header.label(text=text(context, f'移出 {self._count} 个，跳过 {skip} 个',
                               f'Remove {self._count}, skip {skip}'), translate=False)
        if pages > 1:
            header.prop(self, 'page', text=text(context, f'页（共 {pages} 页）', f'Page of {pages}'),
                        translate=False)
        box = layout.box()
        for name, collection, selected, active, reason in self._rows[(page - 1) * _PAGE:page * _PAGE]:
            row = box.split(factor=0.51)
            row.label(text=name, icon='CANCEL' if reason else 'CHECKMARK', translate=False)
            status = []
            if active:
                status.append(text(context, '活动', 'Active'))
            if selected:
                status.append(text(context, '已选', 'Selected'))
            if collection:
                status.append(collection)
            row.label(text=' · '.join(status), translate=False)
            if reason:
                box.label(text=text(context, *reason), icon='INFO', translate=False)
        if self._count:
            layout.prop(self, 'confirmed', text=text(context, '确认从场景移出所有页中勾选的物体',
                                                     'Remove checked objects on all pages from this scene'),
                        translate=False)

    def execute(self, context):
        signature = getattr(self, '_signature', None)
        self._signature = None
        if not signature or not self._count:
            return {'CANCELLED'}
        if not self.confirmed:
            self.report({'WARNING'}, layer._text(context, '未确认移出', 'Removal was not confirmed'))
            return {'CANCELLED'}
        try:
            source = menubar_runtime._from_token(context, self._source, True)
            if source:
                with menubar_runtime._override(source):
                    current, objects, _rows = _plan(bpy.context, self.command)
                    if objects and current == signature:
                        return _apply(self, bpy.context, objects)
        except _ERRORS:
            pass
        self.report({'WARNING'}, layer._text(context, *_STALE))
        return {'CANCELLED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_type_unlink('INVOKE_DEFAULT', True, command=command)


classes = (OBJECT_OT_axismeld_type_unlink,)
