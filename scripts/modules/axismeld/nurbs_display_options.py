# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed native preview sampling for the active NURBS object."""

import bpy
from bpy.props import EnumProperty, IntProperty

from . import menubar_runtime
from .custom_axis import text


_LEVELS = {'HULL': 1, 'ROUGH': 4, 'MEDIUM': 12, 'FINE': 24}
_TITLES = {
    'HULL': ('Minimum NURBS Sampling', 'NURBS 最低采样'),
    'ROUGH': ('Rough NURBS Sampling', 'NURBS 粗略采样'),
    'MEDIUM': ('Medium NURBS Sampling', 'NURBS 中等采样'),
    'FINE': ('Fine NURBS Sampling', 'NURBS 精细采样'),
    'CUSTOM': ('Custom NURBS Sampling', '自定义 NURBS 采样'),
    'REPEAT': ('Apply Custom NURBS Sampling', '应用自定义 NURBS 采样'),
}
_LAST = {}
_LIMIT = 1_000_000


def _target(context):
    obj = context.active_object
    view = context.space_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            not obj or obj.type not in {'CURVE', 'SURFACE'} or obj.mode != 'OBJECT' or
            obj.modifiers or obj.constraints or not obj.select_get() or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    data = obj.data
    if (not context.scene.is_editable or data.users != 1 or data.shape_keys or
            any(block.library or block.override_library or not block.is_editable or block.animation_data
                for block in (obj, data)) or
            not 0 < len(data.splines) <= 1024 or data.is_property_readonly('resolution_u') or
            (obj.type == 'SURFACE' and data.is_property_readonly('resolution_v')) or
            (obj.type == 'CURVE' and (data.bevel_depth or data.bevel_object or data.taper_object or
                                     data.extrude or data.offset))):
        return None
    return obj


def _snapshot(context):
    obj = _target(context)
    if not obj:
        return None
    data = obj.data
    surface = obj.type == 'SURFACE'
    shape = []
    resolutions = set()
    for spline in data.splines:
        u, v = spline.point_count_u, spline.point_count_v
        if (spline.type != 'NURBS' or u < 2 or u < spline.order_u or
                (v > 1) != surface or (surface and v < spline.order_v)):
            return None
        shape.append((spline.as_pointer(), u, v, spline.order_u, spline.order_v,
                      spline.use_cyclic_u, spline.use_cyclic_v))
        resolutions.add((spline.resolution_u, spline.resolution_v if surface else 1))
        if len(resolutions) > 1:
            return None
    return (obj.session_uid, data.session_uid, obj.name, obj.type, tuple(shape),
            (data.resolution_u, data.resolution_v if surface else 1), resolutions.pop(),
            (data.render_resolution_u, data.render_resolution_v if surface else 1))


def allowed(context):
    return _snapshot(context) is not None


def _write(data, values, surface):
    # Curve RNA propagates each value to all splines. Reduce before increasing.
    axes = ('resolution_u', 'resolution_v') if surface else ('resolution_u',)
    for key, value in sorted(zip(axes, values), key=lambda item: item[1] - getattr(data, item[0])):
        setattr(data, key, value)


class CURVE_OT_axismeld_nurbs_display_options(bpy.types.Operator):
    bl_idname = 'curve.axismeld_nurbs_display_options'
    bl_label = 'NURBS Sampling Options'
    bl_options = {'INTERNAL', 'UNDO'}

    preset: EnumProperty(items=tuple((key, title[0], '') for key, title in _TITLES.items()),
                         options={'HIDDEN', 'SKIP_SAVE'})
    u: IntProperty(min=1, max=1024, soft_max=64, default=24, options={'SKIP_SAVE'})
    v: IntProperty(min=1, max=1024, soft_max=64, default=24, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        self._stamp = _snapshot(context)
        if not self._source or not self._stamp:
            return {'CANCELLED'}
        self._preset = self.preset
        self._surface = self._stamp[3] == 'SURFACE'
        self._last = _LAST.get(self._stamp[3])
        level = _LEVELS.get(self.preset)
        self.u, self.v = (level, level) if level else self._last or (24, 24)
        return context.window_manager.invoke_props_dialog(
            self, width=395, title=text(context, *_TITLES[self.preset]),
            confirm_text=text(context, 'Apply', '应用'), translate=False)

    def _values(self):
        return self.u, self.v if self._surface else 1

    def _size(self):
        u, v = self._values()
        # A curve has at most point_count_u segments, including its cyclic closing segment.
        return sum(nu * u * nv * v for _, nu, nv, *_ in self._stamp[4])

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._stamp[2], translate=False, icon='SURFACE_DATA' if self._surface else 'CURVE_DATA')
        axes = 'UV' if self._surface else 'U'
        if self.preset == 'REPEAT':
            label = (text(context, 'Last custom sampling', '上次自定义采样') if self._last else
                     text(context, 'Default sampling', '默认采样'))
            values = '  '.join(f'{axis} {n}' for axis, n in zip(axes, self._values()))
            layout.label(text=f'{label} · {values}', translate=False)
        else:
            for axis in axes:
                layout.prop(self, axis.lower(), text=text(context, f'Preview {axis}', f'预览 {axis}'),
                            translate=False)
        if self._size() > _LIMIT:
            layout.label(text=text(context, 'Reduce sampling to at most 1,000,000 points.',
                                   '请将采样数量降至 100 万点以内。'), translate=False, icon='ERROR')
        inherited = ', '.join(axis for axis, old, new, render in
                              zip(axes, self._stamp[6], self._values(), self._stamp[7])
                              if render == 0 and old != new)
        if inherited:
            layout.label(text=text(context, f'Render sampling follows preview on {inherited}.',
                                   f'渲染采样将同步变化（{inherited}）。'), icon='INFO', translate=False)

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner or self.preset != self._preset:
            return {'CANCELLED'}
        self._source = ''
        with menubar_runtime._override(owner):
            ctx = bpy.context
            if (_snapshot(ctx) != self._stamp or
                    (self.preset not in _LEVELS and self._last != _LAST.get(self._stamp[3]))):
                self.report({'WARNING'}, text(ctx, 'Sampling or target changed. Reopen the options.',
                                              '采样或目标已更改，请重新打开选项。'))
                return {'CANCELLED'}
            values = self._values()
            if self._size() > _LIMIT:
                self.report({'WARNING'}, text(ctx, 'Sampling exceeds 1,000,000 points.', '采样超过 100 万点。'))
                return {'CANCELLED'}
            previous, spline_values = self._stamp[5:7]
            if previous == spline_values == values:
                self.report({'INFO'}, text(ctx, 'Sampling is unchanged.', '采样值未变。'))
                return {'CANCELLED'}
            data = ctx.active_object.data
            try:
                _write(data, values, self._surface)
            except Exception as error:
                try:
                    _write(data, previous, self._surface)
                    if previous != spline_values:
                        for spline in data.splines:
                            spline.resolution_u = spline_values[0]
                            if self._surface:
                                spline.resolution_v = spline_values[1]
                except Exception:
                    self.report({'ERROR'}, text(ctx, 'Incomplete rollback. Undo this operation.',
                                                '回滚未完成，请撤销本次操作。'))
                    return {'FINISHED'}
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}
            if self.preset == 'CUSTOM':
                _LAST[self._stamp[3]] = values
            return {'FINISHED'}


COMMAND_POLLS = {
    **{'display.nurbs_' + key.lower() + '.options': allowed for key in _LEVELS},
    'display.nurbs_custom_smoothness': allowed,
    'display.nurbs_custom_smoothness.options': allowed,
}
classes = (CURVE_OT_axismeld_nurbs_display_options,)
