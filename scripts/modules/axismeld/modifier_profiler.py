# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Inspect recorded viewport modifier times without requesting a graph update."""

from hashlib import sha256
from math import isfinite

import bpy
from bpy.props import IntProperty, StringProperty

from . import menubar_runtime
from .commands import PRESET_NAME
from .custom_axis import text


KEY = 'window.modifier_profiler'
_PAGE = 8
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def target(context, key=KEY):
    obj = context.active_object
    if key == KEY and obj and obj == context.view_layer.objects.active:
        return (context.scene.session_uid, context.view_layer.as_pointer(), obj.session_uid)
    return None


def available(context, key=KEY):
    from bl_ui.space_axismeld_layout import is_maya_panel

    try:
        win = context.window
        if (key != KEY or win.workspace != context.workspace or win.screen != context.screen or
                win.scene != context.scene or win.view_layer != context.view_layer or
                context.area.type != 'VIEW_3D' or context.area.spaces.active != context.space_data or
                context.region.type != 'WINDOW' or context.window_manager.is_interface_locked or
                context.window_manager.keyconfigs.active.name != PRESET_NAME or not is_maya_panel(context)):
            return False, 'Source window is unavailable'
        if not target(context, key):
            return False, 'Choose an active object'
        return True, ''
    except _ERRORS:
        return False, 'Source window is unavailable'


def _stack(obj):
    return tuple((mod.persistent_uid, mod.type, mod.name) for mod in obj.modifiers)


def _read(context):
    obj = context.active_object
    stack = _stack(obj)
    if not stack:
        return (), text(context, 'No modifiers on this object', '该物体没有修改器')
    # ViewLayer.depsgraph only looks up an existing graph. Do not request
    # context.evaluated_depsgraph_get(), which may evaluate pending updates.
    graph = context.view_layer.depsgraph
    if (not graph or graph.mode != 'VIEWPORT' or graph.scene != context.scene or
            graph.view_layer != context.view_layer):
        return (), text(context, 'No viewport graph available', '暂无视口依赖图')
    evaluated = obj.evaluated_get(graph)
    if not evaluated or not evaluated.is_evaluated or evaluated.original != obj:
        return (), text(context, 'No evaluated copy available', '暂未取得已求值的物体副本')
    if _stack(evaluated) != stack:
        return (), text(context, 'Evaluated stack differs. Refresh after evaluation.',
                        '求值结果与当前修改器栈不一致，请在求值后刷新。')
    rows = []
    for index, mod in enumerate(evaluated.modifiers, 1):
        seconds = mod.execution_time
        enabled = mod.show_viewport and (obj.mode != 'EDIT' or mod.show_in_editmode)
        ms = 1000.0 * seconds if enabled and isfinite(seconds) and seconds > 0 else 0.0
        rows.append((ms, index, mod.name, enabled))
    rows.sort(key=lambda row: -row[0])
    return tuple(rows), ''


def _show(context, page=0, previous=''):
    obj = context.active_object
    token = menubar_runtime.source_token(context)
    if not token:
        return {'CANCELLED'}
    view = repr((context.workspace.session_uid, context.space_data.as_pointer()))
    rows, message = _read(context)
    stamp = sha256(repr((target(context), obj.name_full, obj.mode, rows)).encode()).hexdigest()
    changed = bool(previous and previous != stamp)
    pages = max(1, (len(rows) + _PAGE - 1) // _PAGE)
    page = 0 if changed else min(page, pages - 1)
    name, layer = obj.name_full, context.view_layer.name

    def draw(popup, ctx):
        ui = popup.layout
        ui.label(text=text(ctx, 'Modifier Timings · Active Object', '修改器耗时 · 活动物体'),
                 icon='MODIFIER', translate=False)
        ui.label(text=f'{name}  ·  {layer}', icon='OBJECT_DATA', translate=False)
        if changed:
            ui.label(text=text(ctx, 'Object or times changed. Showing first page.',
                               '物体或耗时已变化，已返回第一页。'), translate=False, icon='INFO')
        if message:
            ui.label(text=message, icon='INFO', translate=False)
        else:
            ui.label(text=text(ctx, 'Last viewport records (ms) · May be from earlier frames',
                               '最近视口记录（毫秒）· 可能来自先前帧'), translate=False)
            ui.label(text=text(ctx, 'Parallel times are approximate. Do not add them.',
                               '并行耗时仅供参考，不能相加。'), icon='INFO', translate=False)
            if not rows[0][0]:
                ui.label(text=text(ctx, 'No positive timings recorded', '暂无有效耗时记录'), translate=False)
            col = ui.column(align=True)
            start = page * _PAGE
            for ms, index, label, enabled in rows[start:start + _PAGE]:
                if not enabled:
                    value = text(ctx, 'Disabled', '未启用')
                elif not ms:
                    value = text(ctx, 'No data', '无数据')
                else:
                    value = '<0.001 ms' if ms < 0.001 else f'{ms:.3f} ms'
                row = col.split(factor=0.32)
                row.label(text=value, translate=False)
                row.label(text=f'{index}.  {label}', translate=False)

        buttons = ui.row(align=True)
        buttons.operator_context = 'EXEC_DEFAULT'

        def button(label, icon, dest):
            op = buttons.operator('object.axismeld_modifier_timings', text=label, icon=icon, translate=False)
            op.source, op.view = token, view
            if dest is not None:
                op.page, op.previous = dest, stamp

        button(text(ctx, 'Refresh Active Object', '刷新活动物体'), 'FILE_REFRESH', None)
        if pages > 1:
            if page:
                button('', 'TRIA_LEFT', page - 1)
            buttons.label(text=f'{page + 1} / {pages}', translate=False)
            if page + 1 < pages:
                button('', 'TRIA_RIGHT', page + 1)

    context.window_manager.popover(draw, ui_units_x=23)
    return {'FINISHED'}


def run(context, key=KEY):
    if available(context, key)[0]:
        try:
            return _show(context)
        except _ERRORS:
            pass
    return {'CANCELLED'}


class OBJECT_OT_axismeld_modifier_timings(bpy.types.Operator):
    bl_idname = 'object.axismeld_modifier_timings'
    bl_label = 'Refresh Modifier Timings'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    view: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    previous: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(min=0, options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        try:
            source = menubar_runtime._from_token(context, self.source, True)
            if source and self.view == repr((context.workspace.session_uid, source.area.spaces.active.as_pointer())):
                with menubar_runtime._override(source):
                    ctx = bpy.context
                    if available(ctx)[0]:
                        return _show(ctx, self.page, self.previous)
        except _ERRORS:
            pass
        self.report({'WARNING'}, text(context, 'Reopen from a 3D view with an active object',
                                     '请在有活动物体的 3D 视图重新打开'))
        return {'CANCELLED'}


classes = (OBJECT_OT_axismeld_modifier_timings,)
