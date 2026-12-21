# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reviewed bindings, kept independent of runtime tables and context polling."""

FILE = {
    'maya.common.file.' + row: 'file.' + command
    for row, command in (
        ('new_scene', 'new_scene'), ('open_scene', 'open'), ('save_scene', 'save'),
        ('save_scene_as', 'save_as'), ('increment_and_save', 'save_incremental'),
        ('save_preferences', 'save_preferences'), ('import', 'import'), ('export_all', 'export'),
        ('view_image', 'view_image'), ('view_sequence', 'view_sequence'),
        ('recent_files', 'recent'), ('exit', 'quit'),
        ('archive_scene', 'archive_scene'), ('optimize_scene_size', 'cleanup'),
        ('export_selection', 'export_selection'), ('create_reference', 'create_reference'),
        ('reference_editor', 'reference_editor'), ('project_window', 'project_window'),
        ('set_project', 'set_project'),
        ('recent_increments', 'recent_increments'), ('recent_projects', 'recent_projects'),
    )
}

FILE_OPTIONS = {
    'maya.common.file.' + row + '.options': 'file.' + command + '.options'
    for row, command in (
        ('new_scene', 'new_scene'), ('open_scene', 'open'), ('save_scene', 'save'),
        ('save_scene_as', 'save_as'), ('archive_scene', 'archive_scene'),
        ('optimize_scene_size', 'cleanup'), ('create_reference', 'create_reference'),
        ('import', 'import'), ('export_all', 'export'), ('export_selection', 'export_selection'),
    )
}
FILE.update(FILE_OPTIONS)

CREATE_OPTIONS = {
    'maya.common.create.lights.' + stem + '_light.options': 'object.create_light_' + kind + '.options'
    for stem, kind in (('directional', 'sun'), ('point', 'point'), ('spot', 'spot'), ('area', 'area'))
}
CREATE_OPTIONS['maya.common.create.cameras.camera.options'] = 'object.create_camera.options'

# Menu bar opens independent editors. The hotbox also offers pane replacements.
EDITOR_LABELS = {
    'editor.sequencer': 'Video Sequencer',    'editor.viewport': '3D Viewport', 'editor.text': 'Text Editor', 'editor.console': 'Python Console',
    'editor.nla': 'Nonlinear Animation', 'editor.shape': 'Shape Key Editor',
    'editor.shader': 'Shader Editor', 'editor.assets': 'Asset Browser',
}
SHARED_LABELS = {
    'window.channel_control': 'Channel Control (Transform Locks)',
    'window.render_flags': 'Rendering Flags (Object Visibility)',
    'window.shading_group': 'Active Material Properties',
    'window.light_centric': 'Light-Centric (Active Light)',
    'window.object_centric': 'Object-Centric (Direct Links)',
    'file.cleanup': 'Optimize Scene Size (Unused Data)',
    'file.create_reference': 'Create Reference (Link)...',
    'file.reference_editor': 'Reference Editor (Libraries)',
    'edit.clear_object_constraints': 'Object Constraints...',
    'edit.clear_motion_paths': 'Object Motion Path Caches...',
    'window.attribute_spreadsheet': 'Attribute Spread Sheet (Transforms)',
    'window.component_editor': 'Component Editor · Active Vertex Weights',
    'window.display_layers': 'Display Layer Editor (Collections)',
    'window.file_paths': 'File Path Editor (Read Only)',
    'window.home': 'Home (Splash Screen)',
    'window.drivers': 'Driver Expression Editor',
    'window.render_layers': 'Render Setup (View Layer)',
}
MENUBAR_LABELS = {
    **SHARED_LABELS,
    **{key: value + ' (New Window)' for key, value in EDITOR_LABELS.items()},
    'editor.nodes': 'Node Editor (New Window)',
    'file.recent_increments': 'Recent Increments (By Filename)',
    'file.recent_projects': 'Recent Projects (This Session)',
}
HOTBOX_LABELS = {
    'panel.camera_sequencer': 'Video Sequencer',
    'view.undoable_movement': 'Undoable Movement (Free View)',
    **SHARED_LABELS, **EDITOR_LABELS,
    'editor.trax': 'Trax · Nonlinear Animation',
    'window.animation_layers': 'Animation Layers (Object NLA Tracks)',
    'window.collection_membership': 'Collection Membership (Selection)',
    'window.partition_membership': 'Partitioned Object Sets (Selection)',
    'view.no_scene_lights': 'Disable Scene Lights',
    'display.viewport_lattices': 'Lattice Deformers',
    'display.origins': 'Object Origins',
    'display.viewport_strokes': 'Grease Pencil Objects',
    'view.viewport_hud': 'HUD (Text and Statistics)',
    'file.recent_increments': 'Recent Increments (By Filename)',
    'file.recent_projects': 'Recent Projects (This Session)',
    'display.viewport_curve': 'Curves (NURBS, Bézier, Poly)',
    'display.viewport_hair': 'Hair Curves (Curves Objects)',
    'display.viewport_empty': 'Empties (Including Images)',
    'display.viewport_annotation': 'Viewport Annotations',
    'display.viewport_geometry': 'Curves, Surfaces and Meshes',
    'view.renderer_menu': 'Scene Renderer...',
    'view.flat_shade_all': 'Flat Shade All (Mesh Triangles)',
    'view.cycle_rig_display': 'Cycle Bone Display',
    'view.smooth_wireframe': 'Smooth Wireframe (Preferences)...',
}

