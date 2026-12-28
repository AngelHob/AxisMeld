# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native application menus for the AxisMeld Maya key configuration."""
from contextlib import contextmanager, nullcontext
from hashlib import sha256
import bpy
import blf
from bpy.types import Menu, Operator
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from axismeld.commands import PRESET_NAME
from axismeld.maya_options import OPTION_COMMANDS
from axismeld.workflows import SET_LABELS as _SET_LABELS, SET_HINTS as _SET_HINTS
from axismeld.workflows.animation import NATIVE_MENUS as _ANIMATION_MENUS
from axismeld.workflows import rendering as _rendering
from axismeld.workflows.workspaces import WORKSPACE_MENU, WORKSPACE_ROWS
from axismeld.workspace_menu_catalog import build_workspace_menubar
from axismeld import application_actions, application_fx, application_menu, application_subjects
from . import space_axismeld_application as application_ui
from axismeld import component_sets, menubar_native, menubar_runtime, pose_sets, quick_sets, set_management, set_origins
from axismeld import menu_repeat, popup_choices, viewport_hud, object_partitions, vertex_bake_sets
from axismeld import (attribute_spreadsheet, connection_editor, file_path_editor, menubar_actions, window_channel_control,
                       asset_editor, namespace_editor, modifier_profiler, object_graph, window_layers, window_light_linking, window_lights, window_node_choice,
                       window_ghost, window_motion_paths, window_hair, window_stereo, window_stroke_paint,
                       window_deformer_links, window_field_weights, window_key_links, window_pass_links,
                       window_camera_markers,
                       window_playblast, window_render_properties)
from axismeld import asset_cleanup, brush_presets, channel_cleanup, layer_cleanup, layer_static
from axismeld import clip_unlink
from axismeld import simulation_cleanup
from axismeld import rig_cleanup
from axismeld import material_detach
from axismeld import dynamic_links
from axismeld import driver_cleanup, rigid_cleanup, window_ik, window_quick_rig
from axismeld import ink_spring
from axismeld import ink_blend
from axismeld import ink_fill
from axismeld import auto_strokes, ink_controls, ink_curves, ink_latest, ink_modifier, ink_sharing
from axismeld import surface_ink, type_unlink, window_evaluation, window_node_groups
from axismeld import edit_by_type_ui, edit_keys_ui, key_bake, key_range_options
from axismeld import file_format_options, file_reference_options, file_save_options
from axismeld import cache_edit, cache_files, cache_history, cache_paint, cache_view, mesh_cache_create
from axismeld import distribution_cache
from axismeld import distribution_deform
from axismeld import distribution_dynamics
from axismeld import distribution_trails
from axismeld import distribution_type
from axismeld import cloud_instances, distribution_copy, distribution_edit, instance_distribution
from axismeld import local_tutorials, project_folder, recent_projects, scene_archive, selection_relationships
from . import space_axismeld_menu_palette as palette, space_axismeld_partitions
from axismeld.panel_views import ANIM_OT_axismeld_camera_frame_drag, VIEW3D_OT_axismeld_panel_view_values, clear_ignored_frames
from axismeld.camera_background import (OBJECT_OT_axismeld_camera_background, AXISMELD_MT_image_plane,
                                       OBJECT_OT_axismeld_image_plane_attributes)
from axismeld.translations import iface, tip
from axismeld.translations_maya import MENU_CONTEXT, MENU_LABELS, WORKSPACE_CONTEXT, WORKSPACE_LABELS

_CATALOG = build_workspace_menubar()
_NODES = {}

def _index(nodes):
    for node in nodes:
        _NODES[node['id']] = node
        _index(node.get('children', ()))

# Old user shelves and detached menus still reference the pre-migration row IDs.
# Index those first, then prefer the current visible projection for every shared ID.
_index(_CATALOG['menus'])
_APPLICATION_SETS = application_menu.install(_CATALOG, (application_actions, application_subjects, application_fx))
_index(_CATALOG['menus'])


def _shelf_options():
    """Index the same two fixed option-cell routes as _draw_item, before legacy aliases."""
    result = {}
    for owner, node in _NODES.items():
        option = node.get('options')
        if not option or not option.get('id') or node.get('kind') not in {'command', 'action'}:
            continue
        if any(option.get(k) for k in ('children', 'params', 'kwargs', 'properties', 'preset')):
            continue
        kind = option.get('kind')
        if kind == 'command' and option.get('command') in OPTION_COMMANDS:
            field = 'command'
        elif (kind == 'action' and option.get('action_key') in menubar_actions.ACTION_OPTIONS and
              option['action_key'] == node.get('action_key', '') + '.options'):
            field = 'action_key'
        else:
            continue
        # An option may have a different command stem from its body. Never derive
        # the payload from the persisted key, or retain an invocation's arguments.
        identity = f"axismeld.option:{owner}:{kind}:{option[field]}"
        result[owner] = {'id': identity, 'kind': kind, field: option[field],
                         'label': node['label'], 'reason': option.get('reason', ''),
                         'option_owner': owner}
    return result


_SHELF_OPTIONS = _shelf_options()


def _option_shelf_source(context, node, op):
    if (getattr(context, 'is_menu_search', False) or not enabled(context) or
            not context.window or context.window.parent):
        return
    owner = node.get('id')
    entry = _SHELF_OPTIONS.get(owner)
    if (entry and _NODES[owner] is node and entry['kind'] == op.kind and
            (entry.get('command') or entry.get('action_key')) == op.key):
        op.axismeld_shelf_key = '#' + entry['id']


# Earlier shelves and the renderer use these extension IDs. Keep their fixed
# action payload available without drawing a second menu row.
_NODES['maya.modeling.edit_mesh.smart_extrude'] = dict(
    _NODES['menubar.command.mesh.extrude_manifold'], id='maya.modeling.edit_mesh.smart_extrude')
_NODES['menubar.action.editor.geometry_nodes'] = dict(
    _NODES[menubar_actions.GEOMETRY_EDITOR_ROW], id='menubar.action.editor.geometry_nodes')
for _key in menubar_actions.LEGACY_EDITORS:
    _legacy = 'menubar.action.' + _key
    _NODES[_legacy] = dict(_NODES[menubar_actions.WINDOW_EDITOR_ROWS[_key]], id=_legacy)
_MENU_NAMES = {key: 'AXISMELD_MT_' + sha256(key.encode()).hexdigest()[:24]
               for key, node in _NODES.items() if node['kind'] == 'menu'}
_ACTION_HINTS = {
    'editor.outliner': menubar_actions.OUTLINER_HINT,
    'editor.shader': 'Open the Blender Shader Editor in a new window and keep the current layout',
    'editor.geometry_nodes': 'Open the Blender Geometry Node Editor in a new window and keep the current layout',
    'editor.compositor': 'Open the Blender Compositor in a new window and keep the current layout',
    'editor.graph': 'Open the Blender Graph Editor in a new window and keep the current layout',
    'editor.dopesheet': 'Open the Blender Dope Sheet in a new window and keep the current layout',
    'editor.nla': 'Open the Blender Nonlinear Animation Editor in a new window and keep the current layout',
    'editor.text': 'Open the Blender Text Editor in a new window and keep the current layout',
    'editor.console': 'Open the Blender Python Console in a new window and keep the current layout',
    'editor.uv': 'Open the Blender UV Editor in a new window and keep the current layout',
    'properties.object_transform': 'Show Object Properties in this window without changing pins',
    'properties.modifier': 'Show Modifiers in this window without changing pins',
    'properties.render': 'Open Render Properties for this scene without changing pins or searches',
    'properties.attribute': 'Show the Attribute Editor or navigate native Properties in this window',
    'properties.channel': 'Show the Channel Box and Layer Editor or the native Item sidebar',
    'properties.tool_settings': 'Show the active tool settings without toggling the sidebar',
}
_SHARED_FOOTER = frozenset({'menubar.cache', 'menubar.arnold', 'menubar.help'})
_COMPONENT_MENU_HOSTS = {
    'viewport.modeling.vertex': 'VIEW3D_MT_edit_mesh_vertices',
    'viewport.modeling.edge': 'VIEW3D_MT_edit_mesh_edges',
    'viewport.modeling.face': 'VIEW3D_MT_edit_mesh_faces',
}
_BLENDER_MODELING_MENUS = {
    'modeling.mesh': 'VIEW3D_MT_edit_mesh',
    **_COMPONENT_MENU_HOSTS,
    'modeling.uv': 'VIEW3D_MT_uv_map',
    'modeling.curves': 'VIEW3D_MT_edit_curve',
    'modeling.surfaces': 'VIEW3D_MT_edit_surface',
}
_REPLACED_HEADER_MENUS = frozenset(_BLENDER_MODELING_MENUS.values()) | {
    'VIEW3D_MT_edit_curve_ctrlpoints', 'VIEW3D_MT_edit_curve_segments',
    'VIEW3D_MT_edit_curves', 'VIEW3D_MT_edit_curves_control_points',
    'VIEW3D_MT_edit_curves_segments',
}
_RIGGING_HEADER_MENUS = frozenset({
    'VIEW3D_MT_edit_armature', 'VIEW3D_MT_pose', 'VIEW3D_MT_paint_weight',
})
_VIEWPORT_SUPPLEMENTS = {
    'VIEW3D_MT_view': 'common.display',
    'VIEW3D_MT_select_object': 'common.select',
    'VIEW3D_MT_select_edit_mesh': 'common.select',
    'VIEW3D_MT_select_edit_curve': 'common.select',
    'VIEW3D_MT_select_edit_surface': 'common.select',
    'VIEW3D_MT_add': 'common.create',
    'VIEW3D_MT_mesh_add': 'common.create',
    'VIEW3D_MT_curve_add': 'common.create',
    'VIEW3D_MT_surface_add': 'common.create',
    'VIEW3D_MT_object': 'common.modify',
}
_HOST_CALLBACKS = []


def _icon(node):
    return node.get('icon') or ('FILE_FOLDER' if node['kind'] == 'menu' else 'TOOL_SETTINGS')


def _native_profile(context):
    view = getattr(getattr(context, 'preferences', None), 'view', None)
    return getattr(view, 'use_axismeld_blender_ui', False)


def enabled(context):
    if _native_profile(context):
        return False
    configs = getattr(context.window_manager, 'keyconfigs', None)
    return getattr(getattr(configs, 'active', None), 'name', '') == PRESET_NAME


def _viewport_role(context):
    """Resolve eligibility independently of the selected menu style so users can switch back."""
    if _native_profile(context):
        return None
    workspace = getattr(context, 'workspace', None)
    if workspace is None or getattr(getattr(context, 'area', None), 'type', '') != 'VIEW_3D':
        return None
    name = getattr(workspace, 'name', '').partition('.')[0]
    role = getattr(workspace, 'get', lambda *_: None)('axismeld_workspace_role')
    if role == 'RIGGING' or name == 'Rigging':
        return 'RIGGING'
    if name in {'Modeling', '建模'} and enabled(context):
        return 'MODELING'
    return None


def _style(context):
    return getattr(context.window_manager, 'axismeld_viewport_menus', 'MAYA')


