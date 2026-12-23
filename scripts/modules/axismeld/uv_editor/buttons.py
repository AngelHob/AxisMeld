# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Draw the same command from a menu, a toolbar or the toolkit."""
from axismeld.workflows import uv
from . import brush, colors, sets, translate as t

NATIVE = {
    **{key: ('uv.axismeld_uv_colors', {'action': key}) for key in ('colors', *colors.CONTROLS)},
    'manage_sets': ('wm.call_panel', {'name': 'IMAGE_PT_axismeld_uv_sets', 'keep_open': True}),
    'manage_materials': ('wm.call_panel', {'name': 'IMAGE_PT_axismeld_uv_materials', 'keep_open': True}),
    'find': ('uv.axismeld_uv_find', {}),
    'find_menu': ('wm.search_menu', {}),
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
    'box_project': ('uv.cube_project', {'scale_to_bounds': True}),
    'cylinder': ('uv.cylinder_project', {'seam': False, 'direction': 'ALIGN_TO_OBJECT', 'scale_to_bounds': True}),
    'sphere': ('uv.sphere_project', {'seam': False, 'direction': 'ALIGN_TO_OBJECT', 'scale_to_bounds': True}),
    'join': ('uv.axismeld_uv_stitch', {}),
    'weld': ('uv.weld', {}),
    'merge': ('uv.remove_doubles', {'threshold': .0001}),
    'follow_quads': ('uv.axismeld_uv_follow_quads', {}),
    'lightmap': ('uv.axismeld_uv_lightmap', {}),
    'optimize': ('uv.minimize_stretch', {'iterations': 20}),
    'unfold': ('uv.axismeld_uv_unwrap', {'method': 'ANGLE_BASED'}),
    'orient_edge': ('uv.align_rotation', {'method': 'EDGE'}),
    'randomize': ('uv.randomize_uv_transform', {'use_loc': True, 'loc': (.05, .05), 'use_rot': True, 'rot': .261799}),
    'layout': ('uv.pack_islands', {}),
    'layout_u': ('uv.axismeld_uv_arrange', {'axis': 'X', 'align': 'MIN'}),
    'layout_v': ('uv.axismeld_uv_arrange', {'axis': 'Y', 'align': 'MIN'}),
    'snapshot': ('uv.axismeld_uv_snapshot', {}),
    'native_snapshot': ('uv.export_layout', {}),
    'view_selected': ('image.view_selected', {}),
    'warp_image': ('uv.axismeld_uv_warp', {}),
    'save_image_as': ('image.save_as', {}),
    'image_open': ('image.open', {}),
    'image_reload': ('image.reload', {}),
}
TOOLS = {
    'move_tool': 'builtin.move', 'rotate_tool': 'builtin.rotate', 'scale_tool': 'builtin.scale',
    'lasso': 'builtin.select_lasso',
    'pick': 'builtin.select_box', 'drag': 'builtin.select_circle', 'tweak': 'builtin.select',
    'grab': 'sculpt.uv_sculpt_grab', 'pinch': 'sculpt.uv_sculpt_pinch', 'optimize_tool': 'sculpt.uv_sculpt_relax',
}
INVOKE = uv.INVOKE_ACTIONS | brush.TOOLS | {
    'colors', *colors.CONTROLS,
    'manage_sets', 'manage_materials', 'new_set', 'duplicate_set', 'rename_set',
    'follow_quads', 'lightmap',
    'slide_vertex', 'slide_edge', 'context_menu', 'layout', 'image_open', 'snapshot', 'native_snapshot',
    'warp_image', 'save_image_as', 'unfold_tool', 'randomize', 'find', 'find_menu', 'remove_set', 'unmap',
    'copy_to_set', 'paste_layer', 'instance', 'share_instances', 'unshare_instances',
}
VIEW_ACTIONS = set(uv.VIEW_BAR) | (sets.ACTIONS - {'unmap'}) | {
    'colors', *colors.CONTROLS,
    'manage_sets', 'manage_materials', 'mat_active', 'copy_layer',
    'warp_image', 'save_image_as', 'image_ratio', 'image_range', 'unfiltered', 'show_texture',
    'shelf', 'toggle_tools', 'view_bar', 'show_image', 'checker', 'assign_checker', 'image_open', 'image_reload',
    'image_channel', 'reset_ui', 'hud_isolate', 'uv_position', 'stats', 'repeat', 'rgb', 'rgba', 'alpha', 'actual',
    'find', 'find_menu', 'clear_isolate',
    'checker_more', 'checker_less', 'dim', 'pixel_snap', 'view_all', 'view_selected',
    'view_back', 'view_forward', 'new_set', 'remove_set', 'help', 'hotkeys',
}


