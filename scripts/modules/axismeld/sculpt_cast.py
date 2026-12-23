# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Editable native sphere Cast with a dedicated mask and Empty controller."""

from hashlib import sha256
from math import isfinite
from uuid import uuid4

import bpy
from bpy.props import BoolProperty, FloatProperty

from . import menubar_runtime, shape_bake
from .cleanup_selection import _text
from .transfer_attributes import _topology


_COMMANDS = ('deform.sculpt', 'deform.sculpt.options')
_TAG = '_axismeld_sculpt_cast_v1'
_GROUP = 'Sphere Cast '
_MESH = 'Select one local unshared static mesh without modifiers or shape keys (up to 250,000 vertices)'
_VIEW = 'Enable Empty display, selection, overlays and extras outside local view'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, IndexError, KeyError)


def is_managed(obj, mod):
    """Recognize the binding, not exclusive ownership of its controller."""
    try:
        if (not obj or obj.type != 'MESH' or not mod or mod.id_data != obj or
                mod.type != 'CAST' or mod.cast_type != 'SPHERE'):
            return False
        ctrl = mod.object
        name = mod.vertex_group
        return bool(ctrl and ctrl.type == 'EMPTY' and ctrl.empty_display_type == 'SPHERE' and
                    name.startswith(_GROUP) and obj.vertex_groups.get(name) and
                    ctrl.get(_TAG) == f'{mod.persistent_uid}:{name}')
    except _ERRORS:
        return False


