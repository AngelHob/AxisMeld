# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed Grease Pencil placement settings for the Generate menu."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty

from . import generate_draw

KEY = 'generate.make_paintable'
SUPPORTED = frozenset({'make_paintable'})
_FIELDS = ('gpencil_stroke_placement_view3d', 'gpencil_surface_offset',
           'use_gpencil_project_only_selected', 'gpencil_stroke_snap_mode')
_ERRORS = (AttributeError, ReferenceError, TypeError, RuntimeError, ValueError, OverflowError)
_previous = {}


@bpy.app.handlers.persistent
def clear(*_args):
    _previous.clear()


def _text(en, zh):
    return zh if bpy.app.translations.locale.startswith('zh') else en


def _values(settings):
    return tuple(getattr(settings, field) for field in _FIELDS)


def _valid(values):
    mode, offset, _, snap = values
    return (mode in {'SURFACE', 'STROKE', 'ORIGIN', 'CURSOR'} and isfinite(offset) and
            snap in {'NONE', 'ENDS', 'FIRST'})


def available(context, command=KEY, *, cache=None):
    from .hotbox_generate import _view

    try:
        if command != KEY and command not in SUPPORTED:
            return False, 'Unknown Generate command'
        if not _view(context) or context.window.screen != context.screen:
            return False, 'Stop playback and use the original Maya viewport'
        if context.mode != 'PAINT_GREASE_PENCIL':
            return False, 'Enter Grease Pencil Draw Mode first'
        ok, reason = generate_draw.available(context, 'paint_effects_tool')
        if not ok:
            return False, reason
        settings = context.tool_settings
        if (any(settings.is_property_readonly(field) for field in _FIELDS) or
                not _valid(_values(settings))):
            return False, 'Stroke placement is read only'
        return True, ''
    except _ERRORS:
        return False, 'Grease Pencil drawing is unavailable'


def target(context, command=KEY, *, cache=None):
    from .hotbox_generate import _target

    try:
        if not available(context, command)[0]:
            return None
        settings = context.tool_settings
        owner = (context.scene.session_uid, settings.as_pointer())
        values = _values(settings)
        record = _previous.get(owner)
        restore = record[0] if record and record[1] == values else None
        return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
                context.space_data.as_pointer(), _target(context), owner, values, restore)
    except _ERRORS:
        return None


def _assign(settings, values):
    for name, value in zip(_FIELDS, values):
        if getattr(settings, name) != value:
            setattr(settings, name, value)
    if _values(settings) != values:
        raise ValueError('Stroke placement changed')


class CURVE_OT_axismeld_surface_ink(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_ink'
    bl_label = 'Grease Pencil Surface Placement'
    bl_options = {'INTERNAL'}

    placement: EnumProperty(items=(
        ('SURFACE', 'Surface', ''), ('ORIGIN', 'Origin', ''),
        ('CURSOR', '3D Cursor', ''), ('STROKE', 'Stroke', ''),
    ), options={'SKIP_SAVE'})
    offset: FloatProperty(subtype='DISTANCE', soft_min=0, soft_max=1,
                          precision=3, options={'SKIP_SAVE'})
    selected_only: BoolProperty(options={'SKIP_SAVE'})
    snap: EnumProperty(items=(
        ('NONE', 'All Points', ''), ('ENDS', 'End Points', 'Snap to first and last points and interpolate'),
        ('FIRST', 'First Point', ''),
    ), options={'SKIP_SAVE'})
    restore: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = target(context)
        if not self._source or context.window.modal_operators:
            return {'CANCELLED'}
        _, self.offset, self.selected_only, self.snap = self._source[-2]
        self.placement = 'SURFACE'
        self.restore = False
        return context.window_manager.invoke_props_dialog(
            self, width=390, title=_text('Grease Pencil Surface Placement', '蜡笔表面投射设置'))

    def check(self, context):
        return True

    def draw(self, context):
        layout = self.layout
        layout.label(text=_text('Scene settings for new strokes only', '场景设置，仅影响新绘制的笔画'),
                     icon='INFO', translate=False)
        if self._source[-1] is not None:
            layout.prop(self, 'restore', text=_text('Restore Original Settings', '恢复原设置'), translate=False)
            if self.restore:
                placement, offset, selected, snap = self._source[-1]
                layout.label(text=_text('Original placement', '原放置方式') + ' · ' +
                             bpy.types.UILayout.enum_item_name(self, 'placement', placement), translate=False)
                if placement == 'SURFACE':
                    layout.label(text=_text('Offset', '偏移') + f'  {offset:g}', translate=False)
                    if selected:
                        layout.label(text=_text('Project Onto Selected', '仅投射到选中物体'), translate=False)
                if placement in {'SURFACE', 'STROKE'}:
                    layout.label(text=bpy.types.UILayout.enum_item_name(self, 'snap', snap), translate=False)
                return
        layout.prop(self, 'placement', text=_text('Placement', '放置方式'), translate=False)
        if self.placement == 'SURFACE':
            layout.prop(self, 'offset', text=_text('Normal Offset', '法线偏移'), translate=False)
            layout.prop(self, 'selected_only',
                        text=_text('Only Selected Objects at Draw Time', '仅投射到落笔时选中的物体'), translate=False)
            layout.label(text=_text('Misses may fall back to the origin plane', '未命中时可退回原点平面'),
                         translate=False)
        if self.placement in {'SURFACE', 'STROKE'}:
            layout.prop(self, 'snap', text=_text('Snap Points', '吸附点'), translate=False)

    def execute(self, context):
        source = getattr(self, '_source', None)
        if not source or target(context) != source:
            self.report({'WARNING'}, _text('Stroke placement source changed', '绘制来源或放置设置已改变'))
            return {'CANCELLED'}
        owner, before, original = source[-3:]
        mode = self.placement
        after = original if self.restore else (
            mode, self.offset if mode == 'SURFACE' else before[1],
            self.selected_only if mode == 'SURFACE' else before[2],
            self.snap if mode in {'SURFACE', 'STROKE'} else before[3])
        if not after or not _valid(after) or before == after:
            return {'CANCELLED'}
        settings = context.tool_settings
        try:
            _assign(settings, after)
        except _ERRORS:
            try:
                _assign(settings, before)
            except _ERRORS:
                self.report({'ERROR'}, _text('Could not restore stroke placement', '未能完整恢复笔画放置设置'))
            return {'CANCELLED'}
        if after == original:
            _previous.pop(owner, None)
        else:
            _previous[owner] = (original or before, after)
        context.area.tag_redraw()
        return {'FINISHED'}


def run(context, command=KEY, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    source = target(context, command)
    if not source:
        return {'CANCELLED'}

    def open_dialog(ctx, _token):
        if target(ctx, command) != source:
            return {'CANCELLED'}
        return bpy.ops.curve.axismeld_surface_ink('INVOKE_DEFAULT')

    return _after_hotbox_release(context, open_dialog, defer=True)


classes = (CURVE_OT_axismeld_surface_ink,)
