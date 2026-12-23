# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Archive one complete, independent stretch proxy without deleting its data."""

from math import isclose
from uuid import UUID

import bpy
from bpy.props import BoolProperty, StringProperty
from mathutils import Vector

from . import menubar_runtime, muscle_bind, muscle_stretch as stretch, type_unlink
from .cleanup_selection import _text
from .translations import iface


KEY = 'deform.unlink_muscle_stretch'
COMMANDS = frozenset((KEY,))
_PICK = 'Select only the mesh of an intact two-end stretch proxy at its original control positions'
_USED = 'Bound, modified, duplicated, shared or externally referenced proxy groups are protected'
_STALE = 'The view, selection, proxy or its users changed. Reopen the command.'
_TITLE = ('Archive Stretch Proxy and Unlink from Scene', '归档双端拉伸代理并解除场景链接')
_TAG = stretch._TAG
_ERRORS = stretch._ERRORS


def _scope(ctx, command):
    if command != KEY or ctx.screen.is_scrubbing or bpy.app.is_job_running('RENDER'):
        raise ValueError(_PICK)
    token = menubar_runtime.source_token(ctx)
    if not token:
        raise ValueError(_PICK)
    stamp, (obj, _, _) = stretch._scope(ctx, stretch.PARAMETERS)
    group = (obj, *stretch._chain(obj))
    uid = obj[_TAG]
    if (len(set(group)) != 5 or UUID(hex=uid).hex != uid or UUID(hex=uid).version != 4 or
            any(not item.hide_render or item.use_fake_user or item.use_extra_user or
                item.asset_data or item.animation_data or item.parent or item.rigid_body or
                item.rigid_body_constraint or item.motion_path or item.is_instancer or
                item.instance_collection or item.is_evaluated or set(item.keys()) != {_TAG} or
                not item.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data)
                for item in group)):
        raise ValueError(_USED)
    for item in (obj.data, group[1].data):
        if (item.asset_data or item.use_fake_user or item.use_extra_user or
                item.users != 1 or set(item.keys()) != {_TAG}):
            raise ValueError(_USED)
    return (token, stamp, ctx.scene.name, tuple(item[_TAG] for item in group)), group


def available(context, command=KEY):
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) and str(exc) in {_USED, _PICK} else _PICK


def target(context, command=KEY):
    try:
        return _scope(context, command)[0]
    except _ERRORS:
        return None


def _close(a, b):
    return all(isclose(x, y, rel_tol=1e-5, abs_tol=1e-6) for x, y in zip(a, b, strict=True))


def _rest(group):
    obj, cage, drive, first, last = group
    hook = cage.modifiers[0]
    corners = [obj.matrix_world @ Vector(p) for p in obj.bound_box]
    low = Vector(tuple(min(p[i] for p in corners) for i in range(3)))
    high = Vector(tuple(max(p[i] for p in corners) for i in range(3)))
    size, center = high - low, (low + high) * 0.5
    direction = last.location - first.location
    axis = max(range(3), key=lambda i: abs(direction[i]))
    length = size[axis]
    unit = Vector(tuple(float(i == axis) for i in range(3)))
    span = Vector(cage.data.points[-1].co) - Vector(cage.data.points[0].co)
    if not 0.001 <= length <= 1000 or not all(span):
        raise ValueError(_USED)
    expected = tuple(max(v * 1.001, length * 0.01, 0.001) / span[i] for i, v in enumerate(size))
    inverse = drive.matrix_world.inverted() @ cage.matrix_world
    if (not _close(first.location, center - unit * (length * 0.5)) or
            not _close(last.location, center + unit * (length * 0.5)) or
            not _close(cage.location, center) or not _close(cage.scale, expected) or
            not _close(drive.location, first.location) or
            not _close(drive.rotation_euler, Vector((0, 1, 0)).rotation_difference(unit).to_euler()) or
            not _close(drive.scale, (1, 1, 1)) or not _close(hook.center, (0, 0, 0)) or
            any(not _close(a, b) for a, b in zip(inverse, hook.matrix_inverse)) or
            not isclose(drive.constraints[1].rest_length, length, rel_tol=1e-5) or
            not obj.modifiers[0].show_render or not hook.show_render or
            any(o.modifiers for o in (drive, first, last)) or
            any(o.type != 'EMPTY' or o.data for o in (drive, first, last)) or
            any(o.empty_display_type != 'SPHERE' or not o.show_in_front for o in (first, last)) or
            any(not _close(o.scale, (1, 1, 1)) for o in (first, last)) or
            any(not _close(o.rotation_euler, (0, 0, 0)) for o in (first, last, cage))):
        raise ValueError(_USED)
    for o in group:
        if (o.rotation_mode != 'XYZ' or not _close(o.delta_location, (0, 0, 0)) or
                not _close(o.delta_rotation_euler, (0, 0, 0)) or not _close(o.delta_scale, (1, 1, 1)) or
                any(o.lock_location) or any(o.lock_rotation) or any(o.lock_scale)):
            raise ValueError(_USED)


