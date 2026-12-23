# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One confirmed viewport change for the existing NURBS surface guides."""

import bpy
from bpy.props import BoolProperty, EnumProperty

from . import menubar_runtime, surface_display as surface
from .cleanup_selection import _text

COMMAND = 'display.custom_nurbs'
_ROWS = (
    ('cvs', 'Control vertices and picking', '控制点显示与拾取'),
    ('hulls', 'Control hull', '控制笼'),
    ('boundary', 'Open boundaries', '开放边界'),
    ('origin', 'U/V origin curves', 'U/V 起始线'),
    ('knots', 'Knot intersections', '节点交点'),
    ('centers', 'Patch centers', '片中心'),
)
_ERRORS = (ValueError, RuntimeError, ReferenceError, AttributeError, TypeError, IndexError, ArithmeticError)


def _groups():
    return surface._boundaries, surface._views, surface._point_views[False], surface._point_views[True]


def allowed(context):
    obj = context.active_object
    if not surface.in_maya(context) or context.mode not in {'OBJECT', 'EDIT_SURFACE'}:
        return False
    if any(surface._key(context) in group for group in _groups()):
        return True
    return bool(obj and obj.type == 'SURFACE' and
                (context.mode == 'EDIT_SURFACE' or surface._target(context)))


def _values(view, key):
    return (getattr(view, 'axismeld_surface_cvs', False), getattr(view.overlay, 'show_surface_hulls', False),
            *(key in group for group in _groups()))


def _snapshot(context):
    from .modeling_common_ops import _setting_available
    if not allowed(context):
        raise ValueError
    view, obj = context.space_data, context.active_object
    key = surface._key(context)
    values = _values(view, key)
    enabled = [_setting_available(context, name) for name in ('display.surface_cvs', 'display.surface_hulls')]
    target = surface._target(context)
    graph = context.view_layer.depsgraph
    shape = target[1] if target else None
    can_draw = bool(target and graph and context.region_data and not context.region_data.use_clip_planes)
    lines = knots = centers = False
    if can_draw:
        lines = bool(surface._lines(obj, obj.evaluated_get(graph), *shape))
        spline = surface._point_spline(obj)
        if spline is not None:
            try:
                knots = bool(surface._positions(spline, False))
                centers = bool(surface._positions(spline, True))
            except _ERRORS:
                knots = centers = False
    supported = (lines and not all(shape[2:]), lines, knots, centers)
    enabled.extend(use or old for use, old in zip(supported, values[2:]))
    owners = tuple(sorted((o.session_uid, o.data.session_uid) for o in context.objects_in_mode
                          if o.type == 'SURFACE')) if context.mode == 'EDIT_SURFACE' else ()
    identity = (key, context.mode, owners, obj.session_uid if obj else 0,
                obj.data.session_uid if obj and obj.data else 0, shape, supported)
    return identity, values, tuple(enabled)


def _write(view, key, values):
    if getattr(view, 'axismeld_surface_cvs', False) != values[0]:
        view.axismeld_surface_cvs = values[0]
    if getattr(view.overlay, 'show_surface_hulls', False) != values[1]:
        view.overlay.show_surface_hulls = values[1]
    for group, value in zip(_groups(), values[2:]):
        if value:
            group.add(key)
        else:
            group.discard(key)
    surface._listen()
    if _values(view, key) != values:
        raise RuntimeError('Cannot apply the requested surface display settings')


