# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Recover a missing managed Surface Deform target on an independent skin copy."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, StringProperty

from . import context_view, layer_cleanup, menubar_runtime, muscle_bind as bind, muscle_rest as rest, wire_rest
from .cleanup_selection import _text
from .translations import iface


KEY = 'deform.repair_muscle_target'
COMMANDS = frozenset((KEY,))
_PICK = 'Make a skin copy with a missing target active and select one replacement surface driver'
_PROTECT = 'Use an independent unmasked skin copy and an editable local driver'
_STALE = 'The broken binding, selection or replacement driver changed. Reopen the command.'
_TITLE = ('Repair Missing Surface Target on a New Copy', '用所选驱动面修复缺失目标（新副本）')


def _plan(ctx, command, *, full=False):
    reason = layer_cleanup._reason(ctx, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    view, skin = ctx.space_data, ctx.active_object
    selected = tuple(ctx.selected_objects)
    if (command != KEY or len(selected) != 2 or skin not in selected or
            ctx.view_layer.objects.active != skin or not view.show_object_viewport_mesh or
            not view.show_object_select_mesh or ctx.screen.is_scrubbing or bpy.app.is_job_running('RENDER')):
        raise ValueError(_PICK)
    mod = bind._binding(skin)
    driver = next(o for o in selected if o != skin)
    # is_bound alone cannot discriminate missing targets or invalid per-point data.
    if (not mod or mod.target is not None or not bind.is_proxy(driver) or bind.is_skin(driver) or
            bind.is_proxy(skin)):
        raise ValueError(_PICK)
    if (not mod.show_viewport or mod.vertex_group or mod.invert_vertex_group or mod.use_sparse_bind or
            mod.strength != 1.0 or not isfinite(mod.falloff) or
            any(slot.link != 'DATA' for slot in skin.material_slots)):
        raise ValueError(_PROTECT)
    hidden = context_view.pick_filter(ctx)
    for item in selected:
        if (not wire_rest._static(item) or item.rigid_body_constraint or item.asset_data or
                item.data.asset_data or item.data.users != 1 or item.data.is_editmode or item.hide_select or
                not item.visible_get(view_layer=ctx.view_layer, viewport=view) or (hidden and hidden(item))):
            raise ValueError(_PROTECT)
    token = menubar_runtime.source_token(ctx)
    if not token:
        raise ValueError(_STALE)
    stamp = (command, token, ctx.scene.session_uid, ctx.workspace.session_uid, ctx.view_layer.as_pointer(),
             view.as_pointer(), ctx.scene.frame_current_final, bind._identity(skin), bind._identity(driver),
             bind._tag(skin, 'S'), mod.as_pointer(), mod.persistent_uid, mod.is_bound, mod.show_render,
             mod.falloff, bind._mesh_stamp(skin.data, False))
    if full:
        pair = set(selected)
        if (not pair.issubset(context_view.selectable(ctx)) or layer_cleanup._shared(ctx, pair) or
                any(o not in pair and o.select_get(view_layer=ctx.view_layer) for o in ctx.view_layer.objects) or
                any(attr.name.startswith('.axm_') for attr in skin.data.attributes) or
                any(k != bind._TAG and k.startswith(('_axismeld_', '.axm_', 'axismeld_'))
                    for k in skin.data.keys())):
            raise ValueError(_PROTECT)
        evaluated = driver.evaluated_get(ctx.view_layer.depsgraph)
        if len(evaluated.data.vertices) > 2_000_000 or len(evaluated.data.loops) > 8_000_000:
            raise ValueError(rest._LIMIT)
        stamp += (rest._mesh(skin.data), bind._source(ctx, driver, skin, True))
    return stamp, skin, driver, mod.falloff


def available(context, command=KEY):
    try:
        _plan(context, command)
        return True, ''
    except rest._ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _PICK


def target(context, command=KEY):
    try:
        return _plan(context, command)[0]
    except rest._ERRORS:
        return None


class OBJECT_OT_axismeld_muscle_repair(bpy.types.Operator):
    bl_idname = 'object.axismeld_muscle_repair'
    bl_label = 'Repair Missing Surface Target on a New Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    confirm: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, skin, driver, self._falloff = _plan(context, self.command, full=True)
            self._names = skin.name, driver.name
        except rest._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _PICK))
            return {'CANCELLED'}
        self.confirm = False
        return context.window_manager.invoke_props_dialog(
            self, width=540, title=_text(context, *_TITLE),
            confirm_text=_text(context, 'Create Bound Copy', '创建绑定副本'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=_text(context, 'Missing target', '缺少目标') + ' · ' + self._names[0],
                     icon='ERROR', translate=False)
        layout.label(text=_text(context, 'Replacement', '替代驱动面') + ' · ' + self._names[1],
                     icon='MESH_DATA', translate=False)
        layout.label(text=_text(context, 'Original falloff', '原衰减') + f' · {self._falloff:g}', translate=False)
        layout.label(text=_text(context, 'Bind a new non-rendering copy of the base mesh in place.',
                                '在原位绑定新的底网副本，不参与渲染。'), translate=False)
        layout.label(text=_text(context, 'The original mesh and its broken modifier stay unchanged.',
                                '原网格和缺少目标的修改器保持原样。'), translate=False)
        layout.prop(self, 'confirm', text=_text(context, 'Use the selected replacement on the new copy',
                                                '使用所选驱动面绑定新副本'), translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or self.command != stamp[0] or not self.confirm:
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, stamp[1], True)
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                current, skin, driver, falloff = _plan(ctx, self.command, full=True)
                if current != stamp:
                    raise ValueError(_STALE)
                names = rest._create(ctx, rest.REBIND, skin, driver, None, falloff)
        except bind._Incomplete:
            self.report({'ERROR'}, _text(context, 'Cleanup incomplete. Undo this operation.',
                                         '清理未完成，请撤销本次操作。'))
            return {'FINISHED'}
        except rest._ERRORS as exc:
            self.report({'WARNING'}, iface(str(exc) if isinstance(exc, ValueError) else _STALE))
            return {'CANCELLED'}
        self.report({'INFO'}, names[0])
        return {'FINISHED'}


def run(context, command=KEY):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_muscle_repair('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {KEY: lambda context: available(context, KEY)[0]}
classes = (OBJECT_OT_axismeld_muscle_repair,)
