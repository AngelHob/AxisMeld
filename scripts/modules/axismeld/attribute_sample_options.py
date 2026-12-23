# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Settings for the existing per-view scalar sample overlay."""
from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty

from . import polygon_attributes as samples, polygon_display as guides
from .custom_axis import text
from .polygon_display_keys import ATTRIBUTE_SAMPLES

COMMAND = ATTRIBUTE_SAMPLES + '.options'


def _capture(context, *, inspect=False):
    # Use the full bounded sample here so a sparse invalid subset can be adjusted.
    if (not guides.in_maya(context) or not context.region or context.region.type != 'WINDOW' or
            context.window_manager.is_interface_locked or
            any(op.bl_idname != 'VIEW3D_OT_axismeld_hotbox' for op in context.window.modal_operators)):
        return None
    try:
        key = guides._key(context)
        view = guides._views.get(key)
        data = samples._samples(context, view.attribute_owner if view else None)
        if not data:
            return None
        if not inspect:
            return True
        _, pairs, legend = data
        return (key, context.workspace.session_uid, samples.target_key(context.active_object),
                view.revision if view else 0, view.attribute_owner if view else None,
                view.sample_settings if view else samples.DEFAULT, legend,
                tuple((tuple(point), value) for point, value in pairs))
    except samples._ERRORS:
        return None


def available(context, command=COMMAND):
    return command == COMMAND and _capture(context) is not None


class UI_OT_axismeld_attribute_sample_options(bpy.types.Operator):
    bl_idname = 'ui.axismeld_attribute_sample_options'
    bl_label = 'Attribute Sample Options'
    bl_options = {'INTERNAL'}

    limit: IntProperty(min=2, max=96, default=96, options={'SKIP_SAVE'})
    size: IntProperty(min=3, max=16, default=8, options={'SKIP_SAVE'})
    mode: EnumProperty(items=(('AUTO', 'Sample Range', ''),
                              ('SYMMETRIC', 'Symmetric Around Zero', ''),
                              ('MANUAL', 'Manual', '')), options={'SKIP_SAVE'})
    low: FloatProperty(default=0.0, precision=5, options={'SKIP_SAVE'})
    high: FloatProperty(default=1.0, precision=5, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and guides.in_maya(context)

    def invoke(self, context, _event):
        from . import menubar_runtime
        self._token = menubar_runtime.source_token(context)
        self._stamp = _capture(context, inspect=True)
        if not self._token or not self._stamp:
            return {'CANCELLED'}
        settings = self._stamp[5]
        mode = samples.color_mode(context.active_object, settings)
        defaults = dict(limit=settings.limit, size=settings.size, mode=mode)
        self._boolean = self._stamp[2][5] == 'BOOLEAN'
        if mode == 'MANUAL':
            defaults.update(low=settings.bounds[0], high=settings.bounds[1])
        elif self._stamp[6][-2] < self._stamp[6][-1]:
            defaults.update(low=self._stamp[6][-2], high=self._stamp[6][-1])
        for key, value in defaults.items():
            if not self.properties.is_property_set(key):
                setattr(self, key, value)
        return context.window_manager.invoke_props_dialog(
            self, width=390, title=text(context, 'Attribute Sample Options', '属性抽样选项'),
            confirm_text=text(context, 'Apply', '应用'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.label(text=self._stamp[6][0], translate=False, icon='MESH_DATA')
        layout.prop(self, 'limit', text=text(context, 'Sample Limit', '抽样上限'), translate=False)
        layout.prop(self, 'size', text=text(context, 'Point Size', '点大小'), translate=False)
        if self._boolean:
            layout.label(text=text(context, 'Boolean range is fixed at 0–1.', '布尔范围固定为 0 至 1。'),
                         translate=False)
        else:
            layout.prop(self, 'mode', text=text(context, 'Color Range', '颜色范围'), translate=False)
            if self.mode == 'MANUAL':
                layout.prop(self, 'low', text=text(context, 'Minimum', '最小值'), translate=False)
                layout.prop(self, 'high', text=text(context, 'Maximum', '最大值'), translate=False)
        layout.label(text=text(context, 'This view only. Visibility stays unchanged.',
                               '仅当前视区，不改变显示开关。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source:
            return {'CANCELLED'}
        self._token = ''
        with menubar_runtime._override(source):
            ctx = bpy.context
            if _capture(ctx, inspect=True) != self._stamp:
                self.report({'WARNING'}, text(ctx, 'The view or attribute changed.', '视区或属性已变化。'))
                return {'CANCELLED'}
            mode = self.mode
            bounds = target = None
            if self._boolean:
                # A boolean cannot change the color settings of another numeric attribute.
                old = self._stamp[5]
                mode, bounds, target = old.mode, old.bounds, old.target
            elif mode == 'MANUAL':
                if not (isfinite(self.low) and isfinite(self.high) and self.low < self.high):
                    self.report({'WARNING'}, text(ctx, 'Minimum must be less than maximum.',
                                                 '最小值必须小于最大值。'))
                    return {'CANCELLED'}
                bounds, target = (self.low, self.high), self._stamp[2]
            settings = samples.SampleSettings(self.limit, self.size, mode, bounds, target)
            if not samples._samples(ctx, self._stamp[2][:2], settings):
                self.report({'WARNING'}, text(ctx, 'No valid samples at this limit.',
                                             '该抽样上限下没有有效样本。'))
                return {'CANCELLED'}
            view = guides._views.get(self._stamp[0]) or guides._View()
            if view.sample_settings != settings:
                view.sample_settings = settings
                view.revision += 1
                guides.commit(ctx, view)
        return {'FINISHED'}


COMMAND_POLLS = {COMMAND: available}
classes = (UI_OT_axismeld_attribute_sample_options,)
