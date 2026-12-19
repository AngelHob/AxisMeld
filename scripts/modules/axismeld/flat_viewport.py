# SPDX-License-Identifier: GPL-2.0-or-later
"""Use rasterized triangle normals in one interactive Solid viewport."""

from .viewport_actions import SHADED_SELECTION, FLAT_SELECTION

KEY = 'view.flat_shade_all'


def _view(context):
    view = getattr(context, 'space_data', None)
    if (not hasattr(view, 'axismeld_flat_triangles') or getattr(view, 'type', '') != 'VIEW_3D' or
            not context.area or context.area.spaces.active != view):
        return None
    from bl_ui.space_axismeld_layout import is_maya
    from .commands import PRESET_NAME

    config = context.window_manager.keyconfigs.active
    if (config and config.name == PRESET_NAME and context.window and
            not context.screen.show_fullscreen and is_maya(context)):
        return view
    return None


def available(context, key=KEY):
    view = _view(context)
    if key not in {KEY, SHADED_SELECTION, FLAT_SELECTION} or not view:
        return False, "Use a Maya layout 3D Viewport"
    if view.shading.type != 'SOLID' or view.shading.light not in {'STUDIO', 'MATCAP'}:
        return False, "Use Solid shading with Studio or MatCap lighting"
    if key != KEY and (not hasattr(view, 'axismeld_shade_selected') or
                       getattr(context, 'mode', None) != 'OBJECT' or
                       not view.overlay.show_overlays or view.shading.show_xray):
        return False, "Use Object Mode with overlays visible and X-Ray off"
    return True, ""


def state(context, key=KEY):
    if not available(context, key)[0]:
        return False
    view = context.space_data
    if getattr(view, 'axismeld_shade_selected', False):
        return key == (FLAT_SELECTION if view.axismeld_flat_triangles else SHADED_SELECTION)
    return key == KEY and view.axismeld_flat_triangles


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    view = context.space_data
    if getattr(view, 'axismeld_vertex_lighting', 0):
        view.axismeld_vertex_lighting = 0
    if hasattr(view, 'axismeld_shade_selected') and view.axismeld_shade_selected != (key != KEY):
        view.axismeld_shade_selected = key != KEY
    if view.axismeld_flat_triangles != (key != SHADED_SELECTION):
        view.axismeld_flat_triangles = key != SHADED_SELECTION
    return {'FINISHED'}


def reset(context):
    """Restore native mesh normals even when another shading mode suspended the effect."""
    view = _view(context)
    if not view:
        return False
    changed = False
    for name in ('axismeld_shade_selected', 'axismeld_flat_triangles'):
        if getattr(view, name, False):
            setattr(view, name, False)
            changed = True
    return changed
