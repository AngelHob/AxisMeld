# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-viewport selected-component overlay. Never change native X-Ray or selection."""


def _view(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    from .commands import PRESET_NAME

    view = getattr(context, 'space_data', None)
    if not view or view.type != 'VIEW_3D' or not hasattr(view, 'axismeld_xray_components'):
        return None
    config = context.window_manager.keyconfigs.active
    if (config and config.name == PRESET_NAME and context.window and
            not context.screen.show_fullscreen and is_maya_panel(context)):
        return view
    return None


def state(context):
    view = _view(context)
    return bool(view and view.axismeld_xray_components)


def available(context):
    view = _view(context)
    if not view:
        return False, "Use a Maya layout 3D Viewport"
    if view.axismeld_xray_components:
        return True, ""
    if (context.mode != 'EDIT_MESH' or view.shading.type != 'SOLID' or
            view.shading.show_xray or not view.overlay.show_overlays or view.overlay.show_retopology):
        return False, "Use Solid mesh Edit Mode with overlays, without X-Ray or Retopology"
    modes = context.tool_settings.mesh_select_mode
    if sum(modes) != 1 or (modes[2] and not view.overlay.show_faces):
        return False, "Choose one mesh selection mode and enable Faces in face mode"
    obj = context.edit_object
    if not obj or obj.show_in_front or obj.display_type in {'WIRE', 'BOUNDS'}:
        return False, "Use an opaque edit mesh without In Front"
    return True, ""


def run(context):
    if not available(context)[0]:
        return {'CANCELLED'}
    view = context.space_data
    view.axismeld_xray_components = not view.axismeld_xray_components
    return {'FINISHED'}
