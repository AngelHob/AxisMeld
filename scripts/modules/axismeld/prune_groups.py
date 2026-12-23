# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Prune the actual bound group without switching the object's active group."""

from bisect import bisect_right
from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty

from . import menubar_runtime
from .context_history import _text

TYPES = {'deform.prune_cluster': 'HOOK', 'deform.prune_lattice': 'LATTICE',
         'deform.prune_sculpt': 'CAST', 'deform.prune_wire': 'CURVE'}
_NEED = 'Select one local mesh with an enabled deformer and an unlocked, non-inverted vertex group'
_PICK = 'Make the target modifier active in Properties'
_ERRORS = (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _bound(context, kind):
    ob = context.active_object
    undo = context.preferences.edit
    if (kind not in TYPES.values() or context.mode != 'OBJECT' or not ob or ob.type != 'MESH' or
            context.view_layer.objects.active != ob or ob.mode != 'OBJECT' or ob.is_evaluated or
            ob.hide_select or not ob.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            context.screen.is_animation_playing or context.window_manager.is_interface_locked or
            tuple(context.selected_objects) != (ob,) or tuple(context.selected_editable_objects) != (ob,) or
            not undo.use_global_undo or not undo.undo_steps or ob.data.is_editmode or
            ob.data.users != 1 or not 1 <= len(ob.data.vertices) <= 250000 or
            any(id.library or id.override_library or not id.is_editable for id in (ob, ob.data, context.scene))):
        raise ValueError(_NEED)
    mods = [m for m in ob.modifiers if m.type == kind and m.show_viewport and
            (m.cast_type == 'SPHERE' if kind == 'CAST' else m.object)]
    if not mods:
        raise ValueError(_NEED)
    mod = mods[0] if len(mods) == 1 else ob.modifiers.active
    if mod not in mods:
        raise ValueError(_PICK)
    group = ob.vertex_groups.get(mod.vertex_group) if mod.vertex_group else None
    if not group or group.lock_weight or mod.invert_vertex_group:
        raise ValueError(_NEED)
    return ob, mod, group


def available(context, command):
    try:
        _bound(context, TYPES[command])
        return True, ''
    except ValueError as exc:
        return False, str(exc)
    except _ERRORS:
        return False, _NEED


def _read(context, kind):
    ob, mod, group = _bound(context, kind)
    if len(ob.users_scene) != 1 or ob.users_scene[0] != context.scene:
        raise ValueError(_NEED)
    index = group.index
    weights = []
    for v in ob.data.vertices:
        for entry in v.groups:
            if entry.group == index:
                w = entry.weight
                if v.hide or not isfinite(w) or not 0 <= w <= 1:
                    raise ValueError
                weights.append((w, v.index))
                break
    weights.sort()
    target = mod.object
    stamp = (ob.session_uid, ob.data.session_uid, mod.persistent_uid, mod.name, ob.name,
             target.session_uid if target else 0, index, group.name, len(ob.data.vertices))
    return group, stamp, weights


class OBJECT_OT_axismeld_prune_bound_weights(bpy.types.Operator):
    bl_idname = 'object.axismeld_prune_bound_weights'
    bl_label = 'Prune Deformer Weights'
    bl_options = {'INTERNAL', 'UNDO'}

    kind: EnumProperty(items=tuple((value, value, '') for value in TYPES.values()),
                       options={'HIDDEN', 'SKIP_SAVE'})
    limit: FloatProperty(min=0, max=0.1, default=0, precision=5, options={'SKIP_SAVE'})

    def _count(self):
        return bisect_right(self._weights, (self.limit, self._stamp[-1]))

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            _, self._stamp, self._weights = _read(context, self.kind)
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Use a mesh in one scene with all group members visible.',
                                           '请使用仅属于一个场景且组成员全部可见的网格。'))
            return {'CANCELLED'}
        if not self._weights or self._weights[0][0] > 0.1:
            self.report({'INFO'}, _text(context, 'No weights at or below 0.1 in the bound group.',
                                        '绑定组中没有小于或等于 0.1 的权重。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=436, title=_text(context, self.bl_label, '修剪变形器权重'),
            confirm_text=_text(context, 'Prune', '修剪'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._stamp[4], icon='MESH_DATA', translate=False)
        layout.label(text=self._stamp[3] + '  →  ' + self._stamp[7], icon='GROUP_VERTEX', translate=False)
        layout.prop(self, 'limit', text=_text(context, 'Remove at or Below', '移除不超过此值的成员'), translate=False)
        count = self._count()
        layout.label(text=_text(context, 'Members to remove', '将移除的成员') +
                     f'  {count} / {len(self._weights)}', translate=False)
        if count == len(self._weights):
            layout.label(text=_text(context, 'Keep at least one member.', '至少保留一个成员。'),
                         icon='ERROR', translate=False)
        layout.label(text=_text(context, 'Affects every use of this group.', '会影响引用该组的所有功能。'),
                     icon='INFO', translate=False)

    def execute(self, context):
        origin = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not origin:
            return {'CANCELLED'}
        with menubar_runtime._override(origin):
            try:
                group, stamp, weights = _read(bpy.context, self.kind)
                if stamp != self._stamp or weights != self._weights:
                    raise ValueError
                count = self._count()
                if not 0 < count < len(weights):
                    self.report({'INFO'}, _text(context, 'Choose a non-empty subset of members.',
                                                '请选择能移除部分成员的阈值。'))
                    return {'CANCELLED'}
                group.remove([index for _, index in weights[:count]])
            except _ERRORS:
                self.report({'WARNING'}, _text(context, 'Cannot prune this group. Reopen the command.',
                                               '无法修剪该组，请重新打开命令。'))
                return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {key: (lambda context, command=key: available(context, command)[0]) for key in TYPES}
classes = (OBJECT_OT_axismeld_prune_bound_weights,)