def _manual_set(context):
    # The General workspace has a full menu row above the native mode menus.
    workspace = getattr(context, 'workspace', None)
    if getattr(workspace, 'get', lambda *_: None)('axismeld_maya_layout') == 1:
        return None
    style = _style(context)
    if style in _SET_LABELS and getattr(getattr(context, 'area', None), 'type', '') == 'VIEW_3D':
        if enabled(context) or _viewport_role(context) == 'RIGGING':
            return style
    return None


def gear_button(context, label, text_ctxt='Operator', *, rename=False):
    """Icon-only in the menu. Name both owner and operation in command search."""
    if not getattr(context, 'is_menu_search', False):
        return dict(text='', icon='PREFERENCES')
    # Quick set names are user data, never translation keys.
    owner = label if rename else iface(label, text_ctxt)
    action = iface('Rename', 'Operator') if rename else iface('Options')
    return dict(text=owner + ' · ' + action, translate=False, icon='PREFERENCES')


class AXISMELD_MT_camera_tools(Menu):
    bl_label = 'Camera Tools'

    def draw(self, context):
        from axismeld import viewport_actions
        source = menubar_runtime.resolve_source(context)
        if not source or source.area != context.area:
            return
        self.layout.operator_context = 'INVOKE_REGION_WIN'
        with menubar_runtime._override(source):
            for action, label in viewport_actions.DRAG_NAVIGATION.items():
                if action == 'view.roll':
                    _view_command(self.layout, context, viewport_actions.PAN_ZOOM,
                                  menubar_runtime.source_token(context), label=viewport_actions.PAN_ZOOM_LABEL)
                    _view_command(self.layout, context, viewport_actions.PAN_ZOOM_VALUES,
                                  menubar_runtime.source_token(context))
                row = self.layout.row(align=True)
                row.enabled = viewport_actions.available(context, action)[0]
                row.operator('view3d.axismeld_camera_tool', text=iface(label), translate=False).action = action
                cell = row.row(align=True)
                cell.alignment = 'RIGHT'
                gear = cell.operator('view3d.axismeld_navigation_options', **gear_button(context, label, '*'))
                gear.command = action + '.options'
            if _compact_view_source(context):
                self.layout.separator()
                for key, label, operator in (('view.fly', 'Fly Tool', 'view3d.fly'),
                                             ('view.walk', 'Walk Tool', 'view3d.walk')):
                    row = self.layout.row(align=True)
                    row.enabled = viewport_actions.available(context, key)[0]
                    row.operator(operator, text=iface(label, MENU_CONTEXT), translate=False)
                    if key == 'view.walk':
                        cell = row.row(align=True)
                        cell.alignment = 'RIGHT'
                        gear = cell.operator('view3d.axismeld_navigation_options', **gear_button(context, label, MENU_CONTEXT))
                        gear.command = 'view.walk.options'


class AXISMELD_MT_view_along_axis(Menu):
    bl_label = 'View Along Axis'

    def draw(self, context):
        from axismeld import viewport_actions
        source = menubar_runtime.resolve_source(context)
        if not source or source.area != context.area:
            return
        token = menubar_runtime.source_token(context)
        from axismeld import panel_repeat
        from . import space_axismeld_shelf as shelf
        for key, (label, _, _) in viewport_actions.AXIS_VIEWS.items():
            row = self.layout.row()
            panel_repeat.mark_view(row, context, key, token)
            shelf.panel_row(row, context, key)
            row.enabled, reason = menubar_runtime.available(context, 'command', key, token)
            op = row.operator(WM_OT_axismeld_menubar_execute.bl_idname, text=label, translate=False)
            op.kind, op.key, op.token = 'command', key, token
            op.reason = reason or viewport_actions.COMMANDS[key][2]


def _shortcut_context(row, source):
    # Native UI checks ownership and live list membership before using these identities.
    if source is not None:
        for name in ('window', 'screen', 'scene', 'view_layer', 'area', 'region'):
            row.context_pointer_set('axismeld_shortcut_' + name, getattr(source, name))


def _view_command(layout, context, key, token, *, checked=False, label=None):
    from axismeld import panel_repeat, viewport_actions
    _, path, hint = viewport_actions.COMMANDS[key]
    row = layout.row()
    panel_repeat.mark_view(row, context, key, token)
    from . import space_axismeld_shelf as shelf
    shelf.panel_row(row, context, key)
    row.enabled, reason = menubar_runtime.available(context, 'command', key, token)
    kwargs = {}
    if checked:
        state = menubar_runtime.state(context, 'command', key, token)
        kwargs['icon'] = 'CHECKBOX_HLT' if state and state[1] else 'CHECKBOX_DEHLT'
    _shortcut_context(row, menubar_runtime.shortcut_source(context, 'command', key, token))
    op = row.operator(WM_OT_axismeld_menubar_execute.bl_idname, text=iface(label or path[-1], MENU_CONTEXT),
                      translate=False, **kwargs)
    op.kind, op.key, op.token, op.reason = 'command', key, token, reason or hint


def _view_sequence(layout, context, token):
    from axismeld import sequence_view
    _view_command(layout, context, sequence_view.KEY, token, checked=True)
    state = menubar_runtime.state(context, 'command', sequence_view.KEY, token)
    if state and state[1]:
        layout.menu('AXISMELD_MT_camera_cuts', text=iface('Camera Cuts', MENU_CONTEXT), translate=False)


class AXISMELD_MT_camera_cuts(Menu):
    bl_label = 'Camera Cuts'

    def draw(self, context):
        from axismeld import sequence_view
        source = menubar_runtime.resolve_source(context)
        if not source or source.area != context.area:
            return
        token = menubar_runtime.source_token(context)
        state = menubar_runtime.state(context, 'command', sequence_view.KEY, token)
        if state and state[1]:
            for key in sequence_view.CUTS:
                _view_command(self.layout, context, key, token)


def _view_camera_editors(layout, context, source):
    from axismeld import viewport_actions
    if context.mode == 'OBJECT':
        from axismeld import lock_camera
        with menubar_runtime._override(source):
            can_lock, _ = lock_camera.available(context)
            snapshot = lock_camera.snapshot(context) if can_lock else ''
            locked = lock_camera.state(context)
        row = layout.row()
        row.enabled = can_lock
        row.operator_context = 'EXEC_REGION_WIN'
        op = row.operator('view3d.axismeld_lock_camera', text=iface('Lock Camera Transforms'), translate=False,
                          icon='CHECKBOX_HLT' if locked else 'CHECKBOX_DEHLT')
        op.source = snapshot
        with menubar_runtime._override(source):
            valid = viewport_actions.available(context, viewport_actions.CAMERA_ATTRIBUTES)[0]
            camera = source.area.spaces.active.camera if valid else None
        row = layout.row()
        row.enabled = valid
        row.operator_context = 'INVOKE_REGION_WIN'
        op = row.operator('view3d.axismeld_camera_attributes',
                          text=iface('Camera Attribute Editor...', MENU_CONTEXT), translate=False)
        if camera:
            op.camera_token = f'{camera.session_uid}/{camera.data.session_uid}'
        layout.menu('AXISMELD_MT_camera_tools', text=iface('Camera Tools', MENU_CONTEXT), translate=False)
        layout.menu('AXISMELD_MT_image_plane', text=iface('Image Plane'), translate=False)


def _compact_view_source(context):
    from .space_axismeld_view import compact
    if (not enabled(context) or _style(context) == 'BLENDER' or
            context.mode not in {'OBJECT', 'EDIT_MESH'} or not compact(context)):
        return None
    source = menubar_runtime.resolve_source(context)
    return source if source and source.area == context.area else None


def draw_camera_display(layout, context):
    from axismeld import viewport_actions as actions
    source = _compact_view_source(context)
    if not source:
        return
    token = menubar_runtime.source_token(context)
    if context.mode == 'OBJECT':
        from .space_axismeld_layout import _t
        layout.menu('VIEW3D_MT_axismeld_panel_cameras',
                    text=_t(context, 'Look Through Camera', '通过摄影机查看'), translate=False,
                    icon='VIEW_CAMERA')
    _view_command(layout, context, actions.PERSP_ORTHO, token, checked=True)
    _view_command(layout, context, actions.VIEW_CLIP, token)
    frame = menubar_runtime.state(context, 'command', actions.RESOLUTION_GATE, token)
    if frame is not None:
        _view_command(layout, context, actions.NO_GATE if frame[1] else actions.RESOLUTION_GATE, token)
    for key in (actions.UNDOABLE_MOVEMENT, actions.IGNORE_PAN_ZOOM, actions.FILM_GATE,
                actions.GATE_MASK, actions.SAFE_AREAS, *actions.COMPOSITION_GUIDES):
        _view_command(layout, context, key, token, checked=True)
    layout.menu('AXISMELD_MT_film_fit_preview',
                text=iface('Film Fit Guides (Preview Only)', MENU_CONTEXT), translate=False)
    layout.separator()


class AXISMELD_MT_film_fit_preview(Menu):
    bl_label = 'Film Fit Guides (Preview Only)'

    def draw(self, context):
        from axismeld import viewport_actions
        if not _compact_view_source(context):
            return
        token = menubar_runtime.source_token(context)
        for key in viewport_actions.FILM_FITS:
            _view_command(self.layout, context, key, token, checked=True)


class AXISMELD_MT_view_pies(Menu):
    bl_label = 'Blender Pie Menus'

    def draw(self, _context):
        from axismeld.viewport_time import PIES
        self.layout.operator_context = 'INVOKE_REGION_WIN'
        for menu, label, icon in PIES.values():
            self.layout.operator('wm.call_menu_pie', text=iface(label), translate=False, icon=icon).name = menu


def _view_pies(layout):
    layout.menu('AXISMELD_MT_view_pies', text=iface('Blender Pie Menus'), translate=False)


class AXISMELD_MT_view_more(Menu):
    bl_label = 'More View Options'

    def draw(self, context):
        from .space_view3d import VIEW3D_MT_view
        panes = getattr(context.space_data, 'region_quadviews', ())
        if panes:
            # The header has no hovered quadrant. Only allow a unique native user view.
            unlocked = [pane for pane in panes if not pane.lock_rotation]
            native = self.layout.row()
            native.enabled = len(unlocked) == 1 and unlocked[0].view_perspective in {'PERSP', 'ORTHO'}
            native.operator_context = 'INVOKE_REGION_WIN'
            native.operator('view3d.view_persportho',
                            text=iface('Perspective/Orthographic (Blender Quad View)', MENU_CONTEXT),
                            translate=False)
            self.layout.separator()
        VIEW3D_MT_view.draw_native(self.layout, context, additional=True)


