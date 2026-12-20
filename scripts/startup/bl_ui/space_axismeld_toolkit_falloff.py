# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Modeling Toolkit controls shared with proportional editing and the Q/W/E/R menus."""

import bpy
from axismeld import menubar_runtime, soft_selection as soft, symmetry
from .space_axismeld_layout import _t, is_maya_panel


_SOFT = (soft.TOGGLE, soft.VOLUME, soft.SURFACE, soft.GLOBAL)
_RESET_CURVE = 'toolkit.reset_soft_curve'
_RESET_RAMP = 'toolkit.reset_soft_ramp'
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
        if self.command in {_RESET_CURVE, _RESET_RAMP} and context.mode == 'EDIT_MESH':
            with menubar_runtime._override(source):
                reset = getattr(bpy.context.space_data, 'axismeld_reset_soft_profile', None)
                if not reset or not soft.available(bpy.context, soft.TOGGLE)[0]:
                    return {'CANCELLED'}
                if reset(color=self.command == _RESET_RAMP) is False:
                    return {'CANCELLED'}
                bpy.context.area.tag_redraw()
                return {'FINISHED'}
        if self.command == _PROJECTED and context.mode == 'EDIT_MESH':
            with menubar_runtime._override(source):
                return soft.toggle_projected(bpy.context)
        if self.command in _SOFT or (self.command == soft.COLOR and context.mode == 'EDIT_MESH'):
            provider = soft
        elif context.mode == 'EDIT_MESH' and self.command in symmetry.COMMANDS:
            provider = symmetry
        else:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            if not provider.available(bpy.context, self.command)[0]:
                return {'CANCELLED'}
            return provider.run(bpy.context, self.command)


def _profiles(layout, context, source, button, status, ready):
    view = context.space_data
    if not hasattr(view, 'axismeld_soft_curve_enabled'):
        return
    reset = ready and hasattr(view, 'axismeld_reset_soft_profile')
    status[_RESET_CURVE] = reset, _t(context, 'Reset falloff from 1 to 0', '恢复从 1 降到 0 的衰减曲线')
    header, body = layout.panel('AXISMELD_PT_toolkit_curve', default_closed=True)
    header.enabled = ready
    header.prop(view, 'axismeld_soft_curve_enabled', text=_t(context, 'Custom Curve', '自定义衰减曲线'),
                translate=False)
    if body:
        body.enabled = ready
        row = body.row(align=True)
        row.label(text=_t(context, 'W/E/R drags only', '仅 W/E/R 工具拖动'), translate=False)
        button(row, _RESET_CURVE, '', False, 'LOOP_BACK')
        body.template_curve_mapping(view, 'axismeld_soft_curve', brush=True,
                                    use_negative_slope=True, show_presets=True)

    if not hasattr(view, 'axismeld_soft_ramp_enabled'):
        return
    with menubar_runtime._override(source):
        ok, hint, checked = soft.color_row(bpy.context)
    if hint == soft.COMMANDS[soft.COLOR][1] and view.axismeld_soft_ramp_enabled:
        hint = _t(context, 'Show transform weights with the custom ramp', '用自定义色带显示变换权重')
    status[soft.COLOR] = ok, bpy.app.translations.pgettext_tip(hint)
    button(layout, soft.COLOR, _t(context, 'Color Feedback', '颜色反馈'), checked, 'COLOR')
    header, body = layout.panel('AXISMELD_PT_toolkit_ramp', default_closed=True)
    header.enabled = ready
    header.prop(view, 'axismeld_soft_ramp_enabled', text=_t(context, 'Weight Ramp', '自定义权重色带'),
                translate=False)
    if body:
        body.enabled = ready
        status[_RESET_RAMP] = reset, _t(context, 'Reset weight colors', '恢复默认权重色带')
        row = body.row(align=True)
        row.label(text=_t(context, 'Low to high weight', '权重从低到高'), translate=False)
        button(row, _RESET_RAMP, '', False, 'LOOP_BACK')
        body.template_color_ramp(view, 'axismeld_soft_ramp', expand=True)


def _soft_controls(layout, context, edit, button, status, paused, source):
    ready = status[soft.TOGGLE][0]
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
        if edit and getattr(context.space_data, 'axismeld_soft_curve_enabled', False):
            curve.prop(context.space_data, 'axismeld_soft_curve_enabled', text='', icon='RNDCURVE', toggle=True)
        else:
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
    if edit:
        _profiles(body, context, source, button, status, ready)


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

    _soft_controls(layout, context, edit, button, status, paused, source)
    if edit:
        _mirror_controls(layout, context, button, reading)


classes = (AXISMELD_OT_toolkit_falloff,)
