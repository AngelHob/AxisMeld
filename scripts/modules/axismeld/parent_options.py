# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed object parenting, preserving either world or effective local transforms."""

from math import isclose, isfinite

import bpy
from bpy.props import BoolProperty
from mathutils import Matrix

from .custom_axis import text
from .transform_options import _channels


_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)


def _plain(obj):
    if (obj.type not in {'MESH', 'EMPTY'} or obj.mode != 'OBJECT' or obj.hide_select or
            not obj.is_editable or obj.library or obj.override_library or obj.animation_data or
            obj.parent_type != 'OBJECT' or obj.parent_bone or obj.instance_type != 'NONE' or
            obj.constraints or obj.modifiers or obj.rigid_body or obj.rigid_body_constraint or
            any(obj.lock_location) or any(obj.lock_rotation) or any(obj.lock_scale) or
            obj.lock_rotation_w or min(obj.scale) <= 1e-6):
        return False
    return (tuple(obj.delta_location) == (0, 0, 0) and tuple(obj.delta_scale) == (1, 1, 1) and
            tuple(obj.delta_rotation_quaternion) == (1, 0, 0, 0) and
            tuple(obj.delta_rotation_euler) == (0, 0, 0) and
            not obj.is_property_readonly('parent') and
            all(not obj.is_property_readonly(key) and all(isfinite(v) for v in getattr(obj, key))
                for key, _ in _channels(obj)))


def _targets(context, unparent):
    active = context.active_object
    view = context.space_data
    undo = context.preferences.edit
    if (context.mode != 'OBJECT' or not active or getattr(view, 'type', None) != 'VIEW_3D' or
            view.local_view or not context.scene.is_editable or context.screen.is_animation_playing or
            context.tool_settings.use_keyframe_insert_auto or context.tool_settings.use_transform_data_origin or
            not undo.use_global_undo or not undo.undo_steps):
        return None
    objects = set(context.selected_objects)
    if active not in objects or objects != set(context.selected_editable_objects):
        return None
    if unparent:
        if not bpy.ops.object.parent_clear.poll():
            return None
        parent = None
    else:
        if active.parent or not bpy.ops.object.parent_set.poll() or not bpy.ops.object.parent_no_inverse_set.poll():
            return None
        parent = active
    children = objects - {parent}
    if not children:
        return None
    # Only root parents are eligible, so a child can never be an ancestor of its new parent.
    for obj in children:
        if obj.parent == parent or (obj.parent and (obj.parent in objects or obj.parent.parent)):
            return None
    related = objects | {obj.parent for obj in children if obj.parent}
    return parent, children, related


def _allowed(context, unparent):
    try:
        return _targets(context, unparent) is not None and _plain(context.active_object)
    except _ERRORS:
        return False


def _rows(matrix):
    return tuple(tuple(row) for row in matrix)


def _same(a, b):
    return all(isclose(x, y, rel_tol=1e-5, abs_tol=1e-5)
               for left, right in zip(a, b) for x, y in zip(left, right))


def _representable(matrix):
    return (all(isfinite(value) for row in matrix for value in row) and
            matrix.determinant() > 1e-12 and _same(matrix, Matrix.LocRotScale(*matrix.decompose())))


def _independent(scene, children, related):
    # Object.users_scene and users_collection materialize the same lists per object.
    for other in bpy.data.scenes:
        if other == scene:
            if not related.issubset(other.objects):
                return False
        elif not related.isdisjoint(other.objects):
            return False
    # Keep direct membership only. Other references, including descendants,
    # drivers and constraint consumers, disqualify a selected leaf.
    memberships = {}
    for obj, owners in bpy.data.user_map(subset=children).items():
        for owner in owners:
            if owner == scene:
                continue
            if not isinstance(owner, bpy.types.Collection):
                return False
            memberships.setdefault(owner, set()).add(obj)
    if any(not members.issubset(collection.objects) for collection, members in memberships.items()):
        return False
    instances = {obj.instance_collection for obj in bpy.data.objects if obj.instance_collection}
    return all(related.isdisjoint(collection.all_objects) for collection in instances)


def _snapshot(context, unparent, targets):
    from .menubar_runtime import source_token

    token = source_token(context)
    if not targets or not token:
        return None
    parent, children, related = targets
    layer = context.view_layer
    selected = children | {parent} if parent else children
    if selected != {obj for obj in layer.objects if obj.select_get(view_layer=layer)}:
        return None
    if not all(_plain(obj) and obj.visible_get(view_layer=layer, viewport=context.space_data)
               for obj in related):
        return None
    if not _independent(context.scene, children, related):
        return None
    if not all(_representable(obj.matrix_world) and _representable(obj.matrix_basis) for obj in related):
        return None
    states = tuple(sorted((obj.session_uid, obj.name, obj.parent.session_uid if obj.parent else 0,
                           obj.rotation_mode, tuple(tuple(getattr(obj, key)) for key, _ in _channels(obj)),
                           _rows(obj.matrix_parent_inverse), _rows(obj.matrix_world)) for obj in related))
    return (token, context.workspace.session_uid, unparent, context.active_object.session_uid,
            tuple(sorted(obj.session_uid for obj in children)), states)