def route(key, value=0):
    from . import actions

    if key in {'overlap', 'pin', 'unpin'}:
        return 'uv.axismeld_uv_command', {'action': key}
    if key in uv.EDITOR_ACTIONS:
        operator, options = uv.EDITOR_ACTIONS[key][3:]
    else:
        if key in TOOLS:
            operator, options = 'wm.tool_set_by_id', {'name': TOOLS[key], 'space_type': 'IMAGE_EDITOR'}
        elif key in sets.ACTIONS:
            operator, options = 'uv.axismeld_uv_sets', {'action': key, 'value': value}
        elif key in brush.TOOLS:
            operator, options = 'uv.axismeld_uv_stroke', {'action': key}
        elif key in NATIVE:
            operator, options = NATIVE[key]
        elif key in actions.VIEWS:
            operator, options = 'uv.axismeld_uv_view', {'action': key, 'value': value}
        else:
            operator, options = 'uv.axismeld_uv_command', {'action': key, 'value': value}
    return operator, {prop: set(val) if prop == 'delimit' else val for prop, val in options.items()}


def button(layout, context, key, *, text=None, icon=None, pressed=False, value=0, icon_value=0, settings_button=False):
    from . import actions, icons, shelf
    from .options import SPECS

    if text == '' and (key in uv.MASKS or key in uv.VIEW_BAR):
        icon_value = icons.get(key)

    en, zh, symbol = (uv.EDITOR_ACTIONS.get(key) or uv.TOOLKIT_ACTIONS[key])[:3]
    operator, options = route(key, value)
    cell = layout.row(align=True)
    ts = context.tool_settings
    if key in {'snapshot', 'native_snapshot'}:
        from . import unavailable
        cell.enabled = unavailable(context) is None
    elif operator == 'uv.axismeld_uv_colors':
        cell.enabled = colors.UV_OT_axismeld_uv_colors.poll(context)
        pressed = colors.active(context, key) if key in colors.CONTROLS else False
    elif key == 'warp_image':
        obj = context.active_object
        cell.enabled = bool(obj and obj.type == 'MESH' and len(obj.data.uv_layers) > 1)
    elif key in {'image_ratio', 'unfiltered', 'image_reload', 'save_image_as'}:
        cell.enabled = bool(getattr(context.space_data, 'image', None))
    elif key == 'assign_checker':
        obj = context.active_object
        cell.enabled = bool(obj and obj.type == 'MESH' and obj.data.uv_layers.active)
    elif key == 'cut':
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
    elif key == 'copy_layer':
        obj = context.active_object
        cell.enabled = bool(obj and obj.type == 'MESH' and obj.data.uv_layers.active)
    elif key in sets.ACTIONS:
        obj = context.active_object
        ready = bool(obj and obj.type == 'MESH')
        if key in {'instance', 'select_instances', 'propagate', 'share_instances', 'unshare_instances'}:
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
                if key == 'paste_layer':
                    ready = ready and sets.has_clipboard()
                if key == 'remove_set':
                    ready = ready and (context.mode == 'OBJECT' or len(context.objects_in_mode_unique_data) == 1)
        cell.enabled = ready
    elif operator == 'uv.axismeld_uv_command':
        cell.enabled = key in actions.UV_OT_axismeld_uv_command.handlers
    cell.operator_context = 'INVOKE_REGION_WIN' if key in INVOKE else 'EXEC_REGION_WIN'
    # Cursor-dependent macros need Blender's native button to request the
    # first location in the canvas after coming from a menu or sidebar.
    if (key in SPECS or (shelf.eligible(key) and key not in {'cut', 'slide_vertex', 'slide_edge'})) and (
            context.space_data.type == 'IMAGE_EDITOR'):
        if key not in VIEW_ACTIONS:
            from . import unavailable
            cell.enabled = cell.enabled and unavailable(context) is None
        cell.operator_context = 'INVOKE_REGION_WIN'
        operator, options = 'uv.axismeld_uv_button', {'action': key, 'value': value}
    name = t(context, en, zh) if text is None else text
    if name and context.window_manager.axismeld_uv_fields.highlight_new and key in uv.SUBMENUS['whats_new'][2]:
        name = '★ ' + name
    props = cell.operator(operator, text=name, translate=False, depress=pressed, icon_value=icon_value,
                          icon='NONE' if icon_value else (icon or symbol))
    for prop, val in options.items():
        setattr(props, prop, val)
    if settings_button and key in SPECS and key != 'image_range' and operator == 'uv.axismeld_uv_button':
        props = cell.operator('uv.axismeld_uv_options', text='', icon='PREFERENCES')
        props.action, props.value = key, value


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
