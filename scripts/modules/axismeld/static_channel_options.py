# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Constrain already-proven static channels to the source Channel Box rows."""

from . import channel_actions
from .translations import iface

NO_MATCH = 'Highlight matching static transform rows in this viewport first'
_PAGE = 8
_PREFIX = {'location': 'T', 'rotation_euler': 'R', 'scale': 'S'}


def source(context):
    from bl_ui import space_axismeld_dock as dock
    token = dock._channel_token(context)
    if not token:
        return '', (), ()
    view = dock._channel_view(context, token)
    return token, view, channel_actions.fields(context.active_object, view[2])


def filtered(affected, fields):
    result = []
    for bag, curves, _ in affected:
        keep = tuple(fc for fc in curves if (fc.data_path, fc.array_index) in fields)
        if keep:
            groups = {fc.group for fc in keep if fc.group}
            groups.difference_update(fc.group for fc in bag.fcurves if fc not in keep)
            result.append((bag, keep, len(groups)))
    return result


def preview(context, affected):
    names = {obj.animation_data.action.session_uid: obj.name for obj in context.selected_objects
             if obj.animation_data and obj.animation_data.action}
    rows = []
    for bag, curves, _ in affected:
        axes = '  '.join(_PREFIX[fc.data_path] + 'XYZ'[fc.array_index] for fc in curves)
        rows.append((names[bag.id_data.session_uid], axes))
    return tuple(rows), sum(len(c) for _, c, _ in affected), sum(n for _, _, n in affected)


def scope_changed(op, _context):
    op.confirm_static = False
    op.preview_page = 1


def draw(op, layout):
    layout.prop(op, 'use_channel_box')
    rows, count, groups = op._previews[op.use_channel_box]
    if not rows:
        layout.label(text=NO_MATCH, icon='ERROR')
        return
    layout.label(text=iface('Affected selected objects: {count}').format(count=len(rows)),
                 translate=False, icon='ERROR')
    layout.label(text=iface('Channels: {count}   Groups removed: {groups}').format(
        count=count, groups=groups), translate=False)
    layout.label(text='T: Location    R: Euler Rotation    S: Scale')
    pages = (len(rows) + _PAGE - 1) // _PAGE
    if pages > 1:
        layout.prop(op, 'preview_page', text=iface('Preview page (1–{pages})').format(pages=pages),
                    translate=False)
    if op.preview_page > pages:
        layout.label(text='Choose a valid preview page', icon='ERROR')
        return
    start = (op.preview_page - 1) * _PAGE
    box = layout.box().column(align=True)
    for name, axes in rows[start:start + _PAGE]:
        row = box.split(factor=0.45)
        row.label(text=name, translate=False)
        row.label(text=axes, translate=False)
    layout.label(text='Current values stay. The automatic action range may shrink.')
    layout.prop(op, 'confirm_static')


def confirmed(op, context, affected, fields):
    subset = filtered(affected, fields) if op.use_channel_box else affected
    if not subset:
        op.report({'WARNING'}, iface(NO_MATCH))
        return ()
    current = preview(context, subset)
    if current != op._previews[op.use_channel_box]:
        op.report({'WARNING'}, iface('Source or selection changed. Reopen the command.'))
        return ()
    if (op.preview_page - 1) * _PAGE >= len(current[0]):
        op.report({'WARNING'}, iface('Choose a valid preview page'))
        return ()
    return subset