def draw_compact_view(layout, context):
    """Keep the original VIEW3D_MT_view host so appended menu items still draw."""
    from axismeld import viewport_actions as actions
    from .space_axismeld_view import draw_view_bookmarks
    source = _compact_view_source(context)
    if not source:
        return False
    token = menubar_runtime.source_token(context)
    for key in (actions.SELECT_CAMERA, actions.CREATE_CAMERA, actions.CYCLE_CAMERAS):
        _view_command(layout, context, key, token)
    layout.separator()
    for key in (*actions.VIEW_STEPS, actions.VIEW_HOME):
        _view_command(layout, context, key, token)
    layout.menu('AXISMELD_MT_view_along_axis', text=iface('View Along Axis'), translate=False)
    layout.separator()
    for key in (actions.LOOK_AT_SELECTION, actions.CENTER_SELECTED):
        _view_command(layout, context, key, token)
    from axismeld import panel_repeat
    frame = layout.column()
    _shortcut_context(frame, source)
    all_row = frame.row()
    from . import space_axismeld_shelf as shelf
    panel_repeat.mark_view(all_row, context, 'view.frame_all', token)
    shelf.panel_row(all_row, context, 'view.frame_all')
    with _view_search_names(all_row, context, 'view.frame_all', 'Frame All'):
        all_row.operator("view3d.view_all", text=iface('Frame All', MENU_CONTEXT), translate=False).center = False
    selected = frame.row()
    panel_repeat.mark_view(selected, context, 'view.focus_selected', token)
    shelf.panel_row(selected, context, 'view.focus_selected')
    with _view_search_names(selected, context, 'view.focus_selected', 'Frame Selection'):
        selected.operator("view3d.view_selected", text=iface('Frame Selection', MENU_CONTEXT), translate=False)
    if context.space_data.region_quadviews:
        layout.operator("view3d.view_selected", text="Frame Selected (Quad View)").use_all_regions = True
    _view_command(layout, context, actions.FRAME_CHILDREN, token)
    if context.mode == 'EDIT_MESH':
        _view_command(layout, context, actions.ALIGN_TO_FACE, token)
    layout.separator()
    layout.menu("VIEW3D_MT_view_viewpoint", text=iface('Predefined Bookmarks', MENU_CONTEXT), translate=False)
    draw_view_bookmarks(layout, context)
    layout.separator()
    layout.menu('VIEW3D_MT_view_cameras', text=iface('Camera Settings', MENU_CONTEXT), translate=False)
    _view_camera_editors(layout, context, source)
    _view_sequence(layout, context, token)
    layout.separator()
    _view_pies(layout)
    layout.prop(context.space_data, 'show_region_ui')
    layout.menu('AXISMELD_MT_view_more', text=iface('More View Options'), translate=False)
    return True


def draw_viewport_menu_choice(layout, context, *, additional=False):
    # After a deliberate switch even a plain Layout view needs a route back to automatic menus.
    if _viewport_role(context) or (_style(context) != 'MAYA' and enabled(context) and
                                   getattr(getattr(context, 'area', None), 'type', '') == 'VIEW_3D'):
        layout.prop_menu_enum(context.window_manager, 'axismeld_viewport_menus')
    if not additional and enabled(context) and _style(context) != 'BLENDER':
        _view_pies(layout)
    if (not additional and enabled(context) and _style(context) != 'BLENDER' and
            getattr(context, 'mode', None) in {'OBJECT', 'EDIT_MESH'}):
        from axismeld import viewport_actions as actions
        source = menubar_runtime.resolve_source(context)
        if source and source.area == context.area:
            token = menubar_runtime.source_token(context)
            layout.separator()
            _view_camera_editors(layout, context, source)
            _view_sequence(layout, context, token)
            layout.menu('AXISMELD_MT_view_along_axis', text=iface('View Along Axis'), translate=False)
            for key in (actions.CREATE_CAMERA, actions.CYCLE_CAMERAS, *actions.VIEW_STEPS, actions.VIEW_HOME,
                        actions.LOOK_AT_SELECTION, actions.ALIGN_TO_FACE):
                _view_command(layout, context, key, token)
    if MESH_OT_axismeld_mesh_context_menu.poll(context):
        from .space_axismeld_layout import _t
        row = layout.row()
        row.operator_context = 'INVOKE_REGION_WIN'
        row.operator(MESH_OT_axismeld_mesh_context_menu.bl_idname,
                     text=_t(context, 'Mesh Context Menu', '网格上下文菜单'),
                     translate=False, icon='MENU_PANEL')


class MESH_OT_axismeld_mesh_context_menu(Operator):
    # Direct wm.call_menu rows advertise the fallback RMB binding, which
    # the component marking menu consumes in this layout.
    bl_idname = 'mesh.axismeld_mesh_context_menu'
    bl_label = 'Mesh Context Menu'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        if (getattr(context, 'mode', '') != 'EDIT_MESH' or not enabled(context) or
                not context.area or context.area.type != 'VIEW_3D'):
            return False
        from .space_axismeld_layout import is_maya_panel
        return is_maya_panel(context)

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        return _t(context, 'Open the native mesh menu including add-on commands',
                  '打开原生网格菜单，包含插件在右键菜单中添加的命令')

    def execute(self, context):
        return bpy.ops.wm.call_menu('INVOKE_REGION_WIN', name='VIEW3D_MT_edit_mesh_context_menu')


def _active_role(context):
    if _style(context) == 'BLENDER':
        return None
    return _manual_set(context) or _viewport_role(context)


def modeling_workspace(context):
    return _active_role(context) == 'MODELING'


def rigging_workspace(context):
    return _active_role(context) == 'RIGGING'


class _ViewportMenuLayout:
    """Keep the native draw flow while the same Menu IDs host the new groups."""
    def __init__(self, layout, hidden=_REPLACED_HEADER_MENUS):
        self._layout = layout
        self._hidden = hidden

    def __getattr__(self, name):
        return getattr(self._layout, name)

    def menu(self, identifier, *args, **kwargs):
        if identifier not in self._hidden:
            return self._layout.menu(identifier, *args, **kwargs)


def viewport_menu_layout(layout, context):
    if rigging_workspace(context):
        return _ViewportMenuLayout(layout, _RIGGING_HEADER_MENUS)
    return _ViewportMenuLayout(layout) if modeling_workspace(context) else layout


def _engine_title(context):
    render = getattr(getattr(context, 'scene', None), 'render', None)
    if render is not None:
        # Static RNA enum_items has only the fallback engine. Query the live
        # enum callback so a plug-in can appear or disappear between redraws.
        title = bpy.types.UILayout.enum_item_name(render, 'engine', render.engine)
        if title:
            return title
    return iface('Renderer')


def _root_menu(layout, identifier, *, host=None, context=None, **kwargs):
    node = _NODES[identifier]
    name = host or _MENU_NAMES[identifier]
    layout = menu_repeat.mark_title(layout, context, identifier, name)
    if 'label_zh' in node:
        layout.menu(name, text=application_ui.title(context, node), translate=False, **kwargs)
        return
    if identifier == _rendering.ENGINE_MENU:
        layout.menu(_MENU_NAMES[identifier], text=_engine_title(context), translate=False, **kwargs)
        return
    layout.menu(name, text=node['label'],
                text_ctxt=_workspace_context(node) or '*', **kwargs)


def draw_rigging_menus(layout, context):
    if rigging_workspace(context) and not _manual_set(context):
        for identifier in _CATALOG.get('rigging_roots', ()):
            _root_menu(layout, identifier, context=context)


def draw_selected_menu_set(layout, context):
    # Modeling uses the same native hosts in both automatic and explicit modes.
    # The common menus and shared footer are already accessible from the top bar.
    role = _manual_set(context)
    if role and role != 'MODELING':
        for identifier in _CATALOG['sets'][role]:
            if not identifier.startswith('common.') and identifier not in _SHARED_FOOTER:
                _root_menu(layout, identifier, context=context)


def draw_modeling_menus(layout, context):
    if not modeling_workspace(context):
        return
    for identifier in _CATALOG.get('modeling_roots', ()):
        # Keep real native Menu hosts so their append/prepend hooks still run.
        menu = _BLENDER_MODELING_MENUS.get(identifier, _MENU_NAMES[identifier])
        if identifier == 'modeling.curves' and getattr(context, 'mode', '') == 'EDIT_CURVES':
            menu = 'VIEW3D_MT_edit_curves'
        _root_menu(layout, identifier, host=menu, context=context)


def draw_native_modeling_menu(layout, context, identifier):
    if not modeling_workspace(context):
        return False
    draw_menu(layout, context, identifier)
    return True


def draw_supplement(layout, context, identifier):
    if enabled(context):
        layout.separator()
        node = _NODES[identifier]
        title = menu_repeat.mark_title(layout, context, identifier, _MENU_NAMES[identifier])
        title.menu(_MENU_NAMES[identifier],
                   text=iface('Maya %s') % iface(node['label'], _workspace_context(node) or '*'),
                    translate=False, icon='FILE_FOLDER')


def draw_menu_sets_entry(layout, context):
    if enabled(context):
        layout.menu('AXISMELD_MT_workspace_menu_sets', text='Maya Menu Sets', icon='FILE_FOLDER')


_SECTION_HEIGHT = .5
_RULE_HEIGHT = .3


def section_row(layout, context):
    """Only named section headings get a half-row and the compact native font."""
    from .space_axismeld_layout import is_maya_panel
    row = layout.row()
    if is_maya_panel(context):
        row.scale_y = _SECTION_HEIGHT
        row.context_string_set('axismeld_menu_section', '1')
    return row


def menu_row_units(node, *, compact):
    """Estimate the same heights for popup columns and the detached window."""
    if node['kind'] == 'separator':
        if not node.get('label'):
            return _RULE_HEIGHT
        return _SECTION_HEIGHT if compact else 1
    if node['kind'] == 'native_group':
        return max(1, node.get('row_count_hint', 1))
    return 1


def menu_columns(nodes, context, *, grip=False):
    """Preserve every item and divider; divide only this menu's current level."""
    scale = max(.5, context.preferences.system.ui_scale)
    available = max(3, (context.window.height / scale - 100) / 22 - (.55 if grip else 0))
    from .space_axismeld_layout import is_maya_panel
    compact = is_maya_panel(context)
    columns, column, height = [], [], 0
    for index, node in enumerate(nodes):
        cost = menu_row_units(node, compact=compact)
        reserve = cost
        if node['kind'] == 'separator' and node.get('label'):
            # A named divider is a group heading, not an orphanable last row.
            for following in nodes[index + 1:]:
                reserve += menu_row_units(following, compact=compact)
                if following['kind'] != 'separator':
                    break
        if column and height + reserve > available:
            columns.append(column)
            column, height = [], 0
        column.append(node)
        height += cost
    if column:
        columns.append(column)
    return columns


_HELP_ROOT = 'maya.menubar.help.'
_HELP_OMIT = frozenset(_HELP_ROOT + key for key in (
    'maya_help', 'quick_tour', 'youtube_learning_channel', 'advance', 'autodesk_app_store', 'about_maya',
    'separator_42f9507be9', 'services_and_support.autodesk_account',
))
_HELP_SCRIPTING = _HELP_ROOT + 'scripting_reference'
_HELP_SUPPORT = _HELP_ROOT + 'services_and_support'
# Match Blender's API preset version. Keep the API homepage and feedback editor separate.
_API_ROOT = 'https://docs.blender.org/api/{:d}.{:d}/'.format(*bpy.app.version[:2])
_MEL_REFERENCE = _HELP_SCRIPTING + '.mel_command_reference'
_MEL_DOCS_ZH = 'https://help.autodesk.com/cloudhelp/2026/CHS/Maya-Tech-Docs/Commands/index.html'
_HELP_LINKS = {
    _MEL_REFERENCE: (
        'MEL Command Reference (Web)', 'https://help.autodesk.com/cloudhelp/2026/ENU/Maya-Tech-Docs/Commands/index.html'),
    _HELP_SCRIPTING + '.python_command_reference': (
        'Blender Python Operators (bpy.ops)', _API_ROOT + 'bpy.ops.html'),
    _HELP_SCRIPTING + '.node_and_attribute_reference': (
        'Blender Types and Properties (bpy.types)', _API_ROOT + 'bpy.types.html'),
    _HELP_SUPPORT + '.release_notes_updates': (
        'AxisMeld Releases', 'https://github.com/AngelHob/AxisMeld/releases'),
    _HELP_SUPPORT + '.support_center': (
        'AxisMeld Issues', 'https://github.com/AngelHob/AxisMeld/issues'),
}