def _apply(context, operator, parent, children):
    keep = operator.preserve_position
    before = {}
    desired = {}
    for obj in children:
        inverse = obj.matrix_parent_inverse.copy()
        basis = obj.matrix_basis.copy()
        local = inverse @ basis if obj.parent else basis
        world = obj.matrix_world.copy()
        if not _same(obj.parent.matrix_world @ local if obj.parent else local, world):
            return {'CANCELLED'}
        result = world if keep else (parent.matrix_world @ local if parent else local)
        if not _representable(result) or (not keep and not _representable(local)):
            operator.report({'WARNING'}, text(context, 'Cannot preserve a sheared or singular transform.',
                                               '无法保留含切变或退化的变换。'))
            return {'CANCELLED'}
        desired[obj] = result
        channels = {key: tuple(getattr(obj, key)) for key, _ in _channels(obj)}
        before[obj] = obj.parent, inverse, local, channels

    try:
        if not parent:
            status = bpy.ops.object.parent_clear(
                'EXEC_DEFAULT', False, type='CLEAR_KEEP_TRANSFORM' if keep else 'CLEAR')
        elif keep:
            status = bpy.ops.object.parent_set('EXEC_DEFAULT', False, type='OBJECT', keep_transform=True)
        else:
            status = bpy.ops.object.parent_no_inverse_set('EXEC_DEFAULT', False, keep_transform=False)
        if 'FINISHED' not in status or any(obj.parent != parent for obj in children):
            raise RuntimeError
        if not keep:
            for obj, (old, inverse, local, channels) in before.items():
                if old and not inverse.is_identity:
                    obj.matrix_basis = local
                elif parent:
                    # Blender's no-inverse command zeros location even for a free child.
                    obj.location = channels['location']
        context.view_layer.update()
        if any(not _same(obj.matrix_world, desired[obj]) for obj in children):
            raise RuntimeError
    except _ERRORS:
        try:
            for obj, (old, inverse, _, channels) in before.items():
                if obj.parent != old:
                    obj.parent = old
                obj.matrix_parent_inverse = inverse
                for key, value in channels.items():
                    setattr(obj, key, value)
            context.view_layer.update()
        except _ERRORS:
            operator.report({'ERROR'}, text(context, 'Incomplete rollback. Undo this operation.',
                                             '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        operator.report({'WARNING'}, text(context, 'Could not preserve the requested transform.',
                                           '无法保留指定变换，已取消。'))
        return {'CANCELLED'}
    return {'FINISHED'}


class OBJECT_OT_axismeld_parent_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_parent_options'
    bl_label = 'Parent Options'
    bl_options = {'INTERNAL', 'UNDO'}

    unparent: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    preserve_position: BoolProperty(default=True, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp = _snapshot(context, self.unparent, _targets(context, self.unparent))
        except _ERRORS:
            self._stamp = None
        if not self._stamp:
            self.report({'WARNING'}, text(context, 'Select unlocked static leaf objects and a root parent.',
                                           '请使用未锁定的静态叶子物体和根父级。'))
            return {'CANCELLED'}
        _, _, _, active, children, states = self._stamp
        names = {state[0]: state[1] for state in states}
        self._target = names[active]
        self._preview = tuple(names[uid] for uid in children[:4])
        self._remaining = len(children) - len(self._preview)
        title = (text(context, 'Unparent Options', '取消父级选项') if self.unparent else
                 text(context, 'Parent Options', '设置父级选项'))
        return context.window_manager.invoke_props_dialog(self, width=410, title=title, translate=False)

    def draw(self, context):
        layout = self.layout
        target = text(context, 'World', '世界') if self.unparent else self._target
        layout.label(text=f"{text(context, 'New Parent', '新父级')} · {target}", translate=False)
        for name in self._preview:
            layout.label(text=name, icon='OBJECT_DATA', translate=False)
        if self._remaining:
            layout.label(text=text(context, f'… and {self._remaining} more',
                                   f'… 另有 {self._remaining} 个物体'), translate=False)
        layout.prop(self, 'preserve_position', text=text(context, 'Preserve World Transform', '保留世界变换'),
                    translate=False)
        if not self.preserve_position:
            layout.label(text=text(context, 'Keep local transform including parent inverse. Objects may move.',
                                   '保留含父逆的局部变换。物体可能移动、旋转或缩放。'), icon='INFO', translate=False)

    def execute(self, context):
        from . import menubar_runtime
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        source = stamp and menubar_runtime._from_token(context, stamp[0], True)
        if source:
            try:
                with menubar_runtime._override(source):
                    ctx = bpy.context
                    targets = _targets(ctx, self.unparent)
                    if _snapshot(ctx, self.unparent, targets) == stamp:
                        parent, children, _ = targets
                        return _apply(ctx, self, parent, children)
            except _ERRORS:
                pass
        self.report({'WARNING'}, text(context, 'Selection or transforms changed. Confirm again.',
                                       '选择或变换已改变，请重新确认。'))
        return {'CANCELLED'}


COMMAND_POLLS = {
    'edit.parent.options': lambda context: _allowed(context, False),
    'edit.unparent.options': lambda context: _allowed(context, True),
}

classes = (OBJECT_OT_axismeld_parent_options,)
