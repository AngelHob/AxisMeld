# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native application menus for the AxisMeld Maya key configuration."""
from hashlib import sha256
import bpy
import blf
from bpy.types import Menu, Operator
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from axismeld.commands import PRESET_NAME
from axismeld.workspace_menu_catalog import build_workspace_menubar
from axismeld import menubar_native, menubar_runtime
from axismeld.translations import iface, tip
from axismeld.translations_maya import MENU_CONTEXT, MENU_LABELS, WORKSPACE_CONTEXT, WORKSPACE_LABELS

_CATALOG = build_workspace_menubar()
_NODES = {}

def _index(nodes):
    for node in nodes:
        _NODES[node['id']] = node
        _index(node.get('children', ()))

_index(_CATALOG['menus'])
_MENU_NAMES = {key: 'AXISMELD_MT_' + sha256(key.encode()).hexdigest()[:24]
               for key, node in _NODES.items() if node['kind'] == 'menu'}
_SET_LABELS = {'MODELING': 'Modeling', 'RIGGING': 'Rigging', 'ANIMATION': 'Animation',
               'FX': 'FX', 'RENDERING': 'Rendering'}
_SET_HINTS = {
    'MODELING': 'Show Mesh, Edit Mesh, Mesh Tools, Surfaces and UV in the 3D View',
    'RIGGING': 'Show Skeleton, Skin, Constrain and Control in the 3D View',
    'ANIMATION': 'Show Key, Playback, Audio and Visualize in the 3D View',
    'FX': 'Show particles, fluids, fields and solvers in the 3D View',
    'RENDERING': 'Show Lighting/Shading, Texturing and Render in the 3D View',
}
_ACTION_HINTS = {
    'editor.outliner': 'Open the Blender Outliner in a new window and keep the current layout',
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
    'properties.attribute': 'Show the active object or bone in the Properties editor in this window',
    'properties.channel': 'Show Item in the 3D View sidebar for native channels only, without Maya layers',
}
_ANIMATION_MENUS = {
    'menubar.animation.key': (
        {'OBJECT', 'POSE'}, 'VIEW3D_MT_object_animation', 'Animation (Blender)', 'ANIM_DATA'),
    'menubar.animation.visualize': (
        {'POSE'}, 'VIEW3D_MT_pose_motion', 'Motion Paths (Blender)', 'CURVE_PATH'),
}
_SHARED_FOOTER = frozenset({'menubar.cache', 'menubar.flow', 'menubar.arnold', 'menubar.help'})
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


def enabled(context):
    configs = getattr(context.window_manager, 'keyconfigs', None)
    return getattr(getattr(configs, 'active', None), 'name', '') == PRESET_NAME


def _viewport_role(context):
    """Resolve eligibility independently of the selected menu style so users can switch back."""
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


def draw_viewport_menu_choice(layout, context):
    # After a deliberate switch even a plain Layout view needs a route back to automatic menus.
    if _viewport_role(context) or (_style(context) != 'MAYA' and enabled(context) and
                                   getattr(getattr(context, 'area', None), 'type', '') == 'VIEW_3D'):
        layout.prop_menu_enum(context.window_manager, 'axismeld_viewport_menus')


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


def _root_menu(layout, identifier, *, host=None, **kwargs):
    node = _NODES[identifier]
    layout.menu(host or _MENU_NAMES[identifier], text=node['label'],
                text_ctxt=_workspace_context(node) or '*', **kwargs)


def draw_rigging_menus(layout, context):
    if rigging_workspace(context) and not _manual_set(context):
        for identifier in _CATALOG.get('rigging_roots', ()):
            _root_menu(layout, identifier)


def draw_selected_menu_set(layout, context):
    # Modeling uses the same native hosts in both automatic and explicit modes.
    # The common menus and shared footer are already accessible from the top bar.
    role = _manual_set(context)
    if role and role != 'MODELING':
        for identifier in _CATALOG['sets'][role]:
            if not identifier.startswith('common.') and identifier not in _SHARED_FOOTER:
                _root_menu(layout, identifier)


def draw_modeling_menus(layout, context):
    if not modeling_workspace(context):
        return
    for identifier in _CATALOG.get('modeling_roots', ()):
        # Keep real native Menu hosts so their append/prepend hooks still run.
        menu = _BLENDER_MODELING_MENUS.get(identifier, _MENU_NAMES[identifier])
        if identifier == 'modeling.curves' and getattr(context, 'mode', '') == 'EDIT_CURVES':
            menu = 'VIEW3D_MT_edit_curves'
        _root_menu(layout, identifier, host=menu)


def draw_native_modeling_menu(layout, context, identifier):
    if not modeling_workspace(context):
        return False
    draw_menu(layout, context, identifier)
    return True