def _feedback_chinese(context):
    view = context.preferences.view
    return view.use_translate_interface and bpy.app.translations.locale in {'zh_CN', 'zh_HANS'}


class WM_OT_axismeld_feedback(Operator):
    bl_idname = "wm.axismeld_feedback"
    bl_label = "Feedback"
    bl_description = "Open the public AxisMeld issue editor on GitHub"

    def invoke(self, context, _event):
        zh = _feedback_chinese(context)
        return context.window_manager.invoke_props_dialog(
            self, width=455, title='向 AxisMeld 反馈' if zh else 'Send Feedback to AxisMeld',
            confirm_text='打开反馈窗口' if zh else 'Open Feedback Window')

    def draw(self, context):
        zh = _feedback_chinese(context)
        col = self.layout.column(align=True)
        col.label(text='GitHub  /  AngelHob/AxisMeld', icon='URL', translate=False)
        for line in (('登录后填写标题和说明，在正文按 Ctrl+V 粘贴图片。', '图片粘贴时即上传。请先遮挡敏感内容。',
                      '可先预览，点击“创建议题”后公开发布。') if zh else
                     ('Sign in, describe the problem and paste images in the body.',
                      'Pasting uploads public images. Hide private details first.',
                      'Preview the post, then choose Create to publish it.')):
            col.label(text=line, translate=False)

    def execute(self, context):
        from axismeld.feedback import open_editor
        if not open_editor(_feedback_chinese(context)):
            self.report({'ERROR'}, '无法打开浏览器，请检查默认浏览器设置。' if _feedback_chinese(context)
                        else 'Could not open the browser. Check your default browser settings.')
            return {'CANCELLED'}
        return {'FINISHED'}


class WM_OT_axismeld_menu_set(Operator):
    """Select a menu set without changing the scene, tool or workspace."""
    bl_idname = 'wm.axismeld_menu_set'
    bl_label = 'Switch Maya Menu Set'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (getattr(context.area, 'type', '') == 'VIEW_3D' and
                getattr(context.region, 'type', '') == 'WINDOW' and enabled(context))

    def execute(self, context):
        from axismeld.commands import MENU_SET_COMMANDS
        choice = MENU_SET_COMMANDS.get(self.command)
        if choice not in _SET_LABELS:
            return {'CANCELLED'}
        if _style(context) != choice:
            context.window_manager.axismeld_viewport_menus = choice
        return {'FINISHED'}


class WM_OT_axismeld_menubar_execute(Operator):
    bl_idname = 'wm.axismeld_menubar_execute'
    bl_label = 'AxisMeld Menu Command'
    # The trusted child operator owns Undo, exactly as the existing command dispatcher.
    bl_options = {'INTERNAL'}
    kind: StringProperty(options={'SKIP_SAVE'})
    key: StringProperty(options={'SKIP_SAVE'})
    token: StringProperty(options={'SKIP_SAVE'})
    reason: StringProperty(options={'SKIP_SAVE'})
    editor_subject: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    repeat_owner: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_toolkit_settings: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_show_settings: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_index: IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_tip: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_revision: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_handoff_origin: StringProperty(
        options={'HIDDEN', 'SKIP_SAVE'}, get=menubar_runtime.shelf_handoff_origin)
    axismeld_tool_target: BoolProperty(
        options={'HIDDEN', 'SKIP_SAVE'},
        get=lambda props: menubar_runtime.is_tool_target(bpy.context, props.kind, props.key, props.token),
    )

    @classmethod
    def description(cls, context, properties):
        original = tip(properties.reason or 'Run this menu command in its captured source viewport',
                       'Operator')
        extra = getattr(properties, 'axismeld_shelf_tip', '')
        return original + '\n' + extra if extra else original

    def execute(self, context):
        try:
            if self.axismeld_show_settings:
                if not self.axismeld_toolkit_settings:
                    return {'CANCELLED'}
                from . import space_axismeld_modeling_toolkit
                return space_axismeld_modeling_toolkit.show_settings(context, self)
            menu_repeat.reset_group(context, self.repeat_owner, self.token)
            if self.editor_subject and self.editor_subject != menubar_runtime.editor_stamp(context, self.key, self.token):
                return {'CANCELLED'}
            result = menubar_runtime.run(context, self.kind, self.key, self.token)
            if self.repeat_owner and result == {'FINISHED'}:
                menu_repeat.remember(context, self.repeat_owner, self.token, self.axismeld_shelf_key,
                                     self.kind, self.key)
            if result == {'CANCELLED'} and self.key in {'mesh.bridge', 'mesh.connect_path'}:
                from .space_axismeld_layout import _t
                if self.key == 'mesh.bridge':
                    self.report({'INFO'}, _t(context, 'Select two separate edge loops', '请选择两组分离的边环'))
                else:
                    self.report({'INFO'}, _t(context, 'Select vertices that can be connected across faces',
                                             '请选择可以跨面连接的顶点'))
        except (RuntimeError, ValueError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        # The child owns its modal handler. This dispatcher has no modal method.
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result


_RECENT_HINT = 'Recently executed replayable hotbox commands'


def _recent_allowed(runtime, command):
    return (command in runtime.SUPPORTED_COMMANDS and command in runtime.COMMANDS and
            runtime.command_policy(command)[1])


_RECENT_PARAMS = 'Run Again on Current Selection...'
_RECENT_PARAMS_HINT = ('Start with the options defaults and confirm to run a new operation on the current selection. '
                       'This does not adjust the previous result.')


def _recent_mesh_options(context, runtime, command):
    """Return only a registered, non-replayable dialog paired with this exact native body."""
    if context.mode != 'EDIT_MESH':
        return None
    from axismeld.mesh_parameter_entries import ENTRIES

    entry = ENTRIES.get(command)
    if not entry:
        return None
    option = command + '.options'
    body = runtime.MODELING_SPECS.get(command)
    dialog = runtime.MODELING_SPECS.get(option)
    if (not body or len(body.calls) != 1 or body.calls[0].operator != 'mesh.' + entry.operator or
            option not in OPTION_COMMANDS or option not in runtime.SUPPORTED_COMMANDS or
            not dialog or dialog.replayable or len(dialog.calls) != 1):
        return None
    call = dialog.calls[0]
    if (call.invoke and call.operator == 'mesh.axismeld_mesh_parameters' and
            call.kwargs == (('body', command),) and context.mode in call.modes):
        return option
    return None


class WM_OT_axismeld_recent_command(Operator):
    bl_idname = 'wm.axismeld_recent_command'
    bl_label = 'Recent Commands List'
    bl_options = {'INTERNAL'}

    slot: IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    reason: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.show_options:
            return tip(_RECENT_PARAMS, 'Operator') + '\n' + tip(properties.reason or _RECENT_PARAMS_HINT, 'Operator')
        return tip(properties.reason or _RECENT_HINT, 'Operator')

    def execute(self, context):
        from axismeld import hotbox_runtime as runtime
        items = runtime.recent.items()
        if (not enabled(context) or not 0 <= self.slot < len(items) or
                items[self.slot] != self.command or not _recent_allowed(runtime, self.command)):
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, self.token, True)
        if source is None:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            command = self.command
            if self.show_options:
                from axismeld import modeling_adapter
                command = _recent_mesh_options(bpy.context, runtime, self.command)
                if not command or not modeling_adapter.available(bpy.context, self.command)[0]:
                    return {'CANCELLED'}
            # The existing dispatcher rechecks the actual destination and invokes its dialog.
            result = runtime.dispatch(bpy.context, command)
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result


class AXISMELD_MT_export_selection(Menu):
    bl_label = 'Export Selection...'

    def draw(self, context):
        from axismeld import export_selection
        export_selection.draw(self.layout, context)


class AXISMELD_MT_recent_commands(Menu):
    bl_idname = 'AXISMELD_MT_recent_commands'
    bl_label = 'Recent Commands List'
    bl_description = _RECENT_HINT

    @classmethod
    def poll(cls, context):
        return enabled(context)

    def draw(self, context):
        from axismeld import adapter, hotbox_runtime as runtime
        items = runtime.recent.items()
        if not items:
            self.layout.label(text='No recent commands in this session', icon='INFO')
            return
        token = menubar_runtime.source_token(context)
        source = menubar_runtime._from_token(context, token, True)
        if source is None:
            self.layout.label(text='A 3D View is required to replay commands', icon='INFO')
            return
        cache = {}
        with menubar_runtime._override(source):
            rows = [(slot, key, _recent_mesh_options(bpy.context, runtime, key))
                    for slot, key in enumerate(items) if _recent_allowed(runtime, key)]
            if any(option for _, _, option in rows):
                self.layout.label(text=_RECENT_PARAMS, icon='PREFERENCES')
            for slot, command, option in rows:
                row = self.layout.row(align=True)
                if command in runtime.MODELING_SPECS:
                    ok, reason = adapter.modeling_adapter.available(bpy.context, command, cache=cache)
                else:
                    ok, reason = adapter.available(bpy.context, command)
                row.enabled = ok
                op = row.operator(WM_OT_axismeld_recent_command.bl_idname, text=runtime.COMMANDS[command].label)
                op.slot, op.command, op.token, op.reason = slot, command, token, reason
                if option:
                    gear = row.row(align=True)
                    if ok:
                        gear.enabled, reason = adapter.modeling_adapter.available(bpy.context, option, cache=cache)
                    op = gear.operator(WM_OT_axismeld_recent_command.bl_idname,
                                       **gear_button(context, runtime.COMMANDS[command].label))
                    op.slot, op.command, op.token, op.reason = slot, command, token, reason
                    op.show_options = True


