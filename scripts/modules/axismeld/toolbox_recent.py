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


def _candidate(context):
    from bl_ui import space_axismeld_layout as layout
    if not layout.is_maya_panel(context):
        return None
    source = layout._source(context)
    if not source or source.area != context.area or source.region != context.region:
        return None
    item = layout._recent_item(source)
    # A file or workspace change can remove the old tool from this mode.
    if (not item or not item.idname.startswith('builtin.') or item.idname in layout._toolbox_fixed or
            held(context, item.idname)):
        return None
    return item.idname if bpy.ops.wm.tool_set_by_id.poll() else None


def available(context, key):
    from .interaction_keys import RECENT_TOOL
    if key == RECENT_TOOL and _candidate(context):
        return True, ''
    return False, 'No recent tool available in this viewport and mode'


def run(context, key):
    from .interaction_keys import RECENT_TOOL
    name = _candidate(context) if key == RECENT_TOOL else None
    if not name:
        return {'CANCELLED'}
    return bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', False, name=name, cycle=False, space_type='VIEW_3D')


def _changed():
    from bl_ui import space_axismeld_layout as layout
    context = bpy.context
    if not context.window_manager:
        return
    # Message delivery need not be in the window that activated the tool.
    for window in context.window_manager.windows:
        try:
            if not layout._tagged(window.workspace) or window.screen.is_temporary:
                continue
            with context.temp_override(window=window):
                if layout.is_maya_panel(context):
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
