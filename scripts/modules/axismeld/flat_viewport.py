# SPDX-License-Identifier: GPL-2.0-or-later
"""Use rasterized triangle normals in one interactive Solid viewport."""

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
    if key != KEY or not view:
        return False, "Use a Maya layout 3D Viewport"
    if view.shading.type != 'SOLID' or view.shading.light not in {'STUDIO', 'MATCAP'}:
        return False, "Use Solid shading with Studio or MatCap lighting"
    return True, ""


def state(context, key=KEY):
    return available(context, key)[0] and context.space_data.axismeld_flat_triangles


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    if not context.space_data.axismeld_flat_triangles:
        context.space_data.axismeld_flat_triangles = True
    return {'FINISHED'}


def reset(context):
    """Restore native mesh normals even when another shading mode suspended the effect."""
    view = _view(context)
    if not view or not view.axismeld_flat_triangles:
        return False
    view.axismeld_flat_triangles = False
    return True