def draw_supplement(layout, context, identifier):
    if enabled(context):
        layout.separator()
        node = _NODES[identifier]
        layout.menu(_MENU_NAMES[identifier],
                    text=iface('Maya %s') % iface(node['label'], _workspace_context(node) or '*'),
                    translate=False, icon='FILE_FOLDER')


def draw_menu_sets_entry(layout, context):
    if enabled(context):
        layout.menu('AXISMELD_MT_workspace_menu_sets', text='Maya Menu Sets', icon='FILE_FOLDER')


def menu_columns(nodes, context):
    """Preserve every item and divider; divide only this menu's current level."""
    scale = max(.5, context.preferences.system.ui_scale)
    available = max(3, (context.window.height / scale - 100) / 22)
    columns, column, height = [], [], 0
    for index, node in enumerate(nodes):
        cost = (max(1, node.get('row_count_hint', 1)) if node['kind'] == 'native_group' else
                .3 if node['kind'] == 'separator' and not node.get('label') else 1)
        reserve = cost
        if node['kind'] == 'separator' and node.get('label'):
            # A named divider is a group heading, not an orphanable last row.
            for following in nodes[index + 1:]:
                reserve += .3 if following['kind'] == 'separator' and not following.get('label') else 1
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


class AXISMELD_OT_menu_set(Operator):
    """Select a menu set without changing the scene, tool or workspace."""
    bl_idname = 'axismeld.menu_set'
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


