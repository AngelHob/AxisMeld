# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Additional viewport filtering for actions on captured RMB targets."""


def _camera_filter(context):
    view = getattr(context, 'space_data', None)
    if getattr(getattr(context, 'region_data', None), 'view_perspective', None) == 'CAMERA':
        # The native camera predicate also includes target snapshots in camera view.
        return getattr(view, 'axismeld_camera_hidden', None)
    query = getattr(view, 'axismeld_target_state', None)
    if query and query():
        return getattr(view, 'axismeld_target_hidden', None)
    return None


def camera_hidden(context, obj):
    hidden = _camera_filter(context)
    return bool(hidden and hidden(obj))


def pick_filter(context):
    """Combine view visibility and per-Empty picking without changing object flags."""
    hidden = _camera_filter(context)
    view = getattr(context, 'space_data', None)
    if context.mode != 'OBJECT':
        return hidden
    images = (not getattr(view, 'axismeld_show_image_empties', True) or
              not getattr(view, 'axismeld_pick_image_empties', True))
    springs = not getattr(view, 'axismeld_pick_spring_empties', True)
    if not images and not springs:
        return hidden

    def excluded(obj):
        if hidden and hidden(obj):
            return True
        if obj.type != 'EMPTY':
            return False
        if images and obj.empty_display_type == 'IMAGE':
            return True
        if springs:
            joint = obj.rigid_body_constraint
            return bool(joint and joint.enabled and joint.type == 'GENERIC_SPRING' and
                        (joint.use_spring_x or joint.use_spring_y or joint.use_spring_z or
                         joint.use_spring_ang_x or joint.use_spring_ang_y or joint.use_spring_ang_z))
        return False

    return excluded


def selectable(context):
    hidden = pick_filter(context)
    objects = context.selectable_objects
    if hidden:
        return {obj for obj in objects if not hidden(obj)}
    return set(objects)
