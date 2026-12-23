# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicit hierarchy options for static objects. Keep the direct Group shortcuts unchanged."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from mathutils import Matrix, Vector

from .cleanup_selection import _text


def _plain(obj):
    return (obj.mode == 'OBJECT' and obj.is_editable and not obj.library and not obj.override_library
            and not obj.animation_data and not obj.constraints and not obj.rigid_body
            and obj.instance_type == 'NONE' and obj.parent_type == 'OBJECT'
            and not any(obj.lock_location) and not any(obj.lock_rotation) and not any(obj.lock_scale)
            and not obj.lock_rotation_w and not any(obj.delta_location) and not any(obj.delta_rotation_euler)
            and tuple(obj.delta_rotation_quaternion) == (1, 0, 0, 0) and tuple(obj.delta_scale) == (1, 1, 1)
            and not (obj.parent and obj.parent.type == 'CURVE' and obj.parent.data.use_path))


def _group(obj):
    return (obj.type == 'EMPTY' and obj.empty_display_type in {'GROUP', 'PLAIN_AXES'} and not obj.data
            and not obj.instance_collection and not obj.use_fake_user and not obj.keys())


def allowed(context, ungroup=False):
    view = context.space_data
    scene = context.scene
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            not scene or not scene.is_editable or scene.library or scene.override_library or
            not scene.collection.is_editable or context.screen.is_animation_playing or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps):
        return False
    selected = context.selected_objects
    return bool(selected and context.active_object in selected and
                all(_plain(obj) and (not ungroup or _group(obj)) for obj in selected))


def _ancestors(obj):
    result = []
    parent = obj.parent
    while parent:
        if parent == obj or parent in result:
            raise ValueError
        result.append(parent)
        parent = parent.parent
    return result


def _matrix(matrix):
    return tuple(map(tuple, matrix))


def _channels(obj):
    rotation = {'QUATERNION': 'rotation_quaternion', 'AXIS_ANGLE': 'rotation_axis_angle'}.get(
        obj.rotation_mode, 'rotation_euler')
    return tuple((key, tuple(getattr(obj, key))) for key in ('location', rotation, 'scale'))


def _snapshot(context, ungroup):
    if not allowed(context, ungroup):
        return None
    selected = set(context.selected_objects)
    layer = context.view_layer
    if selected != {ob for ob in layer.objects if ob.select_get(view_layer=layer)}:
        return None
    if ungroup:
        direct = {ob for ob in bpy.data.objects if ob.parent in selected}
        if {ob.parent for ob in direct} != selected or any(ob.user_of_id(ob.parent) != 1 for ob in direct):
            return None
        moving = direct - selected
        parents = {ob: next((p for p in _ancestors(ob) if p not in selected), None) for ob in moving}
        users = bpy.data.user_map(subset=selected)
        for ob in selected:
            collections = ob.users_collection
            if (len(collections) != 1 or not collections[0].is_editable or ob.users != 1 or
                    users[ob] - set(collections) - {context.scene} - {c for c in direct if c.parent == ob}):
                return None
    else:
        moving = {ob for ob in selected if selected.isdisjoint(_ancestors(ob))}
        chains = [_ancestors(ob) for ob in moving]
        common = next((p for p in chains[0] if all(p in chain for chain in chains)), None)
        parents = {ob: common for ob in moving}
    touched = selected | moving
    if not moving or not touched.issubset(context.selectable_objects):
        return None
    hierarchy = touched.union(*(set(_ancestors(ob)) for ob in touched))
    states = []
    for ob in hierarchy:
        if (not _plain(ob) or ob.users_scene != (context.scene,) or
                abs(ob.matrix_world.determinant()) <= 1e-10 or
                not all(isfinite(x) for matrix in (ob.matrix_world, ob.matrix_parent_inverse, ob.matrix_basis)
                        for row in matrix for x in row)):
            return None
        states.append((ob.session_uid, ob.name, ob.parent.session_uid if ob.parent else 0,
                       ob.rotation_mode, _channels(ob), _matrix(ob.matrix_world),
                       _matrix(ob.matrix_parent_inverse), tuple(c.session_uid for c in ob.users_collection)))
    stamp = (context.scene.session_uid, layer.as_pointer(), context.active_object.session_uid,
             ungroup, tuple(sorted(ob.session_uid for ob in selected)), tuple(sorted(states)))
    return stamp, selected, parents


