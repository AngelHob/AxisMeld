# SPDX-License-Identifier: GPL-2.0-or-later
"""Control the native viewport history, independently of scene undo."""

KEY = 'view.undoable_movement'


def _view(context, key):
    view = getattr(context, 'space_data', None)
    if (key != KEY or getattr(view, 'type', None) != 'VIEW_3D' or
            not hasattr(view, 'axismeld_view_history') or not context.area or
            context.area.spaces.active != view or getattr(context.region, 'type', None) != 'WINDOW' or
            not context.region_data or context.mode not in {'OBJECT', 'EDIT_MESH'}):
        return None
    from .commands import PRESET_NAME
    config = context.window_manager.keyconfigs.active
    return view if config and config.name == PRESET_NAME else None


def available(context, key=KEY):
    view = _view(context, key)
    if not view:
        return False, "Use a Maya 3D viewport in Object or Mesh Edit Mode"
    if (context.region_data.view_perspective not in {'PERSP', 'ORTHO'} or
            view.local_view or view.lock_object or view.lock_cursor or view.lock_camera or
            getattr(view, 'mirror_xr_session', False)):
        return False, "Use a free perspective or orthographic view"
    return True, ""


def state(context, key=KEY):
    view = _view(context, key)
    return bool(view and view.axismeld_view_history)


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    view = context.space_data
    view.axismeld_view_history = not view.axismeld_view_history
    return {'FINISHED'}
