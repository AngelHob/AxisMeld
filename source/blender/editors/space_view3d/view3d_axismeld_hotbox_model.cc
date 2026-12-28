/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#include "AXM_hotbox_menu.hh"
#include "AXM_context_modeling.hh"
#include "AXM_history_hold.hh"
#include "BLI_serialize.hh"
#include "view3d_axismeld_hotbox_drag.hh"
#include <algorithm>
#include <utility>
#include <sstream>
#include <unordered_map>
#include <unordered_set>

namespace blender::axismeld {
namespace {
using namespace io::serialize;

#include "view3d_axismeld_workflow_rows.inc"

std::string_view hotbox_placeholder_indicator(const std::string &id)
{
  if (id.starts_with("flow.")) {
    const auto it = workflow_indicators.find(id);
    return it == workflow_indicators.end() ? std::string_view{} : it->second;
  }
  return unavailable_indicator(id);
}
bool fields(const DictionaryValue *dict,
            std::initializer_list<std::string_view> required,
            std::initializer_list<std::string_view> optional = {})
{
  if (!dict)
    return false;
  for (const auto key : required) {
    if (!dict->lookup(std::string(key)))
      return false;
  }
  for (const auto &item : dict->elements()) {
    if (std::find(required.begin(), required.end(), item.first) == required.end() &&
        std::find(optional.begin(), optional.end(), item.first) == optional.end())
      return false;
  }
  return true;
}

bool text(const DictionaryValue &dict,
          const char *key,
          std::string &out,
          const bool identifier = false,
          const bool limited = false)
{
  const auto value = dict.lookup_str(key);
  if (!value)
    return false;
  out = *value;
  size_t characters = 0;
  for (const unsigned char c : out) {
    if (c < 32 || (identifier && c >= 127))
      return false;
    characters += (c & 0xc0) != 0x80;
  }
  return (!limited || characters <= 128) &&
         (!identifier || (!out.empty() && out.size() <= 128 && !out.starts_with("@scroll:")));
}

bool setting_value(const std::string &command, const std::string &value)
{
  if (command == "style")
    return value == "rows" || value == "zones" || value == "center";
  if (command == "transparency")
    return value == "0" || value == "25" || value == "50" || value == "75" || value == "100";
  if (command == "center.LEFTMOUSE" || command == "center.MIDDLEMOUSE" ||
      command == "center.RIGHTMOUSE")
    return !value.empty();
  if (command == "center_rmb_popups" || command == "row.common" || command == "row.pane" ||
      command == "row.custom") {
    return value == "toggle";
  }
  if (command == "row.sets") {
    return value == "all" || value == "none" || value == "restore";
  }
  return (command == "row.modeling" || command == "row.rigging" || command == "row.animation" ||
          command == "row.fx" || command == "row.rendering") &&
         (value == "toggle" || value == "only");
}

bool appearance(const DictionaryValue &dict, MenuAppearance &out)
{
  if (!fields(&dict,
              {},
              {"theme_background",
               "background",
               "brightness",
               "text",
               "placeholder",
               "theme_hover_text",
               "hover_text"}))
  {
    return false;
  }
  for (const auto &[key, target] : {std::pair{"theme_background", &out.theme_background},
                                    std::pair{"theme_hover_text", &out.theme_hover_text}})
  {
    if (dict.lookup(key)) {
      const auto value = dict.lookup_bool(key);
      if (!value) {
        return false;
      }
      *target = *value;
    }
  }
  if (dict.lookup("brightness")) {
    const auto value = dict.lookup_int("brightness");
    if (!value || *value < -128 || *value > 128) {
      return false;
    }
    out.brightness = int(*value);
  }
  for (const auto &[key, target] : {std::pair{"background", &out.background},
                                    std::pair{"text", &out.text},
                                    std::pair{"placeholder", &out.placeholder},
                                    std::pair{"hover_text", &out.hover_text}})
  {
    if (!dict.lookup(key)) {
      continue;
    }
    const auto *channels = dict.lookup_array(key);
    if (!channels || channels->elements().size() != 3) {
      return false;
    }
    for (int i = 0; i < 3; i++) {
      const auto *value = channels->elements()[i]->as_int_value();
      if (!value || value->value() < 0 || value->value() > 255) {
        return false;
      }
      (*target)[i] = int(value->value());
    }
  }
  return true;
}

constexpr char along_pos_x[] = "view.along_pos_x";
constexpr char along_pos_y[] = "view.along_pos_y";
constexpr char along_pos_z[] = "view.along_pos_z";
constexpr char along_neg_x[] = "view.along_neg_x";
constexpr char along_neg_y[] = "view.along_neg_y";
constexpr char along_neg_z[] = "view.along_neg_z";
constexpr char look_at_selection[] = "view.look_at_selection";
constexpr char align_to_face[] = "view.align_camera_to_polygon";
constexpr char camera_attribute_editor[] = "view.camera_attribute_editor";
constexpr char import_image[] = "view.import_image";
constexpr char view_image[] = "file.view_image";
constexpr char view_sequence[] = "file.view_sequence";
constexpr char import_movie[] = "view.import_movie";
constexpr char image_plane_attributes[] = "view.image_plane_attributes";
constexpr char film_gate[] = "view.film_gate";
constexpr char no_gate[] = "view.no_gate";
constexpr char resolution_gate[] = "view.resolution_gate";
constexpr char gate_mask[] = "view.gate_mask";
constexpr char safe_areas[] = "view.safe_areas";
constexpr char field_chart[] = "view.field_chart";
constexpr char film_origin[] = "view.film_origin";
constexpr char film_pivot[] = "view.film_pivot";
constexpr char camera_thirds[] = "view.camera_thirds";
constexpr char camera_frame_center[] = "view.camera_frame_center";
constexpr char fit_fill[] = "view.film_fit_fill";
constexpr char fit_horizontal[] = "view.film_fit_horizontal";
constexpr char fit_vertical[] = "view.film_fit_vertical";
constexpr char fit_overscan[] = "view.film_fit_overscan";
constexpr char default_material[] = "view.use_default_material";
constexpr char hardware_texturing[] = "view.hardware_texturing";
constexpr char apply_shading[] = "view.apply_shading";
constexpr char x_ray_joints[] = "view.x_ray_joints";
constexpr char x_ray_active[] = "view.x_ray_active_components";
constexpr char cycle_rig[] = "view.cycle_rig_display";
constexpr char flat_mesh[] = "view.flat_shade_all";
constexpr char shaded_selection[] = "view.shaded_selected";
constexpr char flat_selection[] = "view.flat_shade_selected";
constexpr char smooth_wire[] = "view.smooth_wireframe";
constexpr char lock_camera[] = "view.lock_camera";
constexpr char depth_of_field[] = "view.depth_of_field";
/* Pin the exact parent of editor and panel commands without option cells.
 * A Windows action may share its Maya RTC with a Panels command. */
struct WindowEditorRow {
  const char *command;
  const char *row;
};
constexpr WindowEditorRow window_editors[] = {
    {"create.stereo_camera", "maya.common.create.cameras.stereo_camera"},
    {"create.multi_stereo_rig", "maya.common.create.cameras.multi_stereo_rig"},
    {"panel.create_stereo_camera", "maya.pane.panels.stereo.create_stereo_camera"},
    {"panel.create_stereo_layer", "maya.pane.panels.stereo.create_stereo_layer"},
    {"panel.stereo_eye_preview", "maya.pane.panels.stereo.axismeld_eye_preview"},
    {"panel.stroke_paint", "maya.pane.panels.panel.paint_effects"},
    {"window.stroke_paint", "maya.common.windows.modeling_editors.paint_effects"},
    {"panel.new_perspective", "maya.pane.panels.perspective.new"},
    {"panel.new_front", "maya.pane.panels.orthographic.new.front"},
    {"panel.new_back", "maya.pane.panels.orthographic.new.back"},
    {"panel.new_right", "maya.pane.panels.orthographic.new.right"},
    {"panel.new_left", "maya.pane.panels.orthographic.new.left"},
    {"panel.new_top", "maya.pane.panels.orthographic.new.top"},
    {"panel.new_bottom", "maya.pane.panels.orthographic.new.bottom"},
    {"window.minimize_application", "maya.common.windows.minimize_application"},
    {"window.home", "maya.common.windows.home"},
    {"window.drivers", "maya.common.windows.animation_editors.expression_editor"},
    {"window.render_layers", "maya.common.windows.rendering_editors.render_setup"},
    {"window.channel_control", "maya.common.windows.general_editors.channel_control"},
    {"window.light_centric", "maya.common.windows.relationship_editors.light_linking.light_centric"},
    {"window.object_centric", "maya.common.windows.relationship_editors.light_linking.object_centric"},
    {"window.render_flags", "maya.common.windows.rendering_editors.rendering_flags"},
    {"window.shading_group", "maya.common.windows.rendering_editors.shading_group_attributes"},
    {"window.stereo_editor", "maya.common.windows.rendering_editors.custom_stereo_rig_editor"},
    {"window.light_editor", "maya.common.windows.rendering_editors.light_editor"},
    {"window.display_layers", "maya.common.windows.general_editors.display_layer_editor"},
    {"window.file_paths", "maya.common.windows.general_editors.file_path_editor"},
    {"window.render_view", "maya.common.windows.rendering_editors.render_view"},
    {"window.output_window", "maya.common.windows.output_window"},
    {"editor.outliner", "maya.common.windows.outliner"},
    {"editor.graph", "maya.common.windows.animation_editors.graph_editor"},
    {"editor.dopesheet", "maya.common.windows.animation_editors.dope_sheet"},
    {"window.component_editor", "maya.common.windows.general_editors.component_editor"},
    {"window.connection_editor", "maya.common.windows.general_editors.connection_editor"},
    {"window.modifier_profiler", "maya.common.windows.general_editors.profiler"},
    {"window.evaluation_graph", "maya.common.windows.general_editors.evaluation_toolkit"},
    {"window.namespace_editor", "maya.common.windows.general_editors.namespace_editor"},
    {"window.asset_editor", "maya.common.windows.general_editors.asset_editor"},
    {"editor.viewport", "maya.common.windows.general_editors.viewport"},
    {"window.attribute_spreadsheet", "maya.common.windows.general_editors.attribute_spread_sheet"},
    {"editor.text", "maya.common.windows.general_editors.script_editor"},
    {"editor.console", "maya.common.windows.general_editors.command_shell"},
    {"editor.nla", "maya.common.windows.animation_editors.time_editor"},
    {"window.motion_trail", "maya.common.windows.animation_editors.motion_trail_editor"},
    {"window.quick_rig", "maya.common.windows.animation_editors.quick_rig"},
    {"window.ik_editor", "maya.common.windows.animation_editors.humanik"},
    {"window.ghosting_editor", "maya.common.windows.animation_editors.ghosting_editor"},
    {"window.pose_assets", "maya.common.windows.animation_editors.pose_editor"},
    {"editor.trax", "maya.common.windows.animation_editors.trax_editor"},
    {"editor.sequencer", "maya.common.windows.animation_editors.camera_sequencer"},
    {"window.field_weights", "maya.common.windows.relationship_editors.dynamic_relationships"},
    {"window.deformer_links", "maya.common.windows.relationship_editors.deformer_sets"},
    {"window.key_links", "maya.common.windows.relationship_editors.character_sets"},
    {"window.pass_links", "maya.common.windows.relationship_editors.render_pass_sets"},
    {"window.camera_markers", "maya.common.windows.relationship_editors.camera_sets"},
    {"window.collection_membership", "maya.common.windows.relationship_editors.display_layers"},
    {"window.partition_membership", "maya.common.windows.relationship_editors.partitions"},
    {"window.animation_layers", "maya.common.windows.relationship_editors.animation_layers"},
    {"editor.shape", "maya.common.windows.animation_editors.shape_editor"},
    {"editor.shader", "maya.common.windows.rendering_editors.hypershade"},
    {"editor.nodes", "maya.common.windows.node_editor"},
    {"editor.assets", "maya.common.windows.content_browser"},
};

const std::unordered_set<std::string> commands = {"tool.select",
                                                  "display.hud_cache",
                                                  "display.hud_material_loading",
                                                  "display.hud_hik_details",
                                                  "display.hud_xgen_info",
                                                  "display.hud_camera_names",
                                                  "display.hud_current_asset",
                                                  "display.hud_current_frame",
                                                  "display.hud_evaluation",
                                                  "display.hud_frame_rate",
                                                  "display.hud_object_details",
                                                  "display.hud_origin_axis",
                                                  "display.hud_poly_count",
                                                  "display.hud_view_axis",
                                                  "display.hud_viewcube",
                                                  "display.hud_in_view_messages",
                                                  "display.hud_in_view_editors",
                                                  "display.hud_animation_details",
                                                  "display.hud_focal_length",
                                                  "display.hud_scene_timecode",
                                                  "display.hud_select_details",
                                                  "display.hud_pick_order",
                                                  "display.hud_symmetry",
                                                  "display.hud_viewport_renderer",
                                                  "display.hud_particle_count",
                                                  "display.hud_caps_lock",
                                                  "display.isolation_list",
                                                  "display.preset_list",
                                                  "view.bookmark_list",
                                                  "view.renderer_menu",
                                                  "view.renderer_menu.options",
                                                  "view.shading_settings",
                                                  "view.lighting_settings",
                                                  "view.overlay_settings",
                                                  "view.mesh_edit_overlays",
                                                  "view.curve_edit_overlays",
                                                  "view.gizmo_settings",
                                                  "view.object_types",
                                                  "edit.cut_keys",
                                                  "edit.cut_keys.options",
                                                  "edit.copy_keys",
                                                  "edit.copy_keys.options",
                                                  "edit.paste_keys",
                                                  "edit.paste_keys.options",
                                                  "edit.delete_keys",
                                                  "edit.delete_keys.options",
                                                  "edit.scale_keys",
                                                  "edit.scale_keys.options",
                                                  "edit.snap_keys",
                                                  "edit.snap_keys.options",
                                                  "edit.bake_simulation",
                                                  "edit.bake_simulation.options",
                                                  "edit.unlink_layer_cameras",
                                                  "edit.unlink_layer_lights",
                                                  "edit.unlink_layer_image_planes",
                                                  "edit.unlink_layer_sounds",
                                                  "edit.unlink_layer_clips",
                                                  "edit.clear_selected_cloth",
                                                  "edit.clear_selected_collision",
                                                  "edit.clear_selected_sph",
                                                  "edit.clear_selected_emitters",
                                                  "edit.clear_selected_fluid_inputs",
                                                  "edit.clear_selected_ik",
                                                  "edit.clear_selected_controls",
                                                  "edit.clear_selected_sculpt",
                                                  "edit.detach_selected_materials",
                                                  "edit.unlink_layer_joints",
                                                  "edit.clear_pair_springs",
                                                  "edit.unlink_layer_strokes",
                                                  "edit.clear_object_expressions",
                                                  "edit.clear_object_expressions.options",
                                                  "edit.clear_scene_expressions",
                                                  "edit.clear_rigid_bodies",
                                                  "edit.clear_layer_rigid_bodies",
                                                  "edit.clear_layer_rigid_constraints",
                                                  "edit.unlink_object_action",
                                                  "edit.unlink_object_action.options",
                                                  "edit.unlink_layer_actions",
                                                  "edit.clear_collection_asset",
                                                  "edit.clear_all_collection_assets",
                                                  "edit.clear_layer_motion_paths",
                                                  "edit.clear_layer_constraints",
                                                  "edit.clear_layer_static_channels",
                                                  "edit.clear_object_constraints",
                                                  "edit.clear_motion_paths",
                                                  "edit.clear_static_channels",
                                                  "edit.clear_static_channels.options",
                                                  "sets.quick_create",
                                                  "sets.quick_select",
                                                  "sets.editor",
                                                  "create.stereo_camera",
                                                  "create.multi_stereo_rig",
                                                  "panel.create_stereo_camera",
                                                  "panel.create_stereo_layer",
                                                  "panel.stereo_eye_preview",
                                                  "panel.stroke_paint",
                                                  "window.stroke_paint",
                                                  "panel.new_perspective",
                                                  "panel.new_front",
                                                  "panel.new_back",
                                                  "panel.new_right",
                                                  "panel.new_left",
                                                  "panel.new_top",
                                                  "panel.new_bottom",
                                                  "panel.tear_off",
                                                  "panel.tear_off_copy",
                                                  "panel.single_pane",
                                                  "panel.two_panes_side_by_side",
                                                  "panel.two_panes_stacked",
                                                  "panel.three_panes_split_top",
                                                  "panel.three_panes_split_bottom",
                                                  "panel.three_panes_split_left",
                                                  "panel.three_panes_split_right",
                                                  "panel.next_arrangement",
                                                  "panel.previous_arrangement",
                                                  "panel.four_panes",
                                                  "panel.outliner",
                                                  "panel.graph_editor",
                                                  "panel.dope_sheet",
                                                  "panel.content_browser",
                                                  "panel.render_view",
                                                  "panel.hypershade",
                                                  "panel.node_editor",
                                                  "panel.create_node",
                                                  "panel.script_editor",
                                                  "panel.shape_editor",
                                                  "panel.camera_sequencer",
                                                  "panel.time_editor",
                                                  "panel.trax_editor",
                                                  "panel.uv_editor",
                                                  "panel.hypergraph_hierarchy",
                                                  "panel.hypergraph_connections",
                                                  "panel.relationship_editor",
                                                  "panel.modifier_profiler",
                                                  "panel.field_weights",
                                                  "panel.pose_assets",
                                                  "panel.reference_editor",
                                                  "panel.edit_layouts",
                                                  "view.look_through_selected",
                                                  "view.look_through_selected.options",
                                                  "window.home",
                                                  "window.drivers",
                                                  "window.render_layers",
                                                  "window.channel_control",
                                                  "window.light_centric",
                                                  "window.object_centric",
                                                  "window.render_flags",
                                                  "window.shading_group",
                                                  "window.stereo_editor",
                                                  "window.light_editor",
                                                  "window.display_layers",
                                                  "window.file_paths",
                                                  "window.render_view",
                                                  "window.output_window",
                                                  "window.playblast",
                                                  "window.playblast.options",
                                                  "editor.outliner",
                                                  "editor.graph",
                                                  "editor.dopesheet",
                                                  "window.component_editor",
                                                  "window.hypergraph_hierarchy",
                                                  "window.hypergraph_hierarchy.options",
                                                  "window.hypergraph_connections",
                                                  "window.hypergraph_connections.options",
                                                  "window.connection_editor",
                                                  "window.namespace_editor",
                                                  "window.modifier_profiler",
                                                  "window.evaluation_graph",
                                                  "window.asset_editor",
                                                  "editor.viewport",
                                                  "window.attribute_spreadsheet",
                                                  "editor.text",
                                                  "editor.console",
                                                  "editor.nla",
                                                  "window.motion_trail",
                                                  "window.quick_rig",
                                                  "window.ik_editor",
                                                  "window.ghosting_editor",
                                                  "window.pose_assets",
                                                  "editor.trax",
                                                  "editor.sequencer",
                                                  "window.field_weights",
                                                  "window.deformer_links",
                                                  "window.key_links",
                                                  "window.pass_links",
                                                  "window.camera_markers",
                                                  "window.collection_membership",
                                                  "window.partition_membership",
                                                  "window.animation_layers",
                                                  "editor.shape",
                                                  "editor.shader",
                                                  "editor.nodes",
                                                  "editor.assets",
                                                  "properties.render",
                                                  "properties.attribute",
                                                  "properties.channel",
                                                  "properties.tool_settings",
                                                  "preferences.preferences",
                                                  "preferences.hotkey_editor",
                                                  "preferences.color_settings",
                                                  "preferences.marking_menu_editor",
                                                  "preferences.panel_editor",
                                                  "panel.panel_editor",
                                                  "window.minimize_application",
                                                  "window.raise_main_window",
                                                  "window.raise_application_windows",
                                                  "preferences.shelf_editor",
                                                  "preferences.plug_in_manager",
                                                  "workspace.general",
                                                  "workspace.modeling_standard",
                                                  "workspace.modeling_expert",
                                                  "workspace.sculpting",
                                                  "workspace.sculpt",
                                                  "workspace.texture_paint",
                                                  "workspace.shading",
                                                  "workspace.compositing",
                                                  "workspace.geometry_nodes",
                                                  "workspace.scripting",
                                                  "workspace.animation_2d",
                                                  "workspace.full_canvas_2d",
                                                  "workspace.storyboarding",
                                                  "workspace.motion_tracking",
                                                  "workspace.masking",
                                                  "workspace.video_editing",
                                                  "workspace.pose_sculpting",
                                                  "workspace.uv_editing",
                                                  "workspace.rigging",
                                                  "workspace.animation",
                                                  "workspace.fx",
                                                  "workspace.rendering_standard",
                                                  "workspace.rendering_expert",
                                                  "workspace.xgen",
                                                  "workspace.xgen_interactive_groom",
                                                  "workspace.mash",
                                                  "workspace.bifrost_fluids",
                                                  "workspace.motion_graphics",
                                                  "workspace.reset_current_workspace_to_factory_default",
                                                  "workspace.save_current_workspace_as",
                                                  "workspace.delete_current_workspace",
                                                  "workspace.import_workspace_files",
                                                  "workspace.export_workspace_file",
                                                  "workspace.disable_docking_undocking",
                                                  "display.isolate_auto_new",
                                                  "display.isolate_auto_selected",
                                                  "display.isolation_bookmark",
                                                  "display.isolation_bookmark.options",
                                                  "display.preset_save",
                                                  "display.preset_reset",
                                                  "display.preset_delete",
                                                  "file.open",
                                                  view_image,
                                                  view_sequence,
                                                  "file.save_as",
                                                  "file.import_svg",
                                                  "mesh.create_disc",
                                                  "mesh.create_sphere",
                                                  "mesh.create_torus",
                                                  "mesh.create_cube",
                                                  "mesh.create_cone",
                                                  "mesh.create_cylinder",
                                                  "mesh.create_plane",
                                                  "symmetry.options",
                                                  "custom_axis.move.custom",
                                                  "custom_axis.move.component",
                                                  "custom_axis.move.point",
                                                  "custom_axis.move.edge",
                                                  "custom_axis.move.face",
                                                  "custom_axis.move.object",
                                                  "custom_axis.move.reset",
                                                  "custom_axis.move.live",
                                                  "custom_axis.rotate.custom",
                                                  "custom_axis.rotate.component",
                                                  "custom_axis.rotate.point",
                                                  "custom_axis.rotate.edge",
                                                  "custom_axis.rotate.face",
                                                  "custom_axis.rotate.object",
                                                  "custom_axis.rotate.reset",
                                                  "custom_axis.scale.custom",
                                                  "custom_axis.scale.component",
                                                  "custom_axis.scale.point",
                                                  "custom_axis.scale.edge",
                                                  "custom_axis.scale.face",
                                                  "custom_axis.scale.object",
                                                  "custom_axis.scale.reset",
                                                  "custom_axis.scale.live",
                                                  "selection.marquee",
                                                  "selection.lasso",
                                                  "selection.paint",
                                                  "selection.clear",
                                                  "orientation.move.world",
                                                  "orientation.move.object",
                                                  "orientation.move.normal",
                                                  "orientation.move.parent",
                                                  "orientation.move.gimbal",
                                                  "orientation.move.view",
                                                  "orientation.rotate.world",
                                                  "orientation.rotate.object",
                                                  "orientation.rotate.normal",
                                                  "orientation.rotate.view",
                                                  "orientation.rotate.gimbal",
                                                  "orientation.scale.world",
                                                  "orientation.scale.object",
                                                  "orientation.scale.normal",
                                                  "orientation.scale.parent",
                                                  "orientation.scale.gimbal",
                                                  "orientation.scale.view",
                                                  "transform.move.options",
                                                  "transform.rotate.options",
                                                  "transform.scale.options",
                                                  "transform.move",
                                                  "transform.rotate",
                                                  "transform.scale",
                                                  "mode.object",
                                                  "selection.toggle_component",
                                                  "selection.vertex_mode",
                                                  "selection.edge_mode",
                                                  "selection.face_mode",
                                                  "selection.select_all",
                                                  "selection.grow",
                                                  "selection.shrink",
                                                  "view.focus_selected",
                                                  "view.frame_all",
                                                  "view.orbit",
                                                  "view.pan",
                                                  "view.dolly",
                                                  "view.wireframe",
                                                  "view.shaded",
                                                  "view.scene_lights",
                                                  "view.no_scene_lights",
                                                  "view.selected_lights",
                                                  "view.mesh_bounds",
                                                  "view.hardware_fog",
                                                  "view.hardware_fog.options",
                                                  "view.two_sided_lighting",
                                                  "display.isolation_previous",
                                                  "view.preview_material",
                                                  "view.scene_world",
                                                  "view.default_lighting",
                                                  "view.flat_lighting",
                                                  "view.shadows",
                                                  "hotbox.open",
                                                  "view.toggle_quad",
                                                  "view.perspective",
                                                  "view.select_camera",
                                                  camera_attribute_editor,
                                                  import_image,
                                                  import_movie,
                                                  image_plane_attributes,
                                                  "view.create_camera_from_view",
                                                  "view.cycle_through_cameras",
                                                  "view.undo_view_change",
                                                  "view.redo_view_change",
                                                  "view.default_view",
                                                  "view.sequence_time",
                                                  "view.previous_camera_cut",
                                                  "view.next_camera_cut",
                                                  "view.find_camera_cut",
                                                  "view.viewport_hud",
                                                  "view.clip_range",
                                                  "view.undoable_movement",
                                                  "view.ignore_2d_pan_zoom",
                                                  "view.find_perspective_camera",
                                                  "view.find_orthographic_camera",
                                                  "view.camera_pan_zoom",
                                                  "view.camera_pan_zoom_values",
                                                  "view.frame_children",
                                                  "view.center_selected",
                                                  along_pos_x,
                                                  along_pos_y,
                                                  along_pos_z,
                                                  along_neg_x,
                                                  along_neg_y,
                                                  along_neg_z,
                                                  look_at_selection,
                                                  align_to_face,
                                                  "view.persportho",
                                                  "view.fly",
                                                  "view.walk",
                                                  "view.walk.options",
                                                  film_gate,
                                                  no_gate,
                                                  resolution_gate,
                                                  gate_mask,
                                                  safe_areas,
                                                  field_chart,
                                                  film_origin,
                                                  film_pivot,
                                                  camera_thirds,
                                                  camera_frame_center,
                                                  fit_fill,
                                                  fit_horizontal,
                                                  fit_vertical,
                                                  fit_overscan,
                                                  default_material,
                                                  hardware_texturing,
                                                  apply_shading,
                                                  x_ray_joints,
                                                  x_ray_active,
                                                  cycle_rig,
                                                  flat_mesh,
                                                  shaded_selection,
                                                  flat_selection,
                                                  smooth_wire,
                                                  lock_camera,
                                                  depth_of_field,
                                                  "view.side",
                                                  "view.front",
                                                  "view.top",
                                                  "view.left",
                                                  "view.back",
                                                  "view.bottom",
#include "view3d_axismeld_tool_commands.inc"
#include "view3d_axismeld_modeling_commands.inc"
};

/* Bind the captured menu and the extra Blender-only rows to their exact type switches. */
static constexpr std::pair<std::string_view, std::string_view> playblast_rows[] = {
    {"playblast.override", "maya.pane.show.playblast_display.override_viewport"},
    {"playblast.all", "maya.pane.show.playblast_display.all"},
    {"playblast.none", "maya.pane.show.playblast_display.none"},
    {"playblast.geometry", "maya.pane.show.playblast_display.curves_surfaces"},
    {"playblast.mesh", "maya.pane.show.playblast_display.polygons"},
    {"playblast.curve", "maya.pane.show.playblast_display.nurbs_curves"},
    {"playblast.surf", "maya.pane.show.playblast_display.nurbs_surfaces"},
    {"playblast.meta", "panel.playblast.meta"},
    {"playblast.font", "panel.playblast.font"},
    {"playblast.effects", "maya.pane.show.playblast_display.fx"},
    {"playblast.curves", "maya.pane.show.playblast_display.hair_systems"},
    {"playblast.volume", "panel.playblast.volume"},
    {"playblast.pointcloud", "panel.playblast.pointcloud"},
    {"playblast.rigging", "maya.pane.show.playblast_display.rigging_animation"},
    {"playblast.armature", "maya.pane.show.playblast_display.joints"},
    {"playblast.lattice", "maya.pane.show.playblast_display.deformers"},
    {"playblast.empty", "maya.pane.show.playblast_display.locators"},
    {"playblast.image_planes", "maya.pane.show.playblast_display.image_planes"},
    {"playblast.lighting", "maya.pane.show.playblast_display.lighting_shading_rendering"},
    {"playblast.camera", "maya.pane.show.playblast_display.cameras"},
    {"playblast.light", "maya.pane.show.playblast_display.lights"},
    {"playblast.light_probe", "panel.playblast.light_probe"},
    {"playblast.utilities", "maya.pane.show.playblast_display.viewport_utilities"},
    {"playblast.grease_pencil", "maya.pane.show.playblast_display.strokes"},
    {"playblast.speaker", "panel.playblast.speaker"},
    {"playblast.plugins", "maya.pane.show.playblast_display.plugins"},
    {"playblast.plugin_shapes", "maya.pane.show.playblast_display.plugin_shapes"},
    {"playblast.grid", "maya.pane.show.playblast_display.grid"},
    {"playblast.pivots", "maya.pane.show.playblast_display.pivots"},
    {"playblast.motion_trails", "maya.pane.show.playblast_display.motion_trails"},
    {"playblast.selection_highlighting", "maya.pane.show.playblast_display.selection_highlighting"},
    {"playblast.blue_pencil", "maya.pane.show.playblast_display.blue_pencil"},
    {"playblast.nurbs_cvs", "maya.pane.show.playblast_display.nurbs_cvs"},
    {"playblast.nurbs_hulls", "maya.pane.show.playblast_display.nurbs_hulls"},
    {"playblast.dimensions", "maya.pane.show.playblast_display.dimensions"},
    {"playblast.clip_ghosts", "maya.pane.show.playblast_display.clip_ghosts"},
    {"playblast.hud", "maya.pane.show.playblast_display.hud"},
    {"playblast.construction_planes", "maya.pane.show.playblast_display.construction_planes"},
    {"playblast.subdiv_surfaces", "maya.pane.show.playblast_display.subdiv_surfaces"},
    {"playblast.dynamics", "maya.pane.show.playblast_display.dynamics"},
    {"playblast.dynamic_constraints", "maya.pane.show.playblast_display.dynamic_constraints"},
    {"playblast.fluids", "maya.pane.show.playblast_display.fluids"},
    {"playblast.ncloths", "maya.pane.show.playblast_display.ncloths"},
    {"playblast.nrigids", "maya.pane.show.playblast_display.nrigids"},
    {"playblast.nparticles", "maya.pane.show.playblast_display.nparticles"},
    {"playblast.particle_instancers", "maya.pane.show.playblast_display.particle_instancers"},
    {"playblast.follicles", "maya.pane.show.playblast_display.follicles"},
    {"playblast.handles", "maya.pane.show.playblast_display.handles"},
    {"playblast.ik_handles", "maya.pane.show.playblast_display.ik_handles"},
    {"playblast.controllers", "maya.pane.show.playblast_display.controllers"},
    {"playblast.texture_placements", "maya.pane.show.playblast_display.texture_placements"},
    {"playblast.hold_outs", "maya.pane.show.playblast_display.hold_outs"},
};

static bool playblast_binding(const std::string_view command, const std::string_view id)
{
  for (const auto &row : playblast_rows) {
    if (command == row.first && id == row.second) {
      return true;
    }
  }
  return false;
}

struct MaskSlot {
  std::string_view id, parent, direction, kind, command;
  int children;
};

constexpr MaskSlot mask_slots[] = {
#include "view3d_axismeld_mask_rows.inc"
};

bool mask_id(const std::string_view id)
{
  return id.starts_with("tools.component_mask") || id.starts_with("tools.polygon_mask");
}

bool mask_slot_matches(const MenuNode &node,
                       const std::string_view parent,
                       const std::string_view kind,
                       const int64_t child_count)
{
  for (const MaskSlot &slot : mask_slots) {
    if (node.id == slot.id) {
      return parent == slot.parent && node.direction == slot.direction && kind == slot.kind &&
             node.command == slot.command && child_count == slot.children &&
             node.indicator.empty() && node.value.empty() &&
             (kind != "menu" || node.presentation == "radial") &&
             (kind != "disabled" || !node.enabled);
    }
  }
  return false;
}

/* Only direct 3D hotbox UV rows, never global or marking-menu commands. */
bool uv_menu_binding(const MenuNode &node,
                     const std::string_view parent_id,
                     const std::string_view parent_command,
                     const int depth,
                     const int64_t child_count)
{
  struct Entry {
    std::string_view suffix;
    bool options;
  };
  static constexpr Entry entries[] = {
      {"uv_editor", false},
      {"uv_set_editor", false},
      {"assign_checker_shader", false},
      {"automatic", true},
      {"best_plane", false},
      {"camera_based", true},
      {"contour_stretch", true},
      {"normal_based", true},
      {"cylindrical", true},
      {"planar", true},
      {"spherical", true},
      {"auto_seams", true},
      {"cut_uv_edges", false},
      {"sew_uv_edges", false},
      {"split_uvs", false},
      {"delete_uvs", false},
      {"merge_uvs", true},
      {"3d_cut_and_sew_uv_tool", true},
      {"3d_grab_uv_tool", true},
  };
  constexpr std::string_view row_prefix = "maya.modeling.uv.";
  constexpr std::string_view key_prefix = "hotbox_uv.";
  constexpr std::string_view option = ".options";
  const std::string_view row = node.id, key = node.command;
  if (!row.starts_with(row_prefix) || !key.starts_with(key_prefix) ||
      row.substr(row_prefix.size()) != key.substr(key_prefix.size()))
  {
    return false;
  }
  std::string_view suffix = key.substr(key_prefix.size());
  const bool is_option = suffix.ends_with(option);
  if (is_option) {
    suffix.remove_suffix(option.size());
  }
  for (const Entry &entry : entries) {
    if (suffix != entry.suffix) {
      continue;
    }
    if (is_option) {
      return entry.options && depth == 4 && child_count == 0 &&
             parent_id == row.substr(0, row.size() - option.size()) &&
             parent_command == key.substr(0, key.size() - option.size());
    }
    return depth == 3 && parent_id == "modeling.uv" && parent_command.empty() &&
           child_count == int(entry.options);
  }
  return false;
}

/* The Generate catalog may leave any unimplemented item disabled. Only these exact
 * original paths can carry commands, including the single Paint Effects option. */
bool generate_menu_binding(const MenuNode &node,
                           const std::string_view kind,
                           const std::string_view parent_id,
                           const std::string_view parent_command,
                           const int depth,
                           const int64_t child_count)
{
  constexpr std::string_view root = "modeling.generate";
  constexpr std::string_view prefix = "maya.modeling.generate.";
  const std::string_view id = node.id;
  if (id == root) {
    return depth == 2 && parent_id == "modeling" && kind == "menu" && node.presentation == "list";
  }
  if (!id.starts_with(prefix)) {
    return false;
  }
  const std::string_view suffix = id.substr(prefix.size());
  const bool direct = suffix.find('.') == std::string_view::npos;
  if (suffix.empty() || (direct && depth != 3) ||
      parent_id != (direct ? root : id.substr(0, id.rfind('.'))))
  {
    return false;
  }
  if (kind != "command") {
    return node.command.empty() && (kind == "disabled" || kind == "separator" ||
                                    (kind == "menu" && node.presentation == "list"));
  }
  if (node.command != id.substr(std::string_view("maya.modeling.").size())) {
    return false;
  }
  const bool radio = suffix == "paint_on_paintable_objects" || suffix == "paint_on_view_plane";
  if (node.indicator != (radio ? "radio" : "")) {
    return false;
  }
  if (suffix == "auto_paint.paint_grid") {
    return depth == 4 && parent_command.empty() && child_count == 1;
  }
  if (suffix == "auto_paint.paint_grid.options") {
    return depth == 5 && child_count == 0 &&
           parent_command == "generate.auto_paint.paint_grid";
  }
  if (suffix == "auto_paint.paint_random") {
    return depth == 4 && parent_command.empty() && child_count == 1;
  }
  if (suffix == "auto_paint.paint_random.options") {
    return depth == 5 && child_count == 0 &&
           parent_command == "generate.auto_paint.paint_random";
  }
  if (suffix == "curve_utilities.attach_brush_to_curves") {
    return depth == 4 && parent_command.empty() && child_count == 0;
  }
  if (suffix == "curve_utilities.make_pressure_curve") {
    return depth == 4 && parent_command.empty() && child_count == 1;
  }
  if (suffix == "curve_utilities.make_pressure_curve.options") {
    return depth == 5 && child_count == 0 &&
           parent_command == "generate.curve_utilities.make_pressure_curve";
  }
  if (suffix == "share_one_brush") {
    return depth == 3 && parent_command.empty() && child_count == 0;
  }
  if (suffix == "remove_brush_sharing") {
    return depth == 3 && parent_command.empty() && child_count == 0;
  }
  if (suffix == "select_brush_stroke_names_containing") {
    return depth == 3 && parent_command.empty() && child_count == 0;
  }
  if (suffix == "paint_effects_globals") {
    return depth == 3 && parent_command.empty() && child_count == 0;
  }
  if (suffix == "apply_settings_to_last_stroke") {
    return depth == 3 && parent_command.empty() && child_count == 0;
  }
  if (suffix == "create_modifier") {
    return depth == 3 && parent_command.empty() && child_count == 0;
  }
  if (suffix == "curve_utilities.set_stroke_control_curves") {
    return depth == 4 && parent_command.empty() && child_count == 0;
  }
  if (suffix == "brush_animation.make_brush_spring") {
    return depth == 4 && parent_command.empty() && child_count == 1;
  }
  if (suffix == "brush_animation.make_brush_spring.options") {
    return depth == 5 && child_count == 0 &&
           parent_command == "generate.brush_animation.make_brush_spring";
  }
  if (suffix == "brush_animation.loop_brush_animation") {
    return depth == 4 && parent_command.empty() && child_count == 1;
  }
  if (suffix == "brush_animation.loop_brush_animation.options") {
    return depth == 5 && child_count == 0 &&
           parent_command == "generate.brush_animation.loop_brush_animation";
  }
  if (suffix == "brush_animation.bake_spring_animation") {
    return depth == 4 && parent_command.empty() && child_count == 1;
  }
  if (suffix == "brush_animation.bake_spring_animation.options") {
    return depth == 5 && child_count == 0 &&
           parent_command == "generate.brush_animation.bake_spring_animation";
  }
  if (suffix == "preset_blending") {
    return depth == 3 && parent_command.empty() && child_count == 1;
  }
  if (suffix == "preset_blending.options") {
    return depth == 4 && child_count == 0 &&
           parent_command == "generate.preset_blending";
  }
  if (suffix == "mesh_quality_attributes") {
    return depth == 3 && parent_command.empty() && child_count == 0;
  }
  if (suffix == "make_collide") {
    return depth == 3 && parent_command.empty() && child_count == 0;
  }
  if (suffix == "set_modifier_fill_object") {
    return depth == 3 && parent_command.empty() && child_count == 0;
  }
  if (suffix == "paint_effects_tool") {
    return child_count == 1;
  }
  if (child_count != 0) {
    return false;
  }
  if (suffix == "paint_effects_tool.options") {
    return depth == 4 && parent_command == "generate.paint_effects_tool";
  }
  if (suffix == "curve_utilities.simplify_stroke_path_curves" ||
      suffix == "curve_utilities.transfer_all_strokes_to_new_object")
  {
    return depth == 4 && parent_command.empty();
  }
  return radio || suffix == "get_brush" || suffix == "template_brush_settings" ||
         suffix == "get_settings_from_selected_stroke" || suffix == "apply_settings_to_selected_strokes" ||
         suffix == "save_brush_preset" || suffix == "reset_template_brush" ||
         suffix == "make_paintable" || suffix == "flip_tube_direction";
}

/* Only carry list ancestry. A matched child can have an unmatched parent.
 * The actual palette ID is resolved again by Python, never supplied in JSON. */
bool tear_off_branch(std::string_view id,
                     const std::string_view parent,
                     const int depth,
                     const bool parent_branch)
{
  if (depth == 2) {
    if (parent == "common") {
      return id == "common.file" || id == "common.edit" || id == "common.create" ||
             id == "common.select" || id == "common.modify" || id == "common.display" ||
             id == "common.windows";
    }
    return parent == "modeling" &&
           (id == "modeling.mesh" || id == "modeling.edit_mesh" || id == "modeling.mesh_tools" ||
            id == "modeling.mesh_display" || id == "modeling.curves" || id == "modeling.surfaces" ||
            id == "modeling.deform" || id == "modeling.uv" || id == "modeling.generate");
  }
  if (!parent_branch || id == "maya.common.select.quick_select_sets" ||
      id == "maya.common.windows.workspaces" || id.ends_with(".options"))
  {
    return false;
  }
  if (depth == 3) {
    if (id == "axismeld.common.display.subdivision_preview") {
      return parent == "common.display";
    }
    if (!id.starts_with("maya.")) {
      return false;
    }
    id.remove_prefix(5);
  }
  return id.size() > parent.size() + 1 && id.rfind('.') == parent.size() && id.starts_with(parent);
}

struct Parser {
  std::unordered_set<std::string> ids, menu_ids;
  size_t base_nodes = 0;
  std::string workflow_prefix;
  std::vector<std::pair<std::string, std::string>> center_settings;
  bool node(const Value &value, MenuNode &out, const int depth,
            const std::string_view parent_presentation = {},
            const std::string_view parent_command = {},
            const std::string_view parent_id = {},
            const bool parent_branch = false)
  {
    const auto *dict = value.as_dictionary_value();
    if (depth > 8 || ids.size() - base_nodes >= 4096 ||
        !fields(
            dict, {"id", "kind", "label", "command", "enabled", "reason", "children"},
            {"value", "direction", "presentation", "indicator", "checked", "tear_off"}))
      return false;
    std::string kind;
    if (!text(*dict, "id", out.id, true) || out.id.starts_with("@tear:") ||
        !ids.insert(out.id).second ||
        !text(*dict, "kind", kind) || !text(*dict, "label", out.label, false, true) ||
        !text(*dict, "command", out.command) || !text(*dict, "reason", out.reason))
      return false;
    if (depth > 1 && (workflow_prefix.empty() ? out.id.starts_with("flow.") :
                                                !out.id.starts_with(workflow_prefix))) {
      return false;
    }
    if (workflow_prefix == "custom." && depth > 1 &&
        (kind != "command" || out.id != "custom.quick_favorites")) {
      return false;
    }
    const bool personal_button = out.id.starts_with("center.controls.personal.");
    if (personal_button && kind != "setting") {
      return false;
    }
    const bool restore_rows = out.id == "center.controls.restore_sets";
    if (restore_rows && (parent_id != "center.controls" || kind != "setting")) {
      return false;
    }
    if (!workflow_prefix.empty() && kind == "setting") {
      return false;
    }
    const auto enabled = dict->lookup_bool("enabled");
    const auto *children = dict->lookup_array("children");
    if (!enabled || !children)
      return false;
    out.enabled = *enabled;
    if (dict->lookup("indicator") || dict->lookup("checked")) {
      const auto checked = dict->lookup_bool("checked");
      const bool readonly_workflow = kind == "disabled" && !out.enabled && out.command.empty() &&
                                     !hotbox_placeholder_indicator(out.id).empty();
      if ((kind != "command" && !readonly_workflow) ||
          !text(*dict, "indicator", out.indicator) || !checked ||
          (out.indicator != "radio" && out.indicator != "checkbox") ||
          (readonly_workflow && (out.indicator != hotbox_placeholder_indicator(out.id) ||
                                (*checked && out.id != "context.create_menu.exit_on_completion"))))
        return false;
      out.checked = *checked;
    }
    if (dict->lookup("value") && !text(*dict, "value", out.value))
      return false;
    const bool personal_parent = personal_marking_branch(parent_id);
    if (dict->lookup("direction") || (parent_presentation == "radial" && !personal_parent)) {
      const std::unordered_set<std::string> valid = {"N", "NE", "E", "SE", "S", "SW", "W", "NW"};
      if (!text(*dict, "direction", out.direction) || !valid.contains(out.direction) ||
          parent_presentation != "radial" || kind == "separator")
        return false;
    }
    if (dict->lookup("presentation") &&
        (!text(*dict, "presentation", out.presentation) || kind != "menu" ||
         (out.presentation != "radial" && out.presentation != "list")))
      return false;
    /* Only personal rings can have undirected rows. Check each slot before
     * dispatch-specific validation, and check sibling ordering in the owner below. */
    if (personal_parent) {
      if (parent_presentation != "radial" || dict->lookup("value") ||
          !personal_marking_leaf(out.id, parent_id, out.direction))
      {
        return false;
      }
      if (kind == "menu") {
        if (out.direction.empty() || !personal_marking_branch(out.id) ||
            out.presentation != "radial" || !out.enabled || children->elements().is_empty() ||
            !out.command.empty())
        {
          return false;
        }
      }
      else if (!children->elements().is_empty()) {
        return false;
      }
      else if (kind == "separator") {
        if (!out.direction.empty() || out.enabled || !out.label.empty() || !out.reason.empty() ||
            !out.command.empty())
        {
          return false;
        }
      }
      else if (kind != "command") {
        return false;
      }
      /* Both directional and list commands still pass the zone_parent allow-list. */
    }
    else if (out.id.starts_with("zone.custom") &&
             (!personal_marking_root(out.id) || kind != "menu" || depth != 2 ||
              parent_id != "internal" || parent_presentation != "list"))
    {
      return false;
    }
    const auto is_bezier_root = [](const std::string_view id) {
      return id == bezier_anchor_root || id == bezier_handle_root || id == bezier_menu;
    };
    if (out.id == control_rmb_root || out.id == control_rmb_menu || is_bezier_root(out.id)) {
      const bool list = out.id == control_rmb_menu || out.id == bezier_menu;
      const auto count = children->elements().size();
      if (depth != 2 || parent_id != "internal" || parent_presentation != "list" ||
          kind != "menu" || out.presentation != (list ? "list" : "radial") || count == 0 ||
          (out.id == bezier_anchor_root && count != 3) ||
          (out.id == bezier_handle_root && count != 4) || (out.id == bezier_menu && count != 6))
      {
        return false;
      }
    }
    else if (parent_id == control_rmb_root || parent_id == control_rmb_menu ||
             is_bezier_root(parent_id))
    {
      const ControlRmbRow *row = is_bezier_root(parent_id) ? bezier_row(out.id) :
                                                              control_rmb_row(out.id);
      if (depth != 3 || !row || row->direction != out.direction ||
          row->id.substr(0, row->id.rfind('.')) != parent_id ||
          !children->elements().is_empty() || !out.indicator.empty() || !out.value.empty())
      {
        return false;
      }
      /* Terminal rows have their own allow-list. Never fall through to ordinary commands. */
      if (!row->command.empty()) {
        out.kind = MenuKind::Command;
        return kind == "command" && out.command == row->command;
      }
      if (out.enabled || !out.command.empty()) {
        return false;
      }
      if (out.id == "context.control_menu.sep" || out.id == "context.bezier_menu.sep") {
        out.kind = MenuKind::Separator;
        return kind == "separator";
      }
      out.kind = MenuKind::Disabled;
      return kind == "disabled" && !out.reason.empty();
    }
    else if (out.id.starts_with("context.bezier_") || out.command.starts_with("bezier.")) {
      return false;
    }
    else if (out.id.starts_with("context.control_points.") ||
             out.id.starts_with("context.control_menu.") || out.command.starts_with("control."))
    {
      return false;
    }
    /* Only the four tool companions own the Angle radio and its dialog cell. */
    constexpr std::string_view angle_key = "selection.constraint_angle";
    constexpr std::string_view options_key = "selection.constraint_angle.options";
    constexpr std::string_view angle_menu = ".selection_constraints";
    constexpr std::string_view angle_row = ".selection_constraints.angle";
    constexpr std::string_view angle_cell = ".selection_constraints.angle.options";
    const std::string_view owner = out.id.starts_with("tools.") ? companion_owner(out.id) :
                                                                     std::string_view{};
    const bool angle_tool = owner == "tools.select_menu" || owner == "tools.move_menu" ||
                            owner == "tools.rotate_menu" || owner == "tools.scale_menu";
    const std::string_view tail = std::string_view(out.id).substr(owner.size());
    const bool angle_options = out.command == options_key;
    if (angle_tool && tail == angle_menu &&
        (depth != 2 || parent_id != owner || parent_presentation != "list" ||
         kind != "menu" || out.presentation != "list"))
    {
      return false;
    }
    if (out.command == angle_key || (angle_tool && tail == angle_row)) {
      if (!angle_tool || tail != angle_row || depth != 3 || parent_presentation != "list" ||
          parent_id != std::string_view(out.id).substr(0, owner.size() + angle_menu.size()) ||
          kind != "command" || out.command != angle_key || out.indicator != "radio" ||
          children->elements().size() != 1)
      {
        return false;
      }
    }
    if (angle_options || parent_command == angle_key || (angle_tool && tail == angle_cell)) {
      if (!angle_tool || tail != angle_cell || depth != 4 || parent_command != angle_key ||
          parent_id != std::string_view(out.id).substr(0, owner.size() + angle_row.size()) ||
          kind != "command" || !angle_options || !out.indicator.empty() ||
          !children->elements().is_empty())
      {
        return false;
      }
    }
    const bool generate_action = out.command.starts_with("generate.");
    if (generate_action || out.id == "modeling.generate" || parent_id == "modeling.generate" ||
        out.id.starts_with("maya.modeling.generate.") ||
        parent_id.starts_with("maya.modeling.generate."))
    {
      if (!generate_menu_binding(
              out, kind, parent_id, parent_command, depth, children->elements().size()))
      {
        return false;
      }
    }
    constexpr std::string_view object_mapping_menu = "context.modeling_object_menu.mapping";
    if (out.id == object_mapping_menu &&
        (depth != 2 || parent_id != object_modeling_menu || parent_presentation != "list" ||
         kind != "menu" || out.presentation != "list"))
    {
      return false;
    }
    if (out.id == face_mapping_menu &&
        (depth != 2 || parent_id != "context.modeling_face_menu" ||
         parent_presentation != "list" || kind != "menu" || out.presentation != "list"))
    {
      return false;
    }
    const bool face_mapping = out.command.starts_with("mapping.face.");
    const bool edge_border = out.command == "mapping.edge.texture_border";
    if (edge_border || out.command == "mapping.object.texture_border" ||
        out.command == "mapping.all.texture_border")
    {
      if (kind != "command" || depth != 3 || !children->elements().is_empty() ||
          parent_id != out.id.substr(0, out.id.rfind('.')) ||
          !(modeling_menu_allows_command("context.modeling_edge", out.id, out.command) ||
            object_menu_allows_command(out.id, out.command) ||
            creation_allows_command(out.id, out.command)))
      {
        return false;
      }
    }
    else if (face_mapping || out.command.starts_with("mapping.object.") ||
             (kind == "command" && (out.id.starts_with("context.modeling_face_menu.mapping.") ||
                                    out.id.starts_with("context.modeling_object_menu.mapping."))))
    {
      const auto allows = face_mapping ? face_mapping_allows_command : object_menu_allows_command;
      if (kind != "command" || !allows(out.id, out.command)) {
        return false;
      }
      if (out.id.ends_with(".options")) {
        if (depth != 4 || !children->elements().is_empty() ||
            !allows(parent_id, parent_command) ||
            parent_id != out.id.substr(0, out.id.rfind('.')))
        {
          return false;
        }
      }
      else if (depth != 3 || parent_id != (face_mapping ? face_mapping_menu : object_mapping_menu) ||
               parent_presentation != "list" ||
               children->elements().size() != (out.command.find(".planar_") != std::string::npos ? 0 : 1))
      {
        return false;
      }
    }
    if (out.id == "modeling.uv" &&
        (depth != 2 || parent_id != "modeling" || kind != "menu" || out.presentation != "list"))
    {
      return false;
    }
    const bool uv_menu = out.command.starts_with("hotbox_uv.") ||
                         parent_command.starts_with("hotbox_uv.") ||
                         ((kind == "command" || kind == "setting") &&
                          (parent_id == "modeling.uv" || out.id.starts_with("maya.modeling.uv.")));
    if (uv_menu &&
        (kind != "command" ||
         !uv_menu_binding(out, parent_id, parent_command, depth, children->elements().size())))
    {
      return false;
    }
    static constexpr struct {
      std::string_view id, command;
    } view_toggles[] = {
#define AXM_SNAP_ROW(row, command) {row, command},
#include "view3d_axismeld_snap_rows.inc"
#undef AXM_SNAP_ROW
    };
    const auto uv_selection_row = [](const std::string_view key) {
      return key == "context.components.uv.uv" || key == "context.components.uv.shell" ||
             key == "context.convert.uv.uv" || key == "context.convert.uv.perimeter" ||
             key == "context.convert_menu.uv_shell";
    };
    const bool uv_selection = uv_selection_row(out.id);
    if ((uv_selection || uv_selection_row(out.command)) &&
        (!uv_selection || out.id != out.command || kind != "command" ||
         parent_id != out.id.substr(0, out.id.rfind('.')) || !children->elements().is_empty()))
    {
      return false;
    }
    if (out.id.starts_with("tools.") || out.command.starts_with("tool_snap.")) {
      for (const auto &toggle : view_toggles) {
        if ((out.id == toggle.id || out.command == toggle.command) &&
            (out.id != toggle.id || out.command != toggle.command || kind != "command" ||
             toggle.id.substr(0, toggle.id.rfind('.')) != parent_id ||
             parent_presentation != "list" || out.indicator != "checkbox" ||
             !children->elements().is_empty() || dict->lookup("value") || dict->lookup("direction")))
        {
          return false;
        }
      }
    }
    const std::string_view uv_parent = preserve_uv_parent(out.id);
    if ((!uv_parent.empty() || out.command == "transform.preserve_uv") &&
        (uv_parent.empty() || parent_id != uv_parent || parent_presentation != "list" ||
         kind != "command" || out.command != "transform.preserve_uv" ||
         out.indicator != "checkbox" || !children->elements().is_empty()))
    {
      return false;
    }
    if (out.id == "context.component_menu.assign_existing_material" ||
        out.id == "context.component_menu.assign_favorite_material")
    {
      if (depth != 2 || parent_id != "context.component_menu" || parent_presentation != "list" ||
          kind != "menu" || out.presentation != "list")
      {
        return false;
      }
    }
    if ((out.id.starts_with("context.component_menu.assign_existing_material.m") ||
         out.id.starts_with("context.component_menu.assign_favorite_material.m")) &&
        out.id != "context.component_menu.assign_favorite_material.manage")
    {
      /* No settings, options, checkmarks or other optional fields on material names. */
      if (depth != 3 || parent_presentation != "list" || kind != "command" ||
          component_material_uid(out.id, out.command).empty() || out.label.empty() ||
          !children->elements().is_empty() || dict->elements().size() != 7)
      {
        return false;
      }
    }
    /* Bind the complete list path, not just the immediate parent of a captured command. */
    if (out.id == "context.component_menu.time_editor" ||
        out.id == "context.component_menu.time_editor.select_clip" ||
        out.id == "context.component_menu.time_editor.select_clip.include_parent" ||
        out.id == "context.component_menu.time_editor.select_clip.exclude_parent")
    {
      if (kind != "menu" || out.presentation != "list" || parent_presentation != "list" ||
          out.id.substr(0, out.id.rfind('.')) != parent_id)
      {
        return false;
      }
    }
    const bool mask = mask_id(out.id) || mask_id(parent_id) ||
                      out.command.starts_with("selection.mask_");
    if (mask && !mask_slot_matches(out, parent_id, kind, children->elements().size())) {
      return false;
    }
    const auto delete_matches = [&](const std::string_view key, const std::string_view id) {
      return (out.command != key && out.id != id) ||
             (kind == "command" && out.command == key && out.id == id &&
              parent_id == id.substr(0, id.rfind('.')) && parent_command.empty() &&
              children->elements().size() ==
                  ((key == "edit.clear_static_channels" || key == "edit.unlink_object_action" ||
                    key == "edit.clear_object_expressions") ? 1 : 0));
    };
    if (!delete_matches("edit.unlink_object_action", "maya.common.edit.delete_by_type.channels") ||
        !delete_matches("edit.clear_object_expressions",
                        "maya.common.edit.delete_by_type.non_particle_expressions") ||
        !delete_matches("edit.clear_scene_expressions",
                        "maya.common.edit.delete_all_by_type.non_particle_expressions") ||
        !delete_matches("edit.clear_rigid_bodies",
                        "maya.common.edit.delete_by_type.rigid_bodies") ||
        !delete_matches("edit.clear_layer_rigid_bodies",
                        "maya.common.edit.delete_all_by_type.rigid_bodies") ||
        !delete_matches("edit.clear_layer_rigid_constraints",
                        "maya.common.edit.delete_all_by_type.rigid_constraints") ||
        !delete_matches("edit.unlink_layer_cameras", "maya.common.edit.delete_all_by_type.cameras") ||
        !delete_matches("edit.unlink_layer_lights", "maya.common.edit.delete_all_by_type.lights") ||
        !delete_matches("edit.unlink_layer_image_planes", "maya.common.edit.delete_all_by_type.image_planes") ||
        !delete_matches("edit.unlink_layer_sounds", "maya.common.edit.delete_all_by_type.sounds") ||
        !delete_matches("edit.unlink_layer_clips", "maya.common.edit.delete_all_by_type.clips") ||
        !delete_matches("edit.clear_selected_cloth",
                        "maya.common.edit.delete_all_by_type.ncloths") ||
        !delete_matches("edit.clear_selected_collision",
                        "maya.common.edit.delete_all_by_type.nrigids") ||
        !delete_matches("edit.clear_selected_sph",
                        "maya.common.edit.delete_all_by_type.nparticles") ||
        !delete_matches("edit.clear_selected_emitters",
                        "maya.common.edit.delete_all_by_type.particles") ||
        !delete_matches("edit.clear_selected_fluid_inputs",
                        "maya.common.edit.delete_all_by_type.fluids") ||
        !delete_matches("edit.clear_selected_ik",
                        "maya.common.edit.delete_all_by_type.ik_handles") ||
        !delete_matches("edit.clear_selected_controls",
                        "maya.common.edit.delete_all_by_type.controllers") ||
        !delete_matches("edit.clear_selected_sculpt",
                        "maya.common.edit.delete_all_by_type.sculpt_objects") ||
        !delete_matches("edit.detach_selected_materials",
                        "maya.common.edit.delete_all_by_type.shading_groups_and_materials") ||
        !delete_matches("edit.unlink_layer_joints", "maya.common.edit.delete_all_by_type.joints") ||
        !delete_matches("edit.clear_pair_springs",
                        "maya.common.edit.delete_all_by_type.dynamic_constraints") ||
        !delete_matches("edit.unlink_layer_strokes", "maya.common.edit.delete_all_by_type.strokes") ||
        !delete_matches("edit.unlink_layer_actions", "maya.common.edit.delete_all_by_type.channels") ||
        !delete_matches("edit.clear_collection_asset", "maya.common.edit.delete_by_type.assets") ||
        !delete_matches("edit.clear_all_collection_assets", "maya.common.edit.delete_all_by_type.assets") ||
        !delete_matches("edit.clear_layer_motion_paths", "maya.common.edit.delete_all_by_type.motion_paths") ||
        !delete_matches("edit.clear_layer_static_channels",
                        "maya.common.edit.delete_all_by_type.static_channels") ||
        !delete_matches("edit.clear_layer_constraints", "maya.common.edit.delete_all_by_type.constraints") ||
        !delete_matches("edit.clear_object_constraints", "maya.common.edit.delete_by_type.constraints") ||
        !delete_matches("edit.clear_static_channels", "maya.common.edit.delete_by_type.static_channels") ||
        !delete_matches("edit.clear_motion_paths", "maya.common.edit.delete_by_type.motion_paths"))
    {
      return false;
    }
    const auto cleanup_option = [&](const std::string_view key, const std::string_view id) {
      return (out.command != key && out.id != id) ||
             (kind == "command" && out.command == key && out.id == id &&
              parent_id == id.substr(0, id.rfind('.')) &&
              parent_command == key.substr(0, key.rfind('.')) && children->elements().is_empty());
    };
    if (!cleanup_option("edit.clear_static_channels.options",
                        "maya.common.edit.delete_by_type.static_channels.options") ||
        !cleanup_option("edit.clear_object_expressions.options",
                        "maya.common.edit.delete_by_type.non_particle_expressions.options") ||
        !cleanup_option("edit.unlink_object_action.options",
                        "maya.common.edit.delete_by_type.channels.options"))
    {
      return false;
    }
    /* A key operation and its gear are a fixed pair in both directions. */
    bool key_action = false;
    const auto key_matches = [&](const std::string_view key, const std::string_view id) {
      if (out.command == key || out.id == id) {
        key_action = true;
        return kind == "command" && out.command == key && out.id == id &&
               parent_id == "maya.common.edit.keys" && children->elements().size() == 1;
      }
      const auto is_option = [](const std::string_view value, const std::string_view base) {
        return value.starts_with(base) && value.substr(base.size()) == ".options";
      };
      const bool option_command = is_option(out.command, key);
      const bool option_id = is_option(out.id, id);
      return (!option_command && !option_id) ||
             (kind == "command" && option_command && option_id && parent_id == id &&
              parent_command == key && children->elements().is_empty());
    };
    if (!key_matches("edit.cut_keys", "maya.common.edit.keys.cut_keys") ||
        !key_matches("edit.copy_keys", "maya.common.edit.keys.copy_keys") ||
        !key_matches("edit.paste_keys", "maya.common.edit.keys.paste_keys") ||
        !key_matches("edit.delete_keys", "maya.common.edit.keys.delete_keys") ||
        !key_matches("edit.scale_keys", "maya.common.edit.keys.scale_keys") ||
        !key_matches("edit.snap_keys", "maya.common.edit.keys.snap_keys") ||
        !key_matches("edit.bake_simulation", "maya.common.edit.keys.bake_simulation"))
    {
      return false;
    }
    bool file_action = false;
    bool file_options = false;
    if (out.id.starts_with("maya.common.file.") || out.command.starts_with("file.")) {
      enum class Option { None, Disabled, Active };
      struct FileEntry {
        std::string_view command;
        std::string_view row;
        Option option;
      };
      static constexpr FileEntry files[] = {
          {"file.new_scene", "maya.common.file.new_scene", Option::Active},
          {"file.open", "maya.common.file.open_scene", Option::Active},
          {"file.save", "maya.common.file.save_scene", Option::Active},
          {"file.save_as", "maya.common.file.save_scene_as", Option::Active},
          {"file.save_incremental", "maya.common.file.increment_and_save", Option::None},
          {"file.archive_scene", "maya.common.file.archive_scene", Option::Active},
          {"file.save_preferences", "maya.common.file.save_preferences", Option::None},
          {"file.cleanup", "maya.common.file.optimize_scene_size", Option::Active},
          {"file.import", "maya.common.file.import", Option::Active},
          {"file.export", "maya.common.file.export_all", Option::Active},
          {"file.export_selection", "maya.common.file.export_selection", Option::Active},
          {"file.create_reference", "maya.common.file.create_reference", Option::Active},
          {"file.reference_editor", "maya.common.file.reference_editor", Option::None},
          {"file.project_window", "maya.common.file.project_window", Option::None},
          {"file.set_project", "maya.common.file.set_project", Option::None},
          {"file.recent", "maya.common.file.recent_files", Option::None},
          {"file.recent_increments", "maya.common.file.recent_increments", Option::None},
          {"file.recent_projects", "maya.common.file.recent_projects", Option::None},
          {"file.quit", "maya.common.file.exit", Option::None},
      };
      constexpr std::string_view suffix = ".options";
      std::string_view body = out.command, row = out.id;
      const bool option = row.ends_with(suffix);
      const bool option_command = body.ends_with(suffix);
      if (option) {
        row.remove_suffix(suffix.size());
      }
      if (option_command) {
        body.remove_suffix(suffix.size());
      }
      for (const FileEntry &entry : files) {
        if (body != entry.command && row != entry.row) {
          continue;
        }
        if (row != entry.row) {
          return false;
        }
        if (option && entry.option == Option::Disabled) {
          if (kind != "disabled" || parent_id != entry.row || parent_command != entry.command) {
            return false;
          }
          break;
        }
        if (kind != "command" || option != option_command || body != entry.command) {
          return false;
        }
        if (option) {
          if (entry.option != Option::Active || parent_id != row || parent_command != body ||
              !children->elements().is_empty())
          {
            return false;
          }
        }
        else {
          if (parent_id != "common.file" ||
              children->elements().size() != int(entry.option != Option::None))
          {
            return false;
          }
          file_options = entry.option == Option::Active;
        }
        file_action = true;
        break;
      }
    }
    std::string_view create_option;
    bool drag_action = false;
    /* Dynamic tools are opaque per-view identifiers. Python re-resolves the
     * active mode and registered items at dispatch, never a raw operator name. */
    constexpr std::string_view mode_prefix = "mode_tools.";
    const bool mode_item = parent_id == "mode_tools";
    if (mode_item) {
      if (kind != "command" || out.id != out.command || !children->elements().is_empty() ||
          !out.id.starts_with(mode_prefix) || out.id.size() != mode_prefix.size() + 32 ||
          out.id.find_first_not_of("0123456789abcdef", mode_prefix.size()) != std::string::npos)
      {
        return false;
      }
    }
    else if (out.id == "mode_tools") {
      if (kind != "menu" || out.presentation != "list" ||
          (parent_id != "pane" && parent_id != "pane.panels") || children->elements().is_empty())
      {
        return false;
      }
    }
    else if (out.id.starts_with(mode_prefix) || out.command.starts_with(mode_prefix)) {
      return false;
    }
    const bool edit_history = parent_id == "popup.edit.history";
    const bool edit_search = parent_id == "popup.edit.find";
    const bool edit_popup = edit_history || edit_search;
    if (edit_popup) {
      if (kind != "command" || out.id != out.command || !children->elements().is_empty() ||
          (edit_history && out.id != "popup.edit.undo_history" &&
           out.id != "popup.edit.adjust_last" && out.id != "popup.edit.repeat_history") ||
          (edit_search && out.id != "popup.edit.search" && out.id != "popup.edit.operator_search"))
      {
        return false;
      }
    }
    else if (out.id.starts_with("popup.edit.") || out.command.starts_with("popup.edit.")) {
      if (parent_id != "common.edit" || kind != "menu" || out.presentation != "list" ||
          (out.id != "popup.edit.history" && out.id != "popup.edit.find"))
      {
        return false;
      }
    }
    if (kind == "menu") {
      out.kind = MenuKind::Menu;
      if (out.id == "panel.view.camera_cuts" &&
          (parent_id != "pane.view" || out.presentation != "list" || children->elements().size() != 3))
      {
        return false;
      }
      if (!personal_parent && out.id.starts_with("zone.") &&
          (out.presentation != "radial" ||
           (out.id == "zone.east.attributes" ? parent_id != "zone.east" :
                                               (!hotbox_zone_root(out.id) || parent_id != "internal"))))
      {
        return false;
      }
      /* Keep descendants reachable only through their owning ring. Both center-button
       * bindings and center settings consult this set after parsing. */
      if (!personal_parent) {
        menu_ids.insert(out.id);
      }
      if (!out.command.empty() || !out.value.empty())
        return false;
    }
    else {
      if (!children->elements().is_empty() &&
          ((kind != "command" && kind != "disabled") || children->elements().size() != 1))
        return false;
      if (kind == "command") {
        out.kind = MenuKind::Command;
        const bool playblast = out.command.starts_with("playblast.") ||
                               out.id.starts_with("maya.pane.show.playblast_display.") ||
                               out.id.starts_with("panel.playblast.");
        if (playblast && (parent_id != "maya.pane.show.playblast_display" ||
                          !children->elements().is_empty() || !playblast_binding(out.command, out.id)))
        {
          return false;
        }
        const bool companion = out.id.starts_with("context.component_menu.");
        const bool history_link = history_link_allowed(out.id, out.command);
        if (history_link) {
          if (parent_id != history_root || !children->elements().is_empty()) {
            return false;
          }
        }
        else if (companion || (!uv_selection && out.command.starts_with("context."))) {
          if (!component_menu_allows_command(out.id, out.command) ||
              out.id.substr(0, out.id.rfind('.')) != parent_id ||
              (!children->elements().is_empty() && out.id != "context.component_menu.select_similar")) {
            return false;
          }
        }
        const bool zone = out.id.starts_with("zone.") || out.command.starts_with("zone.");
        if (zone) {
          const auto binding = zone_parent.find(out.command);
          if (binding == zone_parent.end() || !children->elements().is_empty() ||
              (!personal_parent &&
               (parent_id.empty() || out.id != out.command || binding->second != parent_id)))
          {
            return false;
          }
        }
        const bool workflow = !workflow_prefix.empty();
        if (workflow_prefix == "custom." || out.id == "custom.quick_favorites" ||
            out.command == "hotbox.quick_favorites") {
          if (workflow_prefix != "custom." || out.id != "custom.quick_favorites" ||
              out.command != "hotbox.quick_favorites" || parent_id != "custom" ||
              !children->elements().is_empty()) {
            return false;
          }
        }
        else if (workflow) {
          const auto target = workflow_parent.find(out.id);
          if (target == workflow_parent.end() || out.command != out.id || target->second != parent_id) {
            return false;
          }
        }
        const bool bars = (out.command == "window.main_menubar" && out.id == "center.controls.window.main") ||
                          (out.command == "window.pane_menubars" && out.id == "center.controls.window.pane") ||
                          (out.command == "window.model_bars" && out.id == "center.controls.window.model");
        if ((bars && (parent_id != "center.controls.window" || !children->elements().is_empty())) ||
            (!bars && (out.id == "center.controls.window.main" || out.id == "center.controls.window.pane" ||
                       out.id == "center.controls.window.model"))) {
          return false;
        }
        const auto option_matches = [&](const char *row, const char *key, const char *body) {
          return (out.id != row && out.command != key) ||
                 (out.id == row && out.command == key && parent_command == body &&
                  children->elements().is_empty());
        };
        if (!option_matches("maya.common.modify.transformation_tools.move_tool.options",
                            "transform.move.options",
                            "transform.move") ||
            !option_matches("maya.common.modify.transformation_tools.rotate_tool.options",
                            "transform.rotate.options",
                            "transform.rotate") ||
            !option_matches("maya.common.modify.transformation_tools.scale_tool.options",
                            "transform.scale.options",
                            "transform.scale"))
        {
          return false;
        }
        /* Native Create and Hypergraph rows have fixed, distinct option actions. */
        const auto create_matches = [&](const std::string_view command,
                                        const std::string_view row,
                                        const std::string_view option) {
          if (out.command == option || (out.id.ends_with(".options") &&
                                        std::string_view(out.id).substr(0, out.id.size() - 8) == row))
          {
            return out.command == option && parent_command == command && parent_id == row &&
                   children->elements().is_empty();
          }
          if (out.command != command && out.id != row) {
            return true;
          }
          create_option = option;
          return out.command == command && out.id == row && parent_id == row.substr(0, row.rfind('.')) &&
                 children->elements().size() == 1;
        };
        if (!create_matches("window.hypergraph_hierarchy",
                            "maya.common.windows.general_editors.hypergraph_hierarchy",
                            "window.hypergraph_hierarchy.options") ||
            !create_matches("window.hypergraph_connections",
                            "maya.common.windows.general_editors.hypergraph_connections",
                            "window.hypergraph_connections.options") ||
            !create_matches("create.camera", "maya.common.create.cameras.camera", "object.create_camera.options") ||
            !create_matches("create.light_sun", "maya.common.create.lights.directional_light",
                            "object.create_light_sun.options") ||
            !create_matches("create.light_point", "maya.common.create.lights.point_light",
                            "object.create_light_point.options") ||
            !create_matches("create.light_spot", "maya.common.create.lights.spot_light",
                            "object.create_light_spot.options") ||
            !create_matches("create.light_area", "maya.common.create.lights.area_light",
                            "object.create_light_area.options"))
        {
          return false;
        }
        /* These fixed rows have no alternate bindings or option cells. */
        const auto panel_matches = [&](const char *command, const char *row) {
          return (out.command != command && out.id != row) ||
                 (out.command == command && out.id == row && children->elements().is_empty());
        };
        if (!panel_matches("properties.render", "maya.common.windows.rendering_editors.render_settings") ||
            (out.command == "properties.render" && parent_id != "maya.common.windows.rendering_editors") ||
            !panel_matches("properties.attribute", "maya.common.windows.general_editors.attribute_editor") ||
            !panel_matches("properties.channel", "maya.common.windows.general_editors.channel_box_layer_editor") ||
            !panel_matches("properties.tool_settings", "maya.common.windows.general_editors.tool_settings"))
        {
          return false;
        }
        if (((out.command == "window.playblast") != (out.id == "maya.common.windows.playblast")) ||
            (out.command == "window.playblast" &&
             (parent_id != "common.windows" || children->elements().size() != 1)) ||
            !panel_matches("window.playblast.options", "maya.common.windows.playblast.options") ||
            (out.command == "window.playblast.options" &&
             (parent_id != "maya.common.windows.playblast" || parent_command != "window.playblast")))
        {
          return false;
        }
        for (const WindowEditorRow &editor : window_editors) {
          if (out.command == editor.command || out.id == editor.row) {
            const std::string_view row = editor.row;
            const std::string_view parent = row.substr(0, row.rfind('.'));
            const std::string_view expected = parent == "maya.common.windows" ? "common.windows" : parent;
            if (!panel_matches(editor.command, editor.row) || parent_id != expected ||
                !parent_command.empty())
            {
              return false;
            }
          }
        }
        const auto option_body = [](const std::string_view value) {
          constexpr std::string_view suffix = ".options";
          return value.ends_with(suffix) ? value.substr(0, value.size() - suffix.size()) :
                                           std::string_view{};
        };
        const std::string_view drag_body = option_body(out.command);
        const std::string_view drag_row = option_body(out.id);
        for (const CameraDrag &drag : camera_drags) {
          if (drag_body == drag.command || drag_row == drag.row) {
            if (drag_body != drag.command || drag_row != drag.row || parent_id != drag.row ||
                parent_command != drag.command || !children->elements().is_empty())
            {
              return false;
            }
            drag_action = true;
            break;
          }
          if (out.command == drag.command || out.id == drag.row) {
            if (out.command != drag.command || out.id != drag.row ||
                parent_id != "maya.pane.view.camera_tools" || children->elements().size() != 1)
            {
              return false;
            }
            drag_action = true;
          }
        }
        constexpr const char *bookmark_row = "maya.pane.show.isolate_select.bookmarks.bookmark_current_objects";
        if (((out.command == "display.isolation_bookmark") != (out.id == bookmark_row)) ||
            (out.command == "display.isolation_bookmark" &&
             (parent_id != "maya.pane.show.isolate_select.bookmarks" || children->elements().size() != 1)) ||
            !panel_matches("display.isolation_bookmark.options",
                           "maya.pane.show.isolate_select.bookmarks.bookmark_current_objects.options") ||
            (out.command == "display.isolation_bookmark.options" &&
             (parent_id != bookmark_row || parent_command != "display.isolation_bookmark")) ||
            ((out.command == "view.renderer_menu") != (out.id == "maya.pane.renderer.viewport_2_0")) ||
            (out.command == "view.renderer_menu" &&
             (parent_id != "pane.renderer" || children->elements().size() != 1)) ||
            !panel_matches("view.renderer_menu.options", "maya.pane.renderer.viewport_2_0.options") ||
            (out.command == "view.renderer_menu.options" &&
             (parent_id != "maya.pane.renderer.viewport_2_0" || parent_command != "view.renderer_menu")) ||
            !panel_matches("display.isolation_previous", "panel.display.isolation_previous") ||
            (out.command == "display.isolation_previous" &&
             (parent_id != "maya.pane.show.isolate_select" || !out.indicator.empty())) ||
            !panel_matches("view.preview_material", "panel.view.preview_material") ||
            (out.command == "view.preview_material" &&
             (parent_id != "pane.shading" || out.indicator != "radio")) ||
            !panel_matches("view.scene_world", "panel.view.scene_world") ||
            (out.command == "view.scene_world" &&
             (parent_id != "pane.lighting" || out.indicator != "checkbox")) ||
            !panel_matches("view.shading_settings", "panel.view.shading_settings") ||
            (out.command == "view.shading_settings" && parent_id != "pane.shading") ||
            !panel_matches("view.lighting_settings", "panel.view.lighting_settings") ||
            (out.command == "view.lighting_settings" && parent_id != "pane.lighting") ||
            !panel_matches("view.gizmo_settings", "panel.view.gizmo_settings") ||
            (out.command == "view.gizmo_settings" && parent_id != "pane.show") ||
            !panel_matches("view.overlay_settings", "panel.view.overlay_settings") ||
            (out.command == "view.overlay_settings" && parent_id != "pane.show") ||
            !panel_matches("view.mesh_edit_overlays", "panel.view.mesh_edit_overlays") ||
            (out.command == "view.mesh_edit_overlays" && parent_id != "pane.show") ||
            !panel_matches("view.curve_edit_overlays", "panel.view.curve_edit_overlays") ||
            (out.command == "view.curve_edit_overlays" && parent_id != "pane.show") ||
            !panel_matches("view.viewport_hud", "maya.pane.show.viewport.hud") ||
            (out.command == "view.viewport_hud" && parent_id != "maya.pane.show.viewport") ||
            !panel_matches("view.object_types", "panel.view.object_types") ||
            (out.command == "view.object_types" && parent_id != "maya.pane.show.viewport"))
        {
          return false;
        }
        if (!panel_matches("view.default_view", "maya.pane.view.default_view") ||
            (out.command == "view.default_view" && parent_id != "pane.view") ||
            !panel_matches("view.sequence_time", "maya.pane.view.view_sequence_time") ||
            (out.command == "view.sequence_time" &&
             (parent_id != "pane.view" || out.indicator != "checkbox")) ||
            !panel_matches("view.previous_camera_cut", "panel.view.previous_camera_cut") ||
            !panel_matches("view.next_camera_cut", "panel.view.next_camera_cut") ||
            !panel_matches("view.find_camera_cut", "panel.view.find_camera_cut") ||
            ((out.command == "view.previous_camera_cut" || out.command == "view.next_camera_cut" ||
              out.command == "view.find_camera_cut") &&
             (parent_id != "panel.view.camera_cuts" || !out.indicator.empty())) ||
            !panel_matches("view.find_perspective_camera", "panel.find.perspective") ||
            (out.command == "view.find_perspective_camera" &&
             parent_id != "maya.pane.panels.perspective") ||
            !panel_matches("view.find_orthographic_camera", "panel.find.orthographic") ||
            (out.command == "view.find_orthographic_camera" &&
             parent_id != "maya.pane.panels.orthographic") ||
            !panel_matches("view.undoable_movement", "maya.pane.view.camera_settings.undoable_movement") ||
            (out.command == "view.undoable_movement" && parent_id != "maya.pane.view.camera_settings") ||
            !panel_matches("view.ignore_2d_pan_zoom", "maya.pane.view.camera_settings.ignore_2d_pan_zoom") ||
            (out.command == "view.ignore_2d_pan_zoom" && parent_id != "maya.pane.view.camera_settings") ||
            !panel_matches("view.clip_range", "panel.view.clip_range") ||
            (out.command == "view.clip_range" && parent_id != "maya.pane.view.camera_settings") ||
            ((out.command == "view.camera_pan_zoom") !=
             (out.id == "maya.pane.view.camera_tools.2d_pan_zoom_tool")) ||
            (out.command == "view.camera_pan_zoom" &&
             (parent_id != "maya.pane.view.camera_tools" || children->elements().size() != 1)) ||
            !panel_matches("view.camera_pan_zoom_values",
                           "maya.pane.view.camera_tools.2d_pan_zoom_tool.options") ||
            (out.command == "view.camera_pan_zoom_values" &&
             parent_id != "maya.pane.view.camera_tools.2d_pan_zoom_tool") ||
            !panel_matches("view.fly", "maya.pane.view.camera_tools.fly_tool") ||
            ((out.command == "view.walk") != (out.id == "maya.pane.view.camera_tools.walk_tool")) ||
            (out.command == "view.walk" && children->elements().size() != 1) ||
            !panel_matches("view.walk.options", "maya.pane.view.camera_tools.walk_tool.options") ||
            (out.command == "view.walk.options" &&
             (parent_id != "maya.pane.view.camera_tools.walk_tool" || parent_command != "view.walk")) ||
            ((out.command == "view.fly" || out.command == "view.walk") &&
             parent_id != "maya.pane.view.camera_tools") ||
            !panel_matches(along_pos_x, "maya.pane.view.view_along_axis.x") ||
            !panel_matches(along_pos_y, "maya.pane.view.view_along_axis.y") ||
            !panel_matches(along_pos_z, "maya.pane.view.view_along_axis.z") ||
            !panel_matches(along_neg_x, "maya.pane.view.view_along_axis.x_5085433e20_2") ||
            !panel_matches(along_neg_y, "maya.pane.view.view_along_axis.y_00f71fe0b8_2") ||
            !panel_matches(along_neg_z, "maya.pane.view.view_along_axis.z_29d532c96c_2") ||
            (out.command.starts_with("view.along_") && parent_id != "maya.pane.view.view_along_axis") ||
            !panel_matches(look_at_selection, "maya.pane.view.look_at_selection") ||
            (out.command == look_at_selection && parent_id != "pane.view") ||
            !panel_matches(align_to_face, "maya.pane.view.align_camera_to_polygon") ||
            (out.command == align_to_face && parent_id != "pane.view") ||
            !panel_matches(lock_camera, "maya.pane.view.lock_camera") ||
            (out.command == lock_camera && parent_id != "pane.view") ||
            !panel_matches(camera_attribute_editor, "maya.pane.view.camera_attribute_editor") ||
            (out.command == camera_attribute_editor && parent_id != "pane.view") ||
            !panel_matches(view_image, "maya.common.file.view_image") ||
            !panel_matches(view_sequence, "maya.common.file.view_sequence") ||
            ((out.command == view_image || out.command == view_sequence) &&
             parent_id != "common.file") ||
            !panel_matches(import_image, "maya.pane.view.image_plane.import_image") ||
            !panel_matches(import_movie, "maya.pane.view.image_plane.import_movie") ||
            !panel_matches(image_plane_attributes, "maya.pane.view.image_plane.image_plane_attributes") ||
            ((out.command == import_image || out.command == import_movie ||
              out.command == image_plane_attributes) &&
             parent_id != "maya.pane.view.image_plane") ||
            !panel_matches(film_gate, "maya.pane.view.camera_settings.film_gate") ||
            !panel_matches(no_gate, "maya.pane.view.camera_settings.no_gate") ||
            !panel_matches(resolution_gate, "maya.pane.view.camera_settings.resolution_gate") ||
            !panel_matches(field_chart, "maya.pane.view.camera_settings.field_chart") ||
            !panel_matches(film_origin, "maya.pane.view.camera_settings.film_origin") ||
            !panel_matches(film_pivot, "maya.pane.view.camera_settings.film_pivot") ||
            !panel_matches(camera_thirds, "axismeld.pane.view.camera_settings.thirds") ||
            !panel_matches(camera_frame_center, "axismeld.pane.view.camera_settings.frame_center") ||
            !panel_matches(fit_fill, "maya.pane.view.camera_settings.fill") ||
            !panel_matches(fit_horizontal, "maya.pane.view.camera_settings.horizontal") ||
            !panel_matches(fit_vertical, "maya.pane.view.camera_settings.vertical") ||
            !panel_matches(fit_overscan, "maya.pane.view.camera_settings.overscan") ||
            ((out.command == fit_fill || out.command == fit_horizontal ||
              out.command == fit_vertical || out.command == fit_overscan ||
              out.command == film_gate || out.command == no_gate || out.command == resolution_gate ||
              out.command == field_chart || out.command == film_origin || out.command == film_pivot ||
              out.command == camera_thirds || out.command == camera_frame_center) &&
             parent_id != "maya.pane.view.camera_settings") ||
            !panel_matches(gate_mask, "maya.pane.view.camera_settings.gate_mask") ||
            !panel_matches(safe_areas, "maya.pane.view.camera_settings.safe_action") ||
            !panel_matches(default_material, "maya.pane.shading.use_default_material") ||
            !panel_matches(hardware_texturing, "maya.pane.shading.hardware_texturing") ||
            !panel_matches(apply_shading, "maya.pane.shading.apply_current_to_all") ||
            !panel_matches(x_ray_joints, "maya.pane.shading.x_ray_joints") ||
            !panel_matches(x_ray_active, "maya.pane.shading.x_ray_active_components") ||
            !panel_matches(cycle_rig, "maya.pane.shading.cycle_rig_display_mode") ||
            !panel_matches("view.mesh_bounds", "maya.pane.shading.bounding_box") ||
            (out.command == "view.mesh_bounds" &&
             (parent_id != "pane.shading" || out.indicator != "radio")) ||
            !panel_matches(flat_mesh, "maya.pane.shading.flat_shade_all") ||
            !panel_matches(shaded_selection, "maya.pane.shading.smooth_shade_selected_items") ||
            !panel_matches(flat_selection, "maya.pane.shading.flat_shade_selected_items") ||
            !panel_matches(smooth_wire, "maya.pane.shading.smooth_wireframe") ||
            !panel_matches("view.two_sided_lighting", "maya.pane.lighting.two_sided_lighting") ||
            (out.command == "view.two_sided_lighting" &&
             (parent_id != "pane.lighting" || out.indicator != "checkbox")) ||
            ((out.command == "view.hardware_fog") != (out.id == "maya.pane.shading.hardware_fog")) ||
            (out.command == "view.hardware_fog" &&
             (parent_id != "pane.shading" || out.indicator != "checkbox" ||
              children->elements().size() != 1)) ||
            !panel_matches("view.hardware_fog.options", "maya.pane.shading.hardware_fog.options") ||
            (out.command == "view.hardware_fog.options" &&
             (parent_id != "maya.pane.shading.hardware_fog" || parent_command != "view.hardware_fog" ||
              !out.indicator.empty())) ||
            !panel_matches(depth_of_field, "maya.pane.shading.depth_of_field") ||
            ((out.command == default_material || out.command == hardware_texturing ||
              out.command == x_ray_joints || out.command == x_ray_active ||
              out.command == shaded_selection || out.command == flat_selection ||
              out.command == flat_mesh || out.command == cycle_rig || out.command == smooth_wire ||
              out.command == depth_of_field || out.command == apply_shading) &&
             parent_id != "pane.shading") ||
            !panel_matches("panel.tear_off", "maya.pane.panels.tear_off") ||
            (out.command == "panel.tear_off" && parent_id != "pane.panels") ||
            !panel_matches("panel.tear_off_copy", "maya.pane.panels.tear_off_copy") ||
            !panel_matches("panel.panel_editor", "maya.pane.panels.panel_editor") ||
            (out.command == "panel.panel_editor" && parent_id != "pane.panels") ||
            !panel_matches("window.raise_main_window", "maya.common.windows.raise_main_window") ||
            !panel_matches("window.raise_application_windows", "maya.common.windows.raise_application_windows") ||
            (out.command == "panel.tear_off_copy" && parent_id != "pane.panels") ||
            !panel_matches("panel.single_pane", "maya.pane.panels.layouts.single_pane") ||
            !panel_matches("panel.two_panes_side_by_side", "maya.pane.panels.layouts.two_panes_side_by_side") ||
            !panel_matches("panel.two_panes_stacked", "maya.pane.panels.layouts.two_panes_stacked") ||
            !panel_matches("panel.three_panes_split_top", "maya.pane.panels.layouts.three_panes_split_top") ||
            !panel_matches("panel.three_panes_split_bottom", "maya.pane.panels.layouts.three_panes_split_bottom") ||
            !panel_matches("panel.three_panes_split_left", "maya.pane.panels.layouts.three_panes_split_left") ||
            !panel_matches("panel.three_panes_split_right", "maya.pane.panels.layouts.three_panes_split_right") ||
            !panel_matches("panel.next_arrangement", "maya.pane.panels.layouts.next_arrangement") ||
            !panel_matches("panel.previous_arrangement", "maya.pane.panels.layouts.previous_arrangement") ||
            ((out.command == "panel.two_panes_side_by_side" || out.command == "panel.two_panes_stacked" ||
              out.command == "panel.three_panes_split_top" || out.command == "panel.three_panes_split_bottom" ||
              out.command == "panel.three_panes_split_left" || out.command == "panel.three_panes_split_right" ||
              out.command == "panel.next_arrangement" || out.command == "panel.previous_arrangement") &&
             parent_id != "maya.pane.panels.layouts") ||
            !panel_matches("panel.four_panes", "maya.pane.panels.layouts.four_panes") ||
            !panel_matches("panel.outliner", "maya.pane.panels.panel.outliner") ||
            !panel_matches("panel.graph_editor", "maya.pane.panels.panel.graph_editor") ||
            !panel_matches("panel.dope_sheet", "maya.pane.panels.panel.dope_sheet") ||
            !panel_matches("panel.content_browser", "maya.pane.panels.panel.content_browser") ||
            !panel_matches("panel.render_view", "maya.pane.panels.panel.render_view") ||
            !panel_matches("panel.hypershade", "maya.pane.panels.panel.hypershade") ||
            !panel_matches("panel.node_editor", "maya.pane.panels.panel.node_editor") ||
            !panel_matches("panel.create_node", "maya.pane.panels.panel.create_node") ||
            !panel_matches("panel.script_editor", "maya.pane.panels.panel.script_editor") ||
            !panel_matches("panel.shape_editor", "maya.pane.panels.panel.shape_editor") ||
            !panel_matches("panel.camera_sequencer", "maya.pane.panels.panel.camera_sequencer") ||
            !panel_matches("panel.time_editor", "maya.pane.panels.panel.time_editor") ||
            !panel_matches("panel.trax_editor", "maya.pane.panels.panel.trax_editor") ||
            !panel_matches("panel.uv_editor", "maya.pane.panels.panel.uv_editor") ||
            !panel_matches("panel.hypergraph_hierarchy",
                           "maya.pane.panels.hypergraph_panel.new_scene_hierarchy") ||
            !panel_matches("panel.hypergraph_connections",
                           "maya.pane.panels.hypergraph_panel.new_input_and_output_connections") ||
            ((out.command == "panel.hypergraph_hierarchy" ||
              out.command == "panel.hypergraph_connections") &&
             parent_id != "maya.pane.panels.hypergraph_panel") ||
            !panel_matches("panel.relationship_editor", "maya.pane.panels.panel.relationship_editor") ||
            !panel_matches("panel.modifier_profiler", "maya.pane.panels.panel.profiler") ||
            !panel_matches("panel.field_weights",
                           "maya.pane.panels.panel.dynamic_relationships_editor") ||
            !panel_matches("panel.pose_assets", "maya.pane.panels.panel.pose_editor") ||
            ((out.command == "panel.relationship_editor" || out.command == "panel.field_weights" ||
              out.command == "panel.modifier_profiler" || out.command == "panel.pose_assets") &&
             (parent_id != "maya.pane.panels.panel" || !children->elements().is_empty())) ||
            !panel_matches("panel.reference_editor", "maya.pane.panels.panel.reference_editor") ||
            !panel_matches("panel.edit_layouts", "maya.pane.panels.saved_layouts.edit_layouts") ||
            ((out.command == "panel.camera_sequencer" || out.command == "panel.time_editor" ||
              out.command == "panel.reference_editor" || out.command == "panel.create_node" ||
              out.command == "panel.trax_editor" || out.command == "panel.uv_editor") &&
             (parent_id != "maya.pane.panels.panel" || !children->elements().is_empty())) ||
            (out.command == "panel.edit_layouts" &&
             (parent_id != "maya.pane.panels.saved_layouts" || !children->elements().is_empty())) ||
            ((out.command == "panel.content_browser" || out.command == "panel.render_view" ||
              out.command == "panel.hypershade" || out.command == "panel.node_editor" ||
              out.command == "panel.script_editor" || out.command == "panel.shape_editor") &&
             parent_id != "maya.pane.panels.panel") ||
            !panel_matches("view.look_through_selected.options",
                           "maya.pane.panels.look_through_selected.options") ||
            (out.command == "view.look_through_selected.options" &&
             (parent_id != "maya.pane.panels.look_through_selected" ||
              parent_command != "view.look_through_selected")) ||
            (out.command == "view.look_through_selected" &&
             (parent_id != "pane.panels" || children->elements().size() != 1)) ||
            ((out.command == "view.look_through_selected") !=
             (out.id == "maya.pane.panels.look_through_selected")))
        {
          return false;
        }
        constexpr std::string_view preferences_prefix = "preferences.";
        if (out.command.starts_with(preferences_prefix) &&
            out.id != "maya.common.windows.settings_preferences." +
                          out.command.substr(preferences_prefix.size()))
        {
          return false;
        }
        constexpr std::string_view workspace_prefix = "workspace.";
        if (out.command.starts_with(workspace_prefix) &&
            (parent_id != "maya.common.windows.workspaces" || !children->elements().is_empty() ||
             out.id != "maya.common.windows.workspaces." + out.command.substr(workspace_prefix.size())))
        {
          return false;
        }
        if (out.command == "view.tool_settings") {
          if (tool_settings_owner(out.id).empty() || !children->elements().is_empty()) {
            return false;
          }
        }
        else if (!tool_settings_owner(out.id).empty()) {
          return false;
        }
        if ((!uv_selection && !face_mapping && !edge_border && !mask && !playblast && !file_action && !edit_popup && !mode_item &&
             !zone && !workflow && !companion && !history_link &&
             !bars && !uv_menu && !angle_options && create_option.empty() && !drag_action &&
             !generate_action && out.command != "view.tool_settings" && !commands.contains(out.command) &&
             !modeling_root_allows_command(object_modeling_root, out.command) &&
             !object_menu_command_registered(out.command) &&
             !creation_allows_command(out.id, out.command)) ||
            !out.value.empty())
          return false;
      }
      else if (kind == "setting") {
        out.kind = MenuKind::Setting;
        if (restore_rows != (out.command == "row.sets" && out.value == "restore") ||
            (restore_rows && !children->elements().is_empty()))
        {
          return false;
        }
        if (!setting_value(out.command, out.value))
          return false;
        /* A personal slot may not yet be bound. Authorize only its assignment
         * row here. Actual bindings below still require a resolved menu. */
        if (personal_button || (out.command.starts_with("center.") && personal_marking_root(out.value))) {
          const bool button_matches =
              (out.command == "center.LEFTMOUSE" && parent_id == "center.controls.buttons.leftmouse") ||
              (out.command == "center.MIDDLEMOUSE" && parent_id == "center.controls.buttons.middlemouse") ||
              (out.command == "center.RIGHTMOUSE" && parent_id == "center.controls.buttons.rightmouse");
          if (!button_matches || !personal_marking_root(out.value) ||
              out.id != "center.controls.personal." + out.command.substr(7) + "." + out.value ||
              !children->elements().is_empty())
          {
            return false;
          }
        }
        else if (out.command.starts_with("center.")) {
          center_settings.emplace_back(out.command, out.value);
        }
      }
      else {
        if (out.enabled || !out.command.empty() || !out.value.empty())
          return false;
        if (kind == "disabled" && !out.reason.empty())
          out.kind = MenuKind::Disabled;
        else if (kind == "separator")
          out.kind = MenuKind::Separator;
        else
          return false;
      }
    }
    const bool branch = out.kind == MenuKind::Menu && out.presentation == "list" &&
                        out.direction.empty() && workflow_prefix.empty() &&
                        tear_off_branch(out.id, parent_id, depth, parent_branch);
    if (dict->lookup("tear_off")) {
      if (!branch || !out.enabled || children->elements().is_empty() ||
          !dict->lookup_bool("tear_off").value_or(false))
      {
        return false;
      }
      out.tear_off = true;
    }
    const bool personal_menu = out.kind == MenuKind::Menu && personal_marking_branch(out.id);
    int list_rows = 0;
    std::unordered_set<std::string> directions;
    for (const auto &child : children->elements()) {
      MenuNode next{};
      if (!node(*child, next, depth + 1, out.presentation, out.command, out.id, branch) ||
          (!next.direction.empty() && !directions.insert(next.direction).second))
        return false;
      if (personal_menu) {
        if (next.direction.empty()) {
          /* The child parser already required exactly one digit in [1, 8]. */
          if (directions.empty() || next.id.back() != '1' + list_rows ||
              (next.kind == MenuKind::Separator &&
               (list_rows == 0 || out.children.back().kind == MenuKind::Separator)))
          {
            return false;
          }
          list_rows++;
        }
        else if (list_rows != 0) {
          return false;
        }
      }
      if (out.kind != MenuKind::Menu &&
          (next.id != out.id + ".options" ||
           ((face_mapping || out.command.starts_with("mapping.object.")) &&
            (next.kind != MenuKind::Command || next.command != out.command + ".options")) ||
           (out.command == "window.playblast" &&
            (next.kind != MenuKind::Command || next.command != "window.playblast.options")) ||
           (out.command == "view.camera_pan_zoom" &&
            (next.kind != MenuKind::Command || next.command != "view.camera_pan_zoom_values")) ||
           (file_options &&
            (next.kind != MenuKind::Command || next.command != out.command + ".options")) ||
           (out.command == "view.look_through_selected" &&
            (next.kind != MenuKind::Command || next.command != "view.look_through_selected.options")) ||
           ((drag_action || out.command == "view.walk" || out.command == "view.hardware_fog" ||
             out.command == "view.renderer_menu" ||
             out.command == "display.isolation_bookmark") &&
            (next.kind != MenuKind::Command || next.command != out.command + ".options")) ||
           (!create_option.empty() && (next.kind != MenuKind::Command || next.command != create_option)) ||
           (parent_id == "maya.common.edit.keys" &&
            (key_action ?
                 next.kind != MenuKind::Command || next.command != out.command + ".options" :
                 next.kind != MenuKind::Disabled)) ||
           ((out.command == "edit.clear_static_channels" || out.command == "edit.unlink_object_action" ||
             out.command == "edit.clear_object_expressions") &&
            (next.kind != MenuKind::Command || next.command != out.command + ".options")) ||
           (file_action && !file_options && next.kind != MenuKind::Disabled) ||
           (next.kind != MenuKind::Command && next.kind != MenuKind::Disabled) ||
           !next.children.empty() || !next.direction.empty() || !next.presentation.empty()))
        return false;
      out.children.push_back(std::move(next));
    }
    if (personal_menu && (directions.empty() || out.children.back().kind == MenuKind::Separator)) {
      return false;
    }
    return true;
  }
};
}  // namespace

bool parse_menu_snapshot(const std::string_view json, MenuSnapshot &out, std::string &error)
{
  error = "Invalid hotbox snapshot";
  if (json.size() > 2 * 1024 * 1024)
    return false;
  // Bound nesting before the generic JSON decoder allocates a recursively nested value tree.
  int nesting = 0;
  bool quoted = false, escape = false;
  for (const char c : json) {
    if (quoted) {
      if (escape)
        escape = false;
      else if (c == '\\')
        escape = true;
      else if (c == '"')
        quoted = false;
    }
    else if (c == '"')
      quoted = true;
    else if ((c == '{' || c == '[') && ++nesting > 20)
      return false;
    else if (c == '}' || c == ']')
      --nesting;
  }
  std::istringstream stream{std::string(json)};
  blender::io::serialize::JsonFormatter formatter;
  auto root = formatter.deserialize(stream);
  // The shared formatter extracts one value; this boundary accepts exactly one JSON document.
  if (!root || (stream >> std::ws).peek() != std::char_traits<char>::eof()) {
    error = "Invalid hotbox JSON";
    return false;
  }
  const auto *dict = root->as_dictionary_value();
  if (!fields(dict, {"schema_version", "generation", "settings", "menus"}))
    return false;
  const auto schema = dict->lookup_int("schema_version"),
             generation = dict->lookup_int("generation");
  const auto *settings = dict->lookup_dict("settings");
  const auto *menus = dict->lookup_array("menus");
  if (!schema || *schema != 1 || !generation || *generation <= 0 || !menus ||
      !fields(settings, {"style", "transparency", "rows", "center_buttons"},
              {"appearance", "center_rmb_popups", "zone_buttons"}))
    return false;
  MenuSnapshot next{};
  if (settings->lookup("center_rmb_popups")) {
    const auto popups = settings->lookup_bool("center_rmb_popups");
    if (!popups) {
      return false;
    }
    next.center_rmb_popups = *popups;
  }
  if (settings->lookup("appearance")) {
    const auto *value = settings->lookup_dict("appearance");
    if (!value || !appearance(*value, next.appearance)) {
      return false;
    }
  }
  next.generation = *generation;
  const auto transparency = settings->lookup_int("transparency");
  const auto *rows = settings->lookup_array("rows");
  const auto *buttons = settings->lookup_dict("center_buttons");
  if (!text(*settings, "style", next.style) || !setting_value("style", next.style) ||
      !transparency || *transparency < 0 || *transparency > 100 || *transparency % 25 || !rows ||
      !fields(buttons, {"LEFTMOUSE", "MIDDLEMOUSE", "RIGHTMOUSE"}))
    return false;
  next.transparency = int(*transparency);
  const std::vector<std::string> canonical = {
      "common", "pane", "modeling", "rigging", "animation", "fx", "rendering", "custom"};
  std::vector<std::string> extra;
  int previous = -1;
  for (const auto &row : rows->elements()) {
    const auto *str = row->as_string_value();
    if (!str)
      return false;
    const auto it = std::find(canonical.begin(), canonical.end(), str->value());
    const int index = int(it - canonical.begin());
    if (it == canonical.end() || index <= previous)
      return false;
    previous = index;
    next.rows.push_back(*it);
    if (index >= 3) {
      extra.push_back(*it);
    }
  }
  if (!extra.empty() && extra.back() == "custom") {
    next.custom_requested = true;
    // Keep the preference checked when this mode has no Quick Favorites.
    const auto *last = menus->elements().is_empty() ? nullptr :
                                                      menus->elements().last()->as_dictionary_value();
    if (!last || last->lookup_str("id") != "custom") {
      next.rows.pop_back();
      extra.pop_back();
    }
  }
  if ((extra.empty() && json.size() > 1024 * 1024) ||
      size_t(menus->elements().size()) < extra.size() + 4) {
    return false;
  }
  const size_t base_count = size_t(menus->elements().size()) - extra.size();
  Parser parser;
  for (const auto &menu : menus->elements()) {
    const size_t index = next.menus.size();
    if (index >= base_count) {
      if (index == base_count) {
        parser.base_nodes = parser.ids.size();
      }
      const auto &row = extra[index - base_count];
      parser.workflow_prefix = row == "custom" ? "custom." : "flow." + row + ".";
    }
    MenuNode node{};
    if (!parser.node(*menu, node, 1)) {
      return false;
    }
    if (index >= base_count && (node.kind != MenuKind::Menu || node.id != extra[index - base_count] ||
                                node.presentation != "list" || node.children.empty())) {
      return false;
    }
    next.menus.push_back(std::move(node));
  }
  const char *groups[] = {"common", "pane", "center", "modeling"};
  const MenuNode &last_base = next.menus[base_count - 1];
  const bool has_internal = last_base.id == "internal";
  /* These direct-session roots are never valid center-button destinations. */
  const bool control_ring = parser.menu_ids.erase(std::string(control_rmb_root)) != 0;
  const bool control_list = parser.menu_ids.erase(std::string(control_rmb_menu)) != 0;
  const bool anchor = parser.menu_ids.erase(std::string(bezier_anchor_root)) != 0;
  const bool handles = parser.menu_ids.erase(std::string(bezier_handle_root)) != 0;
  const bool tangents = parser.menu_ids.erase(std::string(bezier_menu)) != 0;
  if (control_ring != control_list || anchor != tangents || (anchor && handles) ||
      (control_ring && (anchor || handles)))
  {
    return false;
  }
  if (control_ring || anchor || handles) {
    if (!has_internal) {
      return false;
    }
    parser.menu_ids.erase("internal");
  }
  const size_t ordinary_count = base_count - size_t(has_internal);
  const size_t complete_count = 4 + std::size(companion_roots);
  const size_t legacy_complete_count = complete_count - 1;
  if ((!extra.empty() && (!has_internal || ordinary_count != complete_count)) ||
      (ordinary_count != 4 && ordinary_count != 5 && ordinary_count != 6 &&
       ordinary_count != complete_count && ordinary_count != legacy_complete_count) ||
      (has_internal && ((ordinary_count != complete_count && ordinary_count != legacy_complete_count) ||
                        last_base.kind != MenuKind::Menu ||
                        last_base.presentation != "list"))) {
    return false;
  }
  for (size_t i = 4; i < ordinary_count; i++) {
    if (next.menus[i].id != companion_roots[i - 4].second ||
        next.menus[i].kind != MenuKind::Menu || next.menus[i].presentation != "list") {
      return false;
    }
  }
  for (int i = 0; i < 4; i++) {
    if (next.menus[i].id != groups[i] || next.menus[i].kind != MenuKind::Menu)
      return false;
  }
  const char *names[] = {"LEFTMOUSE", "MIDDLEMOUSE", "RIGHTMOUSE"};
  for (int i = 0; i < 3; i++) {
    const Value &value = **buttons->lookup(names[i]);
    if (value.type() == eValueType::Null)
      continue;
    const auto *str = value.as_string_value();
    if (!str || !parser.menu_ids.contains(str->value()))
      return false;
    next.center_buttons[i] = str->value();
  }
  if (settings->lookup("zone_buttons")) {
    const auto *zones = settings->lookup_dict("zone_buttons");
    if (!zones || zones->elements().size() != 12) {
      return false;
    }
    for (const char *area : {"north", "east", "south", "west"}) {
      auto &bindings = next.zone_buttons[std::string("zone.") + area];
      for (int i = 0; i < 3; i++) {
        const auto *value = zones->lookup(std::string(area) + "." + names[i]);
        if (!value) {
          return false;
        }
        if ((*value)->type() == eValueType::Null) {
          continue;
        }
        const auto *str = (*value)->as_string_value();
        if (!str || (!hotbox_zone_root(str->value()) && str->value() != "views") ||
            !parser.menu_ids.contains(str->value()))
        {
          return false;
        }
        bindings[i] = str->value();
      }
    }
  }
  for (const auto &[command, value] : parser.center_settings) {
    if (value != "none" && !parser.menu_ids.contains(value))
      return false;
  }
  out = std::move(next);
  error.clear();
  return true;
}
}  // namespace blender::axismeld
