# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keep the toolbox slot current while the Outliner tools region is hidden."""

import bpy

_OWNER = object()


def held(context, name):
    # WorkSpace.tools is shared by its windows, including detached 3D Views.
    for window in context.window_manager.windows:
        if window.workspace != context.workspace:
            continue
        for op in window.modal_operators:
            if (op.bl_idname in {'WM_OT_tool_set_by_id_hold', 'wm.tool_set_by_id_hold'} and
                    getattr(op.properties, 'name', '') == name and
                    getattr(op.properties, 'space_type', 'EMPTY') in {'EMPTY', 'VIEW_3D'}):
                return True
    return False


def _changed():
    from bl_ui import space_axismeld_layout as layout
    context = bpy.context
    if not context.window_manager:
        return
    # Message delivery need not be in the window that activated the tool.
    for window in context.window_manager.windows:
        try:
            if window.parent or not layout._tagged(window.workspace) or window.screen.is_temporary:
                continue
            with context.temp_override(window=window):
                if layout.is_maya(context):
                    layout._recent_item(layout._source(context), remember=True)
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            # Screen replacement may temporarily leave no usable source.
            continue


def unsubscribe():
    if not bpy.app.background:
        bpy.msgbus.clear_by_owner(_OWNER)


def subscribe():
    if not bpy.app.background:
        unsubscribe()
        bpy.msgbus.subscribe_rna(key=(bpy.types.WorkSpace, 'tools'), owner=_OWNER,
                                 args=(), notify=_changed)
