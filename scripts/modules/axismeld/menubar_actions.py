# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed native object additions and editor windows; metadata imports without bpy."""

from . import cache_menu
from . import distribution_menu
from .workflows import CREATES as _CREATES, EDITORS as _EDITORS

ACTIONS = {}
for _key, (_label, _operator, _props, _section, _icon, _rtc) in _CREATES.items():
    ACTIONS['create.' + _key] = {
        'label': _label, 'category': 'Create', 'section': (_section,), 'icon': _icon,
        'reason': 'Native Blender object and defaults; Maya option parameters are not shared',
    }
    if _rtc:
        ACTIONS['create.' + _key]['maya_command'] = _rtc
for _key, (_label, _type, _subtype, _icon) in _EDITORS.items():
    ACTIONS['editor.' + _key] = {
        'label': _label + ' (New Window)', 'category': 'Windows', 'section': ('Editors',),
        'icon': _icon, 'reason': 'Open a new Blender editor window; existing layouts stay unchanged',
    }
OUTLINER_HINT = 'Focus the existing Outliner or open one if none exists'
ACTIONS['editor.outliner'].update(label='Outliner', reason=OUTLINER_HINT)
for _key, _label, _icon in (
        ('object_transform', 'Object Transform Properties', 'OBJECT_DATA'),
        ('modifier', 'Modifier Properties', 'MODIFIER')):
    ACTIONS['properties.' + _key] = {
        'label': _label, 'category': 'Windows',
        'section': ('General Editors', 'Blender Object Properties'), 'icon': _icon,
        'reason': 'Navigate native Blender properties in an existing editor; preserve pins and scene data',
    }

GEOMETRY_EDITOR_ROW = 'maya.common.windows.bifrost_graph_editor'
GROUP_BROWSERS = {'editor.geometry_groups', 'editor.shader_groups'}
NODE_MENU_ROWS = {
    ('common.create', 'maya.common.create.bifrost_graph', 'CreateNewBifrostGraph'): 'create.geometry_nodes_modifier',
    ('common.windows', GEOMETRY_EDITOR_ROW, ''): 'editor.geometry_nodes',
    ('common.windows', 'maya.common.windows.bifrost_browser', ''): 'editor.geometry_groups',
    ('common.windows', 'maya.common.windows.lookdevx_graph_editor', ''): 'editor.shader_groups',
}
ACTIONS['create.geometry_nodes_modifier'] = dict(
    label='New Geometry Nodes Modifier', category='Create', section=(), icon='MODIFIER',
    reason='Add a new geometry node group and modifier to the active selected object. Keep existing modifiers')
ACTIONS['editor.geometry_groups'] = dict(
    label='Browse Geometry Modifier Groups…', category='Windows', section=(), icon='NODE_SEL',
    reason='Find a geometry modifier group in this file and open it in a new pinned editor')
ACTIONS['editor.shader_groups'] = dict(
    label='Browse Shader Node Groups…', category='Windows', section=(), icon='NODE_MATERIAL',
    reason='Find a shader node group in this file and open it in a new pinned editor')
_SNAPSHOT_ROOT = 'maya.menubar.animation.visualize.'
SNAPSHOT_ROWS = {
    (_SNAPSHOT_ROOT + 'create_animation_snapshot', 'AnimationSnapshot'): 'animation.create_snapshot',
    (_SNAPSHOT_ROOT + 'update_snapshot', 'UpdateSnapshot'): 'animation.update_snapshot',
}
_SNAPSHOT_OPTIONS = {'animation.create_snapshot.options': _SNAPSHOT_ROOT + 'create_animation_snapshot.options'}
SNAPSHOT_KEYS = frozenset((*SNAPSHOT_ROWS.values(), *_SNAPSHOT_OPTIONS))
ACTIONS['animation.create_snapshot'] = dict(
    label='Create Mesh Action Snapshots…', category='Visualize', section=(), icon='CON_ACTION',
    reason='Create wire copies at sampled frames. Each copy adds a user of the original Action and follows key edits')
ACTIONS['animation.create_snapshot.options'] = dict(
    label='Mesh Action Snapshot Options', category='Visualize', section=(), icon='PREFERENCES',
    reason='Choose the start, end and frame step for 2 to 32 mesh snapshots before creating them')
ACTIONS['animation.update_snapshot'] = dict(
    label='Refresh Paused Snapshots…', category='Visualize', section=(), icon='FILE_REFRESH',
    reason='Refresh selected mesh snapshots from their linked Action and keep evaluation paused')

ACTIONS.update(cache_menu.ACTIONS)
ACTIONS.update(distribution_menu.ACTIONS)
CACHE_ROWS = {row: key for row, key in cache_menu.ROWS.items() if key not in cache_menu.OPTION_ROWS}
CACHE_SWITCHES = {}
for _enable, _verb, _rtc in ((False, 'Disable', 'DisableAllGeometryCache'),
                              (True, 'Enable', 'EnableAllGeometryCache')):
    _key = 'cache.' + _verb.lower() + '_mesh_viewport'
    _row = 'maya.menubar.cache.geometry_cache.' + _verb.lower() + '_all_caches_on_selected'
    CACHE_ROWS[_row, _rtc] = _key
    CACHE_SWITCHES[_key] = _enable
    ACTIONS[_key] = dict(label=_verb + ' Selected Mesh Caches in Viewports…',
                         category='Cache', section=('Geometry Cache',), icon='MOD_MESHDEFORM',
                         reason='Switch Mesh Cache and Mesh Sequence Cache modifiers on selected meshes '
                                'in all viewports. Render switches stay unchanged.')


MINIMIZE = 'window.minimize_application'
ACTIONS[MINIMIZE] = {
    'label': 'Minimize Application', 'category': 'Windows', 'section': (), 'icon': 'REMOVE',
    'reason': "Minimize this application's main windows and their owned windows",
}
_RAISE_WINDOWS = {'window.raise_main_window': False, 'window.raise_application_windows': True}
for _key, _all in _RAISE_WINDOWS.items():
    ACTIONS[_key] = {
        'label': 'Raise Application Windows' if _all else 'Raise Main Window',
        'category': 'Windows', 'section': (), 'icon': 'WINDOW',
        'reason': ('Bring all regular application windows to the front' if _all else
                   'Bring the main window for this editor to the front'),
    }

