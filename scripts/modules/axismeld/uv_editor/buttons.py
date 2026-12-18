# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Draw the same command from a menu, a toolbar or the toolkit."""
from axismeld.workflows import uv
from . import brush, sets, translate as t

NATIVE = {
    'manage_sets': ('wm.call_panel', {'name': 'IMAGE_PT_axismeld_uv_sets', 'keep_open': True}),
    'manage_materials': ('wm.call_panel', {'name': 'IMAGE_PT_axismeld_uv_materials', 'keep_open': True}),
    'find': ('wm.search_menu', {}),
    'context_menu': ('wm.call_menu', {'name': 'IMAGE_MT_axismeld_uv_context'}),
    'shortest': ('uv.shortest_path_select', {}),
    'slide_vertex': ('transform.vert_slide', {}),
    'slide_edge': ('transform.edge_slide', {}),
    'actual': ('image.view_zoom_ratio', {'ratio': 1.0}),
    'all': ('uv.select_all', {'action': 'SELECT'}),
    'none': ('uv.select_all', {'action': 'DESELECT'}),
    'inverse': ('uv.select_all', {'action': 'INVERT'}),
    'grow': ('uv.select_more', {}),
    'shrink': ('uv.select_less', {}),
    'front': ('uv.select_by_winding', {'winding': 'POSITIVE', 'extend': False}),
    'back': ('uv.select_by_winding', {'winding': 'NEGATIVE', 'extend': False}),
    'invert_pin': ('uv.pin', {'invert': True, 'clear': False}),
    'copy': ('uv.copy', {}),
    'paste': ('uv.paste', {}),
    'copy_flip': ('uv.copy_mirrored_faces', {}),
    'normal': ('uv.cube_project', {'scale_to_bounds': True}),
    'cylinder': ('uv.cylinder_project', {'seam': False, 'direction': 'ALIGN_TO_OBJECT', 'scale_to_bounds': True}),
    'sphere': ('uv.sphere_project', {'seam': False, 'direction': 'ALIGN_TO_OBJECT', 'scale_to_bounds': True}),
    'join': ('axismeld.uv_stitch', {}),
    'weld': ('uv.weld', {}),
    'merge': ('uv.remove_doubles', {'threshold': .0001}),
    'follow_quads': ('axismeld.uv_follow_quads', {}),
    'lightmap': ('axismeld.uv_lightmap', {}),
    'optimize': ('uv.minimize_stretch', {'iterations': 20}),
    'unfold': ('axismeld.uv_unwrap', {'method': 'ANGLE_BASED'}),
    'unfold_tool': ('uv.minimize_stretch', {}),
    'orient_edge': ('uv.align_rotation', {'method': 'EDGE'}),
    'randomize': ('uv.randomize_uv_transform', {'use_loc': True, 'loc': (.05, .05), 'use_rot': True, 'rot': .261799}),
    'layout': ('uv.pack_islands', {}),
    'layout_u': ('axismeld.uv_arrange', {'axis': 'X', 'align': 'MIN'}),
    'layout_v': ('axismeld.uv_arrange', {'axis': 'Y', 'align': 'MIN'}),
    'snapshot': ('uv.export_layout', {}),
    'view_selected': ('image.view_selected', {}),
    'image_open': ('image.open', {}),
    'image_reload': ('image.reload', {}),
}
TOOLS = {
    'lasso': 'builtin.select_lasso',
    'pick': 'builtin.select_box', 'drag': 'builtin.select_circle', 'tweak': 'builtin.move',
    'grab': 'sculpt.uv_sculpt_grab', 'pinch': 'sculpt.uv_sculpt_pinch', 'optimize_tool': 'sculpt.uv_sculpt_relax',
}
INVOKE = uv.INVOKE_ACTIONS | brush.TOOLS | {
    'manage_sets', 'manage_materials', 'new_set', 'duplicate_set', 'rename_set',
    'follow_quads', 'lightmap',
    'slide_vertex', 'slide_edge', 'context_menu', 'layout', 'image_open', 'snapshot', 'unfold_tool', 'randomize', 'find', 'remove_set', 'unmap', 'copy_to_set', 'instance',
}
VIEW_ACTIONS = set(uv.VIEW_BAR) | (sets.ACTIONS - {'unmap'}) | {
    'manage_sets', 'manage_materials', 'mat_active',
    'toggle_tools', 'view_bar', 'show_image', 'checker', 'image_open', 'image_reload', 'image_channel',
    'reset_ui', 'stats', 'repeat', 'rgb', 'rgba', 'alpha', 'actual', 'find', 'clear_isolate',
    'checker_more', 'checker_less', 'dim', 'pixel_snap', 'view_all', 'view_selected',
    'view_back', 'view_forward', 'new_set', 'remove_set', 'help', 'hotkeys',
}


