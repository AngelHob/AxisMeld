# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Hardware fog controls for the originating Maya viewport."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty

from . import menubar_runtime
from .commands import PRESET_NAME
from .custom_axis import text

from .viewport_actions import FOG as KEY, FOG_OPTIONS as OPTIONS

_FIELDS = ('axismeld_fog_mode', 'axismeld_fog_start', 'axismeld_fog_end',
           'axismeld_fog_density', 'axismeld_fog_color', 'axismeld_fog_enabled')
_MODES = (('LINEAR', 'Linear', '线性'), ('EXPONENTIAL', 'Exponential', '指数'),
          ('EXPONENTIAL_SQUARED', 'Exponential Squared', '指数平方'))
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)


def command_state(context, key):
    if key == KEY:
        enabled = getattr(getattr(context, 'space_data', None), 'axismeld_fog_enabled', None)
        if type(enabled) is bool:
            return 'checkbox', enabled
    return None


def available(context, key):
    from bl_ui.space_axismeld_layout import is_maya

    reason = 'Use a 3D viewport with the Maya layout and keymap'
    try:
        view = context.space_data
        if (key not in {KEY, OPTIONS} or not context.window or not context.area or
                context.area.type != 'VIEW_3D' or context.area.spaces.active != view or
                context.window.screen != context.screen or context.screen.show_fullscreen or
                context.window.scene != context.scene or context.window.view_layer != context.view_layer or
                not is_maya(context) or context.window_manager.keyconfigs.active.name != PRESET_NAME):
            return False, reason
        if not command_state(context, KEY) or view.is_property_readonly('axismeld_fog_enabled'):
            return False, 'Hardware fog is unavailable in this viewport'
        if key == KEY and view.axismeld_fog_enabled:
            return True, ''
        if view.shading.type != 'SOLID':
            return False, 'Use Solid shading in this viewport'
        if any(not hasattr(view, name) or view.is_property_readonly(name) for name in _FIELDS[:-1]):
            return False, 'Hardware fog is unavailable in this viewport'
        return True, ''
    except _ERRORS:
        return False, reason


def _values(view):
    return (view.axismeld_fog_mode, view.axismeld_fog_start, view.axismeld_fog_end,
            view.axismeld_fog_density, tuple(view.axismeld_fog_color), view.axismeld_fog_enabled)


def _valid(values):
    mode, start, end, density, color, enabled = values
    return (mode in {item[0] for item in _MODES} and type(enabled) is bool and
            all(isfinite(v) and 0 <= v <= 1_000_000 for v in (start, end)) and
            (mode != 'LINEAR' or start < end) and len(color) == 4 and
            all(isfinite(v) and 0 <= v <= 1 for v in (*color, density)))


def _snapshot(context):
    if not available(context, OPTIONS)[0]:
        return None
    view = context.space_data
    return (context.workspace.session_uid, context.screen.session_uid, context.scene.session_uid,
            view.as_pointer(), _values(view))


def _apply(view, before, after):
    changed = []
    try:
        for name, old, new in zip(_FIELDS, before, after):
            if new != old:
                changed.append((name, old))
                setattr(view, name, new)
        if _values(view) == after:
            return True
    except _ERRORS:
        pass
    for name, old in reversed(changed):
        try:
            setattr(view, name, old)
        except _ERRORS:
            continue
    return False


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    if key == OPTIONS:
        return bpy.ops.view3d.axismeld_hardware_fog_options('INVOKE_DEFAULT')
    view = context.space_data
    try:
        enabled = not view.axismeld_fog_enabled
        if enabled and not _valid(_values(view)):
            return {'CANCELLED'}
        view.axismeld_fog_enabled = enabled
        if view.axismeld_fog_enabled == enabled:
            context.area.tag_redraw()
            return {'FINISHED'}
    except _ERRORS:
        pass
    return {'CANCELLED'}