_PANEL_TARGETS = {'properties.attribute': 'ATTRIBUTE', 'properties.channel': 'CHANNEL',
                  'properties.tool_settings': 'TOOL'}
_PANEL_PREFIX = 'maya.common.windows.general_editors.'
PANEL_ROWS = {
    MINIMIZE: 'maya.common.windows.minimize_application',
    'window.raise_main_window': 'maya.common.windows.raise_main_window',
    'window.raise_application_windows': 'maya.common.windows.raise_application_windows',
    'properties.attribute': _PANEL_PREFIX + 'attribute_editor',
    'properties.channel': _PANEL_PREFIX + 'channel_box_layer_editor',
    'properties.tool_settings': _PANEL_PREFIX + 'tool_settings',
    'properties.render': 'maya.common.windows.rendering_editors.render_settings',
}
# Use the captured row and the runtime command together. Other menu sets can
# contain identically named commands with a different window or panel target.
RENDER_TABS = {'properties.render': 'RENDER', 'window.render_layers': 'VIEW_LAYER',
               'window.shading_group': 'MATERIAL'}
GRAPH_WINDOWS = {
    'window.hypergraph_hierarchy': (_PANEL_PREFIX + 'hypergraph_hierarchy', 'HypergraphHierarchyWindow'),
    'window.hypergraph_connections': (_PANEL_PREFIX + 'hypergraph_connections', 'HypergraphDGWindow'),
}
GRAPH_ROWS = frozenset(row for row, _ in GRAPH_WINDOWS.values())
GRAPH_OPTIONS = {key + '.options': row + '.options' for key, (row, _) in GRAPH_WINDOWS.items()}
ACTION_OPTIONS = {**GRAPH_OPTIONS, **cache_menu.OPTION_ROWS, **distribution_menu.OPTION_ROWS, **_SNAPSHOT_OPTIONS}


def graph_option(reference, key):
    option = reference.get('options') or {}
    if (key in GRAPH_WINDOWS and GRAPH_WINDOWS[key] == (reference.get('id'), reference.get('maya_command')) and
            reference.get('kind') == 'item' and not reference.get('children') and
            option.get('kind') == 'item' and option.get('maya_command') == '' and
            option.get('id') == GRAPH_OPTIONS[key + '.options'] and not option.get('children')):
        return key + '.options'
    return None


