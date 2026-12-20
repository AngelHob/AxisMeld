/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#include "view3d_axismeld_hotbox_icons.hh"
#include <string>
#include <string_view>

#include "AXM_hotbox_menu.hh"
#include "UI_resources.hh"

namespace blender::axismeld {
namespace {
struct IconMatch {
  std::string_view key;
  int icon;
};

/* Stable semantic IDs, not translated labels or arbitrary Blender operator lookups.
 * Exact mappings take precedence over the category vocabulary below. */
constexpr IconMatch exact_icons[] = {
    {"views", ICON_ORIENTATION_GLOBAL},
    {"center.recent", ICON_RECOVER_LAST},
    {"center.controls", ICON_PREFERENCES},
    {"common.file", ICON_FILEBROWSER},
    {"common.windows", ICON_WINDOW},
    {"window.home", ICON_HOME},
    {"window.drivers", ICON_DRIVER},
    {"window.render_layers", ICON_RENDERLAYERS},
    {"window.channel_control", ICON_DECORATE_LOCKED},
    {"window.light_centric", ICON_LIGHT_DATA},
    {"window.object_centric", ICON_LINKED},
    {"window.render_flags", ICON_RESTRICT_RENDER_OFF},
    {"window.shading_group", ICON_MATERIAL_DATA},
    {"window.light_editor", ICON_OUTLINER_OB_LIGHT},
    {"window.minimize_application", ICON_REMOVE},
    {"create.camera", ICON_CAMERA_DATA},
    {"create.stereo_camera", ICON_CAMERA_STEREO},
    {"create.multi_stereo_rig", ICON_OUTLINER_OB_CAMERA},
    {"window.stereo_editor", ICON_CAMERA_DATA},
    {"panel.create_stereo_camera", ICON_CAMERA_STEREO},
    {"create.light_sun", ICON_LIGHT_SUN},
    {"create.light_area", ICON_LIGHT_AREA},
    {"create.light_point", ICON_LIGHT_POINT},
    {"create.light_spot", ICON_LIGHT_SPOT},
    {"panel.new_perspective", ICON_VIEW_CAMERA},
    {"view.lock_camera", ICON_LOCKED},
    {"view.undoable_movement", ICON_SORTTIME},
    {"object.type_to_curves", ICON_FONT_DATA},
    {"object.displacement_to_polygons", ICON_MOD_DISPLACE},
    {"object.displacement_to_polygons_with_history", ICON_GEOMETRY_NODES},
    {"selection.grease_pencil_objects", ICON_OUTLINER_OB_GREASEPENCIL},
    {"display.hide_grease_pencil_objects", ICON_HIDE_ON},
    {"display.show_grease_pencil_objects", ICON_HIDE_OFF},
    {"display.hide_ik_targets", ICON_RESTRICT_VIEW_ON},
    {"display.show_ik_targets", ICON_RESTRICT_VIEW_OFF},
    {"display.hide_kinematics", ICON_ARMATURE_DATA},
    {"display.show_kinematics", ICON_OUTLINER_OB_ARMATURE},
    {"display.hide_sphere_cast_controls", ICON_MOD_CAST},
    {"display.show_sphere_cast_controls", ICON_MESH_UVSPHERE},
    {"display.hide_skin_rigs", ICON_MOD_ARMATURE},
    {"display.show_skin_rigs", ICON_CON_ARMATURE},
    {"display.hide_bone_controls", ICON_EMPTY_ARROWS},
    {"display.show_bone_controls", ICON_EMPTY_AXIS},
    {"display.hide_texture_controls", ICON_HIDE_ON},
    {"display.show_texture_controls", ICON_HIDE_OFF},
    {"transform.pixel_up", ICON_TRIA_UP_BAR},
    {"transform.pixel_down", ICON_TRIA_DOWN_BAR},
    {"transform.pixel_left", ICON_TRIA_LEFT_BAR},
    {"transform.pixel_right", ICON_TRIA_RIGHT_BAR},
    {"selection.mask_points", ICON_PIVOT_INDIVIDUAL},
    {"selection.mask_lines", ICON_SNAP_EDGE},
    {"selection.mask_parameters", ICON_CURVE_PATH},
    {"selection.mask_lattice", ICON_LATTICE_DATA},
    {"selection.mask_particle_keys", ICON_PARTICLE_DATA},
    {"selection.mask_shared_pivot", ICON_PIVOT_CURSOR},
    {"selection.mask_joint_points", ICON_BONE_DATA},
    {"selection.mask_bone_axes", ICON_ORIENTATION_LOCAL},
    {"selection.mask_selection_handles", ICON_RESTRICT_SELECT_OFF},
    {"selection.mask_image_planes", ICON_OUTLINER_OB_IMAGE},
    {"display.handle_visibility", ICON_EMPTY_AXIS},
    {"display.viewport_image_planes", ICON_IMAGE_REFERENCE},
    {"display.viewport_construction_planes", ICON_MESH_PLANE},
    {"playblast.construction_planes", ICON_MESH_PLANE},
    {"display.viewport_subdivison_surfaces", ICON_MOD_SUBSURF},
    {"playblast.subdiv_surfaces", ICON_MOD_SUBSURF},
    {"display.viewport_dynamics", ICON_RIGID_BODY},
    {"playblast.dynamics", ICON_RIGID_BODY},
    {"display.viewport_dynamic_constraints", ICON_RIGID_BODY_CONSTRAINT},
    {"playblast.dynamic_constraints", ICON_RIGID_BODY_CONSTRAINT},
    {"display.viewport_fluids", ICON_MOD_FLUID},
    {"playblast.fluids", ICON_MOD_FLUID},
    {"display.viewport_ncloths", ICON_MOD_CLOTH},
    {"playblast.ncloths", ICON_MOD_CLOTH},
    {"display.viewport_nrigids", ICON_MOD_PHYSICS},
    {"playblast.nrigids", ICON_MOD_PHYSICS},
    {"display.viewport_hold_outs", ICON_HOLDOUT_ON},
    {"playblast.hold_outs", ICON_HOLDOUT_ON},
    {"display.viewport_nparticles", ICON_PARTICLE_POINT},
    {"playblast.nparticles", ICON_PARTICLE_POINT},
    {"display.viewport_particle_instancers", ICON_MOD_PARTICLE_INSTANCE},
    {"playblast.particle_instancers", ICON_MOD_PARTICLE_INSTANCE},
    {"playblast.grid", ICON_GRID},
    {"playblast.pivots", ICON_PIVOT_MEDIAN},
    {"playblast.motion_trails", ICON_ANIM},
    {"playblast.selection_highlighting", ICON_RESTRICT_SELECT_OFF},
    {"playblast.blue_pencil", ICON_GREASEPENCIL},
    {"playblast.hud", ICON_TIME},
    {"playblast.image_planes", ICON_IMAGE_DATA},
    {"display.viewport_geometry", ICON_GEOMETRY_SET},
    {"curve.lock_length", ICON_LOCKED},
    {"curve.unlock_length", ICON_UNLOCKED},
    {"curve.nurbs_weight", ICON_CURVE_NCURVE},
    {"surface.nurbs_weight", ICON_SURFACE_NSURFACE},
    {"curve.weight", ICON_MOD_VERTEX_WEIGHT},
    {"curve.radius", ICON_MOD_CURVE_TO_TUBE},
    {"sculpt.spray", ICON_MOD_PARTICLES},
    {"sculpt.repeat", ICON_MOD_ARRAY},
    {"sculpt.imprint", ICON_BRUSH_DATA},
    {"workspace.modeling_expert", ICON_FULLSCREEN_ENTER},
    {"workspace.rendering_expert", ICON_RENDER_RESULT},
    {"workspace.sculpting", ICON_SCULPTMODE_HLT},
    {"workspace.pose_sculpting", ICON_SHAPEKEY_DATA},
    {"workspace.xgen", ICON_CURVES_DATA},
    {"workspace.xgen_interactive_groom", ICON_BRUSH_DATA},
    {"workspace.mash", ICON_OUTLINER_OB_POINTCLOUD},
    {"workspace.bifrost_fluids", ICON_MOD_FLUID},
    {"workspace.motion_graphics", ICON_GRAPH},
    {"selection.mask_vertices", ICON_VERTEXSEL},
    {"selection.mask_edges", ICON_EDGESEL},
    {"selection.mask_faces", ICON_FACESEL},
    {"selection.control_points", ICON_CURVE_BEZCURVE},
    {"selection.edit_point", ICON_HANDLE_VECTOR},
    {"selection.curve_point", ICON_CURVE_NCURVE},
    {"selection.surface_point", ICON_SNAP_FACE_CENTER},
    {"selection.isoparm", ICON_SURFACE_NCURVE},
    {"selection.surface_hull", ICON_SURFACE_NSURFACE},
    {"tools.component_mask.points", ICON_SNAP_VERTEX},
    {"tools.component_mask.parameters", ICON_SNAP_MIDPOINT},
    {"tools.component_mask.lines", ICON_EDGESEL},
    {"tools.component_mask.pivots", ICON_PIVOT_ACTIVE},
    {"tools.component_mask.handles", ICON_RESTRICT_SELECT_OFF},
    {"tools.component_mask.misc", ICON_THREE_DOTS},
    {"tools.component_mask.points.all", ICON_SELECT_SET},
    {"tools.component_mask.points.lattice", ICON_LATTICE_DATA},
    {"tools.component_mask.points.particles", ICON_PARTICLE_DATA},
    {"tools.component_mask.points.subdiv", ICON_MOD_SUBSURF},
    {"tools.component_mask.parameters.all", ICON_SELECT_SET},
    {"tools.component_mask.parameters.subdiv", ICON_UV_DATA},
    {"tools.component_mask.lines.all", ICON_SNAP_EDGE},
    {"tools.component_mask.lines.trim", ICON_MOD_EDGESPLIT},
    {"tools.component_mask.lines.springs", ICON_FORCE_HARMONIC},
    {"tools.component_mask.pivots.all", ICON_PIVOT_INDIVIDUAL},
    {"tools.component_mask.pivots.rotate", ICON_CON_ROTLIKE},
    {"tools.component_mask.pivots.scale", ICON_CON_SIZELIKE},
    {"tools.component_mask.pivots.joint", ICON_BONE_DATA},
    {"tools.component_mask.misc.all", ICON_SELECT_SET},
    {"tools.component_mask.misc.axes", ICON_ORIENTATION_LOCAL},
    {"tools.component_mask.misc.images", ICON_OUTLINER_OB_IMAGE},
    {"tools.polygon_mask.uvs", ICON_UV},
    {"view.flat_shade_all", ICON_NORMALS_FACE},
    {"view.x_ray_active_components", ICON_XRAY},
    {"view.smooth_wireframe", ICON_MOD_WIREFRAME},
    {"view.cycle_rig_display", ICON_ARMATURE_DATA},
    {"display.hud_cache", ICON_FILE_CACHE},
    {"display.hud_material_loading", ICON_TEXTURE},
    {"display.hud_hik_details", ICON_ARMATURE_DATA},
    {"display.hud_xgen_info", ICON_CURVES_DATA},
    {"display.hud_current_asset", ICON_ASSET_MANAGER},
    {"selection.visible_bones", ICON_BONE_DATA},
    {"selection.ik_targets", ICON_CON_KINEMATIC},
    {"object.volume_sphere", ICON_SPHERE},
    {"object.volume_cube", ICON_CUBE},
    {"object.volume_cone", ICON_CONE},
    {"deform.paint_membership", ICON_GROUP_VERTEX},
    {"surface.sculpt_mesh_copy", ICON_SCULPTMODE_HLT},
    {"deform.paint_blend_shape", ICON_SHAPEKEY_DATA},
    {"deform.paint_cluster", ICON_HOOK},
    {"deform.paint_delta_mush", ICON_MOD_SMOOTH},
    {"deform.paint_proximity_wrap", ICON_MOD_MESHDEFORM},
    {"deform.paint_lattice", ICON_MOD_LATTICE},
    {"deform.paint_shrinkwrap", ICON_MOD_SHRINKWRAP},
    {"deform.paint_wire", ICON_MOD_CURVE},
    {"deform.paint_nonlinear", ICON_MOD_SIMPLEDEFORM},
    {"deform.make_capsule", ICON_MESH_CAPSULE},
    {"deform.make_capsule_with_end", ICON_EMPTY_SINGLE_ARROW},
    {"deform.add_capsule_end", ICON_OUTLINER_OB_EMPTY},
    {"deform.capsule_cylinders", ICON_MESH_CYLINDER},
    {"deform.create_muscle_spline", ICON_CURVE_NCURVE},
    {"deform.apply_muscle_spline", ICON_MOD_LATTICE},
    {"deform.reset_muscle_spline", ICON_OUTLINER_DATA_LATTICE},
    {"deform.surface_attach", ICON_VERTEXSEL},
    {"deform.muscle.paint_muscle_weights", ICON_WPAINT_HLT},
    {"deform.muscle.weighting.load_save_weights", ICON_FILE_REFRESH},
    {"deform.muscle.weighting.mirror_weights", ICON_MOD_MIRROR},
    {"deform.muscle.weighting.transfer_weights", ICON_MOD_DATA_TRANSFER},
    {"deform.muscle.weighting.prune_weights", ICON_GROUP_VERTEX},
    {"edit.unlink_layer_clips", ICON_NLA},
    {"display.hide_stroke_control_curves", ICON_RESTRICT_VIEW_ON},
    {"display.hide_stroke_path_curves", ICON_HIDE_ON},
    {"display.show_stroke_control_curves", ICON_RESTRICT_VIEW_OFF},
    {"display.show_stroke_path_curves", ICON_HIDE_OFF},
    {"deform.rig_keepout", ICON_CON_LOCLIKE},
    {"deform.connect_keepout", ICON_CON_SHRINKWRAP},
    {"deform.disconnect_keepout", ICON_CON_CLAMPTO},
    {"modify.rigid_bodies", ICON_RIGID_BODY},
    {"modify.dynamic_constraints", ICON_RIGID_BODY_CONSTRAINT},
    {"deform.surface_muscle_proxy", ICON_SURFACE_DATA},
    {"deform.muscle_skin_copy", ICON_MOD_SKIN},
    {"deform.connect_muscle_proxy", ICON_MOD_MESHDEFORM},
    {"deform.disconnect_muscle_proxy", ICON_MOD_EDGESPLIT},
    {"deform.select_muscle_drivers", ICON_SELECT_INTERSECT},
    {"deform.select_muscle_skins", ICON_SELECT_EXTEND},
    {"display.stroke_display_quality.0", ICON_IPO_CONSTANT},
    {"display.stroke_display_quality.25", ICON_IPO_LINEAR},
    {"display.stroke_display_quality.50", ICON_IPO_QUAD},
    {"display.stroke_display_quality.75", ICON_IPO_CUBIC},
    {"display.stroke_display_quality.100", ICON_IPO_BEZIER},
    {"display.stroke_display_quality.custom", ICON_FCURVE},
    {"deform.apply_muscle_stretch", ICON_CON_STRETCHTO},
    {"deform.set_muscle_parameters", ICON_PROPERTIES},
    {"deform.freeze_muscle_copy", ICON_FILE_BACKUP},
    {"deform.clear_missing_muscles", ICON_LIBRARY_DATA_BROKEN},
    {"deform.disconnect_muscle_batch", ICON_UNLINKED},
    {"deform.paint_texture_deformer", ICON_MOD_DISPLACE},
    {"window.display_layers", ICON_OUTLINER_COLLECTION},
    {"window.animation_layers", ICON_NLA_PUSHDOWN},
    {"window.camera_markers", ICON_CAMERA_DATA},
    {"window.collection_membership", ICON_GROUP},
    {"window.partition_membership", ICON_GROUP_VERTEX},
    {"workspace.delete_current_workspace", ICON_TRASH},
    {"curve.sweep_copy", ICON_CURVE_DATA},
    {"panel.hypergraph_hierarchy", ICON_OUTLINER},
    {"panel.hypergraph_connections", ICON_NODETREE},
    {"panel.relationship_editor", ICON_GROUP},
    {"panel.modifier_profiler", ICON_MOD_TIME},
    {"panel.field_weights", ICON_FORCE_FORCE},
    {"window.field_weights", ICON_FORCE_FORCE},
    {"window.deformer_links", ICON_MOD_VERTEX_WEIGHT},
    {"window.key_links", ICON_KEYINGSET},
    {"window.pass_links", ICON_RENDERLAYERS},
    {"panel.pose_assets", ICON_POSE_HLT},
    {"panel.create_node", ICON_NODE_INSERT_ON},
    {"panel.uv_editor", ICON_UV},
    {"panel.camera_sequencer", ICON_SEQUENCE},
    {"panel.time_editor", ICON_NLA},
    {"panel.trax_editor", ICON_NLA},
    {"window.motion_trail", ICON_CURVE_PATH},
    {"window.pose_assets", ICON_POSE_HLT},
    {"editor.trax", ICON_NLA},
    {"editor.sequencer", ICON_SEQUENCE},
    {"view.no_scene_lights", ICON_LIGHT},
    {"view.selected_lights", ICON_OUTLINER_OB_LIGHT},
    {"sculpt.smooth_target", ICON_MOD_SMOOTH},
    {"sculpt.mask_target", ICON_MOD_VERTEX_WEIGHT},
    {"display.hide_type_armature", ICON_HIDE_ON},
    {"display.show_type_armature", ICON_ARMATURE_DATA},
    {"edit.cut_keys", ICON_REMOVE},
    {"edit.copy_keys", ICON_COPY_ID},
    {"edit.delete_keys", ICON_TRASH},
    {"window.file_paths", ICON_FILE_FOLDER},
    {"window.output_window", ICON_CONSOLE},
    {"window.render_view", ICON_RENDER_RESULT},
    {"window.playblast", ICON_RENDER_ANIMATION},
    {"editor.outliner", ICON_OUTLINER},
    {"editor.graph", ICON_GRAPH},
    {"editor.dopesheet", ICON_ACTION},
    {"window.component_editor", ICON_GROUP_VERTEX},
    {"window.hypergraph_hierarchy", ICON_OUTLINER},
    {"window.hypergraph_connections", ICON_NODETREE},
    {"window.connection_editor", ICON_DRIVER},
    {"window.namespace_editor", ICON_SORTALPHA},
    {"window.modifier_profiler", ICON_MOD_TIME},
    {"window.evaluation_graph", ICON_RNA},
    {"generate.auto_paint.paint_grid", ICON_MESH_GRID},
    {"generate.auto_paint.paint_random", ICON_MOD_NOISE},
    {"generate.curve_utilities.attach_brush_to_curves", ICON_CURVE_DATA},
    {"generate.curve_utilities.make_pressure_curve", ICON_MOD_THICKNESS},
    {"generate.share_one_brush", ICON_LINKED},
    {"generate.remove_brush_sharing", ICON_UNLINKED},
    {"generate.select_brush_stroke_names_containing", ICON_VIEWZOOM},
    {"generate.paint_effects_globals", ICON_SCENE_DATA},
    {"generate.apply_settings_to_last_stroke", ICON_MATERIAL_DATA},
    {"generate.create_modifier", ICON_HOOK},
    {"generate.save_brush_preset", ICON_FILE_TICK},
    {"generate.reset_template_brush", ICON_RECOVER_LAST},
    {"generate.make_paintable", ICON_MOD_SHRINKWRAP},
    {"generate.get_settings_from_selected_stroke", ICON_EYEDROPPER},
    {"generate.apply_settings_to_selected_strokes", ICON_MATERIAL},
    {"generate.curve_utilities.set_stroke_control_curves", ICON_CURVE_NCIRCLE},
    {"generate.paint_effects_tool", ICON_GP_DRAW_STROKE},
    {"generate.get_brush", ICON_BRUSHES_ALL},
    {"generate.template_brush_settings", ICON_BRUSH_DATA},
    {"generate.paint_on_paintable_objects", ICON_SNAP_FACE},
    {"generate.paint_on_view_plane", ICON_ORIENTATION_VIEW},
    {"generate.flip_tube_direction", ICON_ARROW_LEFTRIGHT},
    {"generate.curve_utilities.simplify_stroke_path_curves", ICON_MOD_SIMPLIFY},
    {"generate.curve_utilities.transfer_all_strokes_to_new_object", ICON_OUTLINER_OB_GREASEPENCIL},
    {"window.asset_editor", ICON_OUTLINER_OB_GROUP_INSTANCE},
    {"asset.add_members", ICON_LINKED},
    {"asset.remove_members", ICON_UNLINKED},
    {"asset.select_contents", ICON_RESTRICT_SELECT_OFF},
    {"asset.clear_current", ICON_UNPINNED},
    {"asset.choose_current", ICON_PINNED},
    {"object.create_asset", ICON_COLLECTION_NEW},
    {"object.create_asset_with_transform", ICON_OBJECT_ORIGIN},
    {"editor.viewport", ICON_VIEW3D},
    {"window.attribute_spreadsheet", ICON_SPREADSHEET},
    {"editor.text", ICON_TEXT},
    {"editor.console", ICON_CONSOLE},
    {"editor.nla", ICON_NLA},
    {"editor.shape", ICON_SHAPEKEY_DATA},
    {"editor.shader", ICON_NODE_MATERIAL},
    {"editor.nodes", ICON_NODETREE},
    {"editor.assets", ICON_ASSET_MANAGER},
    {"common.edit", ICON_EDITMODE_HLT},
    {"common.create", ICON_ADD},
    {"common.modify", ICON_MODIFIER},
    {"pane", ICON_WINDOW},
    {"pane.lighting", ICON_LIGHT_DATA},
    {"pane.panels", ICON_WINDOW},
    {"center", ICON_PIVOT_MEDIAN},
    {"modeling", ICON_MESH_DATA},
    {"common", ICON_MENU_PANEL},
    {"style", ICON_MENU_PANEL},
    {"transparency", ICON_SHADING_RENDERED},
    {"file.new", ICON_FILE_NEW},
    {"edit.clear_object_constraints", ICON_CONSTRAINT},
    {"edit.clear_object_expressions", ICON_DRIVER},
    {"edit.clear_scene_expressions", ICON_DRIVER_TRANSFORM},
    {"edit.clear_rigid_bodies", ICON_RIGID_BODY},
    {"edit.clear_layer_rigid_bodies", ICON_PHYSICS},
    {"edit.clear_layer_rigid_constraints", ICON_RIGID_BODY_CONSTRAINT},
    {"edit.clear_motion_paths", ICON_TRACKING},
    {"edit.clear_static_channels", ICON_FCURVE},
    {"file.new_scene", ICON_FILE_NEW},
    {"file.archive_scene", ICON_UGLYPACKAGE},
    {"file.cleanup", ICON_ORPHAN_DATA},
    {"file.create_reference", ICON_LIBRARY_DATA_DIRECT},
    {"file.reference_editor", ICON_OUTLINER},
    {"file.project_window", ICON_PROJECT},
    {"file.set_project", ICON_FILE_FOLDER},
    {"file.recent_increments", ICON_FILE_BACKUP},
    {"file.recent_projects", ICON_FILE_FOLDER},
    {"file.open", ICON_FILE_FOLDER},
    {"file.save", ICON_FILE_TICK},
    {"file.save_as", ICON_FILE_TICK},
    {"file.import", ICON_IMPORT},
    {"file.export", ICON_EXPORT},
    {"file.export_selection", ICON_PACKAGE},
    {"edit.copy_objects", ICON_COPYDOWN},
    {"edit.paste_objects", ICON_PASTEDOWN},
    {"edit.cut_objects", ICON_X},
    {"edit.adjust_last_operation", ICON_PREFERENCES},
    {"object.rename", ICON_FONT_DATA},
    {"object.batch_rename", ICON_FONT_DATA},
    {"view.wireframe", ICON_SHADING_WIRE},
    {"view.shaded", ICON_SHADING_SOLID},
    {"view.perspective", ICON_VIEW_PERSPECTIVE},
    {"view.side", ICON_VIEW_ORTHO},
    {"view.bottom", ICON_VIEW_ORTHO},
    {"view.front", ICON_VIEW_ORTHO},
    {"view.back", ICON_VIEW_ORTHO},
    {"view.top", ICON_VIEW_ORTHO},
    {"view.left", ICON_VIEW_ORTHO},
    {"view.toggle_quad", ICON_SPLIT_VERTICAL},
    {"view.focus_selected", ICON_ZOOM_SELECTED},
    {"view.frame_all", ICON_ZOOM_ALL},
    {"mode.object", ICON_OBJECT_DATA},
    {"selection.vertex_mode", ICON_VERTEXSEL},
    {"selection.edge_mode", ICON_EDGESEL},
    {"selection.face_mode", ICON_FACESEL},
    {"selection.convert_vert", ICON_VERTEXSEL},
    {"selection.convert_edge", ICON_EDGESEL},
    {"selection.convert_face", ICON_FACESEL},
    {"selection.select_all", ICON_SELECT_SET},
    {"selection.clear", ICON_SELECT_SUBTRACT},
    {"selection.grow", ICON_SELECT_EXTEND},
    {"selection.shrink", ICON_SELECT_SUBTRACT},
    {"selection.marquee", ICON_SELECT_SET},
    {"selection.lasso", ICON_GP_SELECT_STROKES},
    {"selection.paint", ICON_BRUSH_DATA},
    {"selection.toggle_component", ICON_EDITMODE_HLT},
    {"tool.select", ICON_RESTRICT_SELECT_OFF},
    {"transform.move", ICON_EMPTY_ARROWS},
    {"transform.rotate", ICON_GESTURE_ROTATE},
    {"transform.scale", ICON_FULLSCREEN_ENTER},
    {"object.modeling_smooth", ICON_MOD_SUBSURF},
    {"object.modeling_mirror", ICON_MOD_MIRROR},
    {"object.modeling_reduce", ICON_MOD_DECIM},
    {"object.modeling_remesh", ICON_MOD_REMESH},
    {"mesh.smooth_subdivide", ICON_MOD_SUBSURF},
    {"mesh.subdivision_modifier", ICON_MOD_SUBSURF},
    {"mesh.combine_objects", ICON_AUTOMERGE_ON},
    {"mesh.create_subdiv_sphere", ICON_MESH_UVSPHERE},
    {"mesh.create_subdiv_cube", ICON_MESH_CUBE},
    {"mesh.create_subdiv_cylinder", ICON_MESH_CYLINDER},
    {"mesh.create_subdiv_cone", ICON_MESH_CONE},
    {"mesh.create_subdiv_plane", ICON_MESH_PLANE},
    {"mesh.create_subdiv_torus", ICON_MESH_TORUS},
    {"pivot.median", ICON_PIVOT_MEDIAN},
    {"pivot.active", ICON_PIVOT_ACTIVE},
    {"pivot.cursor", ICON_PIVOT_CURSOR},
    {"pivot.individual", ICON_PIVOT_INDIVIDUAL},
    {"pivot.bounds", ICON_PIVOT_BOUNDBOX},
    {"snap.vertex", ICON_SNAP_VERTEX},
    {"snap.edge", ICON_SNAP_EDGE},
    {"snap.face", ICON_SNAP_FACE},
    {"snap.increment", ICON_SNAP_INCREMENT},
    {"snap.enabled", ICON_SNAP_ON},
};

/* Vocabulary is bounded by identifier token boundaries: e.g. 'plane' must not
 * classify 'planesomething'. Order resolves deliberately related operations. */
bool token(const std::string_view id, const std::string_view word)
{
  size_t position = 0;
  while ((position = id.find(word, position)) != std::string_view::npos) {
    const size_t end = position + word.size();
    if ((position == 0 || id[position - 1] == '.' || id[position - 1] == '_') &&
        (end == id.size() || id[end] == '.' || id[end] == '_'))
    {
      return true;
    }
    position++;
  }
  return false;
}

constexpr IconMatch operation_icons[] = {
    {"export", ICON_EXPORT},
    {"import", ICON_IMPORT},
    {"boolean", ICON_MOD_BOOLEAN},
    {"booleans", ICON_MOD_BOOLEAN},
    {"mirror", ICON_MOD_MIRROR},
    {"symmetrize", ICON_MOD_MIRROR},
    {"symmetry", ICON_MOD_MIRROR},
    {"reduce", ICON_MOD_DECIM},
    {"decimate", ICON_MOD_DECIM},
    {"remesh", ICON_MOD_REMESH},
    {"retopologize", ICON_MOD_REMESH},
    {"triangulate", ICON_MOD_TRIANGULATE},
    {"knife", ICON_MOD_TRIANGULATE},
    {"multi_cut", ICON_MOD_TRIANGULATE},
    {"bisect", ICON_MOD_TRIANGULATE},
    {"subdivide", ICON_MOD_SUBSURF},
    {"subdivision", ICON_MOD_SUBSURF},
    {"unsubdivide", ICON_MOD_SUBSURF},
    {"subdiv", ICON_MOD_SUBSURF},
    {"bevel", ICON_MOD_BEVEL},
    {"solidify", ICON_MOD_SOLIDIFY},
    {"extrude", ICON_MOD_SOLIDIFY},
    {"wireframe", ICON_SHADING_WIRE},
    {"smooth", ICON_MOD_SMOOTH},
    {"unsmooth", ICON_MOD_SUBSURF},
    {"soften", ICON_MOD_SMOOTH},
    {"harden", ICON_MOD_NORMALEDIT},
    {"normals", ICON_NORMALS_VERTEX},
    {"normal", ICON_NORMALS_VERTEX},
    {"array", ICON_MOD_ARRAY},
    {"weld", ICON_AUTOMERGE_ON},
    {"merge", ICON_AUTOMERGE_ON},
    {"combine", ICON_AUTOMERGE_ON},
    {"join", ICON_AUTOMERGE_ON},
    {"separate", ICON_AUTOMERGE_OFF},
    {"detach", ICON_AUTOMERGE_OFF},
    {"split", ICON_MOD_EDGESPLIT},
    {"extract", ICON_AUTOMERGE_OFF},
    {"duplicate", ICON_DUPLICATE},
    {"transfer", ICON_MOD_DATA_TRANSFER},
    {"cleanup", ICON_BRUSH_DATA},
    {"dissolve", ICON_X},
    {"delete", ICON_X},
    {"remove", ICON_REMOVE},
    {"clear", ICON_X},
    {"undo", ICON_LOOP_BACK},
    {"redo", ICON_LOOP_FORWARDS},
    {"history", ICON_RECOVER_LAST},
    {"repeat", ICON_RECOVER_LAST},
    {"mapping", ICON_UV_DATA},
    {"uv", ICON_UV_DATA},
    {"texture", ICON_TEXTURE},
    {"material", ICON_MATERIAL},
    {"materials", ICON_MATERIAL},
    {"color", ICON_COLOR},
    {"colors", ICON_COLOR},
    {"paint", ICON_BRUSH_DATA},
    {"sculpt", ICON_SCULPTMODE_HLT},
    {"cube", ICON_MESH_CUBE},
    {"sphere", ICON_MESH_UVSPHERE},
    {"icosphere", ICON_MESH_ICOSPHERE},
    {"torus", ICON_MESH_TORUS},
    {"cone", ICON_MESH_CONE},
    {"pyramid", ICON_MESH_CONE},
    {"cylinder", ICON_MESH_CYLINDER},
    {"prism", ICON_MESH_CYLINDER},
    {"plane", ICON_MESH_PLANE},
    {"grid", ICON_MESH_GRID},
    {"circle", ICON_MESH_CIRCLE},
    {"disc", ICON_MESH_CIRCLE},
    {"monkey", ICON_MESH_MONKEY},
    {"bezier", ICON_CURVE_BEZCURVE},
    {"nurbs", ICON_CURVE_NCURVE},
    {"collection", ICON_OUTLINER_COLLECTION},
    {"group", ICON_OUTLINER_COLLECTION},
    {"ungroup", ICON_OUTLINER_COLLECTION},
    {"lod", ICON_OUTLINER_COLLECTION},
    {"hierarchy", ICON_OUTLINER_COLLECTION},
    {"parent", ICON_ORIENTATION_PARENT},
    {"child", ICON_ORIENTATION_PARENT},
    {"camera", ICON_CAMERA_DATA},
    {"light", ICON_LIGHT_DATA},
    {"image", ICON_IMAGE_DATA},
    {"font", ICON_FONT_DATA},
    {"text", ICON_FONT_DATA},
    {"lattice", ICON_MOD_LATTICE},
    {"empty", ICON_EMPTY_DATA},
    {"locator", ICON_EMPTY_AXIS},
    {"cursor", ICON_CURSOR},
    {"world", ICON_ORIENTATION_GLOBAL},
    {"global", ICON_ORIENTATION_GLOBAL},
    {"gimbal", ICON_ORIENTATION_GIMBAL},
    {"local", ICON_ORIENTATION_LOCAL},
    {"rotate", ICON_GESTURE_ROTATE},
    {"rotation", ICON_GESTURE_ROTATE},
    {"spin", ICON_GESTURE_ROTATE},
    {"scale", ICON_FULLSCREEN_ENTER},
    {"resize", ICON_FULLSCREEN_ENTER},
    {"move", ICON_EMPTY_ARROWS},
    {"translate", ICON_EMPTY_ARROWS},
    {"location", ICON_EMPTY_ARROWS},
    {"falloff", ICON_PROP_ON},
    {"proportional", ICON_PROP_ON},
    {"pivot", ICON_PIVOT_MEDIAN},
    {"origin", ICON_OBJECT_ORIGIN},
    {"snap", ICON_SNAP_ON},
    {"measure", ICON_DRIVER_DISTANCE},
    {"distance", ICON_DRIVER_DISTANCE},
    {"angle", ICON_DRIVER_ROTATIONAL_DIFFERENCE},
    {"length", ICON_DRIVER_DISTANCE},
    {"vertex", ICON_VERTEXSEL},
    {"vertices", ICON_VERTEXSEL},
    {"vert", ICON_VERTEXSEL},
    {"edge", ICON_EDGESEL},
    {"edges", ICON_EDGESEL},
    {"loopcut", ICON_EDGESEL},
    {"loop", ICON_EDGESEL},
    {"face", ICON_FACESEL},
    {"faces", ICON_FACESEL},
    {"fill", ICON_FACESEL},
    {"quadrangulate", ICON_FACESEL},
    {"poly_build", ICON_MESH_DATA},
    {"quad_draw", ICON_MESH_DATA},
    {"inset", ICON_FACESEL},
    {"crease", ICON_MOD_SUBSURF},
    {"connect", ICON_EDGESEL},
    {"bridge", ICON_EDGESEL},
    {"bend", ICON_MOD_SIMPLEDEFORM},
    {"twist", ICON_MOD_SIMPLEDEFORM},
    {"taper", ICON_MOD_SIMPLEDEFORM},
    {"hide", ICON_HIDE_ON},
    {"show", ICON_HIDE_OFF},
    {"isolate", ICON_RESTRICT_VIEW_OFF},
    {"xray", ICON_XRAY},
    {"shading", ICON_SHADING_SOLID},
    {"display", ICON_HIDE_OFF},
    {"view", ICON_VIEW_ORTHO},
    {"views", ICON_ORIENTATION_GLOBAL},
    {"controls", ICON_PREFERENCES},
    {"settings", ICON_PREFERENCES},
    {"toolkit", ICON_TOOL_SETTINGS},
    {"toolbox", ICON_TOOL_SETTINGS},
    {"mesh", ICON_MESH_DATA},
    {"curve", ICON_CURVE_DATA},
    {"curves", ICON_CURVE_DATA},
    {"surface", ICON_SURFACE_DATA},
    {"surfaces", ICON_SURFACE_DATA},
    {"deform", ICON_MOD_SIMPLEDEFORM},
    {"select", ICON_RESTRICT_SELECT_OFF},
    {"selection", ICON_RESTRICT_SELECT_OFF},
    {"object", ICON_OBJECT_DATA},
    {"objects", ICON_OBJECT_DATA},
    {"transform", ICON_EMPTY_ARROWS},
    {"edit", ICON_EDITMODE_HLT},
    {"create", ICON_ADD},
    {"modeling", ICON_MESH_DATA},
    {"tools", ICON_TOOL_SETTINGS},
    {"tool", ICON_TOOL_SETTINGS},
};

/* Maya's fixed gap IDs use CamelCase/acronyms; normalize identifiers only,
 * never visible labels. CreateNURBSCube becomes create_nurbs_cube. */
std::string identifier_words(const std::string_view identity)
{
  std::string result;
  result.reserve(identity.size() + 8);
  const auto upper = [](const char c) { return c >= 'A' && c <= 'Z'; };
  const auto lower = [](const char c) { return c >= 'a' && c <= 'z'; };
  for (size_t index = 0; index < identity.size(); index++) {
    const char c = identity[index];
    if (upper(c)) {
      if (index > 0 && (lower(identity[index - 1]) ||
                        (upper(identity[index - 1]) && index + 1 < identity.size() &&
                         lower(identity[index + 1]))))
      {
        result += '_';
      }
      result += char(c - 'A' + 'a');
    }
    else {
      result += c;
    }
  }
  return result;
}

int identity_icon(std::string_view identity)
{
  if (identity.ends_with(".options")) {
    identity.remove_suffix(std::string_view(".options").size());
  }
  if (identity.starts_with("object.modeling_") && identity.ends_with("_options")) {
    identity.remove_suffix(std::string_view("_options").size());
  }
  for (const auto &entry : exact_icons) {
    if (identity == entry.key) {
      return entry.icon;
    }
  }
  /* Orientation describes the frame, not the move/rotate/scale tool namespace. */
  if (identity.starts_with("orientation.")) {
    if (identity.ends_with(".world")) {
      return ICON_ORIENTATION_GLOBAL;
    }
    if (identity.ends_with(".object")) {
      return ICON_ORIENTATION_LOCAL;
    }
    if (identity.ends_with(".normal")) {
      return ICON_ORIENTATION_NORMAL;
    }
    if (identity.ends_with(".view")) {
      return ICON_ORIENTATION_VIEW;
    }
    if (identity.ends_with(".gimbal")) {
      return ICON_ORIENTATION_GIMBAL;
    }
  }
  const std::string words = identifier_words(identity);
  for (const auto &entry : operation_icons) {
    if (token(words, entry.key)) {
      return entry.icon;
    }
  }
  return ICON_NONE;
}
}  // namespace

int hotbox_semantic_icon(const MenuNode &node)
{
  if (node.kind == MenuKind::Separator) {
    return ICON_NONE;
  }
  /* Controls have their own icon-only rendering and never receive another slot. */
  if (node.id.starts_with("@back:")) {
    return ICON_BACK;
  }
  if (node.id.starts_with("@scroll:")) {
    return node.id.ends_with(":previous") ? ICON_TRIA_UP : ICON_TRIA_DOWN;
  }
  if (node.kind == MenuKind::Setting && node.command.starts_with("center.")) {
    if (const int icon = identity_icon(node.value)) {
      return icon;
    }
    return ICON_MENU_PANEL;
  }
  if (!node.command.empty()) {
    /* No ID fallback here: aliases/Recent of the same command must stay identical. */
    const int icon = identity_icon(node.command);
    return icon != ICON_NONE ? icon : ICON_TOOL_SETTINGS;
  }
  if (const int icon = identity_icon(node.id)) {
    return icon;
  }
  return node.kind == MenuKind::Menu ? ICON_FILE_FOLDER : ICON_TOOL_SETTINGS;
}
}  // namespace blender::axismeld
