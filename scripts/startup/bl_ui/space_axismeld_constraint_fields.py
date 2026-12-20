# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compact RNA fields for a single object constraint in the Attribute Editor."""

_COPY_AXES = {'COPY_LOCATION', 'COPY_ROTATION', 'COPY_SCALE'}
_LIMITS = {'LIMIT_LOCATION', 'LIMIT_ROTATION', 'LIMIT_SCALE'}
_OWNER_SPACE = _LIMITS | {'MAINTAIN_VOLUME'}
_BOTH_SPACES = _COPY_AXES | {'COPY_TRANSFORMS', 'TRACK_TO', 'LIMIT_DISTANCE', 'FLOOR', 'TRANSFORM'}
_TARGET = _BOTH_SPACES | {'CHILD_OF', 'DAMPED_TRACK', 'LOCKED_TRACK', 'FOLLOW_PATH', 'CLAMP_TO', 'STRETCH_TO'}
_FIELDS = {
    'COPY_LOCATION': ('use_offset',),
    'COPY_ROTATION': ('euler_order', 'mix_mode'),
    'COPY_SCALE': ('power', 'use_make_uniform', 'use_offset'),
    'COPY_TRANSFORMS': ('remove_target_shear', 'mix_mode'),
    'DAMPED_TRACK': ('track_axis',),
    'TRACK_TO': ('track_axis', 'up_axis', 'use_target_z'),
    'LOCKED_TRACK': ('track_axis', 'lock_axis'),
    'LIMIT_DISTANCE': ('distance', 'limit_mode', 'use_transform_limit'),
    'MAINTAIN_VOLUME': ('mode', 'free_axis', 'volume'),
    'FLOOR': ('offset', 'floor_location', 'use_rotation'),
    'STRETCH_TO': ('rest_length', 'bulge', 'volume', 'keep_axis'),
    'CLAMP_TO': ('main_axis', 'use_cyclic'),
    'TRANSFORM': ('use_motion_extrapolate',),
}


def _read_only(context, obj, con):
    from .space_axismeld_layout import _t

    if tuple(context.selected_objects) != (obj,):
        return _t(context, 'Select this object only', '请仅选择此物体')
    if (not obj.is_editable or obj.library or obj.override_library or obj.is_evaluated or
            context.screen.is_animation_playing or context.window_manager.is_interface_locked):
        return _t(context, 'Constraint is read-only', '约束当前只读')
    animation = obj.animation_data
    if animation and animation.drivers:
        # Mute and enabled share a flag. Do not offer the inverse of a driven property.
        prefix = con.path_from_id() + '.'
        if any(curve.data_path.startswith(prefix) for curve in animation.drivers):
            return _t(context, 'Driven constraint · read-only', '约束含驱动 · 只读')
    return ''


def _axes(layout, con, prefix, label):
    row = layout.row(align=True)
    row.use_property_split = False
    row.label(text=label, translate=False)
    for axis in 'xyz':
        row.prop(con, prefix + axis, text=axis.upper(), translate=False, toggle=True)


def _limits(layout, context, con):
    from .space_axismeld_layout import _t

    rotate = con.type == 'LIMIT_ROTATION'
    limits = layout.column(align=True)
    limits.use_property_split = False
    for axis in 'xyz':
        if rotate:
            row = limits.row(align=True)
            toggle = 'use_limit_' + axis
            row.prop(con, toggle, text=axis.upper(), translate=False)
            values = row.column(align=True)
            values.enabled = getattr(con, toggle)
        for bound, label in (('min_', _t(context, 'Min', '最小')), ('max_', _t(context, 'Max', '最大'))):
            field = bound + axis
            if not rotate:
                row = limits.row(align=True)
                row.prop(con, 'use_' + field, text='', translate=False)
                values = row.row(align=True)
                values.enabled = getattr(con, 'use_' + field)
                label = f'{label} {axis.upper()}'
            values.prop(con, field, text=label, translate=False)
    if rotate:
        layout.prop(con, 'euler_order')
        layout.prop(con, 'use_legacy_behavior')
    layout.prop(con, 'use_transform_limit')


def draw(layout, context, obj, constraint):
    """Return False for stale or non-object targets. Navigation belongs to the surrounding tab."""
    from .properties_constraint import ConstraintButtonsPanel
    from .space_axismeld_layout import _t

    con = constraint
    try:
        if (context.mode != 'OBJECT' or not obj or obj != context.active_object or
                obj != context.view_layer.objects.active or not con or con.id_data != obj or
                obj.constraints.get(con.name) != con or con.type in {'IK', 'SPLINE_IK'}):
            return False
        reason = _read_only(context, obj, con)
    except (AttributeError, ReferenceError, RuntimeError, ValueError):
        return False

    if reason:
        layout.label(text=reason, translate=False, icon='LOCKED')
    if not con.is_valid:
        layout.label(text=_t(context, 'Invalid constraint settings', '约束设置无效'),
                     translate=False, icon='ERROR')

    col = layout.column(align=True)
    col.enabled = not reason
    col.use_property_split = context.region.width / context.preferences.system.ui_scale >= 280
    col.use_property_decorate = False
    col.prop(con, 'name')
    col.prop(con, 'enabled')
    col.prop(con, 'influence', slider=True)

    kind = con.type
    if kind in _TARGET:
        # Keep the native target picker. Its standard bone row adds a keyframe decorator,
        # so expose only the subtarget search and the constraint's own fields here.
        ConstraintButtonsPanel.target_template(col, con, subtargets=False)
        if con.target and hasattr(con, 'subtarget'):
            if con.target.type == 'ARMATURE' and con.target.data:
                col.prop_search(con, 'subtarget', con.target.data, 'bones', text='Bone')
                if con.subtarget and hasattr(con, 'head_tail'):
                    col.prop(con, 'head_tail')
                    col.prop(con, 'use_bbone_shape')
            elif con.target.type in {'MESH', 'LATTICE'}:
                col.prop_search(con, 'subtarget', con.target, 'vertex_groups', text='Vertex Group')

    if kind in _COPY_AXES:
        _axes(col, con, 'use_', _t(context, 'Axis', '轴向'))
        if kind != 'COPY_SCALE':
            _axes(col, con, 'invert_', _t(context, 'Invert', '反向'))
    elif kind == 'CHILD_OF':
        _axes(col, con, 'use_location_', _t(context, 'Location', '位置'))
        _axes(col, con, 'use_rotation_', _t(context, 'Rotation', '旋转'))
        _axes(col, con, 'use_scale_', _t(context, 'Scale', '缩放'))
    elif kind in _LIMITS:
        _limits(col, context, con)
    elif kind == 'FOLLOW_PATH':
        col.prop(con, 'use_fixed_location')
        col.prop(con, 'offset_factor' if con.use_fixed_location else 'offset')
        col.prop(con, 'use_curve_radius')
        col.prop(con, 'use_curve_follow')
        if con.use_curve_follow:
            col.prop(con, 'forward_axis')
            col.prop(con, 'up_axis')

    for field in _FIELDS.get(kind, ()):
        col.prop(con, field)
    if kind == 'COPY_SCALE' and con.use_offset:
        col.prop(con, 'use_add')
    if kind in _BOTH_SPACES or kind in _OWNER_SPACE:
        ConstraintButtonsPanel.space_template(col, con, target=kind in _BOTH_SPACES, separator=False)
    return True