WINDOW_ADAPTERS = {
    'window.stereo_editor': ('maya.common.windows.rendering_editors.custom_stereo_rig_editor',
                             'OpenStereoRigManager'),
    **GRAPH_WINDOWS,
    'window.field_weights': ('maya.common.windows.relationship_editors.dynamic_relationships',
                              'DynamicRelationshipEditor'),
    'window.deformer_links': ('maya.common.windows.relationship_editors.deformer_sets',
                               'DeformerSetEditor'),
    'window.key_links': ('maya.common.windows.relationship_editors.character_sets',
                          'CharacterSetEditor'),
    'window.pass_links': ('maya.common.windows.relationship_editors.render_pass_sets',
                           'RenderPassSetEditor'),
    'window.camera_markers': ('maya.common.windows.relationship_editors.camera_sets', 'CameraSetEditor'),
    'window.collection_membership': ('maya.common.windows.relationship_editors.display_layers',
                                     'LayerRelationshipEditor'),
    'window.partition_membership': ('maya.common.windows.relationship_editors.partitions',
                                    'PartitionEditor'),
    'window.animation_layers': ('maya.common.windows.relationship_editors.animation_layers',
                                'AnimLayerRelationshipEditor'),
    'window.motion_trail': ('maya.common.windows.animation_editors.motion_trail_editor', 'OpenMotionTrailEditor'),
    'window.ghosting_editor': ('maya.common.windows.animation_editors.ghosting_editor', 'OpenGhostEditor'),
    'window.pose_assets': ('maya.common.windows.animation_editors.pose_editor', 'PoseEditor'),
    'window.quick_rig': ('maya.common.windows.animation_editors.quick_rig', 'QuickRigEditor'),
    'window.ik_editor': ('maya.common.windows.animation_editors.humanik', 'HIKCharacterControlsTool'),
    'window.hair_curves': ('maya.common.windows.modeling_editors.xgen_editor', 'OpenXGenEditor'),
    'window.stroke_paint': ('maya.common.windows.modeling_editors.paint_effects', 'PaintEffectsWindow'),
    'editor.trax': ('maya.common.windows.animation_editors.trax_editor', 'CharacterAnimationEditor'),
    'editor.sequencer': ('maya.common.windows.animation_editors.camera_sequencer', 'SequenceEditor'),
    'window.channel_control': ('maya.common.windows.general_editors.channel_control', 'ChannelControlEditor'),
    'window.light_centric': ('maya.common.windows.relationship_editors.light_linking.light_centric', 'LightCentricLightLinkingEditor'),
    'window.object_centric': ('maya.common.windows.relationship_editors.light_linking.object_centric', 'ObjectCentricLightLinkingEditor'),
    'window.render_flags': ('maya.common.windows.rendering_editors.rendering_flags', 'RenderFlagsWindow'),
    'window.shading_group': ('maya.common.windows.rendering_editors.shading_group_attributes', 'ShadingGroupAttributeEditor'),
    'window.home': ('maya.common.windows.home', 'AppHome'),
    'window.drivers': ('maya.common.windows.animation_editors.expression_editor', 'ExpressionEditor'),
    'window.render_layers': ('maya.common.windows.rendering_editors.render_setup', 'RenderSetupWindow'),
    'window.light_editor': ('maya.common.windows.rendering_editors.light_editor', 'OpenLightEditor'),
    'window.file_paths': (_PANEL_PREFIX + 'file_path_editor', 'FilePathEditor'),
    'window.display_layers': (_PANEL_PREFIX + 'display_layer_editor', 'DisplayLayerEditorWindow'),
    'window.connection_editor': (_PANEL_PREFIX + 'connection_editor', 'ConnectionEditor'),
    'window.namespace_editor': (_PANEL_PREFIX + 'namespace_editor', 'NamespaceEditor'),
    'window.modifier_profiler': (_PANEL_PREFIX + 'profiler', 'ProfilerTool'),
    'window.evaluation_graph': (_PANEL_PREFIX + 'evaluation_toolkit', 'EvaluationToolkit'),
    'window.asset_editor': (_PANEL_PREFIX + 'asset_editor', 'AssetEditor'),
    'window.component_editor': (_PANEL_PREFIX + 'component_editor', 'ComponentEditor'),
    'editor.viewport': ('maya.common.windows.general_editors.viewport', 'DisplayViewport'),
    'window.attribute_spreadsheet': ('maya.common.windows.general_editors.attribute_spread_sheet', 'SpreadSheetEditor'),
    'editor.text': ('maya.common.windows.general_editors.script_editor', 'ScriptEditor'),
    'editor.console': ('maya.common.windows.general_editors.command_shell', 'CommandShell'),
    'editor.nla': ('maya.common.windows.animation_editors.time_editor', 'TimeEditorWindow'),
    'editor.shape': ('maya.common.windows.animation_editors.shape_editor', 'ShapeEditor'),
    'editor.shader': ('maya.common.windows.rendering_editors.hypershade', 'HypershadeWindow'),
    'editor.nodes': ('maya.common.windows.node_editor', 'NodeEditorWindow'),
    'editor.assets': ('maya.common.windows.content_browser', 'OpenContentBrowser'),
}
LEGACY_EDITORS = ('editor.text', 'editor.console', 'editor.nla', 'editor.shader')
for _key, _label, _icon, _hint in (
        ('window.collection_membership', 'Collection Membership (Selection)', 'OUTLINER_COLLECTION',
         'Review and edit direct collection links of selected objects in this view layer'),
        ('window.partition_membership', 'Partitioned Object Sets (Selection)', 'GROUP',
         'Review and edit selected objects in mutually exclusive local quick sets'),
        ('window.animation_layers', 'Animation Layers (Object NLA Tracks)', 'NLA_PUSHDOWN',
         'Show NLA tracks for the selected active object without changing the sidebar'),
        ('window.field_weights', 'Field Weights (Active Object)', 'FORCE_FORCE',
         'Edit effector collections and field weights on existing cloth, soft body, fluid domain or particle systems'),
        ('window.deformer_links', 'Modifiers and Vertex Groups', 'MOD_VERTEX_WEIGHT',
         'Edit one modifier mask and its inversion without changing vertex weights'),
        ('window.key_links', 'Keying Sets and Channels', 'KEYINGSET',
         'Edit scene keying sets and their data paths without inserting keyframes'),
        ('window.pass_links', 'View Layer and Render Passes', 'RENDERLAYERS',
         'Edit passes on the current view layer using the active render engine'),
        ('window.camera_markers', 'Camera Markers (Frame Switching)...', 'CAMERA_DATA',
         'Go to a timeline marker or bind the active camera for scene and render camera cuts'),
        ('window.quick_rig', 'Quick Rig', 'ARMATURE_DATA',
         'Place a starter bone, edit an armature or open native armature binding tools'),
        ('window.ik_editor', 'Armature IK Editor', 'CON_KINEMATIC',
         'Inspect IK and Spline IK on the active armature and locate the owner bone in Pose Mode'),
        ('window.hair_curves', 'Hair Curves Editor', 'CURVES_DATA',
         'Edit the surface, UV map, material slots and grooming controls for the active hair curves'),
        ('window.stroke_paint', 'Grease Pencil Drawing Tools', 'BRUSH_DATA',
         'Open layer, material and drawing tools for the active Grease Pencil object'),
        ('window.create_stereo_layer', 'Stereo Camera Collections…', 'OUTLINER_COLLECTION',
         'Organize stereo cameras in a separate collection without changing scene links or compositing'),
        ('window.stereo_eye_preview', 'New Stereo Eye Preview Window…', 'CAMERA_STEREO',
         'Open a copy of this camera view for one eye without changing the source viewport'),
        ('window.pose_assets', 'Armature Pose Assets...', 'POSE_HLT',
         'Open the Blender Pose Library in Pose Mode. Click to apply a pose or right-click for editing options'),
        ('window.ghosting_editor', 'Grease Pencil Onion Skinning', 'ONIONSKIN_ON',
         'Edit onion skinning in this viewport and on the active Grease Pencil object and layer'),
        ('window.motion_trail', 'Motion Paths (Object)', 'CURVE_PATH',
         'Set the range, calculate and display the selected object’s motion path without editing keyframes'),
        ('editor.trax', 'Trax · Nonlinear Animation (New Window)', 'NLA',
         'Open the Blender Nonlinear Animation Editor in a new window and keep the current layout'),
        ('editor.sequencer', 'Video Sequencer (New Window)', 'SEQUENCE',
         'Open the Blender Video Sequencer in a new window and keep the current panel'),
        ('window.channel_control', 'Channel Control (Transform Locks)', 'DECORATE_LOCKED',
         "Review the active object's channels and change individual transform locks together"),
        ('window.light_centric', 'Light-Centric (Active Light)', 'LIGHT_DATA',
         "Edit the active light's receiver collection using Blender Light Linking"),
        ('window.object_centric', 'Object-Centric (Direct Links)', 'LINKED',
         "Find direct receiver links to the active object in this view layer"),
        ('window.render_flags', 'Rendering Flags (Object Visibility)', 'RESTRICT_RENDER_OFF',
         "Edit render visibility for the active object using the current render engine"),
        ('window.shading_group', 'Active Material Properties', 'MATERIAL_DATA',
         "Open material slots and properties for the active object"),
        ('window.home', 'Home (Splash Screen)', 'HOME',
         'Show startup templates and recent files without changing startup preferences'),
        ('window.drivers', 'Driver Expression Editor', 'DRIVER',
         'Open the Blender Drivers Editor to view or edit driver expressions'),
        ('window.render_layers', 'Render Setup (View Layer)', 'RENDERLAYERS',
         'Open View Layer Properties for render passes without changing the render engine'),
        ('window.stereo_editor', 'Stereo Camera Settings', 'CAMERA_DATA',
         'Adjust native stereo settings on the active selected camera'),
        ('window.stereo_group_editor', 'Stereo Camera Group Settings', 'OUTLINER_OB_GROUP_INSTANCE',
         'Switch between cameras without changing the active object or render camera'),
        ('window.light_editor', 'Light Editor', 'OUTLINER_OB_LIGHT',
         'Find lights and adjust color and power in the current view layer'),
        ('window.display_layers', 'Display Layer Editor (Collections)', 'OUTLINER_COLLECTION',
         'Manage collections in the current view layer without changing the layout'),
        ('window.file_paths', 'File Path Editor (Read Only)', 'FILE_FOLDER',
         'Browse and copy referenced file paths without relinking files'),
        ('window.hypergraph_hierarchy', 'Hypergraph: Object Hierarchy', 'OUTLINER',
         'Browse object parents and children in this view layer. Filter, refocus or select an object.'),
        ('window.hypergraph_connections', 'Hypergraph: Direct Object Connections', 'NODETREE',
         'Browse parent links and supported modifier, constraint and driver dependencies without editing nodes.'),
        ('window.hypergraph_hierarchy.options', 'Object Hierarchy Options', 'PREFERENCES',
         'Choose parents, children or both and start from the active object or list for this opening.'),
        ('window.hypergraph_connections.options', 'Object Connection Options', 'PREFERENCES',
         'Choose inputs, outputs or both and start from the active object or list for this opening.'),
        ('window.asset_editor', 'Asset Editor', 'OUTLINER_OB_GROUP_INSTANCE',
         'Browse object and collection assets in this file, select available members or edit local metadata'),
        ('window.evaluation_graph', 'Viewport Dependency Graph…', 'RNA',
         'Read graph statistics and count data-blocks in this view layer without forcing evaluation'),
        ('window.modifier_profiler', 'Modifier Timings (Active Object)…', 'MOD_TIME',
         'Read the latest viewport modifier timings for the active object without forcing an update'),
        ('window.namespace_editor', 'Namespace Editor', 'SORTALPHA',
         'Browse object namespaces, select members or preview exact object names before applying'),
        ('window.connection_editor', 'Connection Editor (Transform Drivers)', 'DRIVER',
         'Connect one local transform channel between two selected objects without replacing animation'),
        ('window.component_editor', 'Component Editor · Active Vertex Weights', 'GROUP_VERTEX',
         'Edit existing weights on the active vertex in the native Vertex Weights panel'),
        ('editor.viewport', '3D Viewport (New Window)', 'VIEW3D',
         "Open an independent 3D viewport and keep the current layout"),
        ('window.attribute_spreadsheet', 'Attribute Spread Sheet (Transforms)', 'SPREADSHEET',
         "Edit individual transform values of selected objects in a table"),
        ('editor.shape', 'Shape Key Editor (New Window)', 'SHAPEKEY_DATA',
         "Open the active object's existing shape keys in a new Dope Sheet"),
        ('editor.nodes', 'Node Editor (New Window)', 'NODETREE',
         "Choose Geometry Nodes or Compositor in a new window"),
        ('editor.assets', 'Asset Browser (New Window)', 'ASSET_MANAGER',
         "Browse Blender assets in a new window")):
    ACTIONS[_key] = dict(label=_label, category='Windows', section=(), icon=_icon, reason=_hint)