_QUICK_SELECT = 'maya.common.select.quick_select_sets'
_QUICK_ERRORS = {
    **space_axismeld_partitions.ERRORS,
    'COMPONENT_EMPTY': ('Select vertices, edges or faces first', '请先选择顶点、边或面'),
    'PARTIAL': ('Enter edit mode with all objects in the set', '请将集内所有对象一起进入编辑模式'),
    'BROKEN': ('Missing or duplicate owners. Manage the set to detach local entries',
               '成员对象缺失或重复，请在选择集管理中解除本地记录'),
    'COPIES': ('Edit one copy at a time', '请单独编辑其中一个副本'),
    'TOPOLOGY': ('Cannot verify the original components. Update the set', '无法确认原组件，请更新选择集'),
    'LIMIT': ('Tracking supports up to 16,777,216 vertices per mesh', '每个网格最多可追踪 16,777,216 个顶点'),
    'NAME': ('Enter 1–80 printable characters', '请输入 1 至 80 个可显示的字符'),
    'DUPLICATE': ('Name already in use', '名称已使用'),
    'LAST': ('Keep at least one member or delete the set', '请至少保留一个成员，或直接删除该集'),
    'INCOMPLETE': ('Cannot verify all members. Update the set first', '无法确认全部成员，请先更新选择集'),
    'EMPTY': ('Select local objects in the source viewport first', '请先在来源视窗选择本地对象'),
    'UNAVAILABLE': ('No available members. Check visibility or update the set', '无可选成员，请检查可见性或更新选择集'),
    'AMBIGUOUS': ('Duplicate members. Select the intended objects and update the set',
                  '存在重复成员标记，请选中目标对象并更新选择集'),
    'MISSING': ('The set or source view has changed', '选择集或来源视窗已改变'),
    'READ_ONLY': ('Use a local scene and local objects without overrides', '请使用本地场景与未被库覆盖的本地对象'),
    'DATA': ('Invalid selection set data', '选择集数据无效'),
}


def _quick_callbacks():
    handlers = bpy.app.handlers
    return ((handlers.load_post, _quick_load), (handlers.save_pre, _quick_save),
            (handlers.frame_change_post, quick_sets.pin_new_scene))


def _quick_load(_file):
    component_sets.clear_session()
    quick_sets.clear_session()
    quick_sets.checkpoint(bpy.data.scenes, saving=False)


def _quick_save(_file):
    quick_sets.checkpoint(bpy.data.scenes, saving=True)


def _set_owners(context):
    if context.mode == 'POSE':
        return pose_sets.signature(context)
    return component_sets.signature(context) if context.mode == 'EDIT_MESH' else ''


def _set_rows(context):
    if context.mode == 'POSE':
        return pose_sets.rows(context)
    if set_management.route(context.mode) == 'COMPONENT':
        return component_sets.rows(context)
    return quick_sets.rows(context.scene)


class _QuickSetBase:
    component = False
    pose = False
    member: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    owners: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    bl_label = 'Quick Select Set...'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    name: StringProperty(options={'SKIP_SAVE'})
    action: EnumProperty(items=[(key, key, '') for key in ('CREATE', 'SELECT', 'RENAME', 'UPDATE', 'DELETE', 'DETACH',
                                                                         'ADD', 'REMOVE')],
                         options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t
        if cls.pose and properties.action == 'SELECT':
            return _t(context, 'Add visible bones on the active rig to the selection', '追加选择活动骨架中的可见骨骼')
        if cls.pose and properties.action == 'CREATE':
            return _t(context, 'Save selected bones on the active rig as a pose set', '将活动骨架中选中的骨骼保存为姿态选择集')
        if properties.action == 'ADD':
            return _t(context, 'Add the current selection to this set', '将当前选择添加到此集')
        if properties.action == 'REMOVE':
            return _t(context, 'Remove the current selection from this set', '从此集中移除当前选择')
        if properties.action == 'SELECT' and properties.member:
            return _t(context, 'Select only this member row', '仅选择该行成员')
        if properties.action == 'SELECT':
            return _t(context, 'Select available members in this viewport', '选择此视窗中可选的成员')
        if properties.token:
            return _t(context, 'Manage the set and its members', '管理选择集及其成员')
        if cls.component:
            return _t(context, 'Save selected components. Shift-click selection modes to combine them',
                      '保存选中的组件。按住 Shift 点击各选择模式，可组合顶点、边和面')
        return _t(context, 'Save selected local objects as a set', '将选中的本地对象保存为选择集')

    def _error(self, context, error):
        from .space_axismeld_layout import _t
        if self.pose and str(error) == 'EMPTY':
            self.report({'WARNING'}, _t(context, 'Select bones on the active rig', '请先在活动骨架中选择骨骼'))
        else:
            self.report({'WARNING'}, _t(context, *_QUICK_ERRORS.get(str(error), _QUICK_ERRORS['DATA'])))
        return {'CANCELLED'}

    def invoke(self, context, _event):
        from .space_axismeld_layout import _t
        if self.action == 'SELECT':
            return self.execute(context)
        try:
            if not menubar_runtime._from_token(context, self.source, True):
                raise set_management.SetError('MISSING')
            if (self.component or self.pose) and not self.owners:
                self.owners = _set_owners(context)
            if self.pose and self.owners != pose_sets.signature(context):
                raise set_management.SetError('MISSING')
            records = _set_rows(context)
            if self.token:
                self.name = (pose_sets.raw_name(context, self.token) if self.pose
                             else set_management.find(records, self.token)[1])
                if self.component and component_sets.needs_repair(context, self.token):
                    self.action = 'DETACH'
            else:
                names = {row[1] for row in records}
                self.name = next(f'Set {i}' for i in range(1, len(names) + 2) if f'Set {i}' not in names)
        except set_management.SetError as error:
            return self._error(context, error)
        title = _t(context, 'Quick Select Set', '快速选择集')
        return context.window_manager.invoke_props_dialog(self, title=title, width=340, translate=False)

    def draw(self, context):
        from .space_axismeld_layout import _t
        layout = self.layout
        if self.token:
            try:
                title = set_management.find(_set_rows(context), self.token)[1]
            except set_management.SetError:
                layout.label(text=_t(context, *_QUICK_ERRORS['MISSING']), translate=False, icon='ERROR')
                return
            layout.label(text=title, translate=False)
            if self.component and self.action == 'DETACH':
                layout.label(text=_t(context, 'Missing or duplicate owners', '成员对象缺失或重复'),
                             icon='ERROR', translate=False)
                layout.label(text=_t(context, 'Detach this set from the objects in edit mode?',
                                     '仅从当前编辑的对象中移除此集的记录？'), translate=False)
                return
            row = layout.row(align=True)
            for key, en, zh in (('RENAME', 'Rename', '重命名'), ('UPDATE', 'Update', '更新'), ('DELETE', 'Delete', '删除')):
                if key != 'UPDATE' or not self.pose:
                    row.prop_enum(self, 'action', key, text=_t(context, en, zh), translate=False)
            row = layout.row(align=True)
            for key, en, zh in (('ADD', 'Add Selection', '添加当前选择'), ('REMOVE', 'Remove Selection', '移除当前选择')):
                row.prop_enum(self, 'action', key, text=_t(context, en, zh), translate=False)
        if self.action in {'CREATE', 'RENAME'}:
            layout.prop(self, 'name', text=_t(context, 'Name', '名称'), translate=False)
        elif self.action == 'ADD':
            layout.label(text=_t(context, 'Keep existing members and add the selection?', '保留原成员并加入当前选择？'), translate=False)
        elif self.action == 'REMOVE':
            layout.label(text=_t(context, 'Remove the selection from this set only?', '仅从此集中移除当前选择？'), translate=False)
        elif self.action == 'UPDATE':
            layout.label(text=_t(context, 'Replace members with current selection?', '用当前选择替换成员？'), translate=False)
        elif self.pose:
            layout.label(text=_t(context, 'Delete this set and keep the bones?', '删除此集并保留骨骼？'), translate=False)
        elif self.component:
            layout.label(text=_t(context, 'Delete this set and keep the geometry?', '删除此集并保留几何体？'), translate=False)
        else:
            layout.label(text=_t(context, 'Delete this set and keep the objects?', '删除此集并保留对象？'), translate=False)

    def execute(self, context):
        from .space_axismeld_layout import _t
        source = menubar_runtime._from_token(context, self.source, True)
        if not source:
            return self._error(context, 'MISSING')
        try:
            with menubar_runtime._override(source):
                if not self.poll(bpy.context):
                    raise set_management.SetError('MISSING')
                if self.component and self.owners and self.owners != component_sets.signature(bpy.context):
                    raise set_management.SetError('MISSING')
                if self.pose and self.owners != pose_sets.signature(bpy.context):
                    raise set_management.SetError('MISSING')
                updated = None
                if self.action == 'SELECT':
                    provider = pose_sets if self.pose else (component_sets if self.component else quick_sets)
                    missed = provider.recall(bpy.context, self.token, member=self.member)
                    if missed:
                        self.report({'WARNING'}, _t(context, f'{missed} members unavailable. Check visibility or update the set',
                                                    f'{missed} 个成员不可用，请检查可见性或更新选择集'))
                elif self.pose:
                    updated = pose_sets.edit(bpy.context, self.action, token=self.token, name=self.name)
                    if self.action == 'RENAME' and updated == self.token:
                        return {'CANCELLED'}
                elif self.component:
                    try:
                        updated = component_sets.edit(bpy.context, self.action, name=self.name, token=self.token)
                    except component_sets.CleanupWarning as warning:
                        updated = warning.token
                        self.report({'WARNING'}, _t(context, 'Set saved. Cleanup incomplete. Undo to restore',
                                                    '选择集改动已保存，标记清理未完成，可撤销恢复'))
                else:
                    if self.action == 'DETACH':
                        raise set_management.SetError('MISSING')
                    save = self.action in {'CREATE', 'UPDATE', 'ADD', 'REMOVE'}
                    updated = quick_sets.edit(bpy.data, source.scene, self.action, name=self.name, token=self.token,
                                              members=quick_sets.selected(bpy.context) if save else ())
                if self.action in {'ADD', 'REMOVE'} and updated == self.token:
                    self.report({'INFO'}, _t(context, 'Membership unchanged', '选择集成员未改变'))
                    return {'CANCELLED'}
                if self.action != 'SELECT':
                    from . import space_axismeld_sets
                    try:
                        space_axismeld_sets.changed(bpy.context, self.action, self.token, updated)
                    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
                        self.report({'WARNING'}, _t(context, 'Set saved. Refresh the member list',
                                                    '选择集改动已保存，请刷新成员列表'))
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError) as error:
            return self._error(context, error)
        return {'FINISHED'}


class OBJECT_OT_axismeld_quick_set(_QuickSetBase, Operator):
    bl_idname = 'object.axismeld_quick_set'

    @classmethod
    def register(cls):
        setattr(bpy.types.Scene, object_partitions.FIELD, StringProperty(options={'HIDDEN'}))
        setattr(bpy.types.Scene, vertex_bake_sets.SETS, StringProperty(options={'HIDDEN'}))
        setattr(bpy.types.Object, vertex_bake_sets.TAGS, StringProperty(options={'HIDDEN'}))
        setattr(bpy.types.Scene, quick_sets.SETS, StringProperty(options={'HIDDEN'}))
        setattr(bpy.types.Object, quick_sets.TAGS, StringProperty(options={'HIDDEN'}))
        setattr(bpy.types.Scene, set_origins.OBJECT_LINKS, StringProperty(options={'HIDDEN'}))
        setattr(bpy.types.Object, set_origins.MANIFEST, StringProperty(options={'HIDDEN'}))
        for callbacks, func in _quick_callbacks():
            if func not in callbacks:
                callbacks.append(bpy.app.handlers.persistent(func))

    @classmethod
    def unregister(cls):
        for callbacks, func in _quick_callbacks():
            if func in callbacks:
                callbacks.remove(func)
        quick_sets.clear_session()
        delattr(bpy.types.Object, set_origins.MANIFEST)
        delattr(bpy.types.Scene, set_origins.OBJECT_LINKS)
        delattr(bpy.types.Object, quick_sets.TAGS)
        delattr(bpy.types.Scene, quick_sets.SETS)
        delattr(bpy.types.Object, vertex_bake_sets.TAGS)
        delattr(bpy.types.Scene, vertex_bake_sets.SETS)
        delattr(bpy.types.Scene, object_partitions.FIELD)

    @classmethod
    def poll(cls, context):
        return enabled(context) and set_management.route(context.mode) == 'OBJECT'

