# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed stroke changes on the already active Essentials Draw only."""

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, FloatProperty, IntProperty, StringProperty

from . import sculpt_brushes
from .custom_axis import text
from .translations import iface


_FIELDS = ('stroke_method', 'use_edge_to_edge', 'spacing', 'jitter_unit', 'jitter')
_history = {}


@persistent
def _clear(_):
    _history.clear()


def _brush(context):
    if not sculpt_brushes.active(context, 'sculpt.sculpt'):
        return None
    brush = context.tool_settings.sculpt.brush
    if (not brush.is_editable or brush.override_library or getattr(brush, 'animation_data', None) or
            any(brush.is_property_readonly(field) for field in _FIELDS)):
        return None
    return brush


def _snapshot(context, command):
    from .menubar_runtime import source_token

    brush = _brush(context)
    token = source_token(context)
    if not brush or not token:
        return None
    obj = context.sculpt_object
    uid = (brush.session_uid, brush.as_pointer())
    current = tuple(getattr(brush, field) for field in _FIELDS)
    saved = _history.get(uid)
    if saved and saved[1] != current:
        _history.pop(uid)
        saved = None
    return (command, token, context.workspace.session_uid, obj.session_uid, obj.data.session_uid,
            uid, current, saved)


def _write(brush, old, new):
    written = []
    try:
        for field, before, after in zip(_FIELDS, old, new):
            if before != after:
                written.append((field, before))
                setattr(brush, field, after)
                if getattr(brush, field) != after:
                    raise ValueError(field)
    except (AttributeError, ValueError, RuntimeError, TypeError, ReferenceError):
        for field, before in reversed(written):
            setattr(brush, field, before)
        raise


class AXISMELD_OT_draw_stroke(bpy.types.Operator):
    bl_idname = 'axismeld.draw_stroke'
    bl_label = 'Draw Stroke Settings'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    spacing: IntProperty(default=25, min=1, max=1000, subtype='PERCENTAGE', options={'SKIP_SAVE'})
    jitter: FloatProperty(default=1.0, min=0.01, max=2.0, options={'SKIP_SAVE'})
    edge: BoolProperty(default=False, options={'SKIP_SAVE'})
    restore: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        if _clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(_clear)

    @classmethod
    def unregister(cls):
        _clear(None)
        if _clear in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.remove(_clear)

    @classmethod
    def poll(cls, context):
        return _brush(context) is not None

    def invoke(self, context, event):
        if self.command not in sculpt_brushes.STROKE_COMMANDS:
            return {'CANCELLED'}
        self._source = _snapshot(context, self.command)
        if not self._source:
            return {'CANCELLED'}
        self._body = self.command.removesuffix('.options')
        self._options = self.command != self._body
        if not self._options or not self.properties.is_property_set('spacing'):
            self.spacing = 120 if self._body == 'sculpt.repeat' else 25
        if not self._options:
            self.edge = False
            self.jitter = 1.0
        label = sculpt_brushes.STROKES[self._body][1]
        return context.window_manager.invoke_props_dialog(
            self, width=510, title=iface(label), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=text(context, 'Changes Essentials Draw in all views and marks it modified.',
                               '影响所有视图中的内置 Draw 笔刷，笔刷会被标记为已修改。'), icon='INFO', translate=False)
        layout.label(text=text(context, 'Keeps the current tip and texture. No stamp image is loaded.',
                               '沿用现有笔尖和纹理，不加载印章图像。'), translate=False)
        if self._source[-1]:
            layout.prop(self, 'restore', text=text(context, 'Restore original stroke settings',
                                                   '恢复本轮调整前的笔触参数'), translate=False)
            if self.restore:
                return
        column = layout.column()
        column.enabled = self._options
        if self._body == 'sculpt.imprint':
            column.prop(self, 'edge', text=text(context, 'Edge to Edge', '从边到边'), translate=False)
        else:
            column.prop(self, 'spacing', text=text(context, 'Spacing (% of diameter)', '间距（直径百分比）'),
                        translate=False)
            if self._body == 'sculpt.spray':
                column.prop(self, 'jitter', text=text(context, 'Brush-relative Jitter', '相对笔刷大小的抖动'),
                            translate=False)

    def execute(self, context):
        source = getattr(self, '_source', None)
        self._source = None
        if not source or source != _snapshot(context, self.command):
            self.report({'WARNING'}, text(context, 'Brush or source changed. Reopen the menu.',
                                          '笔刷或来源已改变，请重新打开菜单。'))
            return {'CANCELLED'}
        uid, old, saved = source[-3:]
        original = saved[0] if saved else old
        if self.restore:
            if not saved:
                return {'CANCELLED'}
            new = original
        elif self._body == 'sculpt.imprint':
            new = ('ANCHORED', self.edge, *old[2:])
        else:
            new = ('SPACE', old[1], self.spacing, 'BRUSH', self.jitter if self._body == 'sculpt.spray' else 0.0)
        if old == new:
            return {'CANCELLED'}
        try:
            _write(context.tool_settings.sculpt.brush, old, new)
        except (AttributeError, ValueError, RuntimeError, TypeError, ReferenceError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        if new == original:
            _history.pop(uid, None)
        else:
            _history[uid] = (original, new)
        return {'FINISHED'}


classes = (AXISMELD_OT_draw_stroke,)