WINDOW_EDITOR_ROWS = {
    **GRAPH_OPTIONS,
    **{key: row for key, (row, _) in WINDOW_ADAPTERS.items()},
    'editor.outliner': 'maya.common.windows.outliner',
    'editor.graph': 'maya.common.windows.animation_editors.graph_editor',
    'editor.dopesheet': 'maya.common.windows.animation_editors.dope_sheet',
}
HOTBOX_WINDOWS = {**PANEL_ROWS, **WINDOW_EDITOR_ROWS}
ANIMATION_MENU = 'maya.common.windows.animation_editors'
PANEL_MENU = 'maya.pane.panels.panel'


def clip_rows(nodes, *, hotbox=False, panel=False):
    """Present one NLA destination while retaining both command IDs in the catalog."""
    field = 'command' if hotbox else 'action_key'
    if panel:
        time, trax = PANEL_MENU + '.time_editor', PANEL_MENU + '.trax_editor'
        expected = {time: 'panel.time_editor', trax: 'panel.trax_editor'}
        label = 'Time / Trax'
    else:
        time, trax = WINDOW_EDITOR_ROWS['editor.nla'], WINDOW_EDITOR_ROWS['editor.trax']
        expected = {time: 'editor.nla', trax: 'editor.trax'}
        label = 'Nonlinear Animation (Time / Trax)' if hotbox else 'Nonlinear Animation (Time / Trax) (New Window)'
    pair = [(n['id'], n.get(field)) for n in nodes if n['id'] in expected]
    if len(pair) != 2 or dict(pair) != expected:
        return nodes
    return [dict(n, label=label) if n['id'] == time else n for n in nodes if n['id'] != trax]


STEREO = 'create.stereo_camera'
STEREO_GROUP = 'create.multi_stereo_rig'
STEREO_ACTIONS = (STEREO, STEREO_GROUP)
STEREO_PANEL_EDITS = ('window.create_stereo_layer', 'window.stereo_eye_preview')
STEREO_EDITS = ('window.stereo_editor', 'window.stereo_group_editor', *STEREO_PANEL_EDITS)
STEREO_ROWS = {
    'maya.menubar.rendering.stereo.' + parent + '.' + leaf: key
    for stem, suffix, actions in (
        ('create', '_fc2dd94212_2', (('stereo_camera', STEREO), ('multi_stereo_rig', STEREO_GROUP))),
        ('editors', '_191d05fa7a_2', (('custom_stereo_rig', STEREO_EDITS[0]),
                                     ('custom_multi_rig', STEREO_EDITS[1]))))
    for parent in (stem, stem + suffix) for leaf, key in actions
}
ACTIONS[STEREO_GROUP] = dict(
    label='Near/Mid/Far Stereo Camera Group...', category='Create', section=('Cameras',), icon='OUTLINER_OB_CAMERA',
    reason='Create three stereo cameras under one Empty with separate convergence distances, without layer compositing')
