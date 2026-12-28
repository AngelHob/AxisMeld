# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Application menus organized by the captured Maya hierarchy.

Only fixed semantic IDs and native keys are executable. Captured Maya command
text is provenance, never code. This tree is separate from the hotbox protocol.
"""
from copy import deepcopy
from hashlib import sha256

from . import muscle_entries
from . import asset_control_entries, bezier_hotbox
from .maya_menu_catalog import (ADAPTED_LABELS, LIVE_INDICATORS, _binding, UNAVAILABLE_BINDINGS,
                                visible_children)
from .menubar_actions import (ACTIONS, ACTION_OPTIONS, CACHE_ROWS, CREATE_BINDINGS, PANEL_BINDINGS, PANEL_ROWS,
                              SNAPSHOT_KEYS, SNAPSHOT_ROWS,
                              NODE_MENU_ROWS, STEREO_ACTIONS, STEREO_ROWS, WINDOW_ADAPTERS, graph_option)
from .menubar_native import NATIVE_KEYS
from .menubar_reference import MENU_SETS, REFERENCE_MENUS
from . import cache_menu, distribution_menu, edit_by_type, edit_keys, export_selection, file_workflows, maya_options
from .modeling_registry import SPECS

CATEGORY_ROOTS = {
    'MASH': 'menubar.mash',
    'Select': 'common.select', 'Modify': 'common.modify', 'Display': 'common.display',
    'Edit': 'common.edit', 'Create': 'common.create', 'Mesh': 'modeling.mesh',
    'Edit Mesh': 'modeling.edit_mesh', 'Mesh Tools': 'modeling.mesh_tools',
    'Mesh Display': 'modeling.mesh_display', 'Curves': 'modeling.curves',
    'Surfaces': 'modeling.surfaces', 'Deform': 'modeling.deform',
    'Windows': 'common.windows',
}

# Exact reviewed runtime-command identities. Similar Maya tools remain disabled.
NATIVE_BINDINGS = {
    'ViewImage': 'file.view_image', 'ViewSequence': 'file.view_sequence',
    'NewScene': 'file.new_scene', 'OpenScene': 'file.open', 'SaveScene': 'file.save',
    'SaveSceneAs': 'file.save_as', 'IncrementAndSave': 'file.save_incremental',
    'SavePreferences': 'file.save_preferences', 'Import': 'file.import',
    'Export': 'file.export', 'ExportSelection': 'file.export_selection',
    'Quit': 'file.quit', 'Undo': 'edit.undo',
    'Redo': 'edit.redo', 'RepeatLast': 'edit.repeat_last',
    'PreferencesWindow': 'windows.preferences', 'OutputWindow': 'windows.console',
    'RenderIntoNewWindow': 'render.image', 'RenderViewWindow': 'render.view_render',
    'SetKey': 'animation.set_key',
    'SetKeyTranslate': 'animation.set_key_translate',
    'SetKeyRotate': 'animation.set_key_rotate',
    'SetKeyScale': 'animation.set_key_scale',
    'PlaybackForward': 'animation.play', 'PlaybackBackward': 'animation.reverse',
    'PlaybackStop': 'animation.stop',
    'NextKey': 'animation.next_key', 'PreviousKey': 'animation.prev_key',
    'NextFrame': 'animation.next_frame', 'PreviousFrame': 'animation.prev_frame',
    'GoToMinFrame': 'animation.start', 'GoToMaxFrame': 'animation.end',
}
_PANEL_ROWS = {
    **{row: action for action, row in PANEL_ROWS.items()},
    # The Render menu row has no runtime command in the captured Maya data.
    # Bind only this fixed row, never a dynamic test resolution by caption.
    'maya.menubar.rendering.render.render_settings_6cec3be042_1': 'properties.render',
}
ACTION_BINDINGS = {
    value['maya_command']: key for key, value in ACTIONS.items() if value.get('maya_command')
}
ACTION_BINDINGS.update({
    'OutlinerWindow': 'editor.outliner', 'GraphEditor': 'editor.graph',
    'DopeSheetEditor': 'editor.dopesheet', 'TextureViewWindow': 'editor.uv',
})

# Reuse real parent menus where the registry's section names describe that purpose.
SECTION_PATHS = {
    ('Create', 'Additional Primitives'): ('Polygon Primitives', 'Additional Primitives'),
    ('Create', 'Subdivision Primitives'): ('Polygon Primitives', 'Subdivision Primitives'),
    ('Create', 'Curve Primitives'): ('Curve Tools', 'Curve Primitives'),
    ('Create', 'Measure'): ('Measure Tools',),
    ('Create', 'Object Collections'): ('Collections',),
    ('Modify', 'Snapping'): ('Snap Align Objects', 'Snapping Settings'),
    ('Modify', 'Snap Actions'): ('Snap Align Objects', 'Snap Actions'),
    ('Modify', 'Transform Actions'): ('Transformation Tools', 'Transform Actions'),
    ('Modify', 'Names'): ('Naming Tools',),
    ('Select', 'Selection'): ('Selection Tools',),
    ('Select', 'Select Similar'): ('Similarity Filters',),
    ('Edit', 'Hierarchy'): ('Hierarchy Tools',),
    ('Edit', 'Duplicate'): ('Duplicate Tools',),
    ('Mesh', 'Clean Up'): ('Cleanup Tools',),
    ('Mesh', 'Combine'): ('Combine Tools',),
    ('Edit Mesh', 'Extrude'): ('Extrusion Tools',),
    ('Edit Mesh', 'Merge'): ('Merge Tools',),
    ('Mesh Display', 'Average Normals'): ('Average Normal Tools',),
}

# Real Maya named dividers define chapters; blank dividers only split groups.
# Every extension in a chaptered menu has an explicit placement. A missing rule
# must not silently put unrelated Blender tools under the last Maya heading.
CHAPTER_EXTENSIONS = {
    'common.file': {'References': ('References and Data',), 'Project': ('Project Tools',), 'View': ('View Previews',)},
    'common.edit': {'Duplicate': ('Duplicate Tools',)},
    'common.create': {'Objects': ('Objects', 'Rigging', 'Metaballs', 'Volumes', 'Grease Pencil', 'Audio', 'Force Fields'),
                      'Scene Management': ('Collections',)},
    'common.select': {'Polygons': ('Mesh Components', 'Similarity Filters'), 'NURBS Curves': ('Curve and Surface Points',)},
    'common.modify': {'Transform': ('Proportional Editing', 'Reset Transformations', 'Apply Transformations', 'Mirror', 'Transform Deltas'),
                      'Pivot': ('Pivot', 'Object Origin'), 'Rotate Order': ('Rotation Order',), 'Naming': ('Naming Tools',)},
    'common.display': {'Viewport': ('Viewport Settings', 'Viewport')},
    'modeling.mesh': {'Combine': ('Combine Tools',), 'Remesh': ('Remesh',),
                      'Transfer': ('Transfer', 'Element Order'), 'Optimize': ('Cleanup Tools',)},
    'modeling.edit_mesh': {'Components': ('Extrusion Tools', 'Construction History', 'Components', 'Merge Tools',
                                               'Topology', 'Interactive Topology', 'Creases'),
                           'Face': ('Face Boolean',), 'Curve': ('Projected Cutting',)},
    'modeling.mesh_tools': {'Tools': ('Tools', 'Immediate Tools')},
    'modeling.mesh_display': {'Normals': ('Normals', 'Average Normal Tools', 'Edit Normals', 'Face Strength', 'Shading', 'Normal Modifiers'),
                              'Vertex Colors': ('Vertex Colors',), 'Vertex Color Sets': ('Color Attributes',),
                              'Display Attributes': ('Viewport Analysis', 'Data Marks')},
    'modeling.curves': {'Modify': ('Geometry',), 'Edit': ('Control Points', 'Topology')},
    'modeling.surfaces': {'Edit NURBS Surfaces': ('Topology', 'Control Points')},
    'modeling.deform': {'Create': ('Blender Deformers',), 'Edit': ('Binding', 'Hook Transforms'),
                        'Weights': ('Vertex Groups',), 'Deformer Sets (legacy)': ('Blender Hook Membership',)},
    'menubar.help': {'Learn': ('Blender Help',), 'Support': ('Diagnostics',)},
    'menubar.rendering.render': {'Rendering': ('Render Output',)},
}
SECTION_PLACEMENTS = {(root, label): ('chapter_end', chapter)
                      for root, chapters in CHAPTER_EXTENSIONS.items()
                      for chapter, labels in chapters.items() for label in labels}
SECTION_PLACEMENTS.update({
    **{('common.select', label): ('opening', '') for label in
       ('Object Picking', 'Object Relationships', 'Hierarchy', 'Grouped', 'Linked Objects', 'Pattern')},
    **{('common.edit', label): ('opening', '') for label in ('History', 'Search')},
    ('common.file', 'Scene Templates'): ('opening', ''),
    ('common.file', 'Save and Recover'): ('after', 'Save Preferences'),
    ('common.display', 'Component Display'): ('after', 'Per Camera Visibility'),
    ('common.windows', 'Window Management'): ('after', 'Raise Application Windows'),
    ('modeling.mesh', 'Modifiers'): ('new_heading', 'Blender Modifiers'),
    ('modeling.curves', 'Bezier Handles'): ('after', 'Bezier Curves'),
    ('modeling.curves', 'Spline Type'): ('after', 'Rebuild'),
    ('modeling.surfaces', 'Construct'): ('after', 'Extrude'),
    ('modeling.surfaces', 'Geometry'): ('after', 'maya.modeling.surfaces.rebuild'),
    ('maya.common.create.polygon_primitives', 'Additional Primitives'): ('before_heading', 'Super Shapes'),
    ('maya.common.create.polygon_primitives', 'Subdivision Primitives'): ('before_heading', 'Super Shapes'),
    ('maya.common.windows.workspaces', 'Switch Workspace'): ('new_heading', 'Blender Workspaces'),
})

# These former mixed groups span creating deformers, editing existing bindings,
# weights and membership. Preserve each command but assign its actual purpose.
COMMAND_SECTION_PATHS = {
    **{key: ('Blender Deformers',) for key in ('deform.laplacian', 'deform.smooth',
        'deform.laplacian_smooth', 'deform.cast', 'deform.warp', 'deform.solidify')},
    **{key: ('Binding',) for key in ('deform.surface_bind_existing', 'deform.surface_unbind_existing',
        'deform.mesh_bind_existing', 'deform.mesh_unbind_existing')},
    'deform.hook_reset': ('Hook Transforms',),
    'deform.lattice_flip_x': ('Lattice',),
    'deform.shape_key_mirror': ('Blend Shape',),
    **{key: ('Vertex Groups',) for key in ('deform.vertex_group_assign',
        'deform.vertex_group_remove', 'deform.vertex_group_normalize', 'deform.vertex_group_clean')},
    'deform.hook_assign': ('Blender Hook Membership',),
}

NATIVE_COMMAND_ALIASES = {'object.rename': 'modify.rename', 'object.batch_rename': 'modify.batch_rename'}

# Each tuple is (root, real or purpose parent path, fixed native entries).
# Original native dynamic menu IDs are drawn by menubar_native, preserving hooks.
NATIVE_GROUPS = (
    ('common.file', ('Scene Templates',), (('file.new', 'New from Template'),)),
    ('common.file', ('Save and Recover',), (
        ('file.save_copy', 'Save Copy...'), ('file.revert', 'Revert'),
        ('file.recover', 'Recover'))),
    ('common.file', ('References and Data',), (
        ('file.link', 'Link...'), ('file.append', 'Append...'),
        ('file.external_data', 'External Data'), ('file.cleanup', 'Clean Up'))),
    ('common.file', ('Project Tools',), (('file.project', 'Blender Project'),)),
    ('common.file', ('View Previews',), (('file.previews', 'Data Previews'),)),
    ('common.edit', ('History',), (
        ('edit.undo_history', 'Undo History'), ('edit.adjust_last', 'Adjust Last Operation...'),
        ('edit.repeat_history', 'Repeat History...'))),
    ('common.edit', ('Search',), (
        ('edit.search', 'Menu Search...'), ('edit.operator_search', 'Operator Search...'))),
    ('common.modify', ('Naming Tools',), (
        ('modify.rename', 'Rename Active Item...'), ('modify.batch_rename', 'Batch Rename...'))),
    ('common.windows', ('Settings/Preferences', 'Startup and Defaults'), (
        ('windows.defaults', 'Defaults'), ('windows.install_template', 'Install Application Template...'),
        ('windows.lock_object_mode', 'Lock Object Modes'))),
    ('common.windows', ('Workspaces', 'Switch Workspace'), (
        ('windows.workspace_next', 'Next Workspace'), ('windows.workspace_previous', 'Previous Workspace'))),
    ('common.windows', ('UI Elements', 'Window Display'), (
        ('windows.fullscreen', 'Toggle Window Fullscreen'), ('windows.statusbar', 'Status Bar'),
        ('windows.stereo', 'Set Stereo 3D'))),
    ('common.windows', ('Window Management',), (
        ('windows.new', 'New Window'), ('windows.new_main', 'New Main Window'),
        ('windows.screenshot', 'Save Screenshot...'),
        ('windows.screenshot_editor', 'Save Screenshot (Editor)...'))),
    ('common.windows', ('Rendering Editors', 'Render'), (('render.native', 'Render'),)),
    ('menubar.rendering.render', ('Render Output',), (
        ('render.image', 'Render Image'), ('render.animation', 'Render Animation'),
        ('render.sequence_image', 'Render Sequence Image'),
        ('render.sequence_animation', 'Render Sequence Animation'),
        ('render.mixdown', 'Render Audio...'), ('render.view_render', 'View Render'),
        ('render.play_animation', 'View Animation'), ('render.lock_interface', 'Lock Interface'))),
    ('menubar.help', ('Blender Help',), (
        ('help.about', 'About Blender'),
        ('help.manual', 'Blender Manual'), ('help.support', 'Blender Support'),
        ('help.community', 'Blender Community'), ('help.get_involved', 'Get Involved'),
        ('help.release_notes', 'Blender Release Notes'))),
    ('menubar.help', ('Scripting Reference', 'Blender Development'), (
        ('help.developer_docs', 'Developer Documentation'),
        ('help.developer_community', 'Developer Community'), ('help.api', 'Python API Reference'),
        ('help.cheat_sheet', 'Operator Cheat Sheet'))),
    ('menubar.help', ('Diagnostics',), (
        ('help.report_bug', 'Report a Blender Bug'), ('help.sysinfo', 'Save System Info'),
        ('help.system', 'System'))),
)

EDITOR_PATHS = {
    'editor.outliner': ('General Editors',), 'editor.text': ('General Editors', 'Scripting'),
    'editor.console': ('General Editors', 'Scripting'),
    'editor.geometry_nodes': ('Modeling Editors',), 'editor.uv': ('Modeling Editors',),
    'editor.graph': ('Animation Editors',), 'editor.dopesheet': ('Animation Editors',),
    'editor.nla': ('Animation Editors',), 'editor.shader': ('Rendering Editors',),
    'editor.compositor': ('Rendering Editors',),
}

ROOT_ICONS = {
    'common.file': 'FILE_BLEND', 'common.edit': 'EDITMODE_HLT',
    'common.create': 'ADD', 'common.select': 'RESTRICT_SELECT_OFF',
    'common.modify': 'OBJECT_DATA', 'common.display': 'HIDE_OFF',
    'common.windows': 'WINDOW', 'modeling.mesh': 'MESH_DATA',
    'modeling.edit_mesh': 'EDITMODE_HLT', 'modeling.mesh_tools': 'TOOL_SETTINGS',
    'modeling.mesh_display': 'MESH_DATA', 'modeling.curves': 'CURVE_DATA',
    'modeling.surfaces': 'SURFACE_DATA', 'modeling.deform': 'MODIFIER',
    'modeling.uv': 'UV', 'modeling.generate': 'PARTICLES',
    'menubar.mash': 'MOD_INSTANCE',
    'menubar.cache': 'FILE_CACHE', 'menubar.help': 'HELP',
}
KEY_ICONS = {
    **muscle_entries.ICONS,
    **asset_control_entries.ICONS,
    'color.attribute_active': 'VIEWZOOM',
    'color.attribute_editor': 'GROUP_VCOL',
    'color.key_selected': 'KEY_HLT',
    'color.prelight': 'LIGHT_DATA',
    'color.bake_set_new': 'ADD',
    'color.bake_set_assign': 'GROUP',
    'color.bake_set_edit': 'PREFERENCES',
    'view.undoable_movement': 'SORTTIME',
    'object.hair_to_polygons': 'MOD_CURVE',
    'object.nparticle_to_polygons': 'POINTCLOUD_DATA',
    'object.fluid_to_polygons': 'MOD_FLUID',
    'object.type_to_curves': 'FONT_DATA',
    'object.displacement_to_polygons': 'MOD_DISPLACE',
    'object.strokes_to_mesh': 'MESH_CYLINDER',
    'object.strokes_to_curves': 'CURVE_PATH',
    'object.strokes_to_nurbs': 'SURFACE_NCYLINDER',
    'object.displacement_to_polygons_with_history': 'GEOMETRY_NODES',
    'selection.grease_pencil_objects': 'OUTLINER_OB_GREASEPENCIL',
    'display.hide_grease_pencil_objects': 'HIDE_ON',
    'display.show_grease_pencil_objects': 'HIDE_OFF',
    'display.hide_ik_targets': 'RESTRICT_VIEW_ON',
    'display.show_ik_targets': 'RESTRICT_VIEW_OFF',
    'display.hide_kinematics': 'ARMATURE_DATA',
    'display.show_kinematics': 'OUTLINER_OB_ARMATURE',
    'display.hide_sphere_cast_controls': 'MOD_CAST',
    'display.show_sphere_cast_controls': 'MESH_UVSPHERE',
    'display.hide_skin_rigs': 'MOD_ARMATURE',
    'display.show_skin_rigs': 'CON_ARMATURE',
    'display.hide_bone_controls': 'EMPTY_ARROWS',
    'display.show_bone_controls': 'EMPTY_AXIS',
    'display.hide_texture_controls': 'HIDE_ON',
    'display.viewport_construction_planes': 'MESH_PLANE',
    'playblast.construction_planes': 'MESH_PLANE',
    'display.viewport_subdivison_surfaces': 'MOD_SUBSURF',
    'playblast.subdiv_surfaces': 'MOD_SUBSURF',
    'display.viewport_dynamics': 'RIGID_BODY',
    'playblast.dynamics': 'RIGID_BODY',
    'display.viewport_dynamic_constraints': 'RIGID_BODY_CONSTRAINT',
    'playblast.dynamic_constraints': 'RIGID_BODY_CONSTRAINT',
    'display.viewport_fluids': 'MOD_FLUID',
    'playblast.fluids': 'MOD_FLUID',
    'display.viewport_ncloths': 'MOD_CLOTH',
    'playblast.ncloths': 'MOD_CLOTH',
    'display.viewport_nrigids': 'MOD_PHYSICS',
    'playblast.nrigids': 'MOD_PHYSICS',
    'display.viewport_hold_outs': 'HOLDOUT_ON',
    'playblast.hold_outs': 'HOLDOUT_ON',
    'display.viewport_nparticles': 'PARTICLE_POINT',
    'playblast.nparticles': 'PARTICLE_POINT',
    'display.viewport_particle_instancers': 'MOD_PARTICLE_INSTANCE',
    'playblast.particle_instancers': 'MOD_PARTICLE_INSTANCE',
    'display.viewport_follicles': 'CURVES_DATA',
    'playblast.follicles': 'CURVES_DATA',
    'selection.attached_hair': 'CURVES_DATA',
    'display.hide_attached_hair': 'HIDE_ON',
    'display.show_attached_hair': 'HIDE_OFF',
    'deform.pose_correction': 'SHAPEKEY_DATA',
    'deform.pose_interpolator': 'DRIVER',
    'modify.paint_spheres': 'MESH_ICOSPHERE',
    'deform.ml_deformer': 'SHAPEKEY_DATA',
    'deform.wrinkle': 'MOD_WAVE',
    'modify.fluids': 'MOD_FLUIDSIM',
    'modify.nucleuses': 'PHYSICS',
    'modify.nrigids': 'MOD_PHYSICS',
    'modify.nparticles': 'PARTICLE_POINT',
    'modify.ncloths': 'MOD_CLOTH',
    'modify.particles': 'MOD_PARTICLES',
    'modify.expressions': 'DRIVER',
    'display.hide_stroke_control_curves': 'RESTRICT_VIEW_ON',
    'display.hide_stroke_path_curves': 'HIDE_ON',
    'display.show_stroke_control_curves': 'RESTRICT_VIEW_OFF',
    'display.show_stroke_path_curves': 'HIDE_OFF',
    'modify.rigid_bodies': 'RIGID_BODY',
    'modify.dynamic_constraints': 'RIGID_BODY_CONSTRAINT',
    'display.stroke_display_quality.0': 'IPO_CONSTANT',
    'display.stroke_display_quality.25': 'IPO_LINEAR',
    'display.stroke_display_quality.50': 'IPO_QUAD',
    'display.stroke_display_quality.75': 'IPO_CUBIC',
    'display.stroke_display_quality.100': 'IPO_BEZIER',
    'display.stroke_display_quality.custom': 'FCURVE',
    'display.paint_effects_mesh_display': 'SHADING_SOLID',
    'selection.loaded_brushes': 'BRUSH_DATA',
    'display.viewport_plugin_shapes': 'VIEW_CAMERA',
    'display.viewport_plugins': 'PLUGIN',
    'playblast.plugin_shapes': 'CAMERA_DATA',
    'playblast.plugins': 'PLUGIN',
    'modify.snapshots': 'CON_ACTION',
    'deform.sculpt': 'MOD_CAST',
    'deform.prune_cluster': 'HOOK',
    'deform.prune_lattice': 'MOD_LATTICE',
    'deform.prune_sculpt': 'MESH_UVSPHERE',
    'deform.prune_wire': 'CURVE_BEZCURVE',
    'modify.constraints': 'CONSTRAINT',
    'modify.ik_solvers': 'CON_KINEMATIC',
    'deform.jiggle_cache': 'FILE_CACHE',
    'deform.jiggle_cache_attributes': 'INFO',
    'deform.jiggle': 'MOD_SOFT',
    'deform.paint_jiggle': 'WPAINT_HLT',
    'display.object_color_preview': 'OBJECT_DATA',
    'display.restore_material_color': 'MATERIAL',
    'display.joint_size': 'BONE_DATA',
    'display.ik_joint_size': 'CON_KINEMATIC',
    'display.ik_handle_size': 'EMPTY_AXIS',
    'object.assembly_definition': 'ASSET_MANAGER',
    'object.assembly_reference': 'OUTLINER_OB_GROUP_INSTANCE',
    'display.viewport_ik_handles': 'CON_KINEMATIC',
    'playblast.handles': 'PIVOT_CURSOR',
    'playblast.ik_handles': 'CON_KINEMATIC',
    'display.viewport_controllers': 'CON_TRANSFORM',
    'playblast.controllers': 'CON_TRANSFORM',
    'display.viewport_texture_placements': 'TEXTURE',
    'playblast.texture_placements': 'TEXTURE',
    'display.viewport_clip_ghosts': 'ONIONSKIN_ON',
    'display.viewport_utilities': 'OUTLINER_OB_SPEAKER',
    'playblast.clip_ghosts': 'ONIONSKIN_ON',
    'playblast.nurbs_cvs': 'SNAP_VERTEX',
    'playblast.nurbs_hulls': 'OUTLINER_DATA_SURFACE',
    'playblast.dimensions': 'DRIVER_DISTANCE',
    'playblast.grid': 'GRID',
    'playblast.pivots': 'PIVOT_MEDIAN',
    'playblast.motion_trails': 'ANIM',
    'playblast.selection_highlighting': 'RESTRICT_SELECT_OFF',
    'playblast.blue_pencil': 'GREASEPENCIL',
    'playblast.hud': 'TIME',
    'display.show_texture_controls': 'HIDE_OFF',
    'transform.pixel_up': 'TRIA_UP_BAR',
    'transform.pixel_down': 'TRIA_DOWN_BAR',
    'transform.pixel_left': 'TRIA_LEFT_BAR',
    'transform.pixel_right': 'TRIA_RIGHT_BAR',
    'file.new': 'FILE_NEW', 'file.new_scene': 'FILE_NEW', 'file.open': 'FILE_FOLDER',
    'file.save': 'FILE_TICK', 'file.save_as': 'FILE_TICK', 'file.save_copy': 'DUPLICATE',
    'file.import': 'IMPORT', 'file.export': 'EXPORT', 'file.export_selection': 'PACKAGE', 'file.quit': 'QUIT',
    'file.view_image': 'IMAGE_DATA', 'file.view_sequence': 'FILE_MOVIE',
    'file.recent_increments': 'FILE_BACKUP', 'file.recent_projects': 'FILE_FOLDER',
    'window.playblast': 'RENDER_ANIMATION',
    'mesh.create_pipe': 'MOD_SOLIDIFY', 'mesh.create_helix': 'MOD_SCREW', 'mesh.create_gear': 'SETTINGS',
    'mesh.create_soccer_ball': 'MESH_ICOSPHERE', 'mesh.create_platonic': 'MESH_DATA',
    'snap.together': 'SNAP_FACE',
    'snap.point_to_point': 'SNAP_VERTEX', 'snap.two_points': 'SNAP_EDGE', 'snap.three_points': 'SNAP_FACE',
    'edit.undo': 'LOOP_BACK', 'edit.redo': 'LOOP_FORWARDS', 'edit.undo_history': 'LOOP_BACK',
    'edit.repeat_last': 'FILE_REFRESH', 'edit.search': 'VIEWZOOM',
    'mesh.check_point_data': 'VIEWZOOM',
    'mesh.smart_extrude': 'MOD_SOLIDIFY', 'mesh.smart_bevel': 'MOD_BEVEL',
    'display.hud_pick_order': 'SORT_ASC',
    'mesh.arrange_vertices': 'ALIGN_JUSTIFY', 'mesh.match_vertex_pairs': 'SNAP_PERPENDICULAR',
    'snap.quad_references': 'MOD_SHRINKWRAP',
    'mesh.history_enable': 'ADD', 'mesh.history_extrude': 'MOD_SOLIDIFY',
    'mesh.history_bevel': 'MOD_BEVEL', 'mesh.history_edit': 'PREFERENCES',
    'mesh.history_store': 'FILE_TICK', 'mesh.history_session': 'TEMP',
    'mesh.history_clear': 'TRASH',
    'mesh.smart_bevel_sharp': 'EDGESEL', 'mesh.smart_bevel_angle': 'DRIVER_ROTATIONAL_DIFFERENCE',
    'mesh.duplicate_whole': 'DUPLICATE', 'mesh.duplicate_components': 'MESH_DATA', 'mesh.duplicate_faces': 'FACESEL',
    'windows.preferences': 'PREFERENCES', 'windows.console': 'CONSOLE',
    'render.image': 'RENDER_STILL', 'render.animation': 'RENDER_ANIMATION',
    'animation.set_key': 'KEY_HLT', 'animation.play': 'PLAY',
    'animation.set_key_translate': 'CON_LOCLIKE', 'animation.set_key_rotate': 'CON_ROTLIKE',
    'animation.set_key_scale': 'CON_SIZELIKE',
    'animation.reverse': 'PLAY_REVERSE', 'animation.stop': 'PAUSE',
    'animation.next_key': 'NEXT_KEYFRAME', 'animation.prev_key': 'PREV_KEYFRAME',
    'animation.next_frame': 'FRAME_NEXT', 'animation.prev_frame': 'FRAME_PREV',
    'animation.start': 'REW', 'animation.end': 'FF',
    'render.mixdown': 'SOUND', 'help.about': 'INFO', 'help.sysinfo': 'INFO',
    'transform.move': 'EMPTY_ARROWS', 'transform.rotate': 'ORIENTATION_GIMBAL',
    'transform.scale': 'FULLSCREEN_ENTER',
    **{'mesh.create_' + name: 'MESH_' + icon for name, icon in (
        ('cube', 'CUBE'), ('sphere', 'UVSPHERE'), ('cylinder', 'CYLINDER'),
        ('cone', 'CONE'), ('plane', 'PLANE'), ('disc', 'CIRCLE'), ('torus', 'TORUS'))},
}


def _apply_icons(root):
    fallback = ROOT_ICONS.get(root['id'], 'TOOL_SETTINGS')
    if root['id'].startswith('menubar.rigging.'):
        fallback = 'OUTLINER_OB_ARMATURE'
    elif root['id'].startswith('menubar.animation.'):
        fallback = 'ACTION'
    elif root['id'].startswith('menubar.fx.'):
        fallback = 'PARTICLES'
    elif root['id'].startswith('menubar.rendering.'):
        fallback = 'RENDER_STILL'
    for node in _walk((root,)):
        key = node.get('native_key') or node.get('command') or ''
        node.setdefault('icon', KEY_ICONS.get(key, fallback))


def _walk(nodes):
    for node in nodes:
        yield node
        yield from _walk(node.get('children', ()))


def _node(identifier, label, kind, **values):
    return dict(id=identifier, label=label, kind=kind, children=[], **values)


def _section(root, path):
    """Find real directories; create only named purpose directories, never pages."""
    current = root
    for label in path:
        child = next((item for item in current['children']
                      if item['kind'] == 'menu' and item['label'] == label), None)
        if child is None:
            suffix = sha256((current['id'] + '\0' + label).encode()).hexdigest()[:16]
            child = _node('menubar.section.' + suffix, label, 'menu', origin='blender_section')
            placement = SECTION_PLACEMENTS.get((current['id'], label))
            items = current['children']
            if placement is None:
                if any(item['kind'] == 'separator' and item['label'] for item in items):
                    raise ValueError('Missing Maya chapter placement: ' + current['id'] + ' / ' + label)
                items.append(child)
            else:
                mode, anchor = placement
                if mode == 'opening':
                    index = next((i for i, item in enumerate(items) if item['kind'] == 'separator'), len(items))
                elif mode == 'new_heading':
                    heading_id = 'menubar.heading.' + sha256((current['id'] + '\0' + anchor).encode()).hexdigest()[:16]
                    if not any(item['id'] == heading_id for item in items):
                        items.append(_node(heading_id, anchor, 'separator', origin='blender_section'))
                    index = len(items)
                else:
                    # Adapted operation captions can change. Prefer a registered path when supplied.
                    field = 'id' if anchor.startswith('maya.') else 'label'
                    matches = [i for i, item in enumerate(items) if item[field] == anchor and
                               ((item['kind'] == 'separator') if mode in {'chapter_end', 'before_heading'}
                                else item.get('origin') == 'maya' and item['kind'] != 'separator')]
                    if len(matches) != 1:
                        raise ValueError('Ambiguous Maya placement anchor: ' + current['id'] + ' / ' + anchor)
                    index = matches[0]
                    if mode == 'after':
                        index += 1
                    elif mode == 'chapter_end':
                        index = next((i for i in range(index+1, len(items))
                                      if items[i]['kind'] == 'separator' and items[i]['label']), len(items))
                    elif mode != 'before_heading':
                        raise ValueError('Unknown Maya placement mode: ' + mode)
                items.insert(index, child)
        current = child
    return current


def _extension_path(spec):
    if spec.id in COMMAND_SECTION_PATHS:
        return COMMAND_SECTION_PATHS[spec.id]
    path = SECTION_PATHS.get((spec.category, spec.section[0]), spec.section) if spec.section else ()
    if spec.category == 'Display' and spec.section == ('Viewport',) and spec.id.startswith('display.viewport_'):
        key = spec.id.removeprefix('display.viewport_')
        if key in {'all', 'none'}:
            return path
        if key in {'grid', 'gizmo', 'outline', 'motion_trails', 'plugins', 'plugin_shapes',
                   'annotation', 'dimensions', 'clip_ghosts'}:
            return ('Viewport', 'Overlays')
        if key in {'joints', 'lattices', 'rigging', 'ik_handles', 'controllers'}:
            return ('Viewport', 'Rigging')
        if key in {'dynamics', 'dynamic_constraints', 'fluids', 'ncloths', 'nrigids',
                   'nparticles', 'particle_instancers'}:
            return ('Viewport', 'Dynamics')
        return ('Viewport', 'Object Types')
    if spec.category == 'Display' and spec.section == ('Viewport Settings',):
        # This registry section exceeds one compact menu. These are functional
        # partitions, independent of item count, window height or source order.
        if any(marker in spec.id for marker in ('.type_', '.show_type_', '.hide_type_')):
            return ('Viewport Settings', 'Object Types')
        if any(word in spec.id for word in ('xray', 'shading', 'backface', 'cavity', 'color', 'studio', 'matcap')):
            return ('Viewport Settings', 'Shading')
        return ('Viewport Settings', 'Overlays')
    return path


def build_menubar():
    candidates = {}
    for spec in SPECS.values():
        for identity in spec.maya:
            candidates.setdefault(identity, []).append(spec.id)

    def convert(reference, root_id):
        result = deepcopy(reference)
        result['children'] = [convert(child, root_id) for child in visible_children(reference)]
        result['origin'] = 'maya'
        result['reason'] = ('' if reference['id'] == 'maya.common.create.scene_assembly'
                            else reference.get('dynamic', '') or '')
        if reference['id'] == 'maya.common.modify.asset.advanced_assets.set_current_asset':
            result['reason'] = SPECS['asset.choose_current'].difference
        if reference.get('options'):
            result['options'] = dict(reference['options'], kind='disabled',
                                     reason='Maya option parameters are not adapted; this does not execute the main action')
        identity = reference.get('maya_command', '')
        if reference['kind'] not in {'menu', 'separator'}:
            command, reason = _binding(reference, root_id, candidates)
            if identity in bezier_hotbox.MENU_LABELS:
                result['label'] = bezier_hotbox.MENU_LABELS[identity]
            result.update(kind='command' if command else 'disabled', command=command, reason=reason)
            if command == 'mesh.smart_extrude':
                # Saved shelf keys for the captured row still invoke Extrude Manifold.
                result['id'] = 'menubar.command.' + command
            if command in {'curve.lock_anchor_tangents', 'curve.unlock_anchor_tangents'}:
                # Original shelf slots keep matching once or freeing handles, respectively.
                result['id'] = 'menubar.command.' + command
                result['icon'] = 'LOCKED' if command == 'curve.lock_anchor_tangents' else 'UNLOCKED'
            if command == edit_keys.BAKE:
                result.update(icon='ACTION', label=edit_keys.BAKE_LABEL)
            if command in edit_by_type.COMMANDS:
                result.update(icon=edit_by_type.ICONS[command], label=edit_by_type.LABELS[command])
            if root_id == 'common.file' and command in file_workflows.ICONS:
                result.update(icon=file_workflows.ICONS[command], label=file_workflows.LABELS.get(command, result['label']))
                if command in file_workflows.NATIVE:
                    result.update(kind='native', command='', native_key=file_workflows.NATIVE[command])
            if command in {'sets.quick_create', 'sets.editor'}:
                result['icon'] = 'ADD' if command == 'sets.quick_create' else 'GROUP'
            if command in LIVE_INDICATORS:
                result['indicator'] = LIVE_INDICATORS[command]
            if command.startswith('transform.default_manipulator_') or command in {
                    'transform.show_manipulator', 'selection.hook_targets', 'mesh.crease_set_weight',
                    'display.fast_interaction'}:
                result['reason'] = SPECS[command].difference
            if command in ADAPTED_LABELS:
                result['label'] = SPECS[command].label
            option_body = (CREATE_BINDINGS.get((reference['id'], identity), command)
                           if root_id == 'common.create' else command)
            resolved = maya_options.resolve(root_id, reference, option_body)
            if resolved:
                key, hint = resolved
                result['options'].update(kind='command', command=key, reason=hint)
            editor = PANEL_BINDINGS.get((reference['id'], identity)) if root_id == 'common.windows' else None
            stereo_key = (STEREO_ROWS.get(reference['id']) if root_id == 'menubar.rendering.stereo' and
                          not identity else option_body if root_id == 'common.create' and
                          option_body in STEREO_ACTIONS else None)
            node_key = NODE_MENU_ROWS.get((root_id, reference['id'], identity))
            if (node_key and reference['kind'] == 'item' and not reference.get('children') and
                    not reference.get('options')):
                data = ACTIONS[node_key]
                result.update(kind='action', command='', action_key=node_key, icon=data['icon'],
                              label=data['label'], reason=data['reason'])
            elif stereo_key:
                if reference['kind'] != 'item' or reference.get('children') or reference.get('options'):
                    raise ValueError('Invalid Stereo Camera row')
                stereo = ACTIONS[stereo_key]
                result.update(kind='action', command='', action_key=stereo_key, icon=stereo['icon'],
                              label=stereo['label'], reason=stereo['reason'])
            elif editor == 'window.home':
                # Move the existing native entry. Keep the same operator and native identity.
                result.update(kind='native', command='', native_key='help.splash', icon=ACTIONS[editor]['icon'],
                              label=ACTIONS[editor]['label'], reason=ACTIONS[editor]['reason'])
            elif editor in WINDOW_ADAPTERS:
                result.update(kind='action', command='', action_key=editor, icon=ACTIONS[editor]['icon'],
                              label=ACTIONS[editor]['label'], reason=ACTIONS[editor]['reason'])
                if graph_key := graph_option(reference, editor):
                    result['options'].update(kind='action', action_key=graph_key, reason=ACTIONS[graph_key]['reason'])
            elif (reference['id'] in _PANEL_ROWS and
                  (reference['id'] != 'maya.common.windows.minimize_application' or
                   editor == 'window.minimize_application')):
                key = _PANEL_ROWS[reference['id']]
                result.update(kind='action', action_key=key, icon=ACTIONS[key]['icon'],
                              reason=ACTIONS[key]['reason'])
            elif (root_id == 'menubar.animation.visualize' and reference['kind'] == 'item' and
                  not reference.get('children') and (reference['id'], identity) in SNAPSHOT_ROWS):
                key = SNAPSHOT_ROWS[reference['id'], identity]
                data = ACTIONS[key]
                result.update(kind='action', command='', action_key=key, icon=data['icon'],
                              label=data['label'], reason=data['reason'])
                child = reference.get('options') or {}
                option_key = key + '.options'
                if (option_key in ACTION_OPTIONS and child.get('id') == ACTION_OPTIONS[option_key] and
                        child.get('maya_command') == 'AnimationSnapshotOptions' and
                        child.get('kind') == 'item' and not child.get('children')):
                    result['options'].update(kind='action', command='', action_key=option_key,
                                             reason=ACTIONS[option_key]['reason'])
            elif root_id == 'menubar.mash' and (reference['id'], identity) in distribution_menu.ROWS:
                key = distribution_menu.ROWS[reference['id'], identity]
                result.update(kind='action', command='', action_key=key, icon=ACTIONS[key]['icon'],
                              label=ACTIONS[key]['label'], reason=ACTIONS[key]['reason'])
                if option_key := distribution_menu.option(reference, key):
                    result['options'].update(kind='action', action_key=option_key, reason=ACTIONS[option_key]['reason'])
            elif root_id == 'menubar.cache' and (reference['id'], identity) in CACHE_ROWS:
                key = CACHE_ROWS[reference['id'], identity]
                result.update(kind='action', command='', action_key=key, icon=ACTIONS[key]['icon'],
                              label=ACTIONS[key]['label'], reason=ACTIONS[key]['reason'])
                if option_key := cache_menu.option(reference, key):
                    result['options'].update(kind='action', action_key=option_key, reason=ACTIONS[option_key]['reason'])
            elif identity in NATIVE_BINDINGS:
                if identity in {'PreferencesWindow', 'ViewImage', 'ViewSequence'}:
                    result['command'] = ''  # The hotbox action shares this native destination.
                hint = {'ViewImage': 'Preview one image in the built-in player',
                        'ViewSequence': 'Play numbered images from the chosen file to the first gap'}.get(identity)
                result.update(kind='native', native_key=NATIVE_BINDINGS[identity],
                              reason=hint or 'Uses the corresponding native Blender operation and file format')
            elif identity in ACTION_BINDINGS:
                key = ACTION_BINDINGS[identity]
                result.update(kind='action', action_key=key, icon=ACTIONS[key]['icon'],
                              reason=ACTIONS[key]['reason'])
            elif root_id == 'menubar.rigging.skin' and identity in {'NormalizeWeights', 'PruneSmallWeights'}:
                operation = 'NORMALIZE' if identity == 'NormalizeWeights' else 'PRUNE'
                result.update(kind='skin_weight', skin_operation=operation, icon='WPAINT_HLT',
                              reason='Bounded one-time deform weights adapter; see Skin weight cleanup design')
                result['options'].update(kind='skin_weight_options', skin_operation=operation,
                                         reason='Open independent parameters without modifying weights')
            if identity == 'ExportSelection':
                result['reason'] = export_selection.HINT
        elif root_id == 'common.file' and (recent := file_workflows.recent(reference)):
            key, hint = recent
            result.update(kind='native', native_key=key,
                          label=file_workflows.LABELS.get(key, result['label']),
                          reason='Current Blender recent-file history' if key == 'file.recent' else hint)
        return result

    # Remove the complete cloud-only tree before publishing any searchable or draggable nodes.
    menus = [convert(dict(reference, kind='menu'), reference['id']) for reference in REFERENCE_MENUS
             if reference['id'] != 'menubar.flow']
    roots = {root['id']: root for root in menus}
    used_commands = {item.get('command') for item in _walk(menus)}
    used_commands.update(item['options'].get('command') for item in _walk(menus) if item.get('options'))
    cells = maya_options.extension_options(used_commands)
    used_commands.update(option.id for option in cells.values())
    for spec in SPECS.values():
        if spec.id in used_commands:
            continue
        parent = _section(roots[CATEGORY_ROOTS[spec.category]], _extension_path(spec))
        native_key = NATIVE_COMMAND_ALIASES.get(spec.id)
        values = {'native_key': native_key} if native_key else {}
        option = cells.get(spec.id)
        if option:
            values['options'] = _node('menubar.command.' + option.id, 'Options', 'command',
                                      command=option.id, reason=option.difference, origin='blender_extension')
        row = _node('menubar.command.' + spec.id, spec.label,
                    'native' if native_key else 'command', command=spec.id,
                    reason=spec.difference, origin='blender_extension', **values)
        items = parent['children']
        if spec.id == 'snap.quad_references':
            # A drawing list never changes the single move target directly above it.
            index = next(i for i, item in enumerate(items) if item['id'] == 'maya.common.modify.make_live')
            items.insert(index + 1, row)
        else:
            items.append(row)

    for root_id, path, entries in NATIVE_GROUPS:
        root = roots[root_id]
        present = {item.get('native_key') for item in _walk((root,))}
        missing = [(key, label) for key, label in entries if key not in present]
        if not missing:
            continue
        parent = _section(root, path)
        for key, label in missing:
            suffix = sha256((root_id + '\0' + key).encode()).hexdigest()[:16]
            parent['children'].append(_node('menubar.native.' + suffix, label, 'native',
                                            native_key=key, origin='native',
                                            reason='Native Blender operation'))

    used_actions = {item.get('action_key') for item in _walk(menus)}
    for key, metadata in ACTIONS.items():
        # Visualize actions are only valid at their captured Maya rows.
        if key in used_actions or key in ACTION_OPTIONS or key in SNAPSHOT_KEYS or key == 'window.home':
            continue
        root = roots[CATEGORY_ROOTS[metadata['category']]]
        path = EDITOR_PATHS[key] if key.startswith('editor.') else metadata['section']
        parent = _section(root, path)
        parent['children'].append(_node('menubar.action.' + key, metadata['label'], 'action',
                                        action_key=key, icon=metadata['icon'],
                                        reason=metadata['reason'], origin='native'))

    # These are construction invariants, independent of UI availability/poll.
    nodes = list(_walk(menus))
    identifiers = [item['id'] for item in nodes]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError('Duplicate menubar node ID')
    if {item.get('native_key') for item in nodes if item.get('native_key')} != NATIVE_KEYS:
        raise ValueError('Native menubar capability inventory is incomplete')
    for item in nodes:
        if item.get('maya_command') in UNAVAILABLE_BINDINGS and item['kind'] != 'disabled':
            raise ValueError('Unadapted Maya semantics became executable')
    for root in menus:
        _apply_icons(root)
    sets = {key: tuple(identifier for identifier in group if identifier != 'menubar.flow')
            for key, group in MENU_SETS.items()}
    return {'sets': sets, 'menus': tuple(menus)}