class MESH_OT_axismeld_component_set(_QuickSetBase, Operator):
    bl_idname = 'mesh.axismeld_component_set'
    component = True

    @classmethod
    def register(cls):
        setattr(bpy.types.Object, component_sets.DIRECTORY, StringProperty(options={'HIDDEN'}))
        setattr(bpy.types.Object, component_sets.FACE_DIRECTORY, StringProperty(options={'HIDDEN'}))
        setattr(bpy.types.Mesh, component_sets.MERGE_PROOF, StringProperty(options={'HIDDEN'}))

    @classmethod
    def unregister(cls):
        component_sets.clear_session()
        delattr(bpy.types.Mesh, component_sets.MERGE_PROOF)
        delattr(bpy.types.Object, component_sets.FACE_DIRECTORY)
        delattr(bpy.types.Object, component_sets.DIRECTORY)

    @classmethod
    def poll(cls, context):
        return enabled(context) and set_management.route(context.mode) == 'COMPONENT'


class POSE_OT_axismeld_pose_set(_QuickSetBase, Operator):
    bl_idname = 'pose.axismeld_pose_set'
    pose = True

    @classmethod
    def poll(cls, context):
        return enabled(context) and context.mode == 'POSE' and context.object and context.object.type == 'ARMATURE'


def _set_operator(row, owners, *, pose=False, **kwargs):
    command = 'pose.axismeld_pose_set' if pose else ('mesh.axismeld_component_set' if owners else 'object.axismeld_quick_set')
    op = row.operator(command, **kwargs)
    if owners:
        op.owners = owners
    return op


def _draw_quick_sets(layout, context):
    from .space_axismeld_layout import _t
    source = menubar_runtime.source_token(context)
    pose = context.mode == 'POSE'
    try:
        owners = _set_owners(context)
        records = list(component_sets.menu_rows(context)) if context.mode == 'EDIT_MESH' else _set_rows(context)
        writable = pose_sets.writable(context) if pose else quick_sets.writable(context.scene)
    except set_management.SetError:
        layout.label(text=_t(context, *_QUICK_ERRORS['DATA']), translate=False, icon='ERROR')
        return
    if not records:
        layout.label(text=_t(context, 'Create a set in Create → Sets', '请从创建 → 集合新建选择集'), translate=False)
    icons = {'POINT': 'VERTEXSEL', 'EDGE': 'EDGESEL', 'FACE': 'FACESEL', 'MIXED': 'MESH_DATA', 'BONE': 'BONE_DATA'}
    for token, name, kind in records:
        row = layout.row(align=True)
        row.operator_context = 'INVOKE_DEFAULT'
        op = _set_operator(row, owners, pose=pose, text=name, translate=False,
                           icon=icons[kind] if owners else 'RESTRICT_SELECT_OFF')
        op.action, op.token, op.source = 'SELECT', token, source
        cell = row.row(align=True)
        cell.enabled = writable
        op = _set_operator(cell, owners, pose=pose, **gear_button(context, name, rename=True))
        op.action, op.token, op.source = 'RENAME', token, source


def _quick_entry(layout, context, node):
    row = layout.row(align=True)
    row.operator_context = 'INVOKE_DEFAULT'
    caption = dict(text=node['label'], text_ctxt=_caption_context(node), icon=_icon(node))
    if context.mode == 'POSE' and pose_sets.native_quick(context, create=False):
        row.menu('POSE_MT_selection_sets_select', **caption)
    else:
        row.menu(_MENU_NAMES[_QUICK_SELECT], **caption)


@contextmanager
def _search_aliases(row, names):
    # A subsequent layout context in this block can copy the previous entries.
    # End the alias after drawing its owner, including early returns.
    if not names:
        yield
        return
    row.context_string_set('axismeld_search_names', ' '.join(dict.fromkeys(names))[:256])
    try:
        yield
    finally:
        row.context_string_set('axismeld_search_names', '')


def _view_search_names(row, context, key, caption):
    if not getattr(context, 'is_menu_search', False):
        return nullcontext()
    from axismeld.commands import COMMANDS
    native = COMMANDS[key].label
    return _search_aliases(row, (native, iface(native), caption, iface(caption, MENU_CONTEXT)))


def _search_names(row, context, node, caption, *, options=False):
    """Only label fixed catalog buttons. This text is never a command argument."""
    if not node or not getattr(context, 'is_menu_search', False):
        return nullcontext()
    # TOPBAR_MT_render draws a group, including add-on items. Its title is not a
    # second name for every child. The F6 catalog still names individual actions.
    if node.get('native_key') == 'render.native':
        return nullcontext()
    identity = (node.get('options') or {}).get('maya_command') if options else node.get('maya_command')
    names = []
    if identity and identity.isascii() and identity.isidentifier():
        names.append(identity)
    if not options and node.get('action_key') in menubar_actions.WINDOW_ADAPTERS and node.get('path'):
        original = node['path'][-1]
        names.extend((original, iface(original, MENU_CONTEXT)))
    if not options and node.get('action_key') == 'editor.nla':
        names.extend(('CharacterAnimationEditor', 'Trax Editor', iface('Trax Editor', MENU_CONTEXT)))
    if not options and (node.get('command') or '').startswith('selection.'):
        from axismeld.commands import COMMANDS
        from axismeld.selection_by_type import TYPE_ALIASES
        command = COMMANDS.get(node['command'])
        if command and command.label != caption:
            # A short menu leaf like Select > All does not contain the standalone
            # translated command (e.g. 全选). Give search the registered name too.
            names.extend((command.label, iface(command.label, 'Operator')))
        alias = TYPE_ALIASES.get(node['command'])
        if alias:
            names.extend(alias[2:])
    if not options and node.get('command') == 'edit.bake_simulation':
        names.extend(('Bake Simulation', '烘焙模拟'))
    if not options and node.get('command') == 'display.transform_center':
        names.extend(('ToggleRotationPivots', 'ToggleScalePivots', 'Rotate Pivots', 'Scale Pivots'))
    if caption and caption.isascii():
        if options:
            names.append(caption + ' Options')
        elif iface(caption, _caption_context(node)) != caption:
            names.append(caption)
        joined = ''.join(char for char in caption if char.isalnum())
        if joined and joined != caption:
            names.append(joined + ('Options' if options else ''))
    return _search_aliases(row, names)


def _command_button(layout, side, **kwargs):
    return layout.operator(WM_OT_axismeld_menubar_execute.bl_idname, **kwargs)