ACTIONS[STEREO] = dict(label='Stereo Camera', category='Create', section=('Cameras',), icon='CAMERA_STEREO',
                       reason='Create a native stereo camera in a Stereo 3D scene without changing render settings')
HOTBOX_CREATES = {
    STEREO: 'maya.common.create.cameras.stereo_camera',
    STEREO_GROUP: 'maya.common.create.cameras.multi_stereo_rig',
    'create.camera': 'maya.common.create.cameras.camera',
    'create.light_sun': 'maya.common.create.lights.directional_light',
    'create.light_point': 'maya.common.create.lights.point_light',
    'create.light_spot': 'maya.common.create.lights.spot_light',
    'create.light_area': 'maya.common.create.lights.area_light',
}
CREATE_BINDINGS = {(row, ACTIONS[key].get('maya_command', '')): key for key, row in HOTBOX_CREATES.items()}
PANEL_BINDINGS = {
    **{pair: key for key, pair in WINDOW_ADAPTERS.items()},
    (PANEL_ROWS[MINIMIZE], 'MinimizeApplication'): MINIMIZE,
    (PANEL_ROWS['window.raise_main_window'], 'RaiseMainWindow'): 'window.raise_main_window',
    (PANEL_ROWS['window.raise_application_windows'], 'RaiseApplicationWindows'): 'window.raise_application_windows',
    (WINDOW_EDITOR_ROWS['editor.outliner'], 'OutlinerWindow'): 'editor.outliner',
    (WINDOW_EDITOR_ROWS['editor.graph'], 'GraphEditor'): 'editor.graph',
    (WINDOW_EDITOR_ROWS['editor.dopesheet'], 'DopeSheetEditor'): 'editor.dopesheet',
    (PANEL_ROWS['properties.attribute'], 'AttributeEditor'): 'properties.attribute',
    (PANEL_ROWS['properties.channel'], 'OpenChannelsLayers'): 'properties.channel',
    (PANEL_ROWS['properties.tool_settings'], 'ToolSettingsWindow'): 'properties.tool_settings',
    (PANEL_ROWS['properties.render'], 'RenderGlobalsWindow'): 'properties.render',
}
for _key, _label, _icon, _reason in (
        ('properties.tool_settings', 'Tool Settings', 'TOOL_SETTINGS',
         'Show the active tool settings without toggling the sidebar'),
        ('properties.attribute', 'Attribute Editor', 'PROPERTIES',
         'Show the Attribute Editor or navigate native Properties in this window'),
        ('properties.channel', 'Channel Box / Layer Editor', 'PROPERTIES',
         'Show the Channel Box and Layer Editor or the native Item sidebar')):
    ACTIONS[_key] = {
        'label': _label, 'category': 'Windows', 'section': ('General Editors',),
        'icon': _icon, 'reason': _reason,
    }

_PROPERTY_TARGETS = {'properties.object_transform': 'OBJECT', 'properties.modifier': 'MODIFIER'}
ACTIONS['properties.render'] = {
    'label': 'Render Settings', 'category': 'Windows', 'section': ('Rendering Editors',),
    'maya_command': 'RenderGlobalsWindow', 'icon': 'RENDER_RESULT',
    'reason': 'Open Render Properties for this scene without changing pins or searches',
}


def _render_editor(context, key='properties.render'):
    from . import menubar_runtime
    windows = [context.window]
    windows.extend(w for w in context.window_manager.windows if w.parent == context.window and
                   not w.screen.is_temporary and w.scene == context.scene and
                   w.workspace == context.window.workspace and
                   (key == 'properties.render' or w.view_layer == context.view_layer))
    for window in windows:
        for area in window.screen.areas:
            if (area.type != 'PROPERTIES' or not menubar_runtime._visible(area) or
                    not menubar_runtime._regions(area)):
                continue
            space = area.spaces.active
            if not space.use_pin_id and space.pin_id is None and not space.search_filter:
                return menubar_runtime.Source(window, window.screen, window.scene, window.view_layer), area
    return None


def render_target(context, key='properties.render'):
    """Keep a deferred request from falling back to window creation after target loss."""
    editor = _render_editor(context, key)
    if not editor:
        return ()
    source, area = editor
    from . import menubar_runtime
    return tuple(_identity(item) for item in (
        source.window, source.screen, source.scene, source.view_layer,
        area, area.spaces.active, menubar_runtime._regions(area)[0]))


def _identity(value):
    return value.as_pointer() if hasattr(value, 'as_pointer') else id(value)


def _live_window(context):
    window = getattr(context, 'window', None)
    manager = getattr(context, 'window_manager', None)
    return bool(window and manager and
                any(_identity(item) == _identity(window) for item in manager.windows))


_LIGHT_LINKS = frozenset({'window.light_centric', 'window.object_centric'})
_RENDER_OBJECT = frozenset({'window.render_flags', 'window.shading_group'})
_MEMBERSHIP = frozenset({'window.collection_membership', 'window.partition_membership'})
OBJECT_WINDOWS = _LIGHT_LINKS | _RENDER_OBJECT | _MEMBERSHIP | {
    *SNAPSHOT_KEYS,
    *distribution_menu.ACTIONS, *cache_menu.ACTIONS, 'create.geometry_nodes_modifier',
    'window.field_weights', 'window.deformer_links', 'window.key_links', 'window.pass_links',
    'window.camera_markers',
    'window.quick_rig',
    'window.ik_editor',
    'window.hair_curves',
    'window.motion_trail', 'window.ghosting_editor', 'window.pose_assets', 'window.stroke_paint', *STEREO_EDITS,
    *GRAPH_WINDOWS, *GRAPH_OPTIONS, 'window.asset_editor', 'window.modifier_profiler', 'window.evaluation_graph',
    'window.channel_control', 'window.animation_layers', 'window.connection_editor', 'window.namespace_editor',
}


