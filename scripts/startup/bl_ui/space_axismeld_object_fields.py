# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object node fields in the Attribute Editor. No operator depends on the current selection."""

from axismeld.channel_actions import rotation_path
from .space_axismeld_layout import _t, is_maya_panel


def _vector(layout, obj, prop, locks, label):
    layout.label(text=label, translate=False)
    values = getattr(obj, prop)
    axes = 'XYZ' if len(values) == 3 else 'AXYZ' if prop == 'rotation_axis_angle' else 'WXYZ'
    for index, axis in enumerate(axes):
        locked = (obj.lock_rotation_w if axis in 'AW' else locks['XYZ'.index(axis)])
        if len(values) == 4 and not obj.lock_rotations_4d:
            locked = any(locks)
        cell = layout.row(align=True)
        cell.enabled = not locked
        cell.prop(obj, prop, index=index, text=axis, translate=False)


def draw(layout, context, obj, *, pinned=False):
    layout.prop(obj, 'name', text='Object')
    layout.prop(obj, 'rotation_mode')
    if context.mode == 'OBJECT':
        can_edit = (obj.is_editable and not obj.library and not obj.override_library and
                    not context.screen.is_animation_playing and not context.window_manager.is_interface_locked and
                    (pinned or tuple(context.selected_objects) == (obj,)))
        header, body = layout.panel('AXISMELD_PT_attribute_local', default_closed=True)
        header.label(text=_t(context, 'Transform', '变换'), translate=False)
        if body:
            if not can_edit:
                body.label(text=_t(context, 'Read only', '只读'), translate=False, icon='LOCKED')
            col = body.column(align=True)
            col.enabled = can_edit
            _vector(col, obj, 'location', obj.lock_location, _t(context, 'Translate', '平移'))
            _vector(col, obj, rotation_path(obj), obj.lock_rotation, _t(context, 'Rotate', '旋转'))
            _vector(col, obj, 'scale', obj.lock_scale, _t(context, 'Scale', '缩放'))
        header, body = layout.panel('AXISMELD_PT_attribute_delta', default_closed=True)
        header.label(text=_t(context, 'Delta Transform', '增量变换'), translate=False)
        if body:
            col = body.column(align=True)
            col.enabled = can_edit
            _vector(col, obj, 'delta_location', obj.lock_location, _t(context, 'Translate', '平移'))
            if obj.rotation_mode != 'AXIS_ANGLE':
                _vector(col, obj, 'delta_' + rotation_path(obj), obj.lock_rotation, _t(context, 'Rotate', '旋转'))
            _vector(col, obj, 'delta_scale', obj.lock_scale, _t(context, 'Scale', '缩放'))
    layout.prop(obj, 'display_type')
    layout.prop(obj, 'color')
    layout.prop(obj, 'show_name')
    layout.prop(obj, 'show_in_front')
    if context.mode == 'OBJECT' and is_maya_panel(context):
        # Use the resolved page object even while a different object is active.
        row = layout.row(align=True)
        row.enabled = can_edit
        hide = row.row(align=True)
        hide.enabled = not obj.is_property_readonly('axismeld_hide_in_outliner')
        hide.prop(obj, 'axismeld_hide_in_outliner', text=_t(context, 'Hide in Outliner', '大纲隐藏'),
                  translate=False)
        toggle = row.row(align=True)
        toggle.enabled = not obj.is_property_readonly('axismeld_use_outliner_color')
        toggle.prop(obj, 'axismeld_use_outliner_color', text=_t(context, 'Name Color', '名称颜色'),
                    translate=False)
        swatch = row.row(align=True)
        swatch.enabled = (obj.axismeld_use_outliner_color and
                          not obj.is_property_readonly('axismeld_outliner_color'))
        swatch.ui_units_x = 1.8
        swatch.prop(obj, 'axismeld_outliner_color', text='')
    header, body = layout.panel('AXISMELD_PT_attribute_visibility', default_closed=True)
    header.label(text=_t(context, 'Visibility', '可见性'), translate=False)
    if body:
        body.prop(obj, 'hide_viewport', text=_t(context, 'Viewports', '视区'), translate=False,
                  invert_checkbox=True)
        body.prop(obj, 'hide_render', text=_t(context, 'Renders', '渲染'), translate=False,
                  invert_checkbox=True)
        body.prop(obj, 'hide_select', text=_t(context, 'Selectable', '可选择'), translate=False,
                  invert_checkbox=True)
    if context.mode == 'OBJECT':
        from . import space_axismeld_attribute_extra
        space_axismeld_attribute_extra.draw(layout, context, obj, pinned=pinned)