def _close(a, b):
    return all(abs(x - y) <= 1e-5 for row, other in zip(a, b) for x, y in zip(row, other))


def _select(context, old, new, active):
    context.view_layer.update()
    layer = context.view_layer
    for ob in old | new:
        if ob.select_get(view_layer=layer) != (ob in new):
            ob.select_set(ob in new, view_layer=layer)
    layer.objects.active = active
    if layer.objects.active != active or set(context.selected_objects) != new:
        raise RuntimeError


def _apply(context, operator, selected, parents, *, on_group_created=None):
    from .modeling_common_ops import _matrix_has_shear
    ungroup = operator.ungroup
    name = operator.group_name
    if not ungroup and name and (
            name.strip() != name or not name.isprintable() or len(name.encode('utf-8')) > 255 or
            any(ob.name == name for ob in bpy.data.objects)):
        operator.report({'WARNING'}, _text(context, 'Choose a valid, unused group name',
                                           '请输入有效且未占用的组名'))
        return {'CANCELLED'}
    active = context.active_object
    if operator.world:
        parents = dict.fromkeys(parents)
    if ungroup and any(not parent and _matrix_has_shear(ob.matrix_world) for ob, parent in parents.items()):
        operator.report({'WARNING'}, _text(context, 'Removing this parent would lose shear',
                                           '移除该父级会丢失剪切变换'))
        return {'CANCELLED'}
    before = {ob: (ob.parent, ob.matrix_parent_inverse.copy(), _channels(ob), ob.matrix_world.copy())
              for ob in parents}
    group = None
    deleting = False
    try:
        if not ungroup:
            group_parent = next(iter(parents.values()))
            center = group_parent.matrix_world.translation.copy() if group_parent else Vector()
            if operator.pivot == 'CENTER':
                center = sum((state[3].translation for state in before.values()), Vector()) / len(before)
            group_world = Matrix.Translation(center)
            group = bpy.data.objects.new(name or 'Group', None)
            if name and group.name != name:
                raise ValueError
            group.empty_display_type = 'GROUP'
            context.scene.collection.objects.link(group)
            group.parent = group_parent
            group.matrix_parent_inverse = group_parent.matrix_world.inverted() if group_parent else Matrix.Identity(4)
            group.matrix_basis = group_world
            parents = dict.fromkeys(parents, group)
        for ob, parent in parents.items():
            old_parent, inverse, _, world = before[ob]
            old = old_parent.matrix_world @ inverse if old_parent else Matrix.Identity(4)
            ob.parent = parent
            if parent:
                target = group_world if group else parent.matrix_world
                ob.matrix_parent_inverse = target.inverted() @ old
            else:
                ob.matrix_parent_inverse = Matrix.Identity(4)
                if not _close(ob.matrix_basis, world):
                    ob.matrix_basis = world
        result = set(parents) if ungroup else {group}
        _select(context, selected, result, min(result, key=lambda ob: ob.name))
        if group and (group.parent != group_parent or not _close(group.matrix_world, group_world)):
            raise RuntimeError
        if any(ob.parent != parent or not _close(ob.matrix_world, before[ob][3])
               for ob, parent in parents.items()):
            raise RuntimeError
        if not ungroup and on_group_created is not None:
            on_group_created(group)
        if ungroup:
            # Only selected Empty parents remain in the removal set.
            deleting = True
            bpy.data.batch_remove(ids=tuple(selected))
    except Exception:
        try:
            if deleting:
                raise RuntimeError
            for ob, (parent, inverse, channels, world) in before.items():
                ob.parent = parent
                ob.matrix_parent_inverse = inverse
                for key, value in channels:
                    if tuple(getattr(ob, key)) != value:
                        setattr(ob, key, value)
            if group:
                bpy.data.objects.remove(group, do_unlink=True)
            _select(context, set(parents), selected, active)
            if any(ob.parent != state[0] or not _close(ob.matrix_world, state[3])
                   for ob, state in before.items()):
                raise RuntimeError
        except Exception:
            operator.report({'ERROR'}, _text(context, 'Incomplete rollback. Undo this operation.',
                                             '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        operator.report({'WARNING'}, _text(context, 'Could not preserve the hierarchy and world transforms',
                                           '无法保留层级与世界变换'))
        return {'CANCELLED'}
    return {'FINISHED'}