def _object_editor(key):
    if key in SNAPSHOT_KEYS:
        from . import animation_snapshots
        return animation_snapshots
    if key in distribution_menu.CREATE_KEYS:
        from . import instance_distribution
        return instance_distribution
    if key in distribution_menu.EDIT_KEYS:
        from . import distribution_edit
        return distribution_edit
    if key == 'mash.distribute_on_points':
        from . import cloud_instances
        return cloud_instances
    if key in {'mash.cache_network'}:
        from . import distribution_cache
        return distribution_cache
    if key in {'mash.deform_points', 'mash.blend_mesh'}:
        from . import distribution_deform
        return distribution_deform
    if key in {'mash.shell_dynamics', 'mash.add_solver', 'mash.assign_solver'}:
        from . import distribution_dynamics
        return distribution_dynamics
    if key in {'mash.distribution_trails'}:
        from . import distribution_trails
        return distribution_trails
    if key in {'mash.connect_type_svg'}:
        from . import distribution_type
        return distribution_type
    if key in distribution_menu.ACTIONS:
        from . import distribution_copy
        return distribution_copy
    if key == cache_menu.HISTORY:
        from . import cache_history
        return cache_history
    if key in cache_menu.PAINT_COMMANDS:
        from . import cache_paint
        return cache_paint
    if key in cache_menu.EDIT_COMMANDS:
        from . import cache_edit
        return cache_edit
    if key in cache_menu.PC2_COMMANDS:
        from . import mesh_cache_create
        return mesh_cache_create
    if key == 'create.geometry_nodes_modifier':
        from . import window_node_groups
        return window_node_groups
    if key in cache_menu.ARCHIVE_COMMANDS:
        from . import cache_files
        return cache_files
    if key == 'window.field_weights':
        from . import window_field_weights
        return window_field_weights
    if key == 'window.deformer_links':
        from . import window_deformer_links
        return window_deformer_links
    if key == 'window.key_links':
        from . import window_key_links
        return window_key_links
    if key == 'window.pass_links':
        from . import window_pass_links
        return window_pass_links
    if key == 'window.camera_markers':
        from . import window_camera_markers
        return window_camera_markers
    if key in STEREO_EDITS:
        from . import window_stereo
        return window_stereo
    if key in GRAPH_WINDOWS or key in GRAPH_OPTIONS:
        from . import object_graph
        return object_graph
    if key == 'window.asset_editor':
        from . import asset_editor
        return asset_editor
    if key == 'window.evaluation_graph':
        from . import window_evaluation
        return window_evaluation
    if key == 'window.modifier_profiler':
        from . import modifier_profiler
        return modifier_profiler
    if key == 'window.namespace_editor':
        from . import namespace_editor
        return namespace_editor
    if key == 'window.connection_editor':
        from . import connection_editor
        return connection_editor
    if key in _MEMBERSHIP:
        from . import selection_relationships
        return selection_relationships
    if key == 'window.quick_rig':
        from . import window_quick_rig
        return window_quick_rig
    if key == 'window.ik_editor':
        from . import window_ik
        return window_ik
    if key == 'window.hair_curves':
        from . import window_hair
        return window_hair
    if key == 'window.stroke_paint':
        from . import window_stroke_paint
        return window_stroke_paint
    if key == 'window.ghosting_editor':
        from . import window_ghost
        return window_ghost
    if key == 'window.motion_trail':
        from . import window_motion_paths
        return window_motion_paths
    if key == 'window.pose_assets':
        from . import window_pose_assets
        return window_pose_assets
    if key == 'window.animation_layers':
        from . import window_layers
        return window_layers
    if key in _LIGHT_LINKS:
        from . import window_light_linking
        return window_light_linking
    if key in _RENDER_OBJECT:
        from . import window_render_properties
        return window_render_properties
    if key == 'window.channel_control':
        from . import window_channel_control
        return window_channel_control
    raise ValueError('Unknown object editor')


def object_target(context, key):
    """Keep only session identities while a menu or its release handler owns the mouse."""
    try:
        if key == 'window.channel_control':
            obj = context.active_object
            return (obj.session_uid,) if obj and context.mode == 'OBJECT' else None
        return _object_editor(key).target(context, key)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return None


def shape_target(context):
    obj = getattr(context, 'active_object', None)
    keys = getattr(getattr(obj, 'data', None), 'shape_keys', None)
    return (obj.session_uid, keys.session_uid) if keys else ()


