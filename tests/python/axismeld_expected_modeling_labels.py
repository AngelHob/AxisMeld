# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reviewed Maya row, command and adapted English caption. Preserve row-specific aliases."""

ADAPTED_ROWS = {
    'maya.common.file.set_project': ('file.set_project', 'Set Project Shortcut (This Session)...'),
    'maya.common.edit.keys.bake_simulation': ('edit.bake_simulation', 'Bake Selected Visual Transforms…'),
    'maya.common.edit.delete_by_type.channels': ('edit.unlink_object_action', 'Detach Object Transform Actions...'),
    'maya.common.edit.delete_by_type.static_channels': ('edit.clear_static_channels', 'Static Transform Channels...'),
    'maya.common.edit.delete_by_type.non_particle_expressions':
        ('edit.clear_object_expressions', 'Remove Selected Object Expression Drivers…'),
    'maya.common.edit.delete_by_type.assets': ('edit.clear_collection_asset', 'Active Collection Asset Mark...'),
    'maya.common.edit.delete_by_type.rigid_bodies': ('edit.clear_rigid_bodies', 'Remove Selected Rigid Bodies…'),
    'maya.common.edit.delete_all_by_type.channels':
        ('edit.unlink_layer_actions', 'Detach View Layer Transform Actions...'),
    'maya.common.edit.delete_all_by_type.static_channels':
        ('edit.clear_layer_static_channels', 'View Layer Static Transform Channels...'),
    'maya.common.edit.delete_all_by_type.clips': ('edit.unlink_layer_clips', 'Unlink Plain NLA Clips…'),
    'maya.common.edit.delete_all_by_type.constraints':
        ('edit.clear_layer_constraints', 'View Layer Object Constraints...'),
    'maya.common.edit.delete_all_by_type.motion_paths':
        ('edit.clear_layer_motion_paths', 'View Layer Object Motion Path Caches...'),
    'maya.common.edit.delete_all_by_type.non_particle_expressions':
        ('edit.clear_scene_expressions', 'Remove Scene Object Expression Drivers…'),
    'maya.common.edit.delete_all_by_type.sounds': ('edit.unlink_layer_sounds', 'Unlink Speakers from Scene...'),
    'maya.common.edit.delete_all_by_type.ik_handles':
        ('edit.clear_selected_ik', 'Remove Empty-Target IK on Selected Armature…'),
    'maya.common.edit.delete_all_by_type.joints':
        ('edit.unlink_layer_joints', 'Unlink Independent Static Armatures from Scene...'),
    'maya.common.edit.delete_all_by_type.sculpt_objects':
        ('edit.clear_selected_sculpt', 'Remove Managed Sphere Cast…'),
    'maya.common.edit.delete_all_by_type.cameras': ('edit.unlink_layer_cameras', 'Unlink Cameras from Scene...'),
    'maya.common.edit.delete_all_by_type.image_planes':
        ('edit.unlink_layer_image_planes', 'Unlink Image Empties from Scene...'),
    'maya.common.edit.delete_all_by_type.lights': ('edit.unlink_layer_lights', 'Unlink Lights from Scene...'),
    'maya.common.edit.delete_all_by_type.shading_groups_and_materials':
        ('edit.detach_selected_materials', 'Detach Selected Mesh Materials…'),
    'maya.common.edit.delete_all_by_type.controllers':
        ('edit.clear_selected_controls', 'Remove Empty Copy Constraints on Selected Armature…'),
    'maya.common.edit.delete_all_by_type.assets':
        ('edit.clear_all_collection_assets', 'Scene Collection Asset Marks...'),
    'maya.common.edit.delete_all_by_type.fluids':
        ('edit.clear_selected_fluid_inputs', 'Remove Selected Fluid Sources and Effectors…'),
    'maya.common.edit.delete_all_by_type.particles':
        ('edit.clear_selected_emitters', 'Remove Selected Emitter Systems…'),
    'maya.common.edit.delete_all_by_type.rigid_bodies':
        ('edit.clear_layer_rigid_bodies', 'Remove View Layer Rigid Bodies…'),
    'maya.common.edit.delete_all_by_type.rigid_constraints':
        ('edit.clear_layer_rigid_constraints', 'Remove View Layer Rigid Body Constraints…'),
    'maya.common.edit.delete_all_by_type.strokes':
        ('edit.unlink_layer_strokes', 'Unlink Static Grease Pencil Objects from Scene...'),
    'maya.common.edit.delete_all_by_type.dynamic_constraints':
        ('edit.clear_pair_springs', 'Remove Spring Constraints Between Selected Bodies…'),
    'maya.common.edit.delete_all_by_type.ncloths': ('edit.clear_selected_cloth', 'Remove Selected Cloth Modifiers…'),
    'maya.common.edit.delete_all_by_type.nparticles':
        ('edit.clear_selected_sph', 'Remove Selected SPH Emitter Systems…'),
    'maya.common.edit.delete_all_by_type.nrigids':
        ('edit.clear_selected_collision', 'Remove Selected Collision Modifiers…'),
    'maya.common.create.cameras.multi_stereo_rig': ('create.multi_stereo_rig', 'Near/Mid/Far Stereo Camera Group...'),
    'maya.common.windows.general_editors.hypergraph_hierarchy':
        ('window.hypergraph_hierarchy', 'Hypergraph: Object Hierarchy'),
    'maya.common.windows.general_editors.hypergraph_connections':
        ('window.hypergraph_connections', 'Hypergraph: Direct Object Connections'),
    'maya.common.windows.general_editors.connection_editor':
        ('window.connection_editor', 'Connection Editor (Transform Drivers)'),
    'maya.common.windows.general_editors.profiler': ('window.modifier_profiler', 'Modifier Timings (Active Object)…'),
    'maya.common.windows.general_editors.evaluation_toolkit':
        ('window.evaluation_graph', 'Viewport Dependency Graph…'),
    'maya.common.windows.modeling_editors.paint_effects': ('window.stroke_paint', 'Grease Pencil Drawing Tools'),
    'maya.common.windows.animation_editors.motion_trail_editor': ('window.motion_trail', 'Motion Paths (Object)'),
    'maya.common.windows.animation_editors.ghosting_editor':
        ('window.ghosting_editor', 'Grease Pencil Onion Skinning'),
    'maya.common.windows.animation_editors.humanik': ('window.ik_editor', 'Armature IK Editor'),
    'maya.common.windows.animation_editors.pose_editor': ('window.pose_assets', 'Armature Pose Assets...'),
    'maya.common.windows.rendering_editors.custom_stereo_rig_editor':
        ('window.stereo_editor', 'Stereo Camera Settings'),
    'maya.common.windows.relationship_editors.camera_sets':
        ('window.camera_markers', 'Camera Markers (Frame Switching)...'),
    'maya.common.windows.relationship_editors.character_sets': ('window.key_links', 'Keying Sets and Channels'),
    'maya.common.windows.relationship_editors.deformer_sets':
        ('window.deformer_links', 'Modifiers and Vertex Groups'),
    'maya.common.windows.relationship_editors.dynamic_relationships':
        ('window.field_weights', 'Field Weights (Active Object)'),
    'maya.common.windows.relationship_editors.render_pass_sets':
        ('window.pass_links', 'View Layer and Render Passes'),
    'maya.pane.view.view_sequence_time': ('view.sequence_time', 'Follow Scene Camera (Sequence Time)'),
    'maya.pane.shading.smooth_shade_selected_items': ('view.shaded_selected', 'Shaded Selected Meshes'),
    'maya.pane.shading.flat_shade_selected_items':
        ('view.flat_shade_selected', 'Flat Shade Selected Meshes (Triangles)'),
    'maya.pane.shading.bounding_box': ('view.mesh_bounds', 'Bounding Box (Meshes)'),
    'maya.pane.show.viewport.construction_planes':
        ('display.viewport_construction_planes', 'AxisMeld Construction Planes'),
    'maya.pane.show.viewport.dimensions': ('display.viewport_dimensions', 'Mesh Measurements (Edit Mode)'),
    'maya.pane.show.viewport.subdivison_surfaces':
        ('display.viewport_subdivison_surfaces', 'Subdivision Modifier Meshes'),
    'maya.pane.show.viewport.fx': ('display.viewport_fx', 'Hair Curves, Point Clouds and Volumes'),
    'maya.pane.show.viewport.dynamics': ('display.viewport_dynamics', 'Rigid Body Objects'),
    'maya.pane.show.viewport.dynamic_constraints': ('display.viewport_dynamic_constraints', 'Rigid Body Constraints'),
    'maya.pane.show.viewport.fluids': ('display.viewport_fluids', 'Fluid Domain Meshes'),
    'maya.pane.show.viewport.follicles': ('display.viewport_follicles', 'Surface-Attached Hair Curves'),
    'maya.pane.show.viewport.ncloths': ('display.viewport_ncloths', 'Cloth Modifier Meshes'),
    'maya.pane.show.viewport.nparticles': ('display.viewport_nparticles', 'Emitter Particle Markers'),
    'maya.pane.show.viewport.nrigids': ('display.viewport_nrigids', 'Collision Meshes'),
    'maya.pane.show.viewport.particle_instancers': ('display.viewport_particle_instancers', 'Particle Instances'),
    'maya.pane.show.viewport.rigging_animation': ('display.viewport_rigging', 'Armatures, Lattices and Empties'),
    'maya.pane.show.viewport.clip_ghosts': ('display.viewport_clip_ghosts', 'Grease Pencil Onion Skins'),
    'maya.pane.show.viewport.controllers': ('display.viewport_controllers', 'Bone Control Empties'),
    'maya.pane.show.viewport.handles': ('display.handle_visibility', 'Show Selection Handles'),
    'maya.pane.show.viewport.ik_handles': ('display.viewport_ik_handles', 'IK Target Objects'),
    'maya.pane.show.viewport.lighting_shading_rendering':
        ('display.viewport_lighting', 'Cameras, Lights and Light Probes'),
    'maya.pane.show.viewport.image_planes': ('display.viewport_image_planes', 'Image Empties'),
    'maya.pane.show.viewport.texture_placements':
        ('display.viewport_texture_placements', 'Texture Coordinate Empties'),
    'maya.pane.show.viewport.viewport_utilities':
        ('display.viewport_utilities', 'Other Objects (Grease Pencil and Speakers)'),
    'maya.pane.show.viewport.hold_outs': ('display.viewport_hold_outs', 'Objects with Holdout Enabled'),
    'maya.pane.show.viewport.plugins': ('display.viewport_plugins', 'VR Guides and Annotations'),
    'maya.pane.show.viewport.plugin_shapes': ('display.viewport_plugin_shapes', 'VR Scene Inspection Guides'),
    'maya.pane.panels.stereo.create_stereo_layer': ('panel.create_stereo_layer', 'Stereo Camera Collections…'),
    'maya.pane.panels.panel.dynamic_relationships_editor': ('panel.field_weights', 'Field Weights (Active Object)'),
    'maya.pane.panels.panel.paint_effects': ('panel.stroke_paint', 'Grease Pencil Drawing Tools'),
    'maya.pane.panels.panel.pose_editor': ('panel.pose_assets', 'Armature Pose Assets...'),
    'maya.pane.panels.panel.profiler': ('panel.modifier_profiler', 'Modifier Timings (Active Object)…'),
    'maya.pane.panels.panel.relationship_editor': ('panel.relationship_editor', 'Collection Membership (Selection)'),
    'maya.pane.panels.hypergraph_panel.new_scene_hierarchy':
        ('panel.hypergraph_hierarchy', 'Hypergraph: Object Hierarchy'),
    'maya.pane.panels.hypergraph_panel.new_input_and_output_connections':
        ('panel.hypergraph_connections', 'Hypergraph: Direct Object Connections'),
    'maya.modeling.curves.bezier_curves.anchor_presets.bezier': ('curve.handle_auto', 'Bezier (Automatic)'),
    'maya.modeling.curves.bezier_curves.anchor_presets.bezier_corner': ('curve.handle_free', 'Bezier Corner (Free)'),
    'maya.modeling.curves.bezier_curves.anchor_presets.corner': ('curve.handle_vector', 'Corner (Vector)'),
    'maya.modeling.curves.bezier_curves.tangent_options.smooth_anchor_tangents':
        ('curve.handle_aligned', 'Smooth (Aligned)'),
    'maya.modeling.curves.bezier_curves.tangent_options.break_anchor_tangents':
        ('curve.handle_free', 'Broken (Free)'),
    'maya.modeling.curves.bezier_curves.tangent_options.even_anchor_tangents':
        ('curve.lock_anchor_tangents', 'Lock Equal Lengths'),
    'maya.modeling.curves.bezier_curves.tangent_options.uneven_anchor_tangents':
        ('curve.unlock_anchor_tangents', 'Unlock Lengths'),
    'maya.modeling.uv.assign_checker_shader': ('hotbox_uv.assign_checker_shader', 'Checker Preview in 3D'),
    'maya.modeling.uv.auto_seams': ('hotbox_uv.auto_seams', 'Cut UVs by Angle'),
    'maya.modeling.uv.delete_uvs': ('hotbox_uv.delete_uvs', 'Reset Face UVs to Zero…'),
    'maya.modeling.uv.merge_uvs': ('hotbox_uv.merge_uvs', 'Merge UVs at Shared Vertices'),
    'maya.modeling.generate.paint_effects_tool': ('generate.paint_effects_tool', 'Draw Grease Pencil'),
    'maya.modeling.generate.make_paintable': ('generate.make_paintable', 'Grease Pencil Surface Placement…'),
    'maya.modeling.generate.get_brush': ('generate.get_brush', 'Choose Grease Pencil Brush…'),
    'maya.modeling.generate.template_brush_settings': ('generate.template_brush_settings', 'Current Brush Settings…'),
    'maya.modeling.generate.reset_template_brush': ('generate.reset_template_brush', 'Revert Grease Pencil Brush…'),
    'maya.modeling.generate.flip_tube_direction':
        ('generate.flip_tube_direction', 'Reverse Selected Grease Pencil Strokes'),
    'maya.modeling.generate.make_collide': ('generate.make_collide', 'Push Stroke Points Outside Mesh…'),
    'maya.modeling.generate.paint_on_paintable_objects': ('generate.paint_on_paintable_objects', 'Draw on Surfaces'),
    'maya.modeling.generate.paint_on_view_plane': ('generate.paint_on_view_plane', 'Draw on View Plane'),
    'maya.modeling.generate.apply_settings_to_last_stroke':
        ('generate.apply_settings_to_last_stroke', 'Assign Material to Latest Timed Stroke…'),
    'maya.modeling.generate.get_settings_from_selected_stroke':
        ('generate.get_settings_from_selected_stroke', 'Use Selected Stroke Material'),
    'maya.modeling.generate.apply_settings_to_selected_strokes':
        ('generate.apply_settings_to_selected_strokes', 'Assign Active Material to Selected Strokes'),
    'maya.modeling.generate.share_one_brush':
        ('generate.share_one_brush', 'Share Active Grease Pencil Material Slots…'),
    'maya.modeling.generate.remove_brush_sharing':
        ('generate.remove_brush_sharing', 'Make Active Grease Pencil Materials Single User…'),
    'maya.modeling.generate.select_brush_stroke_names_containing':
        ('generate.select_brush_stroke_names_containing', 'Select Grease Pencil Objects by Name…'),
    'maya.modeling.generate.create_modifier': ('generate.create_modifier', 'Create Grease Pencil Hook…'),
    'maya.modeling.generate.set_modifier_fill_object':
        ('generate.set_modifier_fill_object', 'Grease Pencil Interior Grid Attraction…'),
    'maya.modeling.generate.brush_animation.loop_brush_animation':
        ('generate.brush_animation.loop_brush_animation', 'Repeat Stroke Hook Motion…'),
    'maya.modeling.generate.brush_animation.make_brush_spring':
        ('generate.brush_animation.make_brush_spring', 'Animate an Elastic Stroke Hook…'),
    'maya.modeling.generate.brush_animation.bake_spring_animation':
        ('generate.brush_animation.bake_spring_animation', 'Bake Stroke Hook to a New Action…'),
    'maya.modeling.generate.curve_utilities.simplify_stroke_path_curves':
        ('generate.curve_utilities.simplify_stroke_path_curves', 'Simplify Selected Strokes'),
    'maya.modeling.generate.curve_utilities.set_stroke_control_curves':
        ('generate.curve_utilities.set_stroke_control_curves', 'Set Stroke Control Curve (Grease Pencil)…'),
    'maya.modeling.generate.curve_utilities.attach_brush_to_curves':
        ('generate.curve_utilities.attach_brush_to_curves', 'Create Strokes from Curves…'),
    'maya.modeling.generate.curve_utilities.transfer_all_strokes_to_new_object':
        ('generate.curve_utilities.transfer_all_strokes_to_new_object', 'Separate Selected Strokes'),
    'maya.modeling.generate.curve_utilities.make_pressure_curve':
        ('generate.curve_utilities.make_pressure_curve', 'Create Stroke Radius Profile…'),
    'maya.modeling.generate.auto_paint.paint_grid':
        ('generate.auto_paint.paint_grid', 'Draw Grease Pencil Grid on Mesh…'),
    'maya.modeling.generate.auto_paint.paint_random':
        ('generate.auto_paint.paint_random', 'Draw Random Surface Strokes…'),
    'maya.modeling.generate.paint_effects_globals':
        ('generate.paint_effects_globals', 'Grease Pencil Scene Settings'),
    'maya.modeling.generate.mesh_quality_attributes':
        ('generate.mesh_quality_attributes', 'Stroke Tube Copy Settings…'),
    'maya.modeling.generate.preset_blending': ('generate.preset_blending', 'Blend Grease Pencil Brush Copy…'),
    'maya.modeling.generate.save_brush_preset': ('generate.save_brush_preset', 'Save Grease Pencil Brush As…'),
}