def _plan(ctx, command):
    stamp, group = _scope(ctx, command)
    obj, cage, drive, first, last = group
    scene = ctx.scene
    root = scene.collection
    _rest(group)
    uid = obj[_TAG]
    # A duplicate or a retired copy with the same tag would make ownership ambiguous.
    for pool, expected in ((bpy.data.objects, set(group)), (bpy.data.meshes, {obj.data}),
                           (bpy.data.lattices, {cage.data})):
        if {item for item in pool if str(item.get(_TAG, '')).partition('.')[0] == uid} != expected:
            raise ValueError(_USED)
    members, paths, users, selected_elsewhere, counts = type_unlink._audit(ctx, group)
    if (not paths.get(root) or selected_elsewhere or
            any(s.background_set == scene for s in bpy.data.scenes) or
            any(o != obj and o.select_get(view_layer=ctx.view_layer) for o in ctx.view_layer.objects)):
        raise ValueError(_USED)
    # user_map collapses multiple pointers from the same ID. Check multiplicity too.
    parents = {cage: obj, drive: cage, first: drive, last: drive}
    for item in group:
        owner = parents.get(item)
        allowed = {scene, root}
        if owner:
            allowed.add(owner)
            if owner.user_of_id(item) != 1:
                raise ValueError(_USED)
        if (members.get(item) != root or users[item] - allowed or
                scene.user_of_id(item) != counts[item] + 1 or
                (item.data and (users[item.data] - {item} or item.user_of_id(item.data) != 1))):
            raise ValueError(_USED)
    return (stamp, muscle_bind._mesh_stamp(obj.data, True),
            tuple((o.session_uid, o.name, o.users, counts[o]) for o in group)), group


def _archive(op, ctx, group):
    root = ctx.scene.collection
    archive = None
    changed = False
    try:
        archive = bpy.data.collections.new('Archived ' + group[0].name)
        archive.use_fake_user = True
        for item in group:
            archive.objects.link(item)
        if not archive.use_fake_user or set(archive.objects) != set(group):
            raise ValueError(_USED)
        # Retain all five in the archive before removing even the first link.
        for item in reversed(group):
            root.objects.unlink(item)
            changed = True
            if root.objects.get(item.name) == item:
                raise ValueError(_USED)
        op.report({'INFO'}, _text(ctx, 'Archived in ', '已归档到 ') + archive.name)
        return {'FINISHED'}
    except Exception:
        try:
            for item in group:
                if root.objects.get(item.name) != item:
                    changed = True
                    root.objects.link(item)
            if changed:
                group[0].select_set(True, view_layer=ctx.view_layer)
                ctx.view_layer.objects.active = group[0]
            if archive is not None:
                bpy.data.collections.remove(archive, do_unlink=True)
        except _ERRORS:
            changed = True
        if changed:
            op.report({'WARNING'}, _text(ctx, 'Interrupted. Undo to restore the full group and order.',
                                         '操作中断，请撤销以恢复整组及原顺序。'))
            return {'FINISHED'}
        op.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


class OBJECT_OT_axismeld_muscle_unlink(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_unlink'
    bl_label = 'Archive Stretch Proxy and Unlink from Scene'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    confirm: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, group = _plan(context, self.command)
            self._names = tuple(o.name for o in group)
        except _ERRORS:
            self.report({'WARNING'}, iface(_USED))
            return {'CANCELLED'}
        self.confirm = False
        return context.window_manager.invoke_props_dialog(
            self, width=520, title=_text(context, *_TITLE),
            confirm_text=_text(context, 'Archive', '归档'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._stamp[0][2], icon='SCENE_DATA', translate=False)
        box = layout.box().column(align=True)
        for name, icon in zip(self._names, ('MESH_DATA', 'LATTICE_DATA', 'EMPTY_DATA', 'EMPTY_DATA', 'EMPTY_DATA')):
            box.label(text=name, icon=icon, translate=False)
        layout.label(text=_text(context, 'Unlink all five from every layer of this scene, including controls.',
                                '从本场景全部视图层解除这五件的链接，包括未选中的控制器。'),
                     icon='ERROR', translate=False)
        layout.label(text=_text(context, 'Keep current data together in a new collection with a fake user.',
                                '将当前数据保存在新建的假用户集合中。'), translate=False)
        layout.label(text=_text(context, 'Undo or link the archived collection back into the scene to restore.',
                                '可撤销，或将归档集合链接回场景恢复。'), translate=False)
        layout.prop(self, 'confirm', text=_text(context, 'Archive the entire group', '确认归档整组'), translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or not self.confirm:
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, stamp[0][0], True)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                try:
                    current, group = _plan(ctx, self.command)
                except _ERRORS:
                    current = None
                if current == stamp:
                    return _archive(self, ctx, group)
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


def run(context, command=KEY):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_unlink('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {KEY: lambda context: available(context, KEY)[0]}
classes = (OBJECT_OT_axismeld_muscle_unlink,)