def available(context, key, *, hotbox=False):
    if key not in ACTIONS:
        return False, 'Unknown menubar action'
    try:
        if not _live_window(context):
            return False, 'Source window is unavailable'
        import bpy
        if key in CACHE_SWITCHES:
            from . import cache_view
            return cache_view.available(context, CACHE_SWITCHES[key])
        if key == MINIMIZE:
            import sys
            if sys.platform != 'win32' or 'axismeld_minimize_application' not in dir(bpy.ops.wm):
                return False, 'Minimize Application requires the Windows desktop build'
            with bpy.context.temp_override(window=context.window):
                return ((True, '') if bpy.ops.wm.axismeld_minimize_application.poll()
                        else (False, 'Exit full screen and finish other operations before minimizing'))
        if key in _RAISE_WINDOWS:
            import sys
            if sys.platform != 'win32':
                return False, 'Window raising is available on Windows only'
            with bpy.context.temp_override(window=context.window):
                return ((True, '') if bpy.ops.wm.axismeld_raise_windows.poll()
                        else (False, 'Source window is unavailable'))
        if key in _PANEL_TARGETS:
            from . import property_navigation
            return property_navigation.menu_panel(context, _PANEL_TARGETS[key], hotbox=hotbox, windows=True)
        if key in _PROPERTY_TARGETS:
            from . import property_navigation
            return property_navigation.available(context, _PROPERTY_TARGETS[key])
        if key in STEREO_ACTIONS:
            from . import stereo_camera
            return stereo_camera.available(context, key)
        if hotbox and key not in HOTBOX_CREATES:
            if key not in WINDOW_EDITOR_ROWS and key not in STEREO_PANEL_EDITS and key != 'properties.render':
                return False, 'Unknown menubar action'
            from bl_ui import space_axismeld_dock
            if not space_axismeld_dock.hotbox_editor_available(context):
                return False, 'Source window is unavailable'
        if key in OBJECT_WINDOWS:
            editor = _object_editor(key)
            return editor.available(context) if key == 'window.channel_control' else editor.available(context, key)
        if key in GROUP_BROWSERS:
            from . import window_node_groups
            return window_node_groups.available(context, key)
        if key == 'window.light_editor':
            from . import window_lights
            return window_lights.available(context)
        if key in {'window.home', 'window.drivers'}:
            if bpy.app.background:
                return False, 'Editor windows require the graphical application'
            op = bpy.ops.wm.splash if key == 'window.home' else bpy.ops.screen.drivers_editor_show
            with bpy.context.temp_override(window=context.window):
                return (True, '') if op.poll() else (False, 'Native operation is unavailable')
        if key == 'window.file_paths':
            from . import file_path_editor
            return file_path_editor.available(context)
        if key == 'window.display_layers':
            from . import window_layers
            return window_layers.available(context)
        if key == 'window.component_editor':
            from . import component_editor
            return component_editor.available(context)
        if key.startswith('editor.') or key in RENDER_TABS or key == 'window.attribute_spreadsheet':
            if bpy.app.background:
                return False, 'Editor windows require the graphical application'
            if key == 'window.attribute_spreadsheet':
                from . import attribute_spreadsheet
                return attribute_spreadsheet.available(context)
            if key == 'editor.nodes':
                from . import window_node_choice
                return window_node_choice.available(context)
            if key == 'editor.shape' and not shape_target(context):
                return False, 'The active object has no shape keys'
            if key in RENDER_TABS and _render_editor(context, key):
                return True, ''
            with bpy.context.temp_override(window=context.window):
                return (True, '') if bpy.ops.wm.window_new.poll() else (False, 'Cannot create a new window')
        if context.mode != 'OBJECT':
            return False, 'Requires Object mode'
        area, region = context.area, context.region
        if not (area and area.type == 'VIEW_3D' and region and region.type == 'WINDOW' and
                any(_identity(item) == _identity(area) for item in context.window.screen.areas) and
                any(_identity(item) == _identity(region) for item in area.regions)):
            return False, 'Requires a live 3D viewport source'
        if not context.scene.is_editable:
            return False, 'Scene is not editable'
        operator = getattr(bpy.ops.object, _CREATES[key[7:]][1])
        with bpy.context.temp_override(window=context.window, area=area, region=region):
            return (True, '') if operator.poll() else (False, 'Native operation is unavailable')
    except (ImportError, AttributeError, ReferenceError, RuntimeError):
        return False, 'Source context or native operation is unavailable'


def focus_outliner(*, libraries=False):
    """Return None only when the native lookup permits the original creation path."""
    import bpy
    result = bpy.ops.screen.axismeld_focus_outliner('EXEC_DEFAULT', False, libraries=libraries)
    if result == {'PASS_THROUGH'}:
        return None
    return {'FINISHED'} if result == {'FINISHED'} else {'CANCELLED'}


def initialize_new_editor(context, *, hierarchy=False):
    """Only for a newly created single-editor child, never a reused or detached area."""
    import bpy
    from bl_ui.space_axismeld_layout import is_maya_panel

    area = context.area
    if not area or area.type == 'VIEW_3D' or not context.window.parent or not is_maya_panel(context):
        return
    if hierarchy and area.type == 'OUTLINER':
        from bl_ui.space_outliner import init_maya_outliner
        init_maya_outliner(area.spaces.active)
    if not area.spaces.active.show_region_header:
        return
    header = next((r for r in area.regions if r.type == 'HEADER'), None)
    if not header or header.alignment != 'BOTTOM':
        return
    # Keep the native editor selector first and move the matching footer to the opposite edge.
    for region in area.regions:
        if ((region.type in {'HEADER', 'TOOL_HEADER'} and region.alignment == 'BOTTOM') or
                (region.type == 'FOOTER' and region.alignment == 'TOP')):
            with context.temp_override(region=region):
                bpy.ops.screen.region_flip('EXEC_DEFAULT', False)


def _open_editor(context, key, *, group=None, hierarchy=False):
    import bpy
    manager = context.window_manager
    subject = None
    if key == 'window.shading_group':
        obj = context.active_object
        if not obj or not obj.active_material:
            return {'CANCELLED'}
        subject = context.scene, context.view_layer, obj, obj.active_material
    before = {_identity(window) for window in manager.windows}
    existing_screens = {_identity(window.screen) for window in manager.windows}
    with bpy.context.temp_override(window=context.window):
        result = bpy.ops.wm.window_new('EXEC_DEFAULT', False)
    created = [window for window in manager.windows if _identity(window) not in before]
    # wm.window_new uses WM_window_open(temp=false): it cannot reuse a window.
    # Still require the exact one-new-window postcondition before modifying UI.
    if len(created) != 1:
        return {'CANCELLED'}
    target = created[0]
    try:
        if result != {'FINISHED'} or _identity(target.screen) in existing_screens or len(target.screen.areas) != 1:
            raise RuntimeError('New editor window did not own an independent single-area screen')
        if subject:
            active = target.view_layer.objects.active
            if not active or (target.scene, target.view_layer, active, active.active_material) != subject:
                raise RuntimeError('Material editor target changed')
        area = target.screen.areas[0]
        if key in RENDER_TABS:
            area_type, subtype = 'PROPERTIES', RENDER_TABS[key]
        elif key == 'editor.shape':
            area_type, subtype = 'DOPESHEET_EDITOR', 'SHAPEKEY'
        else:
            _, area_type, subtype, _ = _EDITORS[key[7:]]
        with bpy.context.temp_override(window=target, area=area):
            area.type = area_type
            if area_type == 'PROPERTIES':
                area.spaces.active.context = subtype
                if area.spaces.active.context != subtype:
                    raise RuntimeError('Render Properties are unavailable')
            elif area_type == 'NODE_EDITOR':
                area.spaces.active.tree_type = subtype
                if area.spaces.active.tree_type != subtype:
                    raise RuntimeError('Node editor subtype did not change')
                if group is not None:
                    from . import window_node_groups
                    tree = window_node_groups.resolve(*group)
                    if not tree or tree.bl_idname != subtype:
                        raise RuntimeError('Node group changed')
                    space = area.spaces.active
                    if subtype == 'GeometryNodeTree':
                        space.node_tree_sub_type = 'MODIFIER'
                    space.pin = True
                    space.node_tree = tree
                    if not space.pin or space.node_tree != tree:
                        raise RuntimeError('Unable to pin the requested node group')
            elif subtype == 'SHAPEKEY':
                area.spaces.active.mode = 'SHAPEKEY'
                if area.spaces.active.mode != 'SHAPEKEY':
                    raise RuntimeError('Shape Key Editor is unavailable')
            elif subtype == 'UV':
                area.ui_type = 'UV'
                if area.ui_type != 'UV':
                    raise RuntimeError('UV editor subtype did not change')
            if area.type != area_type:
                raise RuntimeError('Editor type did not change')
            initialize_new_editor(bpy.context, hierarchy=hierarchy)
        return {'FINISHED'}
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        # Only the uniquely identified window created by this call is closed.
        with bpy.context.temp_override(window=target):
            bpy.ops.wm.window_close('EXEC_DEFAULT', False)
        return {'CANCELLED'}


