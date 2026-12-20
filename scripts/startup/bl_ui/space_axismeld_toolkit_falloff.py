# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Modeling Toolkit controls shared with proportional editing and the Q/W/E/R menus."""

import bpy
from axismeld import menubar_runtime, soft_selection as soft, symmetry
from .space_axismeld_layout import _t, is_maya_panel


_SOFT = (soft.TOGGLE, soft.VOLUME, soft.SURFACE, soft.GLOBAL)
_PROJECTED = 'toolkit.projected'
_PAIR = ('symmetry.object', 'symmetry.topology')


def _source(context, token):
    if not is_maya_panel(context) or context.mode not in {'OBJECT', 'EDIT_MESH'}:
        return None
    source = menubar_runtime._from_token(context, token, True)
    return source if source and source.area == context.area else None


def _stamp(context):
    # A local axis and a world axis have different meanings under the same button.
    owners = ()
    if context.mode == 'EDIT_MESH':
        owners = tuple(sorted((obj.session_uid, obj.data.session_uid) for obj in context.objects_in_mode))
    return repr((context.workspace.session_uid, context.space_data.as_pointer(),
                 context.mode, owners, symmetry._world(context), soft.global_enabled(context)))


class AXISMELD_OT_toolkit_falloff(bpy.types.Operator):
    bl_idname = 'axismeld.toolkit_falloff'
    bl_label = 'Modeling Toolkit'
    bl_options = {'INTERNAL'}

    command: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    hint: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return properties.hint

    def execute(self, context):
        source = _source(context, self.token)
        if not source or self.stamp != _stamp(context):
            return {'CANCELLED'}
        if self.command == _PROJECTED and context.mode == 'EDIT_MESH':
            with menubar_runtime._override(source):
                return soft.toggle_projected(bpy.context)
        if self.command in _SOFT:
            provider = soft
        elif context.mode == 'EDIT_MESH' and self.command in symmetry.COMMANDS:
            provider = symmetry
        else:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            if not provider.available(bpy.context, self.command)[0]:
                return {'CANCELLED'}
            return provider.run(bpy.context, self.command)


def _soft_controls(layout, context, edit, button, ready, paused):
    settings = context.tool_settings
    enabled = settings.use_proportional_edit if edit else settings.use_proportional_edit_objects
    scope = soft.mesh_scope(context) if edit else soft.OBJECT
    if not edit:
        kind = _t(context, 'Object', '物体')
    elif scope == soft.GLOBAL:
        kind = _t(context, 'Global paused', '全局暂停') if paused else _t(context, 'Global', '全局')
    elif scope == soft.SURFACE:
        kind = _t(context, 'Surface', '曲面')
    elif scope is None:
        kind = _t(context, 'Projected', '投影')
    else:
        kind = _t(context, 'Volume', '体积')
    header, body = layout.panel('AXISMELD_PT_toolkit_soft', default_closed=True)
    row = header.row(align=True)
    title = _t(context, 'Soft Selection', '软选择')
    if enabled:
        title = _t(context, 'Soft', '软选择') + ' · ' + kind
    elif scope == soft.GLOBAL:
        title = _t(context, 'Soft off · Global', '软选择关 · 全局已保留')
    button(row, soft.TOGGLE, title, enabled, 'PROP_ON' if enabled else 'PROP_OFF')
    if enabled:
        curve = row.row(align=True)
        curve.enabled = ready
        curve.prop(settings, 'proportional_edit_falloff', text='', icon_only=True)
    if not body:
        return
    column = body.column(align=True)
    column.enabled = ready
    column.use_property_decorate = False
    if edit:
        row = column.row(align=True)
        button(row, soft.VOLUME, _t(context, 'Volume', '体积'), scope == soft.VOLUME)
        button(row, soft.SURFACE, _t(context, 'Surface', '曲面'), scope == soft.SURFACE)
        row = column.row(align=True)
        button(row, soft.GLOBAL, _t(context, 'Global', '全局'), scope == soft.GLOBAL)
        button(row, _PROJECTED, _t(context, 'Projected', '投影'), scope is None)
        if scope == soft.GLOBAL:
            hint = (_t(context, 'Global unavailable', '全局暂不可用') if paused else
                    _t(context, 'May affect other meshes', '变换可影响编辑外网格'))
            column.label(text=hint, icon='INFO', translate=False)
    column.prop(settings, 'proportional_distance', text=_t(context, 'Radius', '半径'), translate=False)