def _draw_item(layout, context, node, *, command_button=_command_button, cache=None):
    kind = node['kind']
    if kind in {'subject', 'fx'}:
        provider = application_subjects if kind == 'subject' else application_fx
        provider.draw(layout, context, node['command'], node['label'], cache=cache)
        return
    if kind == 'application_axis':
        from axismeld.uv_editor import viewport
        viewport._draw_action(layout, context, node['command'])
        return
    if kind in {'pane_guide', 'application_shortcut', 'application_native', 'application_tools', 'gesture', 'open_cad', 'cad',
                'normal_toolkit', 'normal_transfer'}:
        application_ui.draw(layout, context, node, cache)
        return
    if node.get('id') == 'maya.common.edit.recent_commands_list' and enabled(context):
        layout.menu(AXISMELD_MT_recent_commands.bl_idname, text=node['label'],
                    text_ctxt=_caption_context(node), icon='TIME')
        return
    if node.get('id') == _QUICK_SELECT and enabled(context) and (
            set_management.route(getattr(context, 'mode', '')) is not None):
        _quick_entry(layout, context, node)
        return
    if kind in {'disabled', 'native_group'} and enabled(context):
        from axismeld.uv_editor import viewport
        if viewport.handles(node):
            caption = dict(text=node['label'], text_ctxt=_caption_context(node), icon=_icon(node))
            if viewport.draw_item(layout, context, node, caption):
                return
    if kind == 'nurbs_panel':
        from . import space_axismeld_cad as cad, space_axismeld_dock as dock
        source = menubar_runtime.resolve_source(context)
        active = False
        if source and dock.nurbs_available():
            with menubar_runtime._override(source):
                active = cad.active(bpy.context)
        row = layout.row()
        row.enabled = active
        if active:
            op = row.operator('screen.axismeld_dock_page', text=node['label'], icon=node['icon'], translate=False)
            op.page = node['label']
            op.token = menubar_runtime.source_token(context)
        else:
            op = command_button(row, 'BODY', text=node['label'], icon=node['icon'], translate=False)
            op.kind, op.key, op.token, op.reason = 'disabled', '', '', 'Enter CAD Mode in the source viewport first'
        return
    if kind == 'engine_selector':
        layout.prop_menu_enum(context.scene.render, 'engine', text=node['label'], icon=_icon(node))
        return
    if kind == 'help_operator':
        row = layout.row(align=True)
        row.operator_context = 'INVOKE_DEFAULT'
        with _search_names(row, context, node if 'tutorial' in node else None, node['label']):
            op = row.operator(node['operator'], text=node['label'], text_ctxt=_caption_context(node), icon=node['icon'])
        if 'tutorial' in node:
            op.topic = node['tutorial']
        elif node['operator'] == 'wm.url_open':
            op.url = (_MEL_DOCS_ZH if node['id'] == _MEL_REFERENCE and _feedback_chinese(context)
                      else _HELP_LINKS[node['id']][1])
        return
    if kind == 'skin_weight':
        from axismeld.skin_weight_ops import context_error
        row = layout.row(align=True)
        row.enabled = not context_error(context)
        identifier = ('object.axismeld_skin_normalize_weights' if node['skin_operation'] == 'NORMALIZE'
                      else 'object.axismeld_skin_prune_weights')
        body = row.row(align=True)
        body.operator_context = 'EXEC_REGION_WIN'
        with _search_names(body, context, node, node['label']):
            op = body.operator(identifier, text=node['label'], text_ctxt=_caption_context(node), icon=_icon(node))
        op.show_options = False
        # Explicit defaults prevent a previous F9/Options run changing body semantics.
        if node['skin_operation'] == 'NORMALIZE':
            op.lock_active = False
        else:
            op.threshold, op.keep_strongest, op.normalize_after = .01, True, True
        cell = row.row(align=True)
        cell.alignment = 'RIGHT'
        cell.operator_context = 'INVOKE_REGION_WIN'
        with _search_names(cell, context, node, node['label'], options=True):
            options = cell.operator(identifier, **gear_button(context, node['label'], _caption_context(node)))
        options.show_options = True
        if node['skin_operation'] == 'NORMALIZE':
            options.lock_active = False
        else:
            options.threshold, options.keep_strongest, options.normalize_after = .01, True, True
        return
    if kind == 'animation_native':
        row = layout.row()
        row.enabled = context.mode in node['modes']
        row.menu(node['host'], text=node['label'], icon=_icon(node))
        return
    if kind == 'rigging_native':
        from bl_ui import space_axismeld_native_rigging
        space_axismeld_native_rigging.draw_entry(layout, context, node['native_key'])
        return
    if kind == 'native_group':
        from bl_ui import space_axismeld_native_modeling
        space_axismeld_native_modeling.draw_group(layout, context, node['group_key'],
                                                include=node.get('include'))
        return
    if kind == 'separator':
        if node.get('label'):
            row = section_row(layout, context)
            row.enabled = False
            if 'label_zh' in node:
                row.label(text=application_ui.title(context, node), translate=False)
            else:
                row.label(text=node['label'], text_ctxt=_caption_context(node))
        else:
            layout.separator(factor=_RULE_HEIGHT)
        return
    row = layout.row(align=True)
    if node.get('id') in WORKSPACE_ROWS and enabled(context):
        from . import space_axismeld_workspaces
        if space_axismeld_workspaces.draw_window_item(row, context, node):
            return  # Workspace provided its own option cell.
    elif kind == 'menu':
        # Missing scene/plug-in providers remain visible placeholders. Creating
        # even a disabled native submenu would still allow an empty preview.
        # A directory containing disabled commands remains inspectable.
        if not any(child['kind'] != 'separator' for child in node.get('children', ())):
            row.enabled = False
            op = command_button(row, 'BODY', text=node['label'], text_ctxt=_caption_context(node), icon=_icon(node))
            op.kind, op.key, op.token = 'disabled', '', ''
            op.reason = node.get('reason') or 'Maya dynamic menu provider is not implemented'
            return
        menu = _MENU_NAMES[node['id']]
        if modeling_workspace(context):
            menu = _COMPONENT_MENU_HOSTS.get(node['id'], menu)
        title = menu_repeat.mark_title(row, context, node['id'], menu)
        if 'label_zh' in node:
            title.menu(menu, text=application_ui.title(context, node), translate=False, icon=_icon(node))
        else:
            title.menu(menu, text=node['label'], text_ctxt=_caption_context(node), icon=_icon(node))
    elif kind == 'native':
        with _search_names(row, context, node, node['label']):
            menubar_native.draw_native(row, context, node['native_key'], text=node['label'], icon=_icon(node),
                                       text_ctxt=_caption_context(node))
    else:
        token = menubar_runtime.source_token(context) if kind in {'command', 'action'} else ''
        key = node.get('command', '') if kind == 'command' else node.get('action_key', '')
        available, reason = menubar_runtime.available(context, kind, key, token) if token else (False, node.get('reason', 'Unavailable in Blender'))
        state = menubar_runtime.state(context, kind, key, token) if token else None
        if key == 'display.modeling_toolkit' and state:
            node = dict(node, label='Hide Modeling Toolkit' if state[1] else 'Show Modeling Toolkit')
        authored_indicator = node.get('indicator', '')
        if node.get('origin') == 'maya' and not authored_indicator:
            state = None
        if state or authored_indicator in {'checkbox', 'radio'}:
            indicator, checked = state or (authored_indicator, False)
            state_cell = row.row(align=True)
            state_cell.enabled = bool(state) and available
            state_cell.label(text='', icon=('RADIOBUT_ON' if checked else 'RADIOBUT_OFF') if indicator == 'radio' else ('CHECKBOX_HLT' if checked else 'CHECKBOX_DEHLT'))
        body = row.row(align=True)
        body.enabled = available
        if command_button is _command_button:
            _shortcut_context(body, menubar_runtime.shortcut_source(context, kind, key, token))
        caption = viewport_hud.COMMANDS[key][1] if key in viewport_hud.COMMANDS else node['label']
        if key == 'display.restore_material_color' and available:
            source = menubar_runtime._from_token(context, token, True)
            if source:
                with menubar_runtime._override(source):
                    if not bpy.context.selected_objects:
                        caption = 'Restore All Material Colors in This Viewport'
        if key == 'file.import_svg':
            from axismeld import svg_creation
            caption = svg_creation.label(context)
        if command_button is _command_button and kind == 'command' and key and node.get('id') and available:
            body.context_string_set('axismeld_menu_marking', '#' + node['id'])
        with _search_names(body, context, node if key else None, caption):
            op = command_button(body, 'BODY', text=caption, text_ctxt=_caption_context(node), icon=_icon(node))
        op.kind, op.key, op.token, op.reason = kind, key, token, reason or node.get('reason', '')
        if available and kind == 'action' and key in menubar_actions.OBJECT_WINDOWS:
            stamp = menubar_runtime.editor_stamp(context, key, token)
            body.enabled = bool(stamp)
            op.editor_subject = stamp
        if kind in {'command', 'action'} and key and node.get('id'):
            op.axismeld_shelf_key = '#' + node['id']
        if available and kind == 'action' and key in _ACTION_HINTS:
            op.reason = _ACTION_HINTS[key]
    # Options are distinct UI cells, never aliases of the main action.
    option = node.get('options')
    if option:
        cell = row.row(align=True)
        gear = gear_button(context, node['label'], _caption_context(node))
        if (option.get('kind') == 'action' and option.get('action_key') in menubar_actions.ACTION_OPTIONS and
                option['action_key'] == node.get('action_key', '') + '.options'):
            key = option['action_key']
            token = menubar_runtime.source_token(context)
            available, reason = menubar_runtime.available(context, 'action', key, token)
            stamp = menubar_runtime.editor_stamp(context, key, token) if available else ''
            cell.enabled = bool(stamp)
            with _search_names(cell, context, node, node['label'], options=True):
                op = command_button(cell, 'OPTIONS', **gear)
            op.kind, op.key, op.token = 'action', key, token
            op.editor_subject = stamp
            op.reason = reason or option['reason']
            if stamp:
                _option_shelf_source(context, node, op)
            return
        if option.get('kind') == 'command' and option.get('command') in OPTION_COMMANDS:
            token = menubar_runtime.source_token(context)
            cell.enabled, reason = menubar_runtime.available(context, 'command', option['command'], token)
            with _search_names(cell, context, node, node['label'], options=True):
                op = command_button(cell, 'OPTIONS', **gear)
            op.kind, op.key, op.token = 'command', option['command'], token
            op.reason = reason or option['reason']
            if cell.enabled:
                _option_shelf_source(context, node, op)
            return
        cell.enabled = False
        op = command_button(cell, 'OPTIONS', **gear)
        op.kind, op.key, op.token = 'disabled', '', ''
        op.reason = option.get('reason') or 'Maya option parameters are not implemented'


_TEST_RESOLUTION = 'maya.menubar.rendering.render.test_resolution'
# These are immutable captured identifiers, independent of the UI language.
_TEST_SCALES = {
    'render_settings_960x540': 100,
    '10_settings_96x54': 10, '25_settings_240x135': 25, '50_settings_480x270': 50,
    '75_settings_720x405': 75, '110_settings_1056x594': 110, '125_settings_1200x675': 125,
    '150_settings_1440x810': 150,
}