class CURVE_OT_axismeld_nurbs_control(bpy.types.Operator):
    bl_idname = 'curve.axismeld_nurbs_control'
    bl_label = 'Custom NURBS Surface Display'
    bl_options = {'INTERNAL'}

    choice: EnumProperty(items=(('CUSTOM', 'Custom', ''), ('ON', 'Show All', ''), ('OFF', 'Hide All', '')),
                         options={'SKIP_SAVE'})
    as_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    remember: BoolProperty(options={'SKIP_SAVE'})
    cvs: BoolProperty(options={'SKIP_SAVE'})
    hulls: BoolProperty(options={'SKIP_SAVE'})
    boundary: BoolProperty(options={'SKIP_SAVE'})
    origin: BoolProperty(options={'SKIP_SAVE'})
    knots: BoolProperty(options={'SKIP_SAVE'})
    centers: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        source = menubar_runtime._from_token(context, self._token, True)
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                self._initial = _snapshot(context)
        except _ERRORS:
            return {'CANCELLED'}
        _, values, enabled = self._initial
        if not any(enabled):
            self.report({'WARNING'}, _text(context, 'No available NURBS surface guides in this view',
                                          '当前视窗没有可用的 NURBS 曲面显示项'))
            return {'CANCELLED'}
        self.choice = 'CUSTOM'
        preset = surface.guide_presets.get(context.mode)
        self.remember = preset is not None
        for i, (prop, _, _) in enumerate(_ROWS):
            value = preset[i] if preset and enabled[i] else None
            setattr(self, prop, values[i] if value is None else value)
        if preset and not self.as_options:
            return self.execute(context)
        return context.window_manager.invoke_props_dialog(
            self, width=385, title=_text(context, 'NURBS Surface Display · This View', 'NURBS 曲面显示 · 当前视窗'),
            confirm_text=_text(context, 'Apply', '应用'), translate=False)

    def _desired(self):
        _, initial, enabled = self._initial
        result = list(initial)
        for index, (prop, _, _) in enumerate(_ROWS):
            if enabled[index]:
                result[index] = getattr(self, prop) if self.choice == 'CUSTOM' else self.choice == 'ON'
        return tuple(result)

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        for choice, en, zh in (('CUSTOM', 'Custom', '自定义'), ('ON', 'Show All', '全部显示'),
                               ('OFF', 'Hide All', '全部关闭')):
            row.prop_enum(self, 'choice', choice, text=_text(context, en, zh), translate=False)
        enabled = self._initial[2]
        values = self._desired()
        for i, (prop, en, zh) in enumerate(_ROWS):
            if i in {0, 2}:
                layout.separator()
                title = (_text(context, 'Edit Mode', '编辑模式') if i == 0 else
                         _text(context, 'Active surface guides', '活动曲面辅助显示'))
                layout.label(text=title, translate=False)
            row = layout.row()
            row.enabled = enabled[i]
            if self.choice == 'CUSTOM':
                row.prop(self, prop, text=_text(context, en, zh), translate=False)
            else:
                row.label(text=_text(context, en, zh), translate=False,
                          icon='CHECKBOX_HLT' if values[i] else 'CHECKBOX_DEHLT')
        if self.as_options:
            layout.separator()
            layout.prop(self, 'remember',
                        text=_text(context, 'Apply directly next time', '下次直接应用'), translate=False)
            layout.label(text=_text(context, 'Current mode only. Cleared on file load.',
                                    '仅当前模式，打开文件后清空。'), icon='INFO', translate=False)
        if not all(enabled):
            layout.label(text=_text(context, 'Unavailable items stay unchanged', '灰色项保持原值'),
                         icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source or not hasattr(self, '_initial'):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                if _snapshot(context) != self._initial:
                    self.report({'WARNING'}, _text(context, 'View or display settings changed', '视窗或显示设置已改变'))
                    return {'CANCELLED'}
                key = surface._key(context)
                before = self._initial[1]
                after = self._desired()
                if before != after:
                    try:
                        _write(context.space_data, key, after)
                    except _ERRORS:
                        _write(context.space_data, key, before)
                        raise
                    context.area.tag_redraw()
                elif not self.as_options:
                    return {'CANCELLED'}
                if self.as_options:
                    if self.remember:
                        surface.guide_presets[context.mode] = tuple(
                            value if enabled else None for value, enabled in zip(after, self._initial[2]))
                    else:
                        surface.guide_presets.pop(context.mode, None)
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Check surface display in the source view', '请检查来源视窗的曲面显示'))
            return {'CANCELLED'}
        return {'FINISHED'}
