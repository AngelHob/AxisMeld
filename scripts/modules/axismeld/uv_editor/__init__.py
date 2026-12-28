# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV tools for AxisMeld windows. Importing the package does not register anything."""


def translate(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def in_editor(context):
    from bl_ui.space_axismeld_layout import is_maya_panel

    space = context.space_data
    return bool(space and space.type == 'IMAGE_EDITOR' and space.mode == 'UV'
                and not context.preferences.view.use_axismeld_blender_ui and is_maya_panel(context))


def visible_editors(context):
    """Yield active UV areas, including tear-offs of this window, never saved layouts."""
    source = context.window
    if not source or context.preferences.view.use_axismeld_blender_ui:
        return
    owner = source.parent or source
    for window in context.window_manager.windows:
        if ((window.parent or window) != owner or window.workspace != source.workspace or
                window.scene != source.scene or window.view_layer != source.view_layer or
                not window.screen or window.screen.is_temporary):
            continue
        for area in window.screen.areas:
            if area.type == 'IMAGE_EDITOR' and area.ui_type == 'UV' and area.spaces.active.mode == 'UV':
                yield window, area


def seam_field(context):
    return 'show_uv_seams' if any(visible_editors(context)) else 'show_uv_seams_without_editor'


def unavailable(context):
    if context.mode != 'EDIT_MESH' or not context.edit_object:
        return translate(context, 'Enter mesh Edit Mode', '请进入网格编辑模式')
    if any(obj.data.uv_layers.active is None for obj in context.objects_in_mode_unique_data):
        return translate(context, 'Each mesh needs a UV map', '每个网格都需要 UV 图层')
    if not context.space_data or not getattr(context.space_data, 'show_uvedit', False):
        return translate(context, 'UV editing unavailable', '当前无法编辑 UV')
    return None


def can_edit(context, *, owner=None):
    from .geometry import mesh_busy
    return in_editor(context) and unavailable(context) is None and not mesh_busy(context, owner=owner)


def suspend_interface():
    """Release only UV session overrides, while the outgoing areas are still live."""
    import bpy
    context = bpy.context
    if (not context.preferences.view.use_axismeld_blender_ui or
            not hasattr(context.window_manager, 'axismeld_uv_fields')):
        return
    from . import (
        brush, checker, display, header, marking, material_filter, overlay, picking, planar_preview, precision,
        shortcuts, surface, toolkit,
    )

    # Keep the operators, add-on keymap rows and paired save handlers registered.
    # The next Maya draw observes its new windows and starts only the timers it needs.
    brush.clear()
    surface.clear()
    marking.clear()
    picking.clear()
    planar_preview.suspend()
    precision.clear()
    shortcuts.suspend()
    overlay.release()
    display.clear()
    checker.clear()
    toolkit.clear()
    header.clear(keep_sync=True)
    material_filter.suspend()