def _schedule_minimize(context):
    """Let the native menu close before changing the OS window state."""
    import bpy
    from . import menubar_runtime

    token = menubar_runtime.source_token(context)
    window_id = _identity(context.window)
    workspace_uid = context.workspace.session_uid
    if not token:
        return {'CANCELLED'}

    def minimize():
        try:
            ctx = bpy.context
            source = next((w for w in ctx.window_manager.windows if _identity(w) == window_id), None)
            if not source or source.workspace.session_uid != workspace_uid or source.modal_operators:
                return
            with ctx.temp_override(window=source):
                if (menubar_runtime._from_token(ctx, token, False) and
                        available(ctx, MINIMIZE)[0]):
                    bpy.ops.wm.axismeld_minimize_application('EXEC_DEFAULT', False)
        except (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError):
            return

    bpy.app.timers.register(minimize, first_interval=0.02)
    return {'FINISHED'}


def run(context, key, *, hotbox=False):
    import bpy
    if not available(context, key, hotbox=hotbox)[0]:
        return {'CANCELLED'}
    if key in CACHE_SWITCHES:
        return bpy.ops.object.axismeld_cache_view('INVOKE_DEFAULT', True, enable=CACHE_SWITCHES[key])
    if key in STEREO_ACTIONS:
        from . import stereo_camera
        return stereo_camera.run(context, key)
    if key == MINIMIZE:
        # The hotbox has already waited for both button and Space release.
        if hotbox:
            return bpy.ops.wm.axismeld_minimize_application('EXEC_DEFAULT', False)
        return _schedule_minimize(context)
    if key in _RAISE_WINDOWS:
        with bpy.context.temp_override(window=context.window):
            return bpy.ops.wm.axismeld_raise_windows('EXEC_DEFAULT', False, all_windows=_RAISE_WINDOWS[key])
    if key in _PANEL_TARGETS:
        from . import property_navigation
        shown, _ = property_navigation.menu_panel(
            context, _PANEL_TARGETS[key], hotbox=hotbox, show=True, windows=True)
        return {'FINISHED'} if shown else {'CANCELLED'}
    if key in _PROPERTY_TARGETS:
        from . import property_navigation
        return property_navigation.run(context, _PROPERTY_TARGETS[key])
    if key == 'window.home':
        return bpy.ops.wm.splash('INVOKE_DEFAULT', False)
    if key == 'window.drivers':
        return bpy.ops.screen.drivers_editor_show('EXEC_DEFAULT', False)
    if key in OBJECT_WINDOWS:
        editor = _object_editor(key)
        return editor.run(context) if key == 'window.channel_control' else editor.run(context, key)
    if key in GROUP_BROWSERS:
        from . import window_node_groups
        return window_node_groups.run(context, key)
    if key == 'window.light_editor':
        from . import window_lights
        return window_lights.run(context)
    if key in RENDER_TABS:
        editor = _render_editor(context, key)
        if editor:
            from . import property_navigation
            return property_navigation._set_tab(*editor, RENDER_TABS[key])
        return _open_editor(context, key)
    if key == 'window.file_paths':
        from . import file_path_editor
        return file_path_editor.run(context)
    if key == 'window.display_layers':
        from . import window_layers
        return window_layers.run(context)
    if key == 'window.component_editor':
        from . import component_editor
        return component_editor.run(context)
    if key == 'window.attribute_spreadsheet':
        from . import attribute_spreadsheet
        return attribute_spreadsheet.run(context)
    if key == 'editor.nodes':
        from . import window_node_choice
        return window_node_choice.run(context)
    if editor := {'editor.viewport': 'VIEW_3D', 'editor.assets': 'ASSETS',
                  'editor.sequencer': 'SEQUENCE_EDITOR'}.get(key):
        with bpy.context.temp_override(window=context.window):
            return bpy.ops.screen.axismeld_open_editor('EXEC_DEFAULT', False, editor=editor)
    if key == 'editor.outliner':
        result = focus_outliner()
        if result is not None:
            return result
        # Reference Editor also uses _open_editor, but needs native library filters.
        return _open_editor(context, key, hierarchy=True)
    if key.startswith('editor.'):
        return _open_editor(context, 'editor.nla' if key == 'editor.trax' else key)
    _, name, props, _, _, _ = _CREATES[key[7:]]
    with bpy.context.temp_override(window=context.window, area=context.area, region=context.region):
        # This is the only undo-owning call: no mode changes or manual undo push.
        return getattr(bpy.ops.object, name)('EXEC_DEFAULT', True, **props)