class VIEW3D_OT_axismeld_hardware_fog_options(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_hardware_fog_options'
    bl_label = 'Hardware Fog Options'
    bl_options = {'INTERNAL'}

    enabled: BoolProperty(options={'SKIP_SAVE'})
    falloff: EnumProperty(items=tuple((key, label, '') for key, label, _ in _MODES),
                          default='LINEAR', options={'SKIP_SAVE'})
    start: FloatProperty(min=0, max=1_000_000, soft_max=1000, options={'SKIP_SAVE'})
    end: FloatProperty(min=0, max=1_000_000, soft_max=1000, default=100, options={'SKIP_SAVE'})
    density: FloatProperty(min=0, max=1, default=0.1, precision=4, options={'SKIP_SAVE'})
    color: FloatVectorProperty(size=3, subtype='COLOR', min=0, max=1, default=(0.5, 0.5, 0.5),
                               options={'SKIP_SAVE'})
    alpha: FloatProperty(min=0, max=1, default=1, options={'SKIP_SAVE'})
    reset: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context, OPTIONS)[0]

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        self._before = _snapshot(context)
        if not self._source or not self._before:
            return {'CANCELLED'}
        self.falloff, self.start, self.end, self.density, color, self.enabled = self._before[-1]
        self.color, self.alpha = color[:3], color[3]
        self.reset = False
        return context.window_manager.invoke_props_dialog(
            self, width=365, title=text(context, 'Hardware Fog Options', '硬件雾选项'))

    def check(self, context):
        if self.reset:
            self.reset = False
            self.enabled = False
            self.falloff = 'LINEAR'
            self.start, self.end, self.density = 0.0, 100.0, 0.1
            self.color, self.alpha = (0.5, 0.5, 0.5), 1.0
        return True

    def draw(self, context):
        layout = self.layout
        layout.label(text=text(context, 'This viewport only · Fragment depth', '仅当前视区 · 片元深度'),
                     icon='INFO', translate=False)
        layout.prop(self, 'enabled', text=text(context, 'Enable Hardware Fog', '启用硬件雾'), translate=False)
        row = layout.row(align=True)
        for mode, en, zh in _MODES:
            row.prop_enum(self, 'falloff', mode, text=text(context, en, zh), translate=False)
        if self.falloff == 'LINEAR':
            layout.prop(self, 'start', text=text(context, 'Start', '起始距离'), translate=False)
            layout.prop(self, 'end', text=text(context, 'End', '结束距离'), translate=False)
            if self.start >= self.end:
                layout.label(text=text(context, 'End must exceed Start', '结束距离必须大于起始距离'),
                             icon='ERROR', translate=False)
        else:
            layout.prop(self, 'density', text=text(context, 'Density', '密度'), slider=True, translate=False)
        layout.prop(self, 'color', text=text(context, 'Fog Color', '雾颜色'), translate=False)
        layout.prop(self, 'alpha', text=text(context, 'Maximum Opacity', '最大不透明度'), slider=True, translate=False)
        layout.prop(self, 'reset', text=text(context, 'Restore Defaults', '恢复默认值'),
                    icon='LOOP_BACK', toggle=True, translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        after = (self.falloff, self.start, self.end, self.density, (*self.color, self.alpha), self.enabled)
        if not _valid(after):
            self.report({'WARNING'}, text(context, 'Invalid fog range or color', '雾范围或颜色无效'))
            return {'CANCELLED'}
        if source:
            with menubar_runtime._override(source):
                current = _snapshot(bpy.context)
                if current and current == getattr(self, '_before', None):
                    if _apply(bpy.context.space_data, current[-1], after):
                        source.area.tag_redraw()
                        return {'FINISHED'}
                    self.report({'WARNING'}, text(context, 'Could not apply hardware fog', '无法应用硬件雾设置'))
                    return {'CANCELLED'}
        self.report({'WARNING'}, text(context, 'Viewport or fog changed. Reopen the dialog.',
                                     '视区或雾设置已改变，请重新打开选项。'))
        return {'CANCELLED'}


classes = (VIEW3D_OT_axismeld_hardware_fog_options,)