def _resolution_rows(nodes, render):
    # BKE_render_resolution(use_crop=false) truncates to whole pixels first.
    # Keep tiny previews readable without writing anything back to RenderData.
    width = max(1, render.resolution_x * render.resolution_percentage // 100)
    height = max(1, render.resolution_y * render.resolution_percentage // 100)
    full = iface('Render Settings ({width}x{height})')
    scaled = iface('{percent}% Settings ({width}x{height})')
    for node in nodes:
        percent = _TEST_SCALES.get(node['id'].rsplit('.', 1)[-1])
        if percent is not None and node['kind'] == 'disabled':
            text = full if percent == 100 else scaled
            label = text.format(percent=percent, width=max(1, width * percent // 100),
                                height=max(1, height * percent // 100))
            node = dict(node, label=label)
        yield node


def _menu_nodes(context, identifier):
    if identifier in _rendering.ENGINE_MENUS:
        # Reuse existing shelf IDs and native poll logic. A captured Maya
        # option box does not apply to a native Blender light preset.
        result = []
        for spec in _rendering.ENGINE_MENUS[identifier]:
            row = dict(spec) if 'kind' in spec else {**_NODES[spec['id']], **spec}
            row.pop('options', None)
            result.append(row)
        return result
    # Keep old shelf IDs in _NODES. The two native history rows own the drag targets.
    nodes = [n for n in _NODES[identifier].get('children', ())
             if n['id'] not in {'menubar.command.edit.repeat_native', 'menubar.command.edit.adjust_last_operation'}]
    if identifier == menubar_actions.ANIMATION_MENU:
        return menubar_actions.clip_rows(nodes)
    if identifier == WORKSPACE_MENU and enabled(context):
        from . import space_axismeld_workspaces
        return space_axismeld_workspaces.window_items(nodes)
    if identifier == 'menubar.rendering.render':
        return [dict(_rendering.ENGINE_SELECTOR_ROW) if n['id'] == _rendering.ENGINE_SELECTOR else n for n in nodes]
    if identifier == local_tutorials.ROOT and enabled(context):
        return [dict(node, kind='help_operator', operator='wm.axismeld_local_tutorial', icon='HELP',
                     tutorial=local_tutorials.ROWS[node['id']])
                if node['id'] in local_tutorials.ROWS and node['kind'] == 'disabled' else node
                for node in nodes]
    if identifier in {'menubar.help', _HELP_SCRIPTING, _HELP_SUPPORT}:
        # Keep the reference capture and IDs intact. Only replace the disabled preview entries.
        result = []
        for node in nodes:
            if node['id'] in _HELP_OMIT:
                continue
            if node['id'] == _HELP_ROOT + 'search':
                node = dict(node, kind='help_operator', operator='wm.search_operator', icon='VIEWZOOM')
            elif node['id'] == _HELP_ROOT + 'feedback':
                node = dict(node, kind='help_operator', operator='wm.axismeld_feedback', icon='URL', children=[])
            elif node['kind'] == 'disabled' and node['id'] in _HELP_LINKS:
                node = dict(node, kind='help_operator', operator='wm.url_open', icon='URL',
                            label=_HELP_LINKS[node['id']][0], reason='')
            result.append(node)
        return result
    if identifier == _TEST_RESOLUTION and getattr(context, 'scene', None):
        return list(_resolution_rows(nodes, context.scene.render))
    native = _ANIMATION_MENUS.get(identifier)
    # The global bar also draws from non-viewport areas in a tagged workspace.
    if native and (_manual_set(context) == 'ANIMATION' or (
            _style(context) == 'ANIMATION' and
            getattr(getattr(context, 'workspace', None), 'get', lambda *_: None)('axismeld_maya_layout') == 1)):
        # Reuse the Object and Pose menus, including all native polls and add-on hooks.
        # Leave the shared catalog and every Maya placeholder intact.
        modes, host, label, icon = native
        first = 1 if nodes and nodes[0]['kind'] == 'separator' else 0
        nodes.insert(first, {'kind': 'animation_native', 'host': host, 'label': label, 'icon': icon, 'modes': modes})
    return nodes


def draw_menu(layout, context, identifier):
    if palette.draw_submenu(layout, context, identifier):
        return
    if identifier == _QUICK_SELECT and context.mode in {'OBJECT', 'EDIT_MESH', 'POSE'} and enabled(context):
        _draw_quick_sets(layout, context)
        return
    if identifier == _rendering.ENGINE_SELECTOR:
        # Direct calls to the original F6 submenu use the live list too.
        layout.prop(context.scene.render, 'engine', expand=True)
        return
    nodes = _menu_nodes(context, identifier)
    grip = palette.draw_grip(layout, context, identifier, nodes)
    # Keep the single grip above built-in additions, including pane return actions.
    if identifier == 'common.windows':
        from .space_axismeld_dock import draw_return_menu
        draw_return_menu(layout, context)
    if identifier == 'common.windows' or identifier.startswith('maya.common.windows.'):
        from .space_axismeld_layout import draw_window_entries
        if draw_window_entries(layout, context, identifier) and nodes and (
                nodes[0]['kind'] != 'separator' or nodes[0].get('label')):
            layout.separator()
    columns = menu_columns(nodes, context, grip=grip)
    container = layout.row() if len(columns) > 1 else layout
    scale = max(.5, context.preferences.system.ui_scale)
    blf.size(0, context.preferences.ui_styles[0].widget.points * scale)
    source = '' if getattr(context, 'is_menu_search', False) else menubar_runtime.source_token(context)
    cache = {}
    for nodes in columns:
        column = container.column()
        if source:
            column.context_string_set('axismeld_repeat_owner', identifier)
            column.context_string_set('axismeld_repeat_token', source)
        # Measure the widget font, including separate semantic/state/option cells;
        # character counts do not predict a proportional caption's width.
        widths = [blf.dimensions(0, application_ui.title(context, node) if 'label_zh' in node else
                                 iface(node.get('label', ''), _caption_context(node)))[0] / scale + 48 +
                  (24 if node.get('options') else 0) +
                  (20 if node.get('indicator') else 0) for node in nodes]
        # Command and native rows also contain live shortcut text. Their
        # native width estimate includes those cells; a caption-only override
        # would shrink them (for example Save As + Shift Ctrl S).
        if not any(node['kind'] in {'command', 'native', 'native_group', 'rigging_native', 'gesture'} for node in nodes):
            column.ui_units_x = max(widths, default=100) / 20
        for node in nodes:
            _draw_item(column, context, node, cache=cache)


def _workspace_context(node):
    if node.get('origin') == 'maya' and node.get('label') in WORKSPACE_LABELS:
        return WORKSPACE_CONTEXT
    return None


def _caption_context(node):
    """Match the concrete UI cell, including an empty directory's grey operator."""
    if _workspace_context(node):
        return WORKSPACE_CONTEXT
    if node.get('origin') == 'maya' and node.get('label') in MENU_LABELS:
        return MENU_CONTEXT
    if node['kind'] in {'separator', 'animation_native'} or (node['kind'] == 'menu' and
            any(child['kind'] != 'separator' for child in node.get('children', ()))):
        return '*'
    return 'Operator'


def draw_bar(layout, context):
    if not enabled(context):
        return False
    layout.prop(context.window_manager, 'axismeld_menubar_set', text='')
    menu_set = getattr(context.window_manager, 'axismeld_menubar_set', 'MODELING')
    for identifier in _APPLICATION_SETS.get(menu_set, _APPLICATION_SETS['MODELING']):
        # Category captions follow a native application menu bar. Semantic icons
        # remain on every submenu and function inside the popup.
        _root_menu(layout, identifier, context=context)
    return True


def _menu_class(identifier):
    def draw(self, context):
        draw_menu(self.layout, context, identifier)
    return type(_MENU_NAMES[identifier], (Menu,), {
        '__module__': __name__, 'bl_idname': _MENU_NAMES[identifier],
        'bl_label': 'Renderer' if identifier == _rendering.ENGINE_MENU else _NODES[identifier]['label'],
        'draw': draw,
    })


def _redraw(_self, context):
    for window in context.window_manager.windows:
        if getattr(getattr(window, 'workspace', None), 'get', lambda *_: None)('axismeld_maya_layout') == 1:
            bpy.msgbus.publish_rna(key=window.workspace.path_resolve('tools', False))
        for area in window.screen.areas:
            if area.type in {'TOPBAR', 'VIEW_3D'}:
                area.tag_redraw()


class AXISMELD_MT_workspace_menu_sets(Menu):
    bl_label = 'Maya Menu Sets'

    def draw(self, _context):
        for key, label in _SET_LABELS.items():
            self.layout.menu('AXISMELD_MT_workspace_set_' + key, text=label, icon='FILE_FOLDER')


def _set_menu_class(key):
    def draw(self, context):
        for identifier in _APPLICATION_SETS[key]:
            _root_menu(self.layout, identifier, context=context, icon='FILE_FOLDER')
    return type('AXISMELD_MT_workspace_set_' + key, (Menu,), {
        '__module__': __name__, 'bl_label': _SET_LABELS[key], 'draw': draw,
    })


def register_props():
    project_folder.register()
    recent_projects.register()
    palette.hotbox_tear.clear()
    if surface_ink.clear not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(surface_ink.clear)
    if popup_choices.clear_searches not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(bpy.app.handlers.persistent(popup_choices.clear_searches))
    if menu_repeat.clear not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(menu_repeat.clear)
    if palette.clear not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(palette.clear)
    if clear_ignored_frames not in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.append(clear_ignored_frames)
    bpy.types.WindowManager.axismeld_viewport_menus = EnumProperty(
        name='Viewport Menus',
        description='Switch menu sets in 3D views for this session without changing workspaces or shortcuts',
        items=(('MAYA', 'Maya', 'Follow the current workspace and clear the manual menu set'),
               ('BLENDER', 'Blender', 'Show the original Blender menus for the current mode'),
               *((key, label, _SET_HINTS[key]) for key, label in _SET_LABELS.items())),
        default='MAYA', options={'SKIP_SAVE'}, update=_redraw,
    )
    bpy.types.WindowManager.axismeld_menubar_set = EnumProperty(
        name='Menu Set', items=tuple((key, _SET_LABELS[key], '') for key in _CATALOG['sets']),
        default='MODELING', options={'SKIP_SAVE'}, update=_redraw,
    )
    # Append to actual native providers, preserving their mode branches and
    # add-on callbacks. The header continues using these same Menu IDs.
    for identifier, root in _VIEWPORT_SUPPLEMENTS.items():
        menu = getattr(bpy.types, identifier, None)
        if menu is not None:
            def draw(self, context, root=root):
                if modeling_workspace(context):
                    draw_supplement(self.layout, context, root)
            menu.append(draw)
            _HOST_CALLBACKS.append((menu, draw))


def unregister_props():
    project_folder.unregister()
    recent_projects.unregister()
    if surface_ink.clear in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(surface_ink.clear)
    surface_ink.clear()
    if popup_choices.clear_searches in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(popup_choices.clear_searches)
    popup_choices.clear_searches()
    if menu_repeat.clear in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(menu_repeat.clear)
    menu_repeat.clear()
    from axismeld import hotbox_repeat
    hotbox_repeat.clear_cache()
    if palette.clear in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(palette.clear)
    palette.clear()
    if clear_ignored_frames in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(clear_ignored_frames)
    clear_ignored_frames()
    if hasattr(bpy.types.WindowManager, 'axismeld_viewport_menus'):
        del bpy.types.WindowManager.axismeld_viewport_menus
    for menu, draw in reversed(_HOST_CALLBACKS):
        menu.remove(draw)
    _HOST_CALLBACKS.clear()
    if hasattr(bpy.types.WindowManager, 'axismeld_menubar_set'):
        del bpy.types.WindowManager.axismeld_menubar_set


classes = ((*palette.classes, *menu_repeat.classes, *attribute_spreadsheet.classes, *file_path_editor.classes, *window_layers.classes, *window_lights.classes,
            *asset_editor.classes, *namespace_editor.classes, *modifier_profiler.classes, *window_evaluation.classes, *window_node_groups.classes,
            *object_graph.classes, *connection_editor.classes, *window_channel_control.classes, *window_light_linking.classes, *window_render_properties.classes,
            *cloud_instances.classes, *distribution_copy.classes, *distribution_edit.classes,
            *distribution_cache.classes,
            *distribution_deform.classes,
            *distribution_dynamics.classes,
            *distribution_trails.classes,
            *distribution_type.classes,
            *instance_distribution.classes, *cache_history.classes, *cache_paint.classes,
            *cache_edit.classes, *cache_files.classes, *cache_view.classes, *mesh_cache_create.classes, *window_ghost.classes, *window_motion_paths.classes, *window_stereo.classes,
            *window_hair.classes, *window_stroke_paint.classes,
            *window_deformer_links.classes, *window_field_weights.classes,
            *window_key_links.classes, *window_pass_links.classes,
            *window_camera_markers.classes,
            *window_playblast.classes, *window_node_choice.classes,
            *clip_unlink.classes,
            *simulation_cleanup.classes,
            *rig_cleanup.classes,
            *material_detach.classes,
            *dynamic_links.classes,
            *driver_cleanup.classes, *rigid_cleanup.classes, *window_ik.classes, *window_quick_rig.classes,
            *asset_cleanup.classes, *channel_cleanup.classes, *layer_cleanup.classes,
            *ink_spring.classes,
            *ink_blend.classes,
            *ink_fill.classes,
            *auto_strokes.classes, *ink_controls.classes, *ink_curves.classes,
            *ink_latest.classes, *ink_modifier.classes, *ink_sharing.classes,
            *type_unlink.classes, *layer_static.classes, *brush_presets.classes, *surface_ink.classes,
            *edit_by_type_ui.classes, *edit_keys_ui.classes, *key_bake.classes, *key_range_options.classes,
            *file_format_options.classes, *file_reference_options.classes,
            *file_save_options.classes,
            *local_tutorials.classes,
            *project_folder.classes, *recent_projects.classes, *scene_archive.classes, *selection_relationships.classes,
            AXISMELD_MT_export_selection,
            ANIM_OT_axismeld_camera_frame_drag, VIEW3D_OT_axismeld_panel_view_values, OBJECT_OT_axismeld_camera_background, OBJECT_OT_axismeld_image_plane_attributes, AXISMELD_MT_image_plane,
            AXISMELD_MT_film_fit_preview, AXISMELD_MT_camera_cuts,
            AXISMELD_MT_camera_tools, AXISMELD_MT_view_along_axis, AXISMELD_MT_view_pies, AXISMELD_MT_view_more,
            WM_OT_axismeld_recent_command, AXISMELD_MT_recent_commands,
            OBJECT_OT_axismeld_quick_set, *space_axismeld_partitions.classes, MESH_OT_axismeld_component_set, POSE_OT_axismeld_pose_set, WM_OT_axismeld_feedback, WM_OT_axismeld_menu_set,
            *application_ui.classes, *application_subjects.operator_classes(), *application_fx.operator_classes(),
            MESH_OT_axismeld_mesh_context_menu, WM_OT_axismeld_menubar_execute, AXISMELD_MT_workspace_menu_sets) +
           tuple(_menu_class(key) for key in _MENU_NAMES) +
           tuple(_set_menu_class(key) for key in _SET_LABELS))