WINDOWS = {
    'maya.common.windows.general_editors.channel_control': 'window.channel_control',
    'maya.common.windows.general_editors.asset_editor': 'window.asset_editor',
    'maya.common.windows.general_editors.connection_editor': 'window.connection_editor',
    'maya.common.windows.general_editors.namespace_editor': 'window.namespace_editor',
    'maya.common.windows.general_editors.evaluation_toolkit': 'window.evaluation_graph',
    'maya.common.windows.general_editors.profiler': 'window.modifier_profiler',
    'maya.common.windows.general_editors.hypergraph_hierarchy': 'window.hypergraph_hierarchy',
    'maya.common.windows.general_editors.hypergraph_hierarchy.options': 'window.hypergraph_hierarchy.options',
    'maya.common.windows.general_editors.hypergraph_connections': 'window.hypergraph_connections',
    'maya.common.windows.general_editors.hypergraph_connections.options': 'window.hypergraph_connections.options',
    'maya.common.windows.animation_editors.camera_sequencer': 'editor.sequencer',
    'maya.common.windows.animation_editors.ghosting_editor': 'window.ghosting_editor',
    'maya.common.windows.animation_editors.humanik': 'window.ik_editor',
    'maya.common.windows.animation_editors.motion_trail_editor': 'window.motion_trail',
    'maya.common.windows.animation_editors.pose_editor': 'window.pose_assets',
    'maya.common.windows.animation_editors.quick_rig': 'window.quick_rig',
    'maya.common.windows.modeling_editors.paint_effects': 'window.stroke_paint',
    'maya.common.windows.rendering_editors.custom_stereo_rig_editor': 'window.stereo_editor',
    'maya.common.windows.relationship_editors.animation_layers': 'window.animation_layers',
    'maya.common.windows.relationship_editors.camera_sets': 'window.camera_markers',
    'maya.common.windows.relationship_editors.character_sets': 'window.key_links',
    'maya.common.windows.relationship_editors.deformer_sets': 'window.deformer_links',
    'maya.common.windows.relationship_editors.display_layers': 'window.collection_membership',
    'maya.common.windows.relationship_editors.dynamic_relationships': 'window.field_weights',
    'maya.common.windows.relationship_editors.partitions': 'window.partition_membership',
    'maya.common.windows.relationship_editors.render_pass_sets': 'window.pass_links',
    'maya.common.windows.rendering_editors.rendering_flags': 'window.render_flags',
    'maya.common.windows.rendering_editors.shading_group_attributes': 'window.shading_group',
    'maya.common.windows.relationship_editors.light_linking.light_centric': 'window.light_centric',
    'maya.common.windows.relationship_editors.light_linking.object_centric': 'window.object_centric',
    'maya.common.windows.home': 'window.home',
    'maya.common.windows.animation_editors.expression_editor': 'window.drivers',
    'maya.common.windows.rendering_editors.render_setup': 'window.render_layers',
    'maya.common.windows.rendering_editors.light_editor': 'window.light_editor',
    'maya.common.windows.minimize_application': 'window.minimize_application',
    'maya.common.windows.general_editors.viewport': 'editor.viewport',
    'maya.common.windows.general_editors.attribute_spread_sheet': 'window.attribute_spreadsheet',
    'maya.common.windows.general_editors.component_editor': 'window.component_editor',
    'maya.common.windows.general_editors.display_layer_editor': 'window.display_layers',
    'maya.common.windows.general_editors.file_path_editor': 'window.file_paths',
    'maya.common.windows.general_editors.script_editor': 'editor.text',
    'maya.common.windows.general_editors.command_shell': 'editor.console',
    'maya.common.windows.animation_editors.time_editor': 'editor.nla',
    'maya.common.windows.animation_editors.shape_editor': 'editor.shape',
    'maya.common.windows.rendering_editors.render_view': 'window.render_view',
    'maya.common.windows.rendering_editors.hypershade': 'editor.shader',
    'maya.common.windows.node_editor': 'editor.nodes',
    'maya.common.windows.content_browser': 'editor.assets',
    'maya.common.windows.playblast': 'window.playblast',
    'maya.common.windows.playblast.options': 'window.playblast.options',
    'maya.common.windows.output_window': 'window.output_window',
    'maya.common.windows.general_editors.attribute_editor': 'properties.attribute',
    'maya.common.windows.general_editors.channel_box_layer_editor': 'properties.channel',
    'maya.common.windows.general_editors.tool_settings': 'properties.tool_settings',
    'maya.common.windows.animation_editors.graph_editor': 'editor.graph',
    'maya.common.windows.animation_editors.dope_sheet': 'editor.dopesheet',
    'maya.common.windows.rendering_editors.render_settings': 'properties.render',
    'maya.common.windows.relationship_editors.sets': 'sets.editor',
    'maya.common.windows.outliner': 'editor.outliner',
    'maya.common.windows.raise_main_window': 'window.raise_main_window',
    'maya.common.windows.raise_application_windows': 'window.raise_application_windows',
    'm3.mesh.crease_set_weight': 'mesh.crease_set_weight',
    **{'m3.display.' + key: 'display.' + key for key in (
        'show_modeling_toolkit', 'status_line', 'shelf', 'time_slider', 'range_slider', 'cut_slider',
        'command_line', 'help_line', 'toolbox', 'hide_ui', 'show_ui', 'restore_ui',
    )},
    **{'maya.common.windows.settings_preferences.' + key: 'preferences.' + key for key in (
        'preferences', 'hotkey_editor', 'color_settings', 'marking_menu_editor',
        'shelf_editor', 'panel_editor', 'plug_in_manager',
    )},
}

# The source catalog retains both Maya IDs. Runtime menus combine Time and Trax under Time.
CATALOG_WINDOWS = {
    **WINDOWS,
    'maya.common.windows.animation_editors.trax_editor': 'editor.trax',
}

# Modeling > UV has nineteen destinations. Only these eleven have separate option boxes.
UV = {
    'maya.modeling.uv.' + row: 'hotbox_uv.' + row
    for row in (
        'uv_editor', 'uv_set_editor', 'assign_checker_shader', 'automatic', 'best_plane',
        'camera_based', 'contour_stretch', 'normal_based', 'cylindrical', 'planar', 'spherical',
        'auto_seams', 'cut_uv_edges', 'sew_uv_edges', 'split_uvs', 'delete_uvs', 'merge_uvs',
        '3d_cut_and_sew_uv_tool', '3d_grab_uv_tool',
    )
}
UV.update({
    'maya.modeling.uv.' + row + '.options': 'hotbox_uv.' + row + '.options'
    for row in (
        'automatic', 'camera_based', 'contour_stretch', 'normal_based', 'cylindrical', 'planar',
        'spherical', 'auto_seams', 'merge_uvs', '3d_cut_and_sew_uv_tool', '3d_grab_uv_tool',
    )
})
