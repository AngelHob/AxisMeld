# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keep the toolbox slot current while the main window toolbox is hidden."""

import bpy
from .modeling_tool_entries import ENTRIES

DRAW_TOOLS = {ENTRIES[key].tool: key for key in ('tool.mesh_poly_build', 'tool.mesh_append')}
MODELING_TOOLS = {**DRAW_TOOLS, ENTRIES['tool.mesh_target_weld'].tool: 'tool.mesh_target_weld'}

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


def modeling_available(context, name, *, validate=False, panel_preview=False):
    from . import modeling_adapter
    command = MODELING_TOOLS.get(name)
    if not command or context.mode != 'EDIT_MESH':
        return False, 'No recent tool available in this viewport and mode'
    status = modeling_adapter.available(context, command, cache={}, panel_preview=panel_preview)
    if not status[0] or name not in DRAW_TOOLS:
        return status
    if command == 'tool.mesh_append':
        # Unsupported cages still have the ordinary Blender Poly Build tool.
        call = modeling_adapter.resolve(context, command)
        if call and dict(call.kwargs).get('name') == 'builtin.poly_build':
            return status

    # Stroke polls require the tool to be active already. Check only view prerequisites here.
    from . import context_view
    obj, view = context.edit_object, context.space_data
    if (not obj or obj != context.view_layer.objects.active or not obj.data.is_editmode or
            not context.region_data or context.window_manager.is_interface_locked or
            context.screen.is_animation_playing or bpy.app.is_job_running('RENDER') or
            not view.show_object_viewport_mesh or context_view.camera_hidden(context, obj) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return False, 'No recent tool available in this viewport and mode'
    if not context.preferences.edit.undo_steps:
        return False, 'Enable undo steps before drawing'
    if not view.overlay.show_overlays:
        return False, ('Enable overlays to see open edges' if command == 'tool.mesh_append'
                       else 'Enable overlays to see the Quad Draw preview')
    if command == 'tool.mesh_poly_build':
        if view.local_view or context.region_data.use_clip_planes:
            return False, 'Quad Draw requires a single edit mesh in an unclipped 3D view'
        if validate:
            from .object_modeling_hotbox import quad_edit_reason
            reason = quad_edit_reason(context, (obj,), validate=True)
            if reason:
                return False, reason
    return status


def recall_modeling(context, name):
    # A recent tool remembers only its ID. Resolve the current selection domain afresh.
    from . import modeling_adapter
    try:
        if not modeling_available(context, name, validate=True)[0]:
            return {'CANCELLED'}
        return modeling_adapter.run(context, MODELING_TOOLS[name])
    except (ValueError, RuntimeError):
        return {'CANCELLED'}


def _candidate(context, *, items=None):
    from bl_ui import space_axismeld_layout as layout
    if not layout.is_maya_panel(context):
        return None
    source = layout._source(context)
    if not source or source.area != context.area or source.region != context.region:
        return None
    item = layout._recent_item(source, items=items)
    # A file or workspace change can remove the old tool from this mode.
    if (not item or not item.idname.startswith('builtin.') or item.idname in layout._toolbox_fixed or
            held(context, item.idname)):
        return None
    return item.idname if bpy.ops.wm.tool_set_by_id.poll() else None


def available(context, key, *, items=None):
    from .interaction_keys import RECENT_TOOL
    name = _candidate(context, items=items) if key == RECENT_TOOL else None
    if name in MODELING_TOOLS:
        return modeling_available(context, name, panel_preview=items is not None)
    if name:
        return True, ''
    return False, 'No recent tool available in this viewport and mode'


def run(context, key):
    from .interaction_keys import RECENT_TOOL
    name = _candidate(context) if key == RECENT_TOOL else None
    if not name:
        return {'CANCELLED'}
    if name in MODELING_TOOLS:
        return recall_modeling(context, name)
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