def _mirror_controls(layout, context, button, reading):
    world = symmetry._world(context)
    values = {key: reading[field][0] for key, field in symmetry._FIELDS.items() if field in reading}
    mixed = {key for key, flags in values.items() if symmetry._mixed(flags)}
    active = {key for key, flags in values.items() if symmetry._checked(key, flags)}
    if world:
        title = _t(context, 'World', '世界变换') + ' ' + world
    elif mixed:
        title = _t(context, 'Mixed', '混合')
    elif not reading:
        title = _t(context, 'Symmetry', '对称')
    elif _PAIR[1] in active:
        title = _t(context, 'Topology', '拓扑')
    else:
        title = _t(context, 'Object', '物体')
    header, body = layout.panel('AXISMELD_PT_toolkit_symmetry', default_closed=True)
    if reading and context.region.width >= 285 * context.preferences.system.ui_scale:
        title = _t(context, 'Symmetry', '对称') + ' · ' + title
    header.label(text=title, translate=False, icon='MOD_MIRROR')
    axes = header.row(align=True)
    for command, axis in symmetry._AXIS_KEYS.items():
        label = axis + '–' if not world and command in mixed else axis
        button(axes, command, label, world == axis if world else command in active)
    if not body:
        return
    column = body.column(align=True)
    row = column.row(align=True)
    for key in _PAIR:
        label = _t(context, *symmetry._LABELS[key])
        if not world and key in mixed:
            label += '–'
        button(row, key, label, not world and key in active)
    row = column.row(align=True)
    button(row, symmetry.WORLD, _t(context, 'World (Transform)', '世界（变换）'), bool(world))
    button(row, symmetry.OPTIONS, '', False, 'PREFERENCES')


def draw(layout, context, token, edit):
    if context.mode != ('EDIT_MESH' if edit else 'OBJECT'):
        return
    source = _source(context, token)
    if not source:
        return
    status = {}
    with menubar_runtime._override(source):
        ctx = bpy.context
        stamp = _stamp(ctx)
        for key in (_SOFT if edit else (soft.TOGGLE,)):
            ok, reason = soft.available(ctx, key)
            status[key] = ok, bpy.app.translations.pgettext_tip(reason or soft.COMMANDS[key][1])
        paused = False
        reading = {}
        if edit:
            paused = soft.global_enabled(ctx) and not soft.global_supported(ctx)
            projected = not ctx.tool_settings.use_proportional_connected
            status[_PROJECTED] = projected, _t(ctx, 'Use screen distance and exit global falloff',
                                                '按屏幕距离衰减并退出全局范围')
            cache = {}
            for identifier, key in symmetry.ROWS.items():
                if not identifier.startswith('tools.select.symmetry.'):
                    continue
                node = {'id': identifier}
                symmetry.decorate(ctx, node, cache)
                status[key] = node['enabled'], node['reason']
            reading = cache['symmetry']

    def button(row, key, label, active, icon='NONE'):
        ok, hint = status[key]
        cell = row.row(align=True)
        cell.operator_context = 'EXEC_DEFAULT'
        cell.enabled = ok
        op = cell.operator(AXISMELD_OT_toolkit_falloff.bl_idname, text=label, icon=icon,
                           translate=False, depress=active)
        op.command, op.token, op.stamp, op.hint = key, token, stamp, hint

    _soft_controls(layout, context, edit, button, status[soft.TOGGLE][0], paused)
    if edit:
        _mirror_controls(layout, context, button, reading)


classes = (AXISMELD_OT_toolkit_falloff,)