def _target(context):
    view = context.space_data
    if (getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or view.use_local_collections or
            not view.show_object_viewport_empty or not view.show_object_select_empty or
            not view.overlay.show_overlays or not view.overlay.show_extras):
        raise ValueError(_VIEW)
    obj = context.active_object
    edit = context.preferences.edit
    if (context.mode != 'OBJECT' or not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or
            obj.is_evaluated or obj.hide_select or context.view_layer.objects.active != obj or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            not edit.use_global_undo or not edit.undo_steps or obj.instance_type != 'NONE' or
            obj.parent or obj.constraints or obj.rigid_body or obj.modifiers or obj.animation_data or
            tuple(context.selected_objects) != (obj,) or tuple(context.selected_editable_objects) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        raise ValueError(_MESH)
    mesh = obj.data
    if (mesh.users != 1 or mesh.is_editmode or mesh.animation_data or mesh.shape_keys or
            not mesh.polygons or not 3 <= len(mesh.vertices) <= 250000 or
            (obj.vertex_groups and not obj.vertex_groups.active) or
            any(not item.is_editable or item.library or item.override_library
                for item in (context.scene, obj, mesh))):
        raise ValueError(_MESH)
    return obj


def available(context, command):
    if command not in _COMMANDS:
        return False, _MESH
    try:
        _target(context)
        return True, ''
    except ValueError as exc:
        return False, str(exc)
    except _ERRORS:
        return False, _MESH


def _read(context, options):
    import numpy as np

    obj = _target(context)
    mesh = obj.data
    topology = _topology(mesh)
    if topology is None or obj.users_scene != (context.scene,):
        raise ValueError
    matrix = np.asarray(obj.matrix_world, dtype=np.float64)
    coords = shape_bake._array(mesh.vertices, 'co', 3, 'float32')
    if (not np.isfinite(matrix).all() or not np.isfinite(coords).all() or
            np.linalg.cond(matrix[:3, :3]) > 1e5):
        raise ValueError
    world = coords @ matrix[:3, :3].T + matrix[:3, 3]
    center = (world.min(axis=0) + world.max(axis=0)) * 0.5
    size = float(np.linalg.norm(world - center, axis=1).max()) * 0.8
    if not 1e-5 <= size <= 1e8:
        raise ValueError

    active = obj.vertex_groups.active
    weights = None
    if options and active:
        index = active.index
        values = np.fromiter((next((g.weight for g in v.groups if g.group == index), 0.0)
                              for v in mesh.vertices), dtype=np.float32, count=len(coords))
        if np.isfinite(values).all() and values.min() >= 0 and 0 < values.max() <= 1:
            weights = values
    stamp = (context.workspace.session_uid, context.space_data.as_pointer(), obj.session_uid,
             mesh.session_uid, obj.name, topology, sha256(coords).digest(), matrix.tobytes(),
             (active.name, active.index, active.as_pointer()) if active else None,
             sha256(weights).digest() if weights is not None else None, options)
    return obj, stamp, tuple(center), size, weights


def _assign(group, count, weights):
    if weights is None:
        group.add(list(range(count)), 1.0, 'REPLACE')
        return
    # Batch equal weights without quantizing painted values.
    import numpy as np
    order = np.argsort(weights)
    sorted_weights = weights[order]
    start = int(np.searchsorted(sorted_weights, 0.0, side='right'))
    while start < count:
        value = float(sorted_weights[start])
        end = int(np.searchsorted(sorted_weights, value, side='right'))
        group.add(order[start:end].tolist(), value, 'REPLACE')
        start = end


class OBJECT_OT_axismeld_sculpt_cast(bpy.types.Operator):
    bl_idname = 'object.axismeld_sculpt_cast'
    bl_label = 'Sphere Cast with Empty Controller'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    factor: FloatProperty(subtype='FACTOR', default=0.5, min=0.001, max=1, options={'SKIP_SAVE'})
    radius: FloatProperty(subtype='DISTANCE', unit='LENGTH', min=1e-5, max=1e8, options={'SKIP_SAVE'})
    inside: BoolProperty(options={'SKIP_SAVE'})
    copy_weights: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context, _COMMANDS[0])[0]

    def invoke(self, context, _event):
        try:
            self._source = menubar_runtime.source_token(context)
            obj, self._stamp, _, size, weights = _read(context, self.show_options)
            self.radius = size
            self._group = obj.vertex_groups.active.name if weights is not None else ''
        except Exception:
            self.report({'WARNING'}, _text(context, 'Use one static mesh with all components visible in one scene.',
                                            '请使用单场景中所有组件均可见的独立静态网格。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=_text(context, self.bl_label, '球形投射与空物体控制器'),
            confirm_text=_text(context, 'Add Modifier', '添加修改器'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._stamp[4], icon='MESH_DATA', translate=False)
        layout.label(text=_text(context, 'Adds a live Cast modifier for viewport and render.',
                                '向原件添加球形投射修改器，影响视口和渲染。'), translate=False)
        layout.label(text=_text(context, 'Move or scale the new sphere Empty at the scene root.',
                                '移动或缩放场景根集合中的新球形空物体来调整效果。'), translate=False)
        if self.show_options:
            for field, en, zh in (('factor', 'Factor', '系数'), ('radius', 'Initial Radius', '初始半径'),
                                  ('inside', 'Only Inside Sphere', '仅影响球内顶点')):
                layout.prop(self, field, text=_text(context, en, zh), translate=False)
            if self._group:
                layout.prop(self, 'copy_weights', text=_text(context, 'Copy Weights From', '复制权重自') +
                            ' · ' + self._group, translate=False)
        if not (self.show_options and self.copy_weights and self._group):
            layout.label(text=_text(context, 'New vertex group with weight 1 on every vertex.',
                                    '新建独立顶点组，所有顶点初始权重为 1。'), translate=False)

    def execute(self, context):
        origin = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not origin:
            return {'CANCELLED'}
        with menubar_runtime._override(origin):
            ctx = bpy.context
            try:
                obj, stamp, center, size, weights = _read(ctx, self.show_options)
                if stamp != self._stamp:
                    raise ValueError
                radius = self.radius if self.show_options else size
                factor = self.factor if self.show_options else 0.5
                if not isfinite(radius) or not isfinite(factor):
                    raise ValueError
                if self.show_options and self.copy_weights:
                    if weights is None:
                        raise ValueError
                else:
                    weights = None
            except Exception:
                self.report({'WARNING'}, _text(ctx, 'Source changed. Reopen the command.',
                                               '来源已变化，请重新打开命令。'))
                return {'CANCELLED'}
            return self._create(ctx, obj, center, radius, factor, weights)

    def _create(self, context, obj, center, radius, factor, weights):
        groups = obj.vertex_groups
        old_index = groups.active_index if groups.active else None
        group = ctrl = mod = None
        try:
            name = _GROUP + uuid4().hex[:12]
            if groups.get(name) or obj.data.attributes.get(name):
                raise ValueError
            ctrl = bpy.data.objects.new('Sphere Cast Control', None)
            ctrl.empty_display_type = 'SPHERE'
            ctrl.empty_display_size = 1.0
            ctrl.location = center
            ctrl.scale = (radius,) * 3
            context.scene.collection.objects.link(ctrl)
            context.view_layer.update()
            if (not ctrl.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                    ctrl not in context.selectable_objects):
                raise ValueError

            group = groups.new(name=name)
            _assign(group, len(obj.data.vertices), weights)
            if old_index is not None:
                groups.active_index = old_index
            mod = obj.modifiers.new('Sphere Cast', 'CAST')
            mod.cast_type = 'SPHERE'
            mod.object = ctrl
            mod.use_transform = True
            mod.use_radius_as_size = False
            mod.size = 1.0
            mod.radius = 1.0 if self.show_options and self.inside else 0.0
            mod.factor = factor
            mod.vertex_group = group.name
            ctrl[_TAG] = f'{mod.persistent_uid}:{group.name}'
            context.view_layer.update()
            if not is_managed(obj, mod) or not mod.use_transform or mod.object != ctrl:
                raise ValueError
        except Exception:
            try:
                if mod is not None:
                    obj.modifiers.remove(mod)
                if group is not None:
                    groups.remove(group)
                    if old_index is not None:
                        groups.active_index = old_index
                if ctrl is not None:
                    bpy.data.objects.remove(ctrl, do_unlink=True)
            except Exception:
                self.report({'WARNING'}, _text(context, 'Incomplete Sphere Cast cleanup. Undo this operation.',
                                                '球形投射清理未完成，请撤销本次操作。'))
                return {'FINISHED'}
            self.report({'WARNING'}, _text(context, 'Cannot create the modifier and a selectable controller.',
                                            '无法创建修改器和可选的控制器。'))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {
    key: (lambda context, command=key: available(context, command)[0]) for key in _COMMANDS
}
classes = (OBJECT_OT_axismeld_sculpt_cast,)