class AXISMELD_OT_menubar_execute(Operator):
    bl_idname = 'axismeld.menubar_execute'
    bl_label = 'AxisMeld Menu Command'
    # The trusted child operator owns Undo, exactly as the existing command dispatcher.
    bl_options = {'INTERNAL'}
    kind: StringProperty(options={'SKIP_SAVE'})
    key: StringProperty(options={'SKIP_SAVE'})
    token: StringProperty(options={'SKIP_SAVE'})
    reason: StringProperty(options={'SKIP_SAVE'})
    axismeld_shelf_index: IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_shelf_key: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_tool_target: BoolProperty(
        options={'HIDDEN', 'SKIP_SAVE'},
        get=lambda props: menubar_runtime.is_tool_target(bpy.context, props.kind, props.key, props.token),
    )

    @classmethod
    def description(cls, context, properties):
        return tip(properties.reason or 'Run this menu command in its captured source viewport',
                   'Operator')

    def execute(self, context):
        try:
            result = menubar_runtime.run(context, self.kind, self.key, self.token)
        except (RuntimeError, ValueError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        # The child owns its modal handler. This dispatcher has no modal method.
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result


def _draw_item(layout, context, node):
    kind = node['kind']
    if kind == 'skin_weight':
        from axismeld.skin_weight_ops import context_error
        row = layout.row(align=True)
        row.enabled = not context_error(context)
        identifier = ('axismeld.skin_normalize_weights' if node['skin_operation'] == 'NORMALIZE'
                      else 'axismeld.skin_prune_weights')
        body = row.row(align=True)
        body.operator_context = 'EXEC_REGION_WIN'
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
        options = cell.operator(identifier, text='', icon='PREFERENCES')
        options.show_options = True
        if node['skin_operation'] == 'NORMALIZE':
            options.lock_active = False
        else:
            options.threshold, options.keep_strongest, options.normalize_after = .01, True, True
        return
    if kind == 'animation_native':
        layout.menu(node['host'], text=node['label'], icon=_icon(node))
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
            row = layout.row()
            row.enabled = False
            row.label(text=node['label'], text_ctxt=_caption_context(node))
        else:
            layout.separator(factor=.3)
        return
    row = layout.row(align=True)
    if kind == 'menu':
        # Missing scene/plug-in providers remain visible placeholders. Creating
        # even a disabled native submenu would still allow an empty preview.
        # A directory containing disabled commands remains inspectable.
        if not any(child['kind'] != 'separator' for child in node.get('children', ())):
            row.enabled = False
            op = row.operator(AXISMELD_OT_menubar_execute.bl_idname,
                              text=node['label'], text_ctxt=_caption_context(node), icon=_icon(node))
            op.kind, op.key, op.token = 'disabled', '', ''
            op.reason = node.get('reason') or 'Maya dynamic menu provider is not implemented'
            return
        menu = _MENU_NAMES[node['id']]
        if modeling_workspace(context):
            menu = _COMPONENT_MENU_HOSTS.get(node['id'], menu)
        row.menu(menu, text=node['label'], text_ctxt=_caption_context(node), icon=_icon(node))
    elif kind == 'native':
        menubar_native.draw_native(row, context, node['native_key'], text=node['label'], icon=_icon(node))
    else:
        token = menubar_runtime.source_token(context) if kind in {'command', 'action'} else ''
        key = node.get('command', '') if kind == 'command' else node.get('action_key', '')
        available, reason = menubar_runtime.available(context, kind, key, token) if token else (False, node.get('reason', 'Unavailable in Blender'))
        state = menubar_runtime.state(context, kind, key, token) if token else None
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
        source = menubar_runtime.shortcut_source(context, kind, key, token)
        if source is not None:
            # Keep lookup identities separate from operator execution. Native
            # UI validates all owners and list membership before using them.
            for name in ('window', 'screen', 'scene', 'view_layer', 'area', 'region'):
                body.context_pointer_set('axismeld_shortcut_' + name, getattr(source, name))
        op = body.operator(AXISMELD_OT_menubar_execute.bl_idname, text=node['label'],
                           text_ctxt=_caption_context(node), icon=_icon(node))
        op.kind, op.key, op.token, op.reason = kind, key, token, reason or node.get('reason', '')
        if kind in {'command', 'action'} and key and node.get('id'):
            op.axismeld_shelf_key = '#' + node['id']
        if available and kind == 'action' and key in _ACTION_HINTS:
            op.reason = _ACTION_HINTS[key]
    # Options are distinct UI cells, never aliases of the main action.
    option = node.get('options')
    if option:
        cell = row.row(align=True)
        cell.enabled = False
        op = cell.operator(AXISMELD_OT_menubar_execute.bl_idname, text='', icon='PREFERENCES')
        op.kind, op.key, op.token = 'disabled', '', ''
        op.reason = option.get('reason') or 'Maya option parameters are not implemented'


def _menu_nodes(context, identifier):
    nodes = list(_NODES[identifier].get('children', ()))
    native = _ANIMATION_MENUS.get(identifier)
    if native and _manual_set(context) == 'ANIMATION' and getattr(context, 'mode', '') in native[0]:
        # Reuse the Object and Pose menus, including all native polls and add-on hooks.
        # Leave the shared catalog and every Maya placeholder intact.
        _, host, label, icon = native
        first = 1 if nodes and nodes[0]['kind'] == 'separator' else 0
        nodes.insert(first, {'kind': 'animation_native', 'host': host, 'label': label, 'icon': icon})
    return nodes


def draw_menu(layout, context, identifier):
    nodes = _menu_nodes(context, identifier)
    columns = menu_columns(nodes, context)
    container = layout.row() if len(columns) > 1 else layout
    scale = max(.5, context.preferences.system.ui_scale)
    blf.size(0, context.preferences.ui_styles[0].widget.points * scale)
    for nodes in columns:
        column = container.column()
        # Measure the widget font, including separate semantic/state/option cells;
        # character counts do not predict a proportional caption's width.
        widths = [blf.dimensions(0, iface(node.get('label', ''), _caption_context(node)))[0] / scale + 48 +
                  (24 if node.get('options') else 0) +
                  (20 if node.get('indicator') else 0) for node in nodes]
        # Command and native rows also contain live shortcut text. Their
        # native width estimate includes those cells; a caption-only override
        # would shrink them (for example Save As + Shift Ctrl S).
        if not any(node['kind'] in {'command', 'native', 'native_group', 'rigging_native'} for node in nodes):
            column.ui_units_x = max(widths, default=100) / 20
        for node in nodes:
            _draw_item(column, context, node)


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
    for identifier in _CATALOG['sets'].get(menu_set, _CATALOG['sets']['MODELING']):
        # Category captions follow a native application menu bar. Semantic icons
        # remain on every submenu and function inside the popup.
        _root_menu(layout, identifier)
    return True


def _menu_class(identifier):
    def draw(self, context):
        draw_menu(self.layout, context, identifier)
    return type(_MENU_NAMES[identifier], (Menu,), {
        '__module__': __name__, 'bl_idname': _MENU_NAMES[identifier],
        'bl_label': _NODES[identifier]['label'], 'draw': draw,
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
    def draw(self, _context):
        for identifier in _CATALOG['sets'][key]:
            _root_menu(self.layout, identifier, icon='FILE_FOLDER')
    return type('AXISMELD_MT_workspace_set_' + key, (Menu,), {
        '__module__': __name__, 'bl_label': _SET_LABELS[key], 'draw': draw,
    })


def register_props():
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
    if hasattr(bpy.types.WindowManager, 'axismeld_viewport_menus'):
        del bpy.types.WindowManager.axismeld_viewport_menus
    for menu, draw in reversed(_HOST_CALLBACKS):
        menu.remove(draw)
    _HOST_CALLBACKS.clear()
    if hasattr(bpy.types.WindowManager, 'axismeld_menubar_set'):
        del bpy.types.WindowManager.axismeld_menubar_set


classes = ((AXISMELD_OT_menu_set, AXISMELD_OT_menubar_execute, AXISMELD_MT_workspace_menu_sets) +
           tuple(_menu_class(key) for key in _MENU_NAMES) +
           tuple(_set_menu_class(key) for key in _SET_LABELS))
