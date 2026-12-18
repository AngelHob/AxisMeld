# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""View and session gesture switches. Geometric eligibility belongs to the native operator."""

DUPLICATE = 'transform.shift_duplicate'
EXTRUDE = 'transform.shift_extrude'
TWEAK = 'transform.tweak'
TRACKBALL = 'transform.free_rotate'
POSITIVE = 'transform.positive_drag'
COMMANDS = {
    EXTRUDE: ('Shift Extrude',
                'Shift-drag an axis to extrude one flat triangle or quad. Rotate clear of the face or inset without collapsing sides.'),
    TWEAK: ('Tweak Mode',
                'Hide transform handles and middle-drag the selection. Hold backtick temporarily over a mesh or empty space.'),
    TRACKBALL: ('Free Rotate',
                'Allow free rotation by dragging the blank center of the Rotate manipulator in this view.'),
    POSITIVE: ('Prevent Flip While Scaling',
                'Drag across the center without flipping. A zero scale or explicit negative input is still possible.'),
    DUPLICATE: ('Shift Duplicate',
                'Shift-drag a transform axis to duplicate a single static mesh. Materials remain shared.'),
}
_FIELDS = {
    EXTRUDE: ('window_manager', 'axismeld_shift_extrude'),
    TWEAK: ('window_manager', 'axismeld_tweak'),
    TRACKBALL: ('space_data', 'axismeld_free_rotate'),
    POSITIVE: ('space_data', 'axismeld_prevent_negative_scale'),
    DUPLICATE: ('window_manager', 'axismeld_shift_duplicate'),
}


def _owner(context, command):
    scope, field = _FIELDS[command]
    return getattr(context, scope, None), field


def available(context, command):
    if command not in _FIELDS or getattr(getattr(context, 'space_data', None), 'type', None) != 'VIEW_3D':
        return False, 'Requires a 3D View.'
    owner, field = _owner(context, command)
    if not hasattr(owner, field):
        return False, 'This gesture requires the matching AxisMeld interaction build.'
    return True, ''


def state(context, command):
    owner, field = _owner(context, command)
    return 'checkbox', bool(getattr(owner, field, False))


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    owner, field = _owner(context, command)
    setattr(owner, field, not getattr(owner, field))
    context.area.tag_redraw()
    return {'FINISHED'}