def route(key, value=0):
    from . import actions

    if key in uv.EDITOR_ACTIONS:
        operator, options = uv.EDITOR_ACTIONS[key][3:]
    else:
        if key in TOOLS:
            operator, options = 'wm.tool_set_by_id', {'name': TOOLS[key], 'space_type': 'IMAGE_EDITOR'}
        elif key in sets.ACTIONS:
            operator, options = 'axismeld.uv_sets', {'action': key, 'value': value}
        elif key in brush.TOOLS:
            operator, options = 'axismeld.uv_stroke', {'action': key}
        elif key in NATIVE:
            operator, options = NATIVE[key]
        elif key in actions.VIEWS:
            operator, options = 'axismeld.uv_view', {'action': key, 'value': value}
        else:
            operator, options = 'axismeld.uv_command', {'action': key, 'value': value}
    return operator, {prop: set(val) if prop == 'delimit' else val for prop, val in options.items()}


def button(layout, context, key, *, text=None, icon=None, pressed=False, value=0, icon_value=0):
    from . import actions, icons

    if text == '' and (key in uv.MASKS or key in uv.VIEW_BAR):
        icon_value = icons.get(key)

    en, zh, symbol = (uv.EDITOR_ACTIONS.get(key) or uv.TOOLKIT_ACTIONS[key])[:3]
    operator, options = route(key, value)
    cell = layout.row(align=True)
    ts = context.tool_settings
    if key == 'cut':
        cell.enabled = ts.uv_sticky_select_mode != 'SHARED_VERTEX'
    elif key in {'checker_more', 'checker_less'}:
        from . import display
        cell.enabled = bool(display.state(context).get('checker'))
    elif key in {'view_back', 'view_forward'}:
        from . import display
        history = display.state(context).get('history')
        cell.enabled = bool(history and history.available(key))
    elif key == 'symmetry_select':
        cell.enabled = context.window_manager.axismeld_uv_fields.symmetry != 'OFF'
    elif key == 'pinned':
        cell.enabled = ts.mesh_select_mode[0] if ts.use_uv_select_sync else ts.uv_select_mode == 'VERTEX'
    elif key in sets.ACTIONS:
        obj = context.active_object
        ready = bool(obj and obj.type == 'MESH')
        if key in {'instance', 'select_instances', 'propagate'}:
            ready = ready and context.mode == 'OBJECT'
        if key not in {'active_mesh', 'instance', 'select_instances', 'show_link', 'auto_load'}:
            ready = ready and obj.data.is_editable
            if ready:
                layers = obj.data.uv_layers
                if key != 'new_set':
                    ready = bool(layers.active)
                if key in {'new_set', 'duplicate_set'}:
                    ready = ready and len(layers) < 8
                if key in {'move_set_up', 'remove_set'}:
                    ready = ready and layers.active_index > 0
                if key == 'move_set_down':
                    ready = ready and layers.active_index + 1 < len(layers)
                if key == 'remove_set':
                    ready = ready and (context.mode == 'OBJECT' or len(context.objects_in_mode_unique_data) == 1)
        cell.enabled = ready
    elif operator == 'axismeld.uv_command':
        cell.enabled = key in actions.COMMANDS
    cell.operator_context = 'INVOKE_REGION_WIN' if key in INVOKE else 'EXEC_REGION_WIN'
    name = t(context, en, zh) if text is None else text
    props = cell.operator(operator, text=name, translate=False, depress=pressed, icon_value=icon_value,
                          icon='NONE' if icon_value else (icon or symbol))
    for prop, val in options.items():
        setattr(props, prop, val)


def active_mask(ts):
    if ts.use_uv_select_island:
        return 'island'
    if ts.use_uv_select_sync:
        if ts.mesh_select_mode[0]:
            return 'vertex' if ts.uv_sticky_select_mode == 'SHARED_VERTEX' else 'uv'
        return 'edge' if ts.mesh_select_mode[1] else 'face'
    return 'uv' if ts.uv_select_mode == 'VERTEX' else ts.uv_select_mode.lower()


def active_tool(context):
    tool = context.workspace.tools.from_space_image_mode('UV', create=False)
    return next((key for key, name in TOOLS.items() if tool and name == tool.idname), 'pick')
