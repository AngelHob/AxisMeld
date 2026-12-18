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


def unavailable(context):
    if context.mode != 'EDIT_MESH' or not context.edit_object:
        return translate(context, 'Enter mesh Edit Mode', '请进入网格编辑模式')
    if any(obj.data.uv_layers.active is None for obj in context.objects_in_mode_unique_data):
        return translate(context, 'Each mesh needs a UV map', '每个网格都需要 UV 图层')
    if not context.space_data or not getattr(context.space_data, 'show_uvedit', False):
        return translate(context, 'UV editing unavailable', '当前无法编辑 UV')
    return None


def can_edit(context):
    from .geometry import mesh_busy
    return in_editor(context) and unavailable(context) is None and not mesh_busy(context)
