/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include "AXM_maya_menu_reference.hh"

#include <string_view>
#include <utility>
#include <string>
#include <vector>

namespace blender::axismeld {

/* Keep this bounded direct-session contract in sync with the Python catalog fixture. */
inline constexpr std::string_view modeling_roots[] = {
    "context.modeling_vertex", "context.modeling_edge", "context.modeling_face"};
inline constexpr std::string_view object_modeling_root = "context.modeling_object";
inline constexpr std::string_view object_modeling_commands[] = {
    "tool.object_mesh_append", "tool.object_mesh_loopcut", "tool.object_mesh_knife",
    "tool.mesh_target_weld.options", "tool.mesh_knife.options", "tool.mesh_loopcut.options",
    "tool.mesh_append.options",
    "tool.mesh_target_weld", "object.modeling_fill_holes", "object.modeling_edge_display",
    "object.modeling_harden_edges", "object.modeling_edge_angle",
    "object.modeling_edge_angle_options", "object.modeling_soften_edges",
    "object.modeling_extrude"};
inline constexpr std::string_view object_modeling_menu = "context.modeling_object_menu";

inline constexpr std::string_view creation_root = "context.create";
inline constexpr std::string_view creation_menu = "context.create_menu";
inline constexpr std::string_view empty_rmb_root = "context.empty";

/* Optional siblings inside internal. Do not change the ordered top-level companion_roots. */
inline constexpr std::string_view control_rmb_root = "context.control_points";
inline constexpr std::string_view control_rmb_menu = "context.control_menu";
inline constexpr std::string_view bezier_anchor_root = "context.bezier_anchor";
inline constexpr std::string_view bezier_handle_root = "context.bezier_handle";
inline constexpr std::string_view bezier_menu = "context.bezier_menu";

struct ControlRmbRow {
  std::string_view id, direction, command;
};

inline const ControlRmbRow *control_rmb_row(const std::string_view id)
{
  static constexpr ControlRmbRow rows[] = {
      {"context.control_points.object", "NE", "control.object"},
      {"context.control_points.cad_object", "NE", "control.cad_object"},
      {"context.control_points.cad_cv", "W", "control.cad_cv"},
      {"context.control_points.cad_hull", "E", "control.cad_hull"},
      {"context.control_points.cad_curve", "N", "control.cad_curve"},
      {"context.control_points.cad_edit", "S", "control.cad_edit"},
      {"context.control_points.cad_isoparm", "N", "control.cad_isoparm"},
      {"context.control_points.cad_surface", "S", "control.cad_surface"},
      {"context.control_points.cad_patch", "SW", "control.cad_patch"},
      {"context.control_points.cad_uv", "SE", "control.cad_uv"},
      {"context.control_points.cad_trim", "NW", "control.cad_trim"},
      {"context.control_menu.cad_menu", "", "control.cad_menu"},
      {"context.control_menu.cad_cancel", "", "control.cad_cancel"},
      {"context.control_points.cv", "W", "control.cv"},
      {"context.control_points.curve", "N", "control.curve"},
      {"context.control_points.edit", "S", "control.edit"},
      {"context.control_points.hull", "E", "control.hull"},
      {"context.control_points.isoparm", "N", "control.isoparm"},
      {"context.control_points.surface", "S", "control.surface"},
      {"context.control_points.lattice", "N", "control.lattice"},
      {"context.control_points.face", "SW", ""},
      {"context.control_points.uv", "SE", ""},
      {"context.control_menu.native", "", "control.native"},
      {"context.control_menu.select_all", "", "control.select_all"},
      {"context.control_menu.clear", "", "control.clear"},
      {"context.control_menu.invert", "", "control.invert"},
      {"context.control_menu.more", "", "control.more"},
      {"context.control_menu.less", "", "control.less"},
      {"context.control_menu.sep", "", ""},
  };
  for (const ControlRmbRow &row : rows) {
    if (row.id == id) {
      return &row;
    }
  }
  return nullptr;
}

inline bool control_rmb_allows_command(const std::string_view id, const std::string_view command)
{
  const ControlRmbRow *row = control_rmb_row(id);
  return row && !row->command.empty() && row->command == command;
}

inline const ControlRmbRow *bezier_row(const std::string_view id)
{
  static constexpr ControlRmbRow rows[] = {
      {"context.bezier_anchor.auto", "N", "bezier.auto"},
      {"context.bezier_anchor.free", "W", "bezier.free"},
      {"context.bezier_anchor.vector", "E", "bezier.vector"},
      {"context.bezier_handle.aligned", "N", "bezier.aligned"},
      {"context.bezier_handle.free", "S", "bezier.free"},
      {"context.bezier_handle.lock", "W", "bezier.lock"},
      {"context.bezier_handle.unlock", "E", "bezier.unlock"},
      {"context.bezier_menu.title", "", ""},
      {"context.bezier_menu.sep", "", ""},
      {"context.bezier_menu.aligned", "", "bezier.aligned"},
      {"context.bezier_menu.free", "", "bezier.free"},
      {"context.bezier_menu.lock", "", "bezier.lock"},
      {"context.bezier_menu.unlock", "", "bezier.unlock"},
  };
  for (const ControlRmbRow &row : rows) {
    if (row.id == id) {
      return &row;
    }
  }
  return nullptr;
}

inline bool bezier_allows_command(const std::string_view id, const std::string_view command)
{
  const ControlRmbRow *row = bezier_row(id);
  return row && !row->command.empty() && row->command == command;
}

inline std::string_view tool_settings_owner(const std::string_view row)
{
  if (row == "tools.move_menu.options") { return "builtin.move"; }
  if (row == "tools.rotate_menu.options") { return "builtin.rotate"; }
  if (row == "tools.scale_menu.options") { return "builtin.scale"; }
  return {};
}

inline bool empty_rmb_allows_command(const std::string_view id, const std::string_view command)
{
  return id == "context.empty.select_all" && command == "selection.select_all";
}

inline constexpr std::pair<std::string_view, std::string_view> companion_roots[] = {
    {"context.modeling_object", "context.modeling_object_menu"},
    {"context.create", "context.create_menu"},
    {"context.components", "context.component_menu"},
    {"context.modeling_vertex", "context.modeling_vertex_menu"},
    {"context.modeling_edge", "context.modeling_edge_menu"},
    {"context.modeling_face", "context.modeling_face_menu"},
    {"tools.select", "tools.select_menu"},
    {"tools.move", "tools.move_menu"},
    {"tools.rotate", "tools.rotate_menu"},
    {"tools.scale", "tools.scale_menu"},
    {"tools.select.select", "tools.select.select_menu"},
    {"tools.move.select", "tools.move.select_menu"},
    {"tools.rotate.select", "tools.rotate.select_menu"},
    {"tools.scale.select", "tools.scale.select_menu"},
    {"tools.move.snap", "tools.move.snap_menu"},
    {"context.convert", "context.convert_menu"},
};

inline bool conversion_allows_command(const std::string_view id, const std::string_view command)
{
  constexpr std::pair<std::string_view, std::string_view> entries[] = {
      {"context.convert.uv.uv", "context.convert.uv.uv"},
      {"context.convert.uv.perimeter", "context.convert.uv.perimeter"},
      {"context.convert_menu.uv_shell", "context.convert_menu.uv_shell"},
      {"context.convert.vertices.vertices", "selection.convert_vert"},
      {"context.convert.vertices.perimeter", "selection.vertex_perimeter"},
      {"context.convert.edges.edges", "selection.convert_edge"},
      {"context.convert.edges.contained", "selection.contained_edges"},
      {"context.convert.edges.contiguous", "selection.contiguous_edges"},
      {"context.convert.edges.contiguous.options", "selection.contiguous_edges.options"},
      {"context.convert.edges.perimeter", "selection.region_boundary"},
      {"context.convert.faces.faces", "selection.convert_face"},
      {"context.convert.faces.contained", "selection.contained_faces"},
      {"context.convert.faces.perimeter", "selection.face_perimeter"},
      {"context.convert.loop.loop", "selection.edge_loop"},
      {"context.convert.ring.ring", "selection.edge_ring"},
      {"context.convert.loop.delete", "selection.loop_delete"},
      {"context.convert.loop.duplicate", "selection.loop_duplicate"},
      {"context.convert.ring.split", "selection.ring_split"},
      {"context.convert.ring.collapse", "selection.ring_collapse"},
      {"context.convert.grow.grow", "selection.grow"},
      {"context.convert.grow.loop", "selection.grow_along_loop"},
      {"context.convert.shrink.shrink", "selection.shrink"},
      {"context.convert.shrink.loop", "selection.shrink_along_loop"},
      {"context.convert_menu.face_path", "selection.face_path"},
      {"context.convert_menu.shell", "selection.linked_mesh"},
      {"context.convert_menu.shell_border", "selection.boundary_loop"},
      {"context.convert_menu.border_tool", "selection.constraint_border"},
      {"context.convert_menu.boundary", "selection.component_boundary"},
      {"context.convert_menu.constraints", "select.polygon_filter"},
  };
  for (const auto &[row, allowed] : entries) {
    if (id == row && command == allowed) { return true; }
  }
  return false;
}

inline std::string_view companion_root(const std::string_view root)
{
  if (root == "context.pivot") {
    return "context.pivot_menu";
  }
  if (root == bezier_anchor_root) {
    return bezier_menu;
  }
  if (root == "tools.target_weld") {
    return "tools.target_weld_menu";
  }
  if (root == control_rmb_root) {
    return control_rmb_menu;
  }
  for (const auto &[owner, menu] : companion_roots) {
    if (root == owner) { return menu; }
  }
  return {};
}

inline std::string_view companion_owner(const std::string_view id)
{
  if (id == bezier_menu || id.starts_with("context.bezier_menu.")) {
    return bezier_menu;
  }
  if (id == "tools.target_weld_menu" || id.starts_with("tools.target_weld_menu.")) {
    return "tools.target_weld_menu";
  }
  if (id == control_rmb_menu || id.starts_with("context.control_menu.")) {
    return control_rmb_menu;
  }
  for (const auto &[owner, menu] : companion_roots) {
    if (id == menu || (id.starts_with(menu) && id.size() > menu.size() && id[menu.size()] == '.')) {
      return menu;
    }
  }
  return {};
}

inline std::string_view active_companion_root(const std::vector<std::string> &path)
{
  // Never fall back to an ancestor list. A subring can own its own settings.
  return path.empty() ? std::string_view{} : companion_root(path.back());
}

inline bool creation_workflow_indicator(const std::string_view id)
{
  return id == "context.create_menu.interactive_creation" ||
         id == "context.create_menu.exit_on_completion";
}

inline bool creation_allows_command(const std::string_view id, const std::string_view command)
{
  constexpr std::pair<std::string_view, std::string_view> entries[] = {
      {"context.create.polygon", "mesh.create_polygon"},
      {"context.create.disc", "mesh.create_disc"},
      {"context.create.sphere", "mesh.create_sphere"},
      {"context.create.torus", "mesh.create_torus"},
      {"context.create.cube", "mesh.create_cube"},
      {"context.create.cone", "mesh.create_cone"},
      {"context.create.cylinder", "mesh.create_cylinder"},
      {"context.create.plane", "mesh.create_plane"},
      {"context.create_menu.interactive_creation", "mesh.primitive_interactive"},
      {"context.create_menu.exit_on_completion", "mesh.primitive_exit"},
      {"context.create_menu.platonic", "mesh.create_platonic"},
      {"context.create_menu.pyramid", "mesh.create_pyramid"},
      {"context.create_menu.prism", "mesh.create_prism"},
      {"context.create_menu.pipe", "mesh.create_pipe"},
      {"context.create_menu.helix", "mesh.create_helix"},
      {"context.create_menu.gear", "mesh.create_gear"},
      {"context.create_menu.soccer_ball", "mesh.create_soccer_ball"},
      {"context.create_menu.super_ellipse", "mesh.create_super_ellipse"},
      {"context.create_menu.spherical_harmonics", "mesh.create_spherical_harmonics"},
      {"context.create_menu.ultra_shape", "mesh.create_ultra_shape"},
      {"context.create_menu.svg", "file.import_svg"},
      {"context.create_menu.type", "object.create_text"},
      {"context.create_menu.quad_draw", "tool.empty_poly_build"},
      { "context.create_menu.polygon_display_all.backface_culling_on", "display.backface_culling_on"},
      {"context.create_menu.polygon_display_all.backface_culling_off", "display.backface_culling_off"},
      {"context.create_menu.polygon_display_all.texture_border_edges", "mapping.all.texture_border"},
      {"context.create_menu.polygon_display_all.border_edges", "display.border_edges"},
      {"context.create_menu.polygon_display_all.face_normals", "display.face_normals"},
      {"context.create_menu.polygon_display_all.vertex_normals", "display.vertex_normals"},
      {"context.create_menu.polygon_display_all.face_centers", "display.face_centers"},
      {"context.create_menu.polygon_display_all.hidden_triangles", "display.face_triangles"},
      {"context.create_menu.polygon_display_all.vertices", "display.vertex_dots"},
      {"context.create_menu.polygon_display_all.reset", "display.reset_polygon_display"},
  };
  constexpr std::string_view suffix = ".options";
  const bool option = id.ends_with(suffix);
  if (option != command.ends_with(suffix)) {
    return false;
  }
  const std::string_view source = option ? id.substr(0, id.size() - suffix.size()) : id;
  const std::string_view body = option ? command.substr(0, command.size() - suffix.size()) : command;
  for (const auto &[row, allowed] : entries) {
    if (source == row && body == allowed) {
      return !option || allowed == "tool.empty_poly_build" ||
             allowed.starts_with("mesh.create_");
    }
  }
  return false;
}

struct ObjectMenuCommand {
  std::string_view row, command, options;
};
inline constexpr ObjectMenuCommand object_menu_commands[] = {
    {"context.modeling_object_menu.offset_loop", "tool.object_mesh_offset_loop", "tool.mesh_offset_loop.options"},
    {"context.modeling_object_menu.smooth", "object.modeling_smooth", "object.modeling_smooth_options"},
    {"context.modeling_object_menu.mirror", "object.modeling_mirror", "object.modeling_mirror_options"},
    {"context.modeling_object_menu.reduce", "object.modeling_reduce", "object.modeling_reduce_options"},
    {"context.modeling_object_menu.remesh", "object.modeling_remesh", "object.modeling_remesh_options"},
    {"context.modeling_object_menu.retopologize", "mesh.retopologize_copy", "mesh.retopologize_copy.options"},
    {"context.modeling_object_menu.cleanup", "mesh.cleanup_selection.options", ""},
    {"context.modeling_object_menu.transfer_order", "mesh.transfer_vertex_order", ""},
    {"context.modeling_object_menu.triangulate", "object.modeling_triangulate", ""},
    {"context.modeling_object_menu.quadrangulate", "object.modeling_quadrangulate", "object.modeling_quadrangulate_options"},
    {"context.modeling_object_menu.unsmooth", "mesh.object_unsmooth", "mesh.object_unsmooth.options"},
    {"context.modeling_object_menu.subdiv_proxy", "mesh.smooth_proxy", "mesh.smooth_proxy.options"},
    {"context.modeling_object_menu.project_curve", "curve.project_mesh", "curve.project_mesh.options"},
    {"context.modeling_object_menu.split_projected", "mesh.split_projected_copy", "mesh.split_projected_copy.options"},
    {"context.modeling_object_menu.crease", "tool.mesh_crease", "tool.mesh_crease.options"},
    {"context.modeling_object_menu.connect", "tool.mesh_connect", "tool.mesh_connect.options"},
    {"context.modeling_object_menu.separate", "mesh.separate_shells", ""},
    {"context.modeling_object_menu.combine", "mesh.combine_objects", "mesh.combine_objects.options"},
    {"context.modeling_object_menu.quad_draw", "tool.object_mesh_poly_build", "tool.mesh_poly_build.options"},
    {"context.modeling_object_menu.booleans.slice", "mesh.boolean_slice", "mesh.boolean_slice.options"},
    {"context.modeling_object_menu.booleans.hole_punch", "mesh.boolean_hole_punch", "mesh.boolean_hole_punch.options"},
    {"context.modeling_object_menu.booleans.cut_out", "mesh.boolean_cut_out", "mesh.boolean_cut_out.options"},
    {"context.modeling_object_menu.booleans.split_edges", "mesh.boolean_split_edges", "mesh.boolean_split_edges.options"},
    {"context.modeling_object_menu.booleans.union", "mesh.boolean_union", "mesh.boolean_union.options"},
    {"context.modeling_object_menu.booleans.difference", "mesh.boolean_difference", "mesh.boolean_difference.options"},
    {"context.modeling_object_menu.booleans.difference_reverse", "mesh.boolean_difference_reverse", "mesh.boolean_difference_reverse.options"},
    {"context.modeling_object_menu.booleans.intersection", "mesh.boolean_intersection", "mesh.boolean_intersection.options"},
    {"context.modeling_object_menu.mapping.planar_x", "mapping.object.planar_x", ""},
    {"context.modeling_object_menu.mapping.planar_y", "mapping.object.planar_y", ""},
    {"context.modeling_object_menu.mapping.planar_z", "mapping.object.planar_z", ""},
    {"context.modeling_object_menu.mapping.planar", "mapping.object.planar", "mapping.object.planar.options"},
    {"context.modeling_object_menu.mapping.cylindrical", "mapping.object.cylindrical", "mapping.object.cylindrical.options"},
    {"context.modeling_object_menu.mapping.spherical", "mapping.object.spherical", "mapping.object.spherical.options"},
    {"context.modeling_object_menu.mapping.automatic", "mapping.object.automatic", "mapping.object.automatic.options"},
    {"context.modeling_object_menu.mapping.camera", "mapping.object.camera", "mapping.object.camera.options"},
    {"context.modeling_object_menu.mapping.normal", "mapping.object.normal", "mapping.object.normal.options"},
    {"context.modeling_object_menu.polygon_display.texture_border_edges", "mapping.object.texture_border", ""},
    {"context.modeling_object_menu.polygon_display.backface_culling", "display.backface_culling", ""},
    {"context.modeling_object_menu.polygon_display.border_edges", "display.border_edges", ""},
    {"context.modeling_object_menu.polygon_display.face_normals", "display.face_normals", ""},
    {"context.modeling_object_menu.polygon_display.vertex_normals", "display.vertex_normals", ""},
    {"context.modeling_object_menu.polygon_display.face_centers", "display.face_centers", ""},
    {"context.modeling_object_menu.polygon_display.hidden_triangles", "display.face_triangles", ""},
    {"context.modeling_object_menu.polygon_display.vertices", "display.vertex_dots", ""},
    {"context.modeling_object_menu.polygon_display.reset", "display.reset_polygon_display", ""},
};

inline bool object_menu_allows_command(const std::string_view id, const std::string_view command)
{
  if (command.empty()) {
    return false;
  }
  const bool option = id.ends_with(".options");
  const auto row = option ? id.substr(0, id.size() - 8) : id;
  for (const auto &entry : object_menu_commands) {
    if (row == entry.row && command == (option ? entry.options : entry.command)) {
      return true;
    }
  }
  return false;
}

inline bool object_menu_command_registered(const std::string_view command)
{
  if (command.empty()) {
    return false;
  }
  for (const auto &entry : object_menu_commands) {
    if (command == entry.command || command == entry.options) {
      return true;
    }
  }
  return false;
}

inline bool object_menu_projection(const std::string_view command)
{
  return command == "curve.project_mesh" || command == "curve.project_mesh.options" ||
         command == "mesh.split_projected_copy" || command == "mesh.split_projected_copy.options";
}

inline bool object_menu_target_aware(const std::string_view command)
{
  return command == "mesh.object_unsmooth" || command == "mesh.object_unsmooth.options" ||
         command == "mesh.cleanup_selection.options" ||
         command == "mesh.retopologize_copy" || command == "mesh.retopologize_copy.options" ||
         command == "tool.mesh_connect" || command == "tool.mesh_connect.options" ||
         command == "tool.mesh_crease" || command == "tool.mesh_crease.options" ||
         command == "tool.mesh_offset_loop.options" || command == "tool.mesh_poly_build.options" ||
         command == "tool.object_mesh_offset_loop" || command == "tool.object_mesh_poly_build" ||
         command == "object.modeling_triangulate" || command == "object.modeling_quadrangulate" ||
         command == "object.modeling_quadrangulate_options" ||
         command == "object.modeling_smooth" || command == "object.modeling_smooth_options" ||
         command == "object.modeling_mirror" || command == "object.modeling_mirror_options" ||
         command == "object.modeling_reduce" || command == "object.modeling_reduce_options" ||
         command == "object.modeling_remesh" || command == "object.modeling_remesh_options";
}

inline int modeling_root_domain(const std::string_view root)
{
  for (int domain = 0; domain < 3; domain++) {
    if (root == modeling_roots[domain]) {
      return domain;
    }
  }
  return -1;
}

struct ModelingCommand {
  std::string_view command;
  int domains;  /* Vertex = 1, Edge = 2, Face = 4; independent of Blender enum values. */
  std::string_view option_row = {};  /* Exact suffix under the domain root for parameter cells. */
};
inline constexpr ModelingCommand modeling_commands[] = {
    {"mesh.extrude_vertex_faces", 1},
    {"mesh.extrude_vertex_faces.options", 1, ".extrude.options"},
    {"mesh.bevel_vertices.options", 1, ".bevel.options"},
    {"mesh.merge_distance.options", 1, ".merge.distance.options"},
    {"normals.average_custom.options", 1, ".normals.average.options"},
    {"normals.set_from_faces.options", 1, ".normals.from_faces.options"},
    {"mesh.bevel_edges.options", 2, ".bevel.options"},
    {"normals.harden_by_angle.options", 2, ".normals.angle.options"},
    {"mesh.poke_faces.options", 4, ".poke.options"},
    {"mesh.bevel_region_boundary", 4},
    {"mesh.bevel_region_boundary.options", 4, ".bevel.options"},
    {"mesh.wedge_face", 4},
    {"mesh.wedge_face.options", 4, ".wedge.options"},
    {"normals.reverse_propagate", 4},
    {"normals.reverse.options", 4, ".normals.reverse.options"},
    {"mesh.merge_center", 7},
    {"mesh.merge_distance", 1},
    {"mesh.average_vertices", 1},
    {"mesh.average_vertices.options", 1, ".average.options"},
    {"mesh.extrude_region.options", 6, ".extrude.options"},
    {"mesh.bevel_vertices", 1},
    {"tool.mesh_knife", 7},
    {"tool.mesh_knife.options", 7, ".knife.options"},
    {"tool.mesh_target_weld.options", 3, ".merge.target_weld.options"},
    {"tool.mesh_target_weld", 3},
    {"mesh.merge_border_edges.options", 2, ".merge.border.options"},
    {"mesh.merge_border_edges", 2},
    {"selection.paint", 7},
    {"display.vertex_normals", 1},
    {"normals.average_custom", 1},
    {"normals.rotate", 1},
    {"normals.set_from_faces", 1},
    {"mesh.collapse", 2},
    {"mesh.delete_edge_vertex", 1},
    {"mesh.flip_triangle_edge", 2},
    {"mesh.edge_rotate_cw", 2},
    {"mesh.edge_rotate_ccw", 2},
    {"mesh.bevel_edges", 2},
    {"mesh.extrude_edges", 2},
    {"mesh.dissolve_edges", 2},
    {"normals.soften_edges", 2},
    {"normals.harden_by_angle", 2},
    {"normals.harden_edges", 2},
    {"display.soft_hard_edges", 2},
    {"mesh.poke_faces", 4},
    {"mesh.extrude_region", 4},
    {"display.face_normals", 4},
    {"normals.reverse", 4},
    {"normals.conform_outside", 4},
};

inline bool modeling_root_allows_command(const std::string_view root,
                                         const std::string_view command)
{
  if (root == object_modeling_root) {
    for (const auto allowed : object_modeling_commands) {
      if (command == allowed) {
        return true;
      }
    }
    return false;
  }
  const int domain = modeling_root_domain(root);
  if (domain < 0) {
    return false;
  }
  for (const ModelingCommand &entry : modeling_commands) {
    if (entry.command == command && (entry.domains & (1 << domain))) {
      return true;
    }
  }
  return false;
}


/* Keep the object ring on its existing contract. Edit-mode parameter cells must
 * match their own radial row as well as the command's component domain. */
inline bool modeling_radial_allows_command(const std::string_view root,
                                           const std::string_view id,
                                           const std::string_view command)
{
  if (root == object_modeling_root || (!id.ends_with(".options") && !command.ends_with(".options"))) {
    return modeling_root_allows_command(root, command);
  }
  const int domain = modeling_root_domain(root);
  if (domain < 0 || !id.starts_with(root)) {
    return false;
  }
  for (const ModelingCommand &entry : modeling_commands) {
    if (!entry.option_row.empty() && entry.command == command && (entry.domains & (1 << domain)) &&
        id.substr(root.size()) == entry.option_row)
    {
      return true;
    }
  }
  return false;
}

/* Preserve UVs is a live switch, only in the three transform companion lists. */
inline std::string_view preserve_uv_parent(const std::string_view id)
{
  if (id == "tools.move_menu.preserve_uv") {
    return "tools.move_menu";
  }
  if (id == "tools.rotate_menu.preserve_uv") {
    return "tools.rotate_menu";
  }
  if (id == "tools.scale_menu.preserve_uv") {
    return "tools.scale_menu";
  }
  return {};
}

/* Fixed authored state IDs: no arbitrary disabled controls or active values. */
inline std::string_view unavailable_indicator(const std::string_view id)
{
  for (const auto &[identifier, indicator] : maya_menu_unavailable_indicators) {
    if (id == identifier) {
      return indicator;
    }
  }
  constexpr std::pair<std::string_view, std::string_view> entries[] = {
      {"tools.select.symmetry.world", "checkbox"},
      {"tools.select.select.container", "checkbox"},
      {"tools.select_menu.selection_constraints.uv_loop", "radio"},
      {"tools.move.symmetry.world", "checkbox"},
      {"tools.move.select.container", "checkbox"},
      {"tools.move_menu.preserve_children", "checkbox"},
      {"tools.move_menu.selection_constraints.uv_loop", "radio"},
      {"tools.rotate.symmetry.world", "checkbox"},
      {"tools.rotate.select.container", "checkbox"},
      {"tools.rotate_menu.preserve_children", "checkbox"},
      {"tools.rotate_menu.selection_constraints.uv_loop", "radio"},
      {"tools.scale.symmetry.world", "checkbox"},
      {"tools.scale.select.container", "checkbox"},
      {"tools.scale_menu.preserve_children", "checkbox"},
      {"tools.scale_menu.selection_constraints.uv_loop", "radio"},
      {"context.create_menu.interactive_creation", "checkbox"},
      {"context.create_menu.exit_on_completion", "checkbox"},
  };
  for (const auto &[row, style] : entries) {
    if (id == row) { return style; }
  }
  return {};
}

/* Only the canonical session UID suffix identifies a direct material pick.
 * The existing search and favorites management rows keep their fixed bindings. */
inline std::string_view component_material_uid(std::string_view id, const std::string_view command)
{
  constexpr std::string_view existing = "context.component_menu.assign_existing_material.m";
  constexpr std::string_view favorite = "context.component_menu.assign_favorite_material.m";
  if (command == "context.assign_existing_material" && id.starts_with(existing)) {
    id.remove_prefix(existing.size());
  }
  else if (command == "context.assign_favorite_material" && id.starts_with(favorite)) {
    id.remove_prefix(favorite.size());
  }
  else {
    return {};
  }
  if (id.empty() || id.front() == '0' || id.size() > 10 ||
      (id.size() == 10 && id > "4294967295") ||
      id.find_first_not_of("0123456789") != std::string_view::npos)
  {
    return {};
  }
  return id;
}

inline bool component_menu_allows_command(const std::string_view id, const std::string_view command)
{
  if (!component_material_uid(id, command).empty()) {
    return true;
  }
  constexpr std::pair<std::string_view, std::string_view> entries[] = {
      {"context.component_menu.object", "context.object_attributes"},
      {"context.component_menu.select", "context.select_target"},
      {"context.component_menu.make_live", "snap.live_target"},
      {"context.component_menu.dg_traversal.nodes", "context.modifier_links"},
      {"context.component_menu.inputs.select_all", "context.select_modifier_inputs"},
      {"context.component_menu.inputs.enable_all", "context.enable_modifier_inputs"},
      {"context.component_menu.inputs.disable_all", "context.disable_modifier_inputs"},
      {"context.component_menu.outputs.select_all", "context.select_modifier_outputs"},
      {"context.component_menu.outputs.enable_all", "context.enable_modifier_outputs"},
      {"context.component_menu.outputs.disable_all", "context.disable_modifier_outputs"},
      {"context.component_menu.inputs.nodes", "context.modifier_inputs"},
      {"context.component_menu.outputs.nodes", "context.modifier_outputs"},
      {"context.component_menu.inputs.all", "context.modifier_input_table"},
      {"context.component_menu.outputs.all", "context.modifier_output_table"},
      {"context.component_menu.paint.select", "selection.paint"},
      {"context.component_menu.paint.3d", "context.object.paint_3d"},
      {"context.component_menu.paint.attributes", "context.paint_color_attribute"},
      {"context.component_menu.metadata.edit", "context.mesh_attributes"},
      {"context.component_menu.metadata.visualize", "context.attribute_distribution"},
      {"context.component_menu.metadata.stream.data", "context.attribute_values"},
      {"context.component_menu.actions.bounds", "context.object.bounds"},
      {"context.component_menu.uv_sets.linking", "context.uv_links"},
      {"context.component_menu.uv_sets.editor", "context.uv_set_editor"},
      {"context.component_menu.uv_sets.data", "context.choose_uv_set"},
      {"context.component_menu.color_sets.editor", "context.color_editor"},
      {"context.component_menu.color_sets.data", "context.color_sets"},
      {"context.component_menu.time_editor.select_clip.exclude_parent.exact",
       "context.object.time_editor.select_clip.exclude_parent.exact"},
      {"context.component_menu.time_editor.select_clip.exclude_parent.all",
       "context.object.time_editor.select_clip.exclude_parent.all"},
      {"context.component_menu.time_editor.select_clip.exclude_parent.any",
       "context.object.time_editor.select_clip.exclude_parent.any"},
      {"context.component_menu.time_editor.select_clip.exclude_parent.none",
       "context.object.time_editor.select_clip.exclude_parent.none"},
      {"context.component_menu.time_editor.select_clip.include_parent.exact",
       "context.object.time_editor.select_clip.include_parent.exact"},
      {"context.component_menu.time_editor.select_clip.include_parent.all",
       "context.object.time_editor.select_clip.include_parent.all"},
      {"context.component_menu.time_editor.select_clip.include_parent.any",
       "context.object.time_editor.select_clip.include_parent.any"},
      {"context.component_menu.time_editor.select_clip.include_parent.none",
       "context.object.time_editor.select_clip.include_parent.none"},
      {"context.component_menu.material_attributes", "context.material_attributes"},
      {"context.component_menu.scene_assembly.data", "context.collection_instances"},
      {"context.component_menu.assign_new_material.new", "context.assign_new_material"},
      {"context.component_menu.assign_new_material.plugins", "context.assign_surface_material"},
      {"context.component_menu.assign_favorite_material.data", "context.assign_favorite_material"},
      {"context.component_menu.assign_favorite_material.manage", "context.material_favorites"},
      {"context.component_menu.assign_existing_material.data", "context.assign_existing_material"},
      {"context.component_menu.select_all", "selection.select_all"},
      {"context.component_menu.deselect_all", "selection.clear"},
      {"context.component_menu.select_hierarchy", "selection.hierarchy"},
      {"context.component_menu.invert_selection", "selection.invert"},
      {"context.component_menu.select_similar", "selection.similar"},
      {"context.component_menu.select_similar.options", "selection.similar.options"},
      {"context.component_menu.actions.template", "display.template"},
      {"context.component_menu.actions.untemplate", "display.untemplate"},
      {"context.component_menu.actions.unparent", "edit.unparent"},
  };
  for (const auto &[row, allowed] : entries) {
    if (id == row && command == allowed) { return true; }
  }
  return false;
}

inline bool component_captured_selection(const std::string_view command)
{
  return command == "context.select_target" || command == "selection.hierarchy";
}

inline bool component_menu_selection_wide(const std::string_view command)
{
  return command == "selection.select_all" || command == "selection.clear" ||
         command == "selection.invert" || command == "selection.similar" ||
         command == "selection.similar.options";
}

/* Face projections belong exclusively to the list accompanying the face marking menu. */
inline constexpr std::string_view face_mapping_menu = "context.modeling_face_menu.mapping";

inline bool face_mapping_allows_command(std::string_view id, std::string_view command)
{
  constexpr std::string_view row_prefix = "context.modeling_face_menu.mapping.";
  constexpr std::string_view command_prefix = "mapping.face.";
  if (!id.starts_with(row_prefix) || !command.starts_with(command_prefix)) {
    return false;
  }
  id.remove_prefix(row_prefix.size());
  command.remove_prefix(command_prefix.size());
  if (id != command) {
    return false;
  }
  if (id == "planar_x" || id == "planar_y" || id == "planar_z") {
    return true;
  }
  constexpr std::string_view option = ".options";
  if (id.ends_with(option)) {
    id.remove_suffix(option.size());
  }
  return id == "planar" || id == "cylindrical" || id == "spherical" || id == "automatic" ||
         id == "camera" || id == "normal";
}

inline bool modeling_menu_allows_command(const std::string_view root,
                                         const std::string_view id,
                                         const std::string_view command)
{
  if (command.starts_with("mapping.face.")) {
    return root == "context.modeling_face" && face_mapping_allows_command(id, command);
  }
  struct Entry { std::string_view root, row, command; };
  constexpr Entry entries[] = {
      {"context.modeling_vertex", "context.modeling_vertex_menu.connect_components", "mesh.connect_path"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.connect_components.options", "mesh.connect_path.options"},
      {"context.modeling_edge", "context.modeling_edge_menu.connect_components.options", "mesh.connect_path.options"},
      {"context.modeling_face", "context.modeling_face_menu.connect_components.options", "mesh.connect_path.options"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.apply_color.options", "color.set_value.options"},
      {"context.modeling_face", "context.modeling_face_menu.extract.options", "mesh.extract_faces.options"},
      {"context.modeling_face", "context.modeling_face_menu.duplicate.options", "mesh.duplicate_faces.options"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.polygon_display.vertices", "display.vertex_dots"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.circularize.options", "mesh.circularize.options"},
      {"context.modeling_edge", "context.modeling_edge_menu.connect_components", "mesh.connect_components"},
      {"context.modeling_edge", "context.modeling_edge_menu.edge_flow.options", "mesh.edge_flow.options"},
      {"context.modeling_edge", "context.modeling_edge_menu.circularize.options", "mesh.circularize.options"},
      {"context.modeling_edge", "context.modeling_edge_menu.subdivide.options", "mesh.subdivide.options"},
      {"context.modeling_edge", "context.modeling_edge_menu.bridge.options", "mesh.bridge.options"},
      {"context.modeling_face", "context.modeling_face_menu.connect_components", "mesh.connect_components"},
      {"context.modeling_face", "context.modeling_face_menu.invisible", "mesh.subdiv_hole_copy"},
      {"context.modeling_face", "context.modeling_face_menu.invisible.options", "mesh.subdiv_hole_copy.options"},
      {"context.modeling_face", "context.modeling_face_menu.smooth.options", "mesh.smooth_subdivide.options"},
      {"context.modeling_face", "context.modeling_face_menu.circularize.options", "mesh.circularize.options"},
      {"context.modeling_face", "context.modeling_face_menu.subdivide.options", "mesh.subdivide.options"},
      {"context.modeling_face", "context.modeling_face_menu.quadrangulate.options", "mesh.quadrangulate.options"},
      {"context.modeling_face", "context.modeling_face_menu.reduce.options", "mesh.reduce.options"},
      {"context.modeling_face", "context.modeling_face_menu.bridge", "mesh.bridge_faces"},
      {"context.modeling_face", "context.modeling_face_menu.bridge.options", "mesh.bridge_faces.options"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.reorder", "mesh.reorder_vertices"},
      {"context.modeling_edge", "context.modeling_edge_menu.insert_loop.options", "tool.mesh_loopcut.options"},
      {"context.modeling_edge", "context.modeling_edge_menu.offset_loop.options", "tool.mesh_offset_loop.options"},
      {"context.modeling_edge", "context.modeling_edge_menu.slide.options", "tool.mesh_edge_slide.options"},
      {"context.modeling_face", "context.modeling_face_menu.target_weld.options", "tool.mesh_target_weld.options"},
      {"context.modeling_face", "context.modeling_face_menu.remesh", "mesh.remesh_faces"},
      {"context.modeling_face", "context.modeling_face_menu.remesh.options", "mesh.remesh_faces.options"},
      {"context.modeling_face", "context.modeling_face_menu.mirror", "mesh.mirror_faces"},
      {"context.modeling_face", "context.modeling_face_menu.mirror.options", "mesh.mirror_faces.options"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.transform", "mesh.transform_components"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.transform.options", "mesh.transform_components.options"},
      {"context.modeling_edge", "context.modeling_edge_menu.transform", "mesh.transform_components"},
      {"context.modeling_edge", "context.modeling_edge_menu.transform.options", "mesh.transform_components.options"},
      {"context.modeling_face", "context.modeling_face_menu.transform", "mesh.transform_components"},
      {"context.modeling_face", "context.modeling_face_menu.transform.options", "mesh.transform_components.options"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.arrange", "mesh.arrange_vertices"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.match_pairs", "mesh.match_vertex_pairs"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.connect_tool", "tool.mesh_connect"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.connect_tool.options", "tool.mesh_connect.options"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.crease.options", "mesh.interactive_crease_vertices.options"},
      {"context.modeling_edge", "context.modeling_edge_menu.connect_tool", "tool.mesh_connect"},
      {"context.modeling_edge", "context.modeling_edge_menu.connect_tool.options", "tool.mesh_connect.options"},
      {"context.modeling_edge", "context.modeling_edge_menu.crease.options", "mesh.interactive_crease_edges.options"},
      {"context.modeling_face", "context.modeling_face_menu.connect_tool", "tool.mesh_connect"},
      {"context.modeling_face", "context.modeling_face_menu.connect_tool.options", "tool.mesh_connect.options"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.crease", "mesh.interactive_crease_vertices"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.detach", "mesh.detach_selection"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.circularize", "mesh.circularize"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.apply_color", "color.set_value"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.polygon_display.backface_culling", "display.backface_culling"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.polygon_display.normals", "display.vertex_normals"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.polygon_display.numbers", "display.component_indices"},
      {"context.modeling_vertex", "context.modeling_vertex_menu.polygon_display.reset", "display.reset_polygon_display"},
      {"context.modeling_edge", "context.modeling_edge_menu.smart_bevel", "mesh.smart_bevel"},
      {"context.modeling_edge", "context.modeling_edge_menu.crease", "mesh.interactive_crease_edges"},
      {"context.modeling_edge", "context.modeling_edge_menu.offset_loop", "tool.mesh_offset_loop"},
      {"context.modeling_edge", "context.modeling_edge_menu.insert_loop", "tool.mesh_loopcut"},
      {"context.modeling_edge", "context.modeling_edge_menu.slide", "tool.mesh_edge_slide"},
      {"context.modeling_edge", "context.modeling_edge_menu.circularize", "mesh.circularize"},
      {"context.modeling_edge", "context.modeling_edge_menu.edge_flow", "mesh.edge_flow"},
      {"context.modeling_edge", "context.modeling_edge_menu.subdivide", "mesh.subdivide"},
      {"context.modeling_edge", "context.modeling_edge_menu.bridge", "mesh.bridge"},
      {"context.modeling_edge", "context.modeling_edge_menu.fill_hole", "mesh.fill_holes"},
      {"context.modeling_edge", "context.modeling_edge_menu.detach", "mesh.edge_split"},
      {"context.modeling_edge", "context.modeling_edge_menu.polygon_display.backface_culling", "display.backface_culling"},
      {"context.modeling_edge", "context.modeling_edge_menu.polygon_display.texture_border", "mapping.edge.texture_border"},
      {"context.modeling_edge", "context.modeling_edge_menu.polygon_display.border", "display.border_edges"},
      {"context.modeling_edge", "context.modeling_edge_menu.polygon_display.hidden_triangles", "display.face_triangles"},
      {"context.modeling_edge", "context.modeling_edge_menu.polygon_display.soft_edges", "display.soft_hard_edges"},
      {"context.modeling_edge", "context.modeling_edge_menu.polygon_display.reset", "display.reset_polygon_display"},
      {"context.modeling_face", "context.modeling_face_menu.smart_extrude", "mesh.smart_extrude"},
      {"context.modeling_face", "context.modeling_face_menu.smooth", "mesh.smooth_subdivide"},
      {"context.modeling_face", "context.modeling_face_menu.subdivide", "mesh.subdivide"},
      {"context.modeling_face", "context.modeling_face_menu.circularize", "mesh.circularize"},
      {"context.modeling_face", "context.modeling_face_menu.detach", "mesh.detach_selection"},
      {"context.modeling_face", "context.modeling_face_menu.triangulate", "mesh.triangulate"},
      {"context.modeling_face", "context.modeling_face_menu.quadrangulate", "mesh.quadrangulate"},
      {"context.modeling_face", "context.modeling_face_menu.reduce", "mesh.reduce"},
      {"context.modeling_face", "context.modeling_face_menu.extract", "mesh.extract_faces"},
      {"context.modeling_face", "context.modeling_face_menu.duplicate", "mesh.duplicate_faces"},
      {"context.modeling_face", "context.modeling_face_menu.target_weld", "tool.mesh_target_weld"},
      {"context.modeling_face", "context.modeling_face_menu.polygon_display.backface_culling", "display.backface_culling"},
      {"context.modeling_face", "context.modeling_face_menu.polygon_display.centers", "display.face_centers"},
      {"context.modeling_face", "context.modeling_face_menu.polygon_display.normals", "display.face_normals"},
      {"context.modeling_face", "context.modeling_face_menu.polygon_display.numbers", "display.component_indices"},
      {"context.modeling_face", "context.modeling_face_menu.polygon_display.hidden_triangles", "display.face_triangles"},
      {"context.modeling_face", "context.modeling_face_menu.polygon_display.reset", "display.reset_polygon_display"},
  };
  for (const auto &entry : entries) {
    if (root == entry.root && id == entry.row && command == entry.command) { return true; }
  }
  return false;
}

}  // namespace blender::axismeld
