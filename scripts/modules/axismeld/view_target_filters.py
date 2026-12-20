# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Snapshot direct control objects only when the user changes a visibility switch."""

# Match the native view cache order. Keep IDs separate from the view layer Hide actions.
# Hidden bit, collector, Maya label, English and Chinese captions.
ROWS = {
    'IK_HANDLES': (1, 'IK_TARGET', 'IK Handles', 'IK Target Objects', 'IK 目标物体'),
    'CONTROLLERS': (2, 'BONE_CONTROL', 'Controllers', 'Bone Control Empties', '骨骼控制空物体'),
    'TEXTURE_PLACEMENTS': (4, 'TEXTURE_CONTROL', 'Texture Placements',
                           'Texture Coordinate Empties', '纹理坐标空物体'),
}
HINT = ('Filter objects by current relationships in this view only. '
        'Changing one of these filters refreshes all three groups.')
PLAYBLAST_HINT = ('Filter objects by current relationships for Playblast only. '
                  'Changing one of these filters refreshes all three groups.')
UNAVAILABLE = 'Use Object Mode in a main Maya viewport with Solid or Wireframe shading'
FAILED = 'The control object list changed or is too large. The previous filter was kept.'
_ERRORS = (AttributeError, LookupError, OverflowError, ReferenceError, RuntimeError, TypeError, ValueError)
_LIMIT = 1024 * 1024


def supported(context):
    from .commands import PRESET_NAME
    from bl_ui.space_axismeld_layout import is_maya

    try:
        view = context.space_data
        return bool(context.mode == 'OBJECT' and view.type == 'VIEW_3D' and
                    view.shading.type in {'SOLID', 'WIREFRAME'} and context.window and
                    context.area and context.area.spaces.active == view and
                    context.window.scene == context.scene and context.window.view_layer == context.view_layer and
                    getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME and
                    is_maya(context) and hasattr(view, 'axismeld_target_state') and
                    hasattr(view, 'axismeld_target_revision') and hasattr(view, 'axismeld_set_targets'))
    except _ERRORS:
        return False


def capture(context, playblast=False):
    """Do not scan targets on redraw or carry RNA wrappers across a dialog."""
    try:
        if supported(context):
            view = context.space_data
            return (view.axismeld_target_state(playblast=playblast),
                    view.axismeld_target_revision(playblast=playblast))
    except _ERRORS:
        pass
    return -1, 0


def editable(context):
    return bool(supported(context) and not context.window_manager.is_interface_locked and
                not context.screen.is_animation_playing)


def checked(context, action):
    hidden, _revision = capture(context)
    return hidden >= 0 and not (hidden & ROWS[action][0])


def replace(context, hidden, *, playblast=False):
    """Collect all affected groups once and replace the cached snapshot atomically."""
    from .display_targets import target_objects

    try:
        if not editable(context) or not 0 <= hidden <= 7:
            return False
        columns = ['', '', '']
        if hidden:
            layer = context.view_layer
            members = set(layer.objects)
            for index, (bit, family, *_labels) in enumerate(ROWS.values()):
                if hidden & bit:
                    candidates = target_objects(layer, family)
                    ids = sorted(obj.session_uid for obj in members.intersection(candidates)
                                 if not obj.is_missing and obj.session_uid > 0)
                    payload = ','.join(map(str, ids))
                    if len(payload) > _LIMIT:
                        return False
                    columns[index] = payload
        changed = context.space_data.axismeld_set_targets(hidden, *columns, playblast=playblast)
        if changed:
            context.area.tag_redraw()
        return bool(changed)
    except _ERRORS:
        return False


def toggle(context, action, *, playblast=False):
    hidden, _revision = capture(context, playblast)
    return hidden >= 0 and replace(context, hidden ^ ROWS[action][0], playblast=playblast)