class OBJECT_OT_axismeld_group_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_group_options'
    bl_label = 'Group and Ungroup Options'
    bl_options = {'INTERNAL', 'UNDO'}

    ungroup: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    group_name: StringProperty(name='Group Name', options={'SKIP_SAVE'})
    world: BoolProperty(name='World', options={'SKIP_SAVE'})
    pivot: EnumProperty(items=(('ORIGIN', 'Parent Origin', ''), ('CENTER', 'Center of Root Origins', '')),
                        default='ORIGIN', options={'SKIP_SAVE'})

    def invoke(self, context, event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        snapshot = _snapshot(context, self.ungroup)
        if not self._source or not snapshot:
            self.report({'WARNING'}, _text(context, 'Choose local static objects or plain Empty parents without external users',
                                           '请选择本地静态物体或没有外部引用的普通坐标轴空物体组'))
            return {'CANCELLED'}
        self._stamp, selected, parents = snapshot
        self._names = tuple(sorted(ob.name for ob in selected))
        self._parent = '' if self.ungroup else getattr(next(iter(parents.values())), 'name', '')
        title = (_text(context, 'Ungroup Options', '取消分组选项') if self.ungroup else
                 _text(context, 'Group Options', '分组选项'))
        return context.window_manager.invoke_props_dialog(self, title=title, width=430, translate=False)

    def draw(self, context):
        layout = self.layout
        if self.ungroup:
            layout.label(text=_text(context, 'Remove these Empty parents', '移除以下空物体组'), translate=False)
            for name in self._names[:6]:
                layout.label(text=name, translate=False, icon='EMPTY_AXIS')
            if len(self._names) > 6:
                layout.label(text=f'… +{len(self._names) - 6}', translate=False)
        else:
            layout.prop(self, 'group_name', text=_text(context, 'Name (blank for automatic)', '名称（留空自动编号）'),
                        translate=False)
        layout.prop(self, 'world', text=_text(context, 'Place under World', '放到世界层级'), translate=False)
        if not self.world:
            if self.ungroup:
                layout.label(text=_text(context, 'Return children to the nearest surviving parent',
                                        '子项接回最近保留的父级'), translate=False)
            else:
                label = _text(context, 'Common parent', '共同父级')
                layout.label(text=f"{label} · {self._parent or _text(context, 'World', '世界')}", translate=False)
        if not self.ungroup:
            row = layout.row(align=True)
            origin = (_text(context, 'World Origin', '世界原点') if self.world or not self._parent else
                      _text(context, 'Parent Origin', '父级原点'))
            row.prop_enum(self, 'pivot', 'ORIGIN', text=origin, translate=False)
            row.prop_enum(self, 'pivot', 'CENTER', text=_text(context, 'Center of Root Origins', '根物体原点均值'),
                          translate=False)
        layout.label(text=_text(context, 'Preserve world transforms', '保持世界变换'), translate=False, icon='LOCKED')

    def execute(self, context):
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if source:
            with menubar_runtime._override(source):
                snapshot = _snapshot(bpy.context, self.ungroup)
                if snapshot and snapshot[0] == self._stamp:
                    return _apply(bpy.context, self, snapshot[1], snapshot[2])
        self.report({'WARNING'}, _text(context, 'Selection or hierarchy changed. Confirm again.',
                                       '选择或层级已改变，请重新确认。'))
        return {'CANCELLED'}


COMMAND_POLLS = {
    'edit.group.options': allowed,
    'edit.ungroup.options': lambda context: allowed(context, True),
}
classes = (OBJECT_OT_axismeld_group_options,)
