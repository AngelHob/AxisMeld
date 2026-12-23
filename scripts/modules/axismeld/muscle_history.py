# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Review a fixed selection of managed skin copies or snapshot one deformed mesh."""

from array import array

import bpy
from bpy.props import StringProperty

from . import context_view, layer_cleanup, menubar_runtime, muscle_bind as bind, wire_rest
from .cleanup_selection import _text
from .translations import iface

BATCH = 'deform.disconnect_muscle_batch'
MISSING = 'deform.clear_missing_muscles'
FREEZE = 'deform.freeze_muscle_copy'
_LABELS = {
    BATCH: ('Unbind Selected Skin Copies', '批量解除所选蒙皮副本绑定'),
    MISSING: ('Clear Missing Surface Drivers', '清理已丢失的驱动面绑定'),
    FREEZE: ('Make Static Skin Copy', '创建静态蒙皮副本'),
}
_SELECT = {
    BATCH: 'Select 2–12 independently bound skin copies without other objects',
    MISSING: 'Select 1–12 managed skin copies whose Surface Deform targets are missing',
    FREEZE: 'Select one bound skin copy with an enabled Surface Deform modifier',
}
_LIMIT = 12
_STALE = 'Skin selection or bind data changed. Reopen the command.'
_ERRORS = bind._ERRORS


def _scope(ctx, command, *, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    selected = tuple(ctx.selected_objects)
    minimum = 2 if command == BATCH else 1
    maximum = 1 if command == FREEZE else _LIMIT
    if (not minimum <= len(selected) <= maximum or ctx.active_object not in selected or
            not ctx.space_data.show_object_viewport_mesh or not ctx.space_data.show_object_select_mesh):
        raise ValueError(_SELECT[command])
    # No implicit expansion to other users of a driver or to other scene objects.
    rows = []
    items = []
    excluded = context_view.pick_filter(ctx)
    for obj in selected:
        mod = bind._binding(obj)
        if (not mod or obj.hide_select or (excluded and excluded(obj)) or
                not wire_rest._static(obj) or obj.rigid_body_constraint or obj.data.users != 1 or
                obj.data.asset_data or obj.asset_data or mod.vertex_group or mod.use_sparse_bind or
                mod.invert_vertex_group or mod.strength != 1.0 or
                not obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data)):
            raise ValueError(_SELECT[command])
        goal = mod.target
        if command == MISSING:
            if goal is not None:
                raise ValueError(_SELECT[command])
        elif (not goal or not mod.is_bound or not mod.show_viewport or not bind.is_proxy(goal) or
              ctx.scene.objects.get(goal.name) != goal):
            raise ValueError(_SELECT[command])
        rows.append((bind._identity(obj), bind._tag(obj, 'S'), mod.as_pointer(), mod.is_bound,
                     mod.falloff, mod.show_viewport, mod.show_render, bind._identity(goal)))
        items.append((obj, mod))
    coords = None
    shape = ()
    if full:
        objects = set(selected)
        if (not objects.issubset(context_view.selectable(ctx)) or layer_cleanup._shared(ctx, objects)):
            raise ValueError(_SELECT[command])
        if command == FREEZE:
            obj = selected[0]
            evaluated = obj.evaluated_get(ctx.view_layer.depsgraph)
            if not evaluated.is_evaluated or evaluated.original != obj:
                raise ValueError(_STALE)
            # Only a single Surface Deform is allowed. Preserve mesh custom data and material slots.
            mesh = evaluated.data
            original = bind._mesh_stamp(obj.data, True)
            current = bind._mesh_stamp(mesh, True)
            if current[0] != original[0]:
                raise ValueError(_STALE)
            shape = (original, current)
            coords = array('f', [0]) * (3 * len(mesh.vertices))
            mesh.vertices.foreach_get('co', coords)
    stamp = (command, ctx.scene.session_uid, ctx.workspace.session_uid, ctx.view_layer.as_pointer(),
             ctx.space_data.as_pointer(), ctx.scene.frame_current_final, ctx.active_object.session_uid,
             tuple(rows), shape)
    return stamp, items, coords


def available(context, command):
    if command not in _LABELS:
        return False, _STALE
    try:
        _scope(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _SELECT[command]


def _freeze(ctx, obj, coords):
    duplicate = None
    data = obj.data.copy()
    try:
        data.use_fake_user = False
        data.vertices.foreach_set('co', coords)
        data.update()
        duplicate = obj.copy()
        duplicate.use_fake_user = False
        duplicate.data = data
        duplicate.modifiers.remove(bind._binding(duplicate))
        del duplicate[bind._TAG]
        del data[bind._TAG]
        duplicate.name = data.name = obj.name + ' · Static'
        duplicate.hide_render = True
        ctx.scene.collection.objects.link(duplicate)
        ctx.view_layer.update()
        if duplicate not in context_view.selectable(ctx):
            raise ValueError(_STALE)
    except Exception:
        try:
            if duplicate is not None:
                bpy.data.objects.remove(duplicate, do_unlink=True)
            if data.users:
                raise RuntimeError
            bpy.data.meshes.remove(data)
        except _ERRORS:
            raise bind._Incomplete
        raise


class OBJECT_OT_axismeld_muscle_history(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_history'
    bl_label = 'Review Skin Copy Bindings'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token or self.command not in _LABELS:
            return {'CANCELLED'}
        try:
            self._stamp, items, _coords = _scope(context, self.command, full=True)
            self._rows = tuple((obj.name, mod.target.name if mod.target else '') for obj, mod in items)
        except _ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=520, title=_text(context, *_LABELS[self.command]), translate=False)

    def draw(self, context):
        col = self.layout.column()
        for name, target in self._rows:
            row = col.row()
            row.label(text=name, icon='MESH_DATA', translate=False)
            row.label(text=target or _text(context, 'No target', '目标缺失'),
                      icon='SURFACE_DATA' if target else 'LIBRARY_DATA_BROKEN', translate=False)
        col.separator()
        if self.command == FREEZE:
            col.label(text=_text(context, 'Copy the current viewport shape. Keep the live binding on the original.',
                                 '复制当前视图形状，保留原件的实时绑定。'))
            col.label(text=_text(context, 'The new copy is excluded from rendering.', '副本不参与渲染。'))
        else:
            col.label(text=_text(context, 'Remove the listed bindings and their data. Keep all objects.',
                                 '移除所列绑定和绑定数据，保留全部物体。'), icon='ERROR')
            col.label(text=_text(context, 'Skin copies revert to their underlying mesh shape.',
                                 '蒙皮副本恢复为基础网格形状。'))

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source or self.command not in _LABELS:
            return {'CANCELLED'}
        changed = 0
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, items, coords = _scope(ctx, self.command, full=True)
                if stamp != self._stamp:
                    raise ValueError(_STALE)
                if self.command == FREEZE:
                    _freeze(ctx, items[0][0], coords)
                else:
                    for obj, mod in items:
                        obj.modifiers.remove(mod)
                        changed += 1
        except _ERRORS as exc:
            if changed or isinstance(exc, bind._Incomplete):
                self.report({'ERROR'}, _text(context, 'Incomplete edit. Undo this operation.',
                                            '操作未完整执行，请立即撤销本次操作。'))
                return {'FINISHED'}
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {key: (lambda context, k=key: available(context, k)[0]) for key in _LABELS}
classes = (OBJECT_OT_axismeld_muscle_history,)
