# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Additional viewport filtering for actions on captured RMB targets."""


def _camera_filter(context):
    if getattr(getattr(context, 'region_data', None), 'view_perspective', None) != 'CAMERA':
        return None
    return getattr(context.space_data, 'axismeld_camera_hidden', None)


def camera_hidden(context, obj):
    hidden = _camera_filter(context)
    return bool(hidden and hidden(obj))


def selectable(context):
    hidden = _camera_filter(context)
    objects = context.selectable_objects
    if hidden:
        return {obj for obj in objects if not hidden(obj)}
    return set(objects)
