/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#include <unordered_map>

#include "AXM_hotbox_menu.hh"
#include "AXM_context_modeling.hh"
#include "testing/testing.h"

namespace blender::axismeld {
#define AXISMELD_JSON_FIXTURE_ONLY
#include "hotbox_menu_fixture.hh"
#undef AXISMELD_JSON_FIXTURE_ONLY
bool parse_menu_snapshot(std::string_view json, MenuSnapshot &out, std::string &error);

static std::string menu(const std::string &id, const std::string &children = "")
{
  return "{\"id\":\"" + id +
         "\",\"kind\":\"menu\",\"label\":\"Menu\",\"command\":\"\",\"enabled\":true,"
         "\"reason\":\"\",\"children\":[" +
         children + "]}";
}

static std::string snapshot(const std::string &child = "")
{
  return R"({"schema_version":1,"generation":7,"settings":{"style":"rows","transparency":25,"rows":["common","pane","modeling"],"center_buttons":{"LEFTMOUSE":null,"MIDDLEMOUSE":"views","RIGHTMOUSE":"views"}},"menus":[)" +
         menu("common", child) + "," + menu("pane") + "," + menu("center", menu("views")) + "," +
         menu("modeling") + "]}";
}

static std::string replace(std::string input, const std::string &from, const std::string &to)
{
  const size_t index = input.find(from);
  EXPECT_NE(index, std::string::npos);
  input.replace(index, from.size(), to);
  return input;
}

TEST(hotbox_model, SnapCompanionIsCompleteAndReadonlyWithExactIdentity)
{
  const std::string relative = R"json({"id":"tools.move.snap_menu.relative","kind":"command","label":"Relative Increment (Shared)","command":"tool_snap.increment","enabled":true,"reason":"","indicator":"radio","checked":true,"children":[]})json";
  const std::string grid = R"({"id":"tools.move.snap_menu.view_grid","kind":"command","label":"Snap to Grid","command":"tool_snap.view_grid","enabled":true,"reason":"","indicator":"checkbox","checked":false,"children":[]})";
  const std::string state = R"({"id":"tools.move_menu.preserve_children","kind":"disabled","label":"Preserve Children","command":"","enabled":false,"reason":"Unavailable","indicator":"checkbox","checked":false,"children":[]})";
  std::string prefix = snapshot();
  for (const std::string id : {"context.modeling_object_menu", "context.create_menu",
                               "context.component_menu", "context.modeling_vertex_menu",
                               "context.modeling_edge_menu", "context.modeling_face_menu",
                               "tools.select_menu", "tools.move_menu", "tools.rotate_menu",
                               "tools.scale_menu", "tools.select.select_menu",
                               "tools.move.select_menu", "tools.rotate.select_menu",
                               "tools.scale.select_menu"}) {
    const std::string root = menu(id, id == "tools.move_menu" ? state : "");
    const std::string list = replace(root, "\"children\":", "\"presentation\":\"list\",\"children\":");
    prefix.insert(prefix.size() - 2, "," + list);
  }
  const auto complete = [&](const std::string &leaf) {
    std::string result = prefix;
    const std::string list = replace(menu("tools.move.snap_menu", leaf),
                                     "\"children\":", "\"presentation\":\"list\",\"children\":");
    result.insert(result.size() - 2, "," + list);
    return result;
  };
  MenuSnapshot out{};
  std::string error;
  const std::string valid = complete(relative + "," + grid);
  ASSERT_TRUE(parse_menu_snapshot(valid, out, error)) << error;
  EXPECT_EQ(out.menus.size(), 19);
  EXPECT_EQ(active_companion_root({"tools.move", "tools.move.snap"}), "tools.move.snap_menu");
  EXPECT_EQ(active_companion_root({"tools.move"}), "tools.move_menu");
  EXPECT_EQ(companion_owner("tools.move.snap_menu.relative"), "tools.move.snap_menu");
  for (const std::string &bad : {
           replace(state, "tools.move_menu.preserve_children", "tools.move_menu.unknown"),
           replace(state, "checkbox", "radio"),
           replace(state, "\"checked\":false", "\"checked\":true"),
           replace(state, "\"enabled\":false", "\"enabled\":true"),
           replace(state, "\"command\":\"\"", "\"command\":\"selection.clear\"")}) {
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(replace(valid, state, bad), out, error));
    EXPECT_EQ(out.generation, 99);
  }
  for (const std::string &bad : {
           replace(grid, "tools.move.snap_menu.view_grid", "tools.move.snap.view_grid"),
           replace(grid, "tools.move.snap_menu.view_grid", "tools.move.snap_menu.unknown"),
           replace(grid, "tool_snap.view_grid", "tool_snap.view_curve"),
           replace(grid, "checkbox", "radio"),
           replace(state, "tools.move_menu.preserve_children", "tools.move.snap_menu.relative")}) {
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(complete(bad), out, error));
    EXPECT_EQ(out.generation, 99);
  }
}

TEST(hotbox_model, IndependentOptionLeafHasOneExactParentAndNoGrandchildren)
{
  const std::string option = R"({"id":"action.options","kind":"command","label":"Options","command":"mesh.quad_remesh","enabled":true,"reason":"","children":[]})";
  const std::string row = R"({"id":"action","kind":"disabled","label":"Action","command":"","enabled":false,"reason":"Unavailable","children":[)" + option + "]}";
  MenuSnapshot out{};
  std::string error;
  ASSERT_TRUE(parse_menu_snapshot(snapshot(row), out, error)) << error;
  EXPECT_TRUE(out.menus[0].children[0].children[0].enabled);
  for (const std::string &bad : {replace(row, "action.options", "other.options"),
                                 replace(row, option, option + "," + option),
                                 replace(row, "\"label\":\"Options\"", "\"label\":\"Options\",\"direction\":\"E\""),
                                 replace(row, option, menu("action.options")),
                                 replace(row, "\"kind\":\"disabled\"", "\"kind\":\"separator\""),
                                 replace(row, "\"children\":[]", "\"children\":[" + replace(option, "action.options", "action.options.options") + "]")}) {
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(snapshot(bad), out, error));
    EXPECT_EQ(out.generation, 99);
  }
}

TEST(hotbox_model, KeyAndPanelEntriesKeepTheirSourceAndOptionRules)
{
  MenuSnapshot out{};
  std::string error;
  const auto command = [](const std::string &id, const std::string &key, const bool option) {
    std::string children = option ?
        R"({"id":")" + id +
            R"(.options","kind":"disabled","label":"Options","enabled":false,"reason":"Unavailable","children":[],"command":""})" :
        "";
    if (option && key.starts_with("edit.")) {
      children = replace(children, R"("kind":"disabled")", R"("kind":"command")");
      children = replace(children, R"("command":"")", R"("command":")" + key + R"(.options")");
    }
    return R"({"id":")" + id +
           R"(","kind":"command","label":"Action","enabled":true,"reason":"","children":[)" +
           children + R"(],"command":")" + key + R"("})";
  };
  for (const std::string name : {"cut_keys", "copy_keys", "delete_keys"}) {
    const std::string parent = "maya.common.edit.keys";
    const std::string id = parent + "." + name;
    const std::string key = "edit." + name;
    const std::string valid = snapshot(menu(parent, command(id, key, true)));
    ASSERT_TRUE(parse_menu_snapshot(valid, out, error)) << name << error;
    EXPECT_FALSE(out.menus[0].children[0].children[0].children[0].enabled);
    EXPECT_FALSE(parse_menu_snapshot(replace(valid, key + ".options", "edit.snap_keys.options"),
                                     out, error));
    const std::string placeholder = replace(
        valid, R"("kind":"command","label":"Options")", R"("kind":"disabled","label":"Options")");
    EXPECT_FALSE(parse_menu_snapshot(replace(placeholder, key + ".options", ""), out, error));
    EXPECT_TRUE(hotbox_command_closes(key));
    EXPECT_FALSE(parse_menu_snapshot(snapshot(command(id, key, true)), out, error));
    EXPECT_FALSE(parse_menu_snapshot(snapshot(menu(parent, command(id, key, false))), out, error));
  }
  for (const std::string name : {"uv_editor", "trax_editor"}) {
    const std::string parent = "maya.pane.panels.panel";
    const std::string id = parent + "." + name;
    const std::string key = "panel." + name;
    ASSERT_TRUE(parse_menu_snapshot(snapshot(menu(parent, command(id, key, false))), out, error))
        << name << error;
    EXPECT_TRUE(hotbox_command_closes(key));
    EXPECT_FALSE(parse_menu_snapshot(snapshot(command(id, key, false)), out, error));
    EXPECT_FALSE(parse_menu_snapshot(snapshot(menu(parent, command(id, key, true))), out, error));
  }
}

TEST(hotbox_model, WorkspaceCommandsBelongToOneRowAndCloseBeforeDispatch)
{
  MenuSnapshot out{};
  std::string error;
  const auto leaf = [](const std::string &id, const std::string &name) {
    return R"({"id":"maya.common.windows.workspaces.)" + id +
           R"(","kind":"command","label":"Workspace","enabled":true,"reason":"","children":[],"command":"workspace.)" +
           name + R"("})";
  };
  const auto workspace = [](const std::string &entry) {
    return snapshot(menu("common.windows", menu("maya.common.windows.workspaces", entry)));
  };
  for (const std::string name : {"general",
                                   "modeling_standard",
                                   "uv_editing",
                                   "rigging",
                                   "animation",
                                   "fx",
                                   "rendering_standard",
                                   "disable_docking_undocking",
                                   "reset_current_workspace_to_factory_default",
                                   "import_workspace_files",
                                   "export_workspace_file",
                                   "save_current_workspace_as",
                                   "delete_current_workspace"}) {
    ASSERT_TRUE(parse_menu_snapshot(workspace(leaf(name, name)), out, error)) << name << error;
    EXPECT_FALSE(parse_menu_snapshot(snapshot(leaf(name, name)), out, error));
    EXPECT_TRUE(hotbox_command_closes("workspace." + name));
    EXPECT_FALSE(parse_menu_snapshot(workspace(leaf("other", name)), out, error));
  }
  EXPECT_FALSE(parse_menu_snapshot(workspace(leaf("delete_current_workspace", "general")),
                                   out,
                                   error));
}

TEST(hotbox_model, SetLaunchersAreExactAndCloseBeforeDispatch)
{
  MenuSnapshot out{};
  std::string error;
  const auto leaf = [](const std::string &command) {
    return R"({"id":"set.action","kind":"command","label":"Sets","enabled":true,"reason":"","children":[],"command":")" +
           command + R"("})";
  };
  for (const char *command : {"sets.quick_create", "sets.quick_select", "sets.editor"}) {
    ASSERT_TRUE(parse_menu_snapshot(snapshot(leaf(command)), out, error)) << command << error;
    EXPECT_TRUE(hotbox_command_closes(command));
  }
  for (const char *command : {"sets", "sets.quick_select.group", "sets.quick_create.extra",
                              "sets.editor.extra", "object.axismeld_set_editor", "pose.selection_set_select"}) {
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(snapshot(leaf(command)), out, error)) << command;
    EXPECT_EQ(out.generation, 99);
  }
}

TEST(hotbox_model, AutoLoadOptionsAcceptOnlyRegisteredViewportCommands)
{
  MenuSnapshot out{};
  std::string error;
  const auto leaf = [](const std::string &command) {
    return R"({"id":"isolate.option","kind":"command","label":"Load","enabled":true,"reason":"","children":[],"indicator":"checkbox","checked":true,"command":")" +
           command + R"("})";
  };
  for (const char *command : {"display.isolate_auto_new", "display.isolate_auto_selected"}) {
    ASSERT_TRUE(parse_menu_snapshot(snapshot(leaf(command)), out, error)) << command << error;
    EXPECT_TRUE(out.menus[0].children[0].checked);
    EXPECT_EQ(out.menus[0].children[0].indicator, "checkbox");
    EXPECT_EQ(out.menus[0].children[0].command, command);
  }
  for (const char *command : {"display.isolate_auto", "display.isolate_auto_new.all",
                              "display.isolate_auto_selected.extra", "view3d.localview"}) {
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(snapshot(leaf(command)), out, error)) << command;
    EXPECT_EQ(out.generation, 99);
  }
}

TEST(hotbox_model, OnlyReviewedFileSelectorsAreAdmittedAndCloseBeforeDispatch)
{
  MenuSnapshot out{};
  std::string error;
  const auto leaf = [](const std::string &id,
                       const std::string &command,
                       const std::string &children = "") {
    return R"({"id":"maya.common.file.)" + id +
           R"(","kind":"command","label":"File","enabled":true,"reason":"","children":[)" +
           children + R"(],"command":")" + command + R"("})";
  };
  const auto file = [](const std::string &entry) {
    return snapshot(menu("common.file", entry));
  };
  const std::pair<std::string, std::string> paired[] = {
      {"new_scene", "file.new_scene"},
      {"open_scene", "file.open"},
      {"save_scene", "file.save"},
      {"save_scene_as", "file.save_as"},
      {"archive_scene", "file.archive_scene"},
      {"import", "file.import"},
      {"export_all", "file.export"},
      {"export_selection", "file.export_selection"},
      {"optimize_scene_size", "file.cleanup"},
      {"create_reference", "file.create_reference"},
  };
  for (const auto &[id, command] : paired) {
    const std::string option = leaf(id + ".options", command + ".options");
    const std::string body = leaf(id, command, option);
    ASSERT_TRUE(parse_menu_snapshot(file(body), out, error)) << command << error;
    EXPECT_TRUE(hotbox_command_closes(command));
    EXPECT_TRUE(hotbox_command_closes(command + ".options"));
    EXPECT_FALSE(parse_menu_snapshot(snapshot(body), out, error));
    EXPECT_FALSE(parse_menu_snapshot(file(leaf(id, command)), out, error));
    EXPECT_FALSE(parse_menu_snapshot(file(leaf(id, command, leaf(id + ".options", command))),
                                     out,
                                     error));
  }
  for (const char *command : {"file.new", "file.revert", "file.save", "file.import",
                              "file.open.extra", "wm.open_mainfile", "wm.save_as_mainfile",
                              "wm.window_new"}) {
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(file(leaf("open_scene", command,
                                               leaf("open_scene.options", "file.open.options"))),
                                     out,
                                     error))
        << command;
    EXPECT_EQ(out.generation, 99);
  }
}

TEST(hotbox_model, ObjectCompanionIsTheOnlyOptionalFifthRootAndActionAdmissionIsExact)
{
  const std::string companion = replace(menu("context.modeling_object_menu"),
                                        "\"kind\":\"menu\"", "\"kind\":\"menu\",\"presentation\":\"list\"");
  const auto fifth = [&](const std::string &root) {
    auto json = snapshot();
    json.insert(json.size() - 2, "," + root);
    return json;
  };
  MenuSnapshot out{};
  std::string error;
  ASSERT_TRUE(parse_menu_snapshot(fifth(companion), out, error)) << error;
  EXPECT_EQ(out.menus.size(), 5);
  EXPECT_FALSE(parse_menu_snapshot(fifth(replace(companion, "context.modeling_object_menu", "context.any_menu")), out, error));
  EXPECT_FALSE(parse_menu_snapshot(fifth(replace(companion, "\"list\"", "\"radial\"")), out, error));
  const auto action = [](const std::string &command) {
    return R"({"id":"action","kind":"command","label":"Action","command":")" + command +
           R"(","enabled":true,"reason":"","children":[]})";
  };
  for (const auto command : {"object.modeling_smooth", "object.modeling_smooth_options",
                             "object.modeling_mirror", "object.modeling_mirror_options",
                             "object.modeling_reduce", "object.modeling_reduce_options",
                             "object.modeling_remesh", "object.modeling_remesh_options",
                             "tool.object_mesh_offset_loop"}) {
    EXPECT_TRUE(parse_menu_snapshot(snapshot(action(command)), out, error)) << command << error;
  }
  for (const auto command : {"object.modeling_eval", "object.modeling_smooth.extra", "object.modeling_smooth_options_extra"}) {
    EXPECT_FALSE(parse_menu_snapshot(snapshot(action(command)), out, error)) << command;
  }
}

TEST(hotbox_model, ExpandedToolTreeRetainsBoundedAtomicParsing)
{
  MenuSnapshot out{};
  std::string error, children;
  for (int i = 0; i < 800; i++) {
    children += (i ? "," : "") + menu("entry" + std::to_string(i));
  }
  ASSERT_TRUE(parse_menu_snapshot(snapshot(children), out, error));
  for (int i = 800; i < 4092; i++) {
    children += "," + menu("entry" + std::to_string(i));
  }
  EXPECT_FALSE(parse_menu_snapshot(snapshot(children), out, error));
  EXPECT_EQ(out.generation, 7);
  EXPECT_EQ(out.menus.front().children.size(), 800);
}

TEST(hotbox_model, ViewportAndWindowActionsKeepTheirExactMenuParents)
{
  MenuSnapshot out{};
  std::string error;
  struct Entry {
    const char *parent;
    const char *id;
    const char *command;
  };
  const Entry entries[] = {
      {"common.windows", "maya.common.windows.home", "window.home"},
      {"common.windows", "maya.common.windows.minimize_application", "window.minimize_application"},
      {"maya.common.windows.animation_editors", "maya.common.windows.animation_editors.expression_editor",
       "window.drivers"},
      {"maya.common.windows.animation_editors", "maya.common.windows.animation_editors.quick_rig",
       "window.quick_rig"},
      {"maya.common.windows.animation_editors", "maya.common.windows.animation_editors.humanik",
       "window.ik_editor"},
      {"maya.common.windows.rendering_editors", "maya.common.windows.rendering_editors.light_editor",
       "window.light_editor"},
      {"maya.common.windows.rendering_editors", "maya.common.windows.rendering_editors.render_setup",
       "window.render_layers"},
      {"maya.common.create.cameras", "maya.common.create.cameras.stereo_camera", "create.stereo_camera"},
      {"maya.pane.panels.stereo", "maya.pane.panels.stereo.create_stereo_camera",
       "panel.create_stereo_camera"},
      {"maya.pane.panels.perspective", "maya.pane.panels.perspective.new", "panel.new_perspective"},
      {"maya.pane.panels.orthographic.new", "maya.pane.panels.orthographic.new.left", "panel.new_left"},
      {"pane.view", "maya.pane.view.lock_camera", "view.lock_camera"},
      {"pane.shading", "maya.pane.shading.flat_shade_all", "view.flat_shade_all"},
      {"pane.shading", "maya.pane.shading.x_ray_active_components", "view.x_ray_active_components"},
      {"pane.shading", "maya.pane.shading.cycle_rig_display_mode", "view.cycle_rig_display"},
      {"pane.shading", "maya.pane.shading.smooth_wireframe", "view.smooth_wireframe"},
  };
  for (const auto &[parent, id, command] : entries) {
    const auto leaf = std::string(R"({"id":")") + id +
                      R"(","kind":"command","label":"Action","enabled":true,"reason":"","children":[],)" +
                      R"("command":")" + command + R"("})";
    ASSERT_TRUE(parse_menu_snapshot(snapshot(menu(parent, leaf)), out, error)) << command << error;
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(snapshot(menu("other", leaf)), out, error)) << command;
    EXPECT_FALSE(parse_menu_snapshot(snapshot(menu(parent, replace(leaf, id, "wrong"))), out, error))
        << command;
    EXPECT_EQ(out.generation, 99);
  }
}

TEST(hotbox_model, ModelingCommandsAndReadOnlyIndicatorsRemainExplicit)
{
  const char *registered[] = {
#include "../view3d_axismeld_modeling_commands.inc"
  };
  MenuSnapshot out{};
  std::string error;
  const auto leaf = [](const std::string &command) {
    return R"({"id":"action","kind":"command","label":"Action","enabled":true,"reason":"","children":[],"command":")" +
           command + R"(","indicator":"radio","checked":false})";
  };
  const std::unordered_map<std::string, std::pair<std::string, std::string>> create_options = {
      {"object.create_camera.options", {"create.camera", "maya.common.create.cameras.camera"}},
      {"object.create_light_sun.options", {"create.light_sun", "maya.common.create.lights.directional_light"}},
      {"object.create_light_point.options", {"create.light_point", "maya.common.create.lights.point_light"}},
      {"object.create_light_spot.options", {"create.light_spot", "maya.common.create.lights.spot_light"}},
      {"object.create_light_area.options", {"create.light_area", "maya.common.create.lights.area_light"}},
  };
  int tested_options = 0;
  for (const auto *command : registered) {
    if (const auto it = create_options.find(command); it != create_options.end()) {
      const auto &[body, row] = it->second;
      const std::string parent = row.substr(0, row.rfind('.'));
      const auto action = replace(leaf(body), "action", row);
      const auto option = replace(leaf(command), "action", row + ".options");
      const auto nested = replace(action, "[]", "[" + option + "]");
      ASSERT_FALSE(parse_menu_snapshot(snapshot(leaf(command)), out, error)) << command;
      ASSERT_TRUE(parse_menu_snapshot(snapshot(menu(parent, nested)), out, error)) << command << error;
      EXPECT_FALSE(parse_menu_snapshot(snapshot(menu(parent, action)), out, error)) << command;
      tested_options++;
      continue;
    }
    ASSERT_TRUE(parse_menu_snapshot(snapshot(leaf(command)), out, error)) << command << error;
    EXPECT_EQ(menu_radio_state(out, out.menus[0].children[0]), MenuRadioState::Unselected);
  }
  EXPECT_EQ(tested_options, create_options.size());
  const std::string valid = leaf(registered[0]);
  for (const auto &bad : {leaf("modeling.execute_arbitrary"),
                          replace(valid, "\"checked\":false", "\"checked\":0"),
                          replace(valid, "\"radio\"", "\"operator_path\""),
                          replace(valid, "\"command\",\"label\"", "\"menu\",\"label\"")})
  {
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(snapshot(bad), out, error));
    EXPECT_EQ(out.generation, 99);
  }
  ASSERT_TRUE(parse_menu_snapshot(snapshot(replace(valid, "\"checked\":false", "\"checked\":true")), out, error));
  EXPECT_EQ(menu_radio_state(out, out.menus[0].children[0]), MenuRadioState::Selected);
}

TEST(hotbox_model, ObjectToolCatalogLeavesAreExplicitAndUnknownToolsAreRejectedAtomically)
{
  MenuSnapshot out{};
  std::string error;
  const auto leaf = [](const std::string &command, const std::string &direction) {
    return "{\"id\":\"" + command +
           "\",\"kind\":\"command\",\"label\":\"Object Tool\",\"command\":\"" + command +
           "\",\"enabled\":true,\"reason\":\"\",\"children\":[],\"direction\":\"" + direction + "\"}";
  };
  const auto root = [](const std::string &children) {
    return replace(menu("context.modeling_object", children),
                   "\"kind\":\"menu\"", "\"kind\":\"menu\",\"presentation\":\"radial\"");
  };
  // Independent catalog spellings: do not let a shared misspelled allowlist define the test.
  const std::string children = leaf("tool.object_mesh_poly_build", "E") + "," +
                               leaf("tool.object_mesh_loopcut", "SW") + "," +
                               leaf("tool.object_mesh_knife", "W");
  ASSERT_TRUE(parse_menu_snapshot(snapshot(root(children)), out, error)) << error;
  ASSERT_EQ(out.menus[0].children[0].children.size(), 3);
  for (const auto command : {"tool.object_mesh_poly_build", "tool.object_mesh_loopcut",
                             "tool.object_mesh_knife"}) {
    EXPECT_TRUE(parse_menu_snapshot(snapshot(root(leaf(command, "W"))), out, error))
        << command << ": " << error;
  }
  for (const auto command : {"tool.object_mesh_loop_cut", "tool.object_mesh_knife.extra",
                             "tool.object_mesh_eval", "object_modeling.execute_arbitrary"}) {
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(snapshot(root(leaf(command, "W"))), out, error)) << command;
    EXPECT_EQ(out.generation, 99);
  }
}

TEST(hotbox_model, CreationCommandsAreExplicitAndUnknownGeometryIsRejected)
{
  MenuSnapshot out{};
  std::string error;
  const auto command_node = [](const std::string &command) {
    return "{\"id\":\"create\",\"kind\":\"command\",\"label\":\"Create\",\"command\":\"" +
           command + "\",\"enabled\":true,\"reason\":\"\",\"children\":[]}";
  };
  for (const std::string name : {"disc", "sphere", "torus", "cube", "cone", "cylinder", "plane"}) {
    EXPECT_TRUE(parse_menu_snapshot(snapshot(command_node("mesh.create_" + name)), out, error))
        << name << ": " << error;
  }
  for (const std::string name : {"unknown", "extrude", "eval"}) {
    EXPECT_FALSE(parse_menu_snapshot(snapshot(command_node("mesh.create_" + name)), out, error));
  }
}

TEST(hotbox_model, PolygonMaskRequiresItsOwnRadialParentAndExactActions)
{
  const std::string prefix = "tools.polygon_mask";
  const auto leaf = [&](const std::string &name, const std::string &direction) {
    const bool uv = name == "uvs";
    return "{\"id\":\"" + prefix + "." + name + "\",\"kind\":\"" +
           (uv ? "disabled" : "command") + "\",\"label\":\"" + name + "\",\"direction\":\"" +
           direction + "\",\"command\":\"" + (uv ? "" : "selection.mask_" + name) +
           "\",\"enabled\":" + (uv ? "false" : "true") + ",\"reason\":\"" +
           (uv ? "Unavailable" : "") + "\",\"children\":[]}";
  };
  const std::string top = leaf("vertices", "N");
  const std::string right = leaf("edges", "E");
  const std::string bottom = leaf("faces", "S");
  const std::string left = leaf("uvs", "W");
  const std::string items = top + "," + right + "," + bottom + "," + left;
  const std::string ring = replace(
      menu(prefix, items), "\"kind\":\"menu\"", "\"kind\":\"menu\",\"presentation\":\"radial\"");
  const auto wrap = [](const std::string &child) {
    return snapshot(menu("internal.marking", child));
  };
  MenuSnapshot out{};
  std::string error;
  ASSERT_TRUE(parse_menu_snapshot(wrap(ring), out, error)) << error;
  for (const auto &bad : {snapshot(ring),
                          snapshot(top),
                          wrap(replace(ring, "\"radial\"", "\"list\"")),
                          wrap(replace(ring, "," + left, "")),
                          wrap(replace(ring, "selection.mask_edges", "selection.mask_faces")),
                          wrap(replace(ring, "\"N\"", "\"NE\"")),
                          wrap(replace(ring, "false", "true"))})
  {
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(bad, out, error));
    EXPECT_EQ(out.generation, 99);
  }
}

TEST(hotbox_model, DirectionMetadataIsOptionalStrictAndAtomic)
{
  const std::string child = replace(
      menu("north"), "\"kind\":\"menu\"", "\"direction\":\"N\",\"kind\":\"menu\"");
  const std::string radial = replace(
      menu("ring", child), "\"id\":\"ring\"", "\"id\":\"ring\",\"presentation\":\"radial\"");
  MenuSnapshot out{};
  std::string error;
  EXPECT_TRUE(parse_menu_snapshot(snapshot(radial), out, error));
  for (const auto &bad : {replace(radial, "\"N\"", "\"UP\""),
                          replace(radial, "\"radial\"", "\"list\""),
                          replace(radial, "\"N\"", "true"),
                          replace(radial, "\"radial\"", "false")})
  {
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(snapshot(bad), out, error));
    EXPECT_EQ(out.generation, 99);
  }
}

TEST(hotbox_model, RadialChildRequiresDirectionAtomically)
{
  const std::string radial = replace(menu("ring", menu("north")),
                                     "\"id\":\"ring\"",
                                     "\"id\":\"ring\",\"presentation\":\"radial\"");
  MenuSnapshot out{};
  out.generation = 99;
  std::string error;
  EXPECT_FALSE(parse_menu_snapshot(snapshot(radial), out, error));
  EXPECT_EQ(out.generation, 99);
}

TEST(hotbox_model, ValidSnapshotOwnsDataAndNormalizesNull)
{
  MenuSnapshot out{};
  std::string error;
  EXPECT_TRUE(parse_menu_snapshot(snapshot(), out, error));
  EXPECT_EQ(out.generation, 7);
  EXPECT_EQ(out.transparency, 25);
  EXPECT_EQ(out.appearance.brightness, -13);
  EXPECT_TRUE(out.appearance.theme_background);
  ASSERT_EQ(out.menus.size(), 4);
  EXPECT_EQ(out.menus[2].children[0].id, "views");
  EXPECT_TRUE(out.center_buttons[0].empty());
  EXPECT_EQ(out.center_buttons[2], "views");
}

TEST(hotbox_model, OptionalAppearanceAcceptsValidColorsAndRejectsMalformedValuesAtomically)
{
  const auto with_appearance = [](const std::string &appearance) {
    return replace(
        snapshot(), "\"style\":\"rows\"", "\"appearance\":" + appearance + ",\"style\":\"rows\"");
  };
  MenuSnapshot out{};
  std::string error;
  EXPECT_TRUE(parse_menu_snapshot(
      with_appearance(
          R"({"theme_background":false,"background":[40,50,60],"brightness":-13,"text":[160,160,160],"placeholder":[0,0,0],"theme_hover_text":false,"hover_text":[200,210,220]})"),
      out,
      error));
  EXPECT_FALSE(out.appearance.theme_background);
  EXPECT_EQ(out.appearance.background, (std::array<int, 3>{40, 50, 60}));
  EXPECT_FALSE(out.appearance.theme_hover_text);
  EXPECT_EQ(out.appearance.hover_text, (std::array<int, 3>{200, 210, 220}));
  for (const std::string appearance : {R"({"text":[-1,0,0]})",
                                       R"({"text":[0,0]})",
                                       R"({"text":[true,0,0]})",
                                       R"({"text":[0.5,0,0]})",
                                       R"({"brightness":129})",
                                       R"({"brightness":true})",
                                       R"({"text":[256,0,0]})",
                                       R"({"brightness":-129})",
                                       R"({"brightness":1.5})",
                                       R"({"theme_background":1})",
                                       R"({"unknown":0})",
                                       "null"})
  {
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(with_appearance(appearance), out, error));
    EXPECT_EQ(out.generation, 99);
  }
}

TEST(hotbox_model, SelectionActionsUseLiteralRegisteredIdsAndUnknownRemainsAtomic)
{
  const std::array<std::pair<const char *, const char *>, 4> actions = {
      std::pair{"context.components.object", "mode.object"},
      std::pair{"common.select.all", "selection.select_all"},
      std::pair{"common.select.grow", "selection.grow"},
      std::pair{"common.select.shrink", "selection.shrink"},
  };
  for (const auto &[id, command] : actions) {
    const std::string child = "{\"id\":\"" + std::string(id) +
                              "\",\"kind\":\"command\",\"label\":\"Selection Action\"," +
                              "\"command\":\"" + command +
                              "\",\"enabled\":true,\"reason\":\"\",\"children\":[]}";
    MenuSnapshot out{};
    std::string error;
    ASSERT_TRUE(parse_menu_snapshot(snapshot(child), out, error)) << error;
    ASSERT_EQ(out.menus[0].children.size(), 1);
    EXPECT_EQ(out.menus[0].children[0].id, id);
    EXPECT_EQ(out.menus[0].children[0].command, command);
  }

  MenuSnapshot out{};
  out.generation = 99;
  out.style = "untouched";
  std::string error;
  EXPECT_FALSE(parse_menu_snapshot(
      snapshot(
          R"({"id":"common.select.unknown","kind":"command","label":"Unknown","command":"selection.unknown","enabled":true,"reason":"","children":[]})"),
      out,
      error));
  EXPECT_EQ(out.generation, 99);
  EXPECT_EQ(out.style, "untouched");
}

TEST(hotbox_model, BoundaryValidationCannotPartiallyReplaceSnapshot)
{
  const std::string valid = snapshot();
  const std::vector<std::string> invalid = {
      replace(valid, "\"schema_version\":1", "\"schema_version\":true"),
      replace(valid, "\"generation\":7", "\"generation\":0"),
      replace(valid, "\"generation\":7", "\"generation\":7.0"),
      replace(valid, "\"transparency\":25", "\"transparency\":false"),
      replace(valid, "\"transparency\":25", "\"transparency\":26"),
      replace(valid, "\"style\":\"rows\"", "\"style\":\"unknown\""),
      replace(valid, "\"LEFTMOUSE\":null", "\"LEFTMOUSE\":\"missing\""),
      replace(valid, "\"LEFTMOUSE\":null", "\"LEFTMOUSE\":7"),
      replace(
          valid, "\"rows\":[\"common\",\"pane\",\"modeling\"]", "\"rows\":[\"pane\",\"common\"]"),
      replace(valid, "\"id\":\"pane\"", "\"id\":\"common\""),
      replace(valid, "\"id\":\"pane\"", "\"id\":\"@scroll:pane:next\""),
      replace(valid, "\"kind\":\"menu\"", "\"kind\":\"group\""),
      replace(valid, "\"enabled\":true", "\"enabled\":1"),
      replace(valid, "\"label\":\"Menu\"", "\"label\":\"" + std::string(129, 'x') + "\""),
      replace(valid, "\"generation\":7", "\"generation\":7,\"script\":\"foo\""),
      replace(valid, "\"enabled\":true", "\"enabled\":true,\"close_before\":false"),
      snapshot(
          R"({"id":"bad","kind":"command","label":"Bad","command":"wm.open_mainfile","enabled":true,"reason":"","children":[]})"),
      snapshot(
          R"({"id":"bad","kind":"command","label":"Bad","command":"view.front","enabled":true,"reason":"","value":"bad","children":[]})"),
      snapshot(
          R"({"id":"bad","kind":"setting","label":"Bad","command":"style","enabled":true,"reason":"","value":"bad","children":[]})"),
      snapshot(
          R"({"id":"bad","kind":"setting","label":"Bad","command":"center.RIGHTMOUSE","enabled":true,"reason":"","value":"missing.menu","children":[]})"),
      snapshot(
          R"({"id":"bad","kind":"disabled","label":"Bad","command":"","enabled":false,"reason":"","children":[]})")};
  for (const auto &json : invalid) {
    MenuSnapshot out{};
    out.generation = 99;
    out.style = "untouched";
    std::string error;
    EXPECT_FALSE(parse_menu_snapshot(json, out, error)) << json;
    EXPECT_EQ(out.generation, 99);
    EXPECT_EQ(out.style, "untouched");
  }
}

TEST(hotbox_model, CenterButtonSettingAcceptsRegisteredMenuOrDisabledOnly)
{
  const std::string registered =
      R"({"id":"center.mapping","kind":"setting","label":"Pane Shading","command":"center.RIGHTMOUSE","enabled":true,"reason":"","value":"views","children":[]})";
  const std::string disabled =
      R"({"id":"center.disabled","kind":"setting","label":"Disabled","command":"center.LEFTMOUSE","enabled":true,"reason":"","value":"none","children":[]})";
  MenuSnapshot out{};
  std::string error;
  EXPECT_TRUE(parse_menu_snapshot(snapshot(registered + "," + disabled), out, error));
}

TEST(hotbox_model, NodeCountAndDepthAreBounded)
{
  std::string children;
  // Four roots plus the nested Views node leave exactly 4091 child slots.
  for (int i = 0; i < 4091; i++) {
    if (i)
      children += ",";
    children += menu("child" + std::to_string(i));
  }
  MenuSnapshot out{};
  std::string error;
  ASSERT_TRUE(parse_menu_snapshot(snapshot(children), out, error)) << error;
  ASSERT_EQ(out.menus.front().children.size(), 4091);
  out.generation = 99;
  out.style = "sentinel";
  EXPECT_FALSE(parse_menu_snapshot(snapshot(children + "," + menu("one_too_many")), out, error));
  EXPECT_EQ(out.generation, 99);
  EXPECT_EQ(out.style, "sentinel");
  EXPECT_EQ(out.menus.front().children.size(), 4091);
  children.clear();
  for (int i = 0; i < 8; i++)
    children = menu("depth" + std::to_string(i), children);
  EXPECT_FALSE(parse_menu_snapshot(snapshot(children), out, error));
  EXPECT_FALSE(parse_menu_snapshot(std::string(10000, '['), out, error));
}

TEST(hotbox_model, InvalidInputIsAtomic)
{
  for (const std::string input : {std::string("{"),
                                  std::string("null"),
                                  std::string(1024 * 1024 + 1, ' '),
                                  std::string(R"({"schema_version":true})")})
  {
    MenuSnapshot out{};
    out.generation = 77;
    out.style = "sentinel";
    std::string error;
    EXPECT_FALSE(parse_menu_snapshot(input, out, error));
    EXPECT_EQ(out.generation, 77);
    EXPECT_EQ(out.style, "sentinel");
    EXPECT_FALSE(error.empty());
  }
}

TEST(hotbox_model, CreationCompanionIsOnlyTheFixedSixthRootAndWorkflowStateIsReadOnly)
{
  const std::string state = R"({"id":"context.create_menu.exit_on_completion","kind":"disabled","label":"Exit On Completion","command":"","enabled":false,"reason":"Not implemented","indicator":"checkbox","checked":true,"children":[]})";
  const auto list = [&](const std::string &id, const std::string &children) {
    return replace(menu(id, children), "\"children\":", "\"presentation\":\"list\",\"children\":");
  };
  std::string valid = snapshot();
  valid.insert(valid.size() - 2, "," + list("context.modeling_object_menu", "") + "," + list("context.create_menu", state));
  MenuSnapshot out{};
  std::string error;
  EXPECT_TRUE(parse_menu_snapshot(valid, out, error)) << error;
  for (const auto &invalid : {
      replace(valid, "context.create_menu\",", "context.create_menu_extra\","),
      replace(valid, "\"indicator\":\"checkbox\"", "\"indicator\":\"radio\""),
      replace(valid, "context.create_menu.exit_on_completion", "unrelated.disabled"),
      replace(valid, "\"enabled\":false", "\"enabled\":true")}) {
    EXPECT_FALSE(parse_menu_snapshot(invalid, out, error));
  }
}

TEST(hotbox_model, DisabledMetadataStateHasAnExactReadonlyContract)
{
  const std::string state = R"({"id":"context.component_menu.metadata.visualize","kind":"disabled","label":"Visualize Metadata","command":"","enabled":false,"reason":"Unavailable","indicator":"checkbox","checked":false,"children":[]})";
  MenuSnapshot out{};
  std::string error;
  // The component row now opens a read-only distribution viewer, not a checkbox.
  const std::string command = R"({"id":"context.component_menu.metadata.visualize","kind":"command","label":"Attribute Sample Distribution","command":"context.attribute_distribution","enabled":true,"reason":"","children":[]})";
  const auto list = [](const std::string &id, const std::string &children) {
    return replace(menu(id, children), "\"children\":", "\"presentation\":\"list\",\"children\":");
  };
  const auto complete = [&](const std::string &leaf) {
    std::string json = snapshot();
    for (const auto &entry : companion_roots) {
      const std::string id(entry.second);
      const std::string children = id == "context.component_menu" ?
                                       list("context.component_menu.metadata", leaf) :
                                       "";
      json.insert(json.size() - 2, "," + list(id, children));
    }
    return json;
  };
  ASSERT_TRUE(parse_menu_snapshot(complete(command), out, error)) << error;
  ASSERT_GT(out.menus.size(), 6);
  ASSERT_EQ(out.menus[6].id, "context.component_menu");
  ASSERT_EQ(out.menus[6].children.size(), 1);
  ASSERT_EQ(out.menus[6].children[0].children.size(), 1);
  const MenuNode &row = out.menus[6].children[0].children[0];
  EXPECT_EQ(row.kind, MenuKind::Command);
  EXPECT_EQ(row.command, "context.attribute_distribution");
  EXPECT_TRUE(row.indicator.empty());
  EXPECT_FALSE(parse_menu_snapshot(snapshot(command), out, error));
  for (const auto &invalid : {
      state,
      replace(state, "\"checked\":false", "\"checked\":true"),
      replace(state, "\"checkbox\"", "\"radio\""),
      replace(state, "metadata.visualize", "metadata.unknown"),
      replace(state, "\"enabled\":false", "\"enabled\":true"),
      replace(command, "metadata.visualize", "metadata.edit"),
      replace(command, "context.attribute_distribution", "context.mesh_attributes"),
      replace(command, "\"children\":", "\"direction\":\"N\",\"children\":")}) {
    EXPECT_FALSE(parse_menu_snapshot(complete(invalid), out, error));
  }
}

TEST(hotbox_model, ExtendedSnapshotByteLimitStillRejectsOversizeAtomically)
{
  auto json = snapshot();
  json.append(1024 * 1024 - json.size(), ' ');
  MenuSnapshot out{};
  std::string error;
  EXPECT_TRUE(parse_menu_snapshot(json, out, error));
  out.generation = 91;
  json += ' ';
  EXPECT_FALSE(parse_menu_snapshot(json, out, error));
  EXPECT_EQ(out.generation, 91);
}

TEST(hotbox_model, CompleteProductionCatalogActuallyParsesWithMayaHierarchyAndInternalRoots)
{
  const std::string json = default_snapshot_json();
  EXPECT_GT(json.size(), 512 * 1024);
  EXPECT_LT(json.size(), 1024 * 1024);
  MenuSnapshot out{};
  std::string error;
  ASSERT_TRUE(parse_menu_snapshot(json, out, error)) << error;
  EXPECT_EQ(out.generation, 73);
  // Production adds the conversion companion immediately before the terminal
  // internal root; preserve every earlier root's identity and relative order.
  const std::vector<std::string> expected_roots = {
      "common", "pane", "center", "modeling", "context.modeling_object_menu",
      "context.create_menu", "context.component_menu", "context.modeling_vertex_menu",
      "context.modeling_edge_menu", "context.modeling_face_menu", "tools.select_menu",
      "tools.move_menu", "tools.rotate_menu", "tools.scale_menu", "tools.select.select_menu",
      "tools.move.select_menu", "tools.rotate.select_menu", "tools.scale.select_menu",
      "tools.move.snap_menu", "context.convert_menu", "internal"};
  ASSERT_EQ(out.menus.size(), expected_roots.size());
  for (size_t i = 0; i < expected_roots.size(); i++) {
    EXPECT_EQ(out.menus[i].id, expected_roots[i]) << i;
  }
  EXPECT_EQ(out.menus.back().id, "internal");
  const MenuNode &conversion = out.menus[out.menus.size() - 2];
  EXPECT_EQ(conversion.kind, MenuKind::Menu);
  EXPECT_EQ(conversion.presentation, "list");
  const std::vector<std::string> conversion_suffixes = {
      "face_path", "uv_shell", "shell", "shell_border", "separator_border",
      "border_tool", "separator_boundary", "boundary", "constraints"};
  ASSERT_EQ(conversion.children.size(), conversion_suffixes.size());
  for (size_t i = 0; i < conversion_suffixes.size(); i++) {
    EXPECT_EQ(conversion.children[i].id, "context.convert_menu." + conversion_suffixes[i]);
  }
  EXPECT_EQ(conversion.children[4].kind, MenuKind::Separator);
  EXPECT_EQ(conversion.children[6].kind, MenuKind::Separator);
  const MenuNode *display = nullptr;
  for (const auto &node : out.menus.front().children) {
    if (node.id == "common.display") {
      display = &node;
    }
  }
  ASSERT_NE(display, nullptr);
  bool found_object_display = false;
  for (const auto &node : display->children) {
    if (node.id == "maya.common.display.object_display") {
      found_object_display = true;
      EXPECT_EQ(node.kind, MenuKind::Menu);
      EXPECT_FALSE(node.children.empty());
    }
  }
  EXPECT_TRUE(found_object_display);
}

TEST(hotbox_model, FullCompanionTreeRequiresAnExactTerminalInternalRoot)
{
  const auto list = [](const std::string &id) {
    return replace(menu(id), "\"children\":", "\"presentation\":\"list\",\"children\":");
  };
  // Literal expected contract, independent of the production companion mapping.
  const std::vector<std::string> ids = {
      "context.modeling_object_menu", "context.create_menu", "context.component_menu",
      "context.modeling_vertex_menu", "context.modeling_edge_menu", "context.modeling_face_menu",
      "tools.select_menu", "tools.move_menu", "tools.rotate_menu", "tools.scale_menu",
      "tools.select.select_menu", "tools.move.select_menu", "tools.rotate.select_menu",
      "tools.scale.select_menu", "tools.move.snap_menu", "internal"};
  const auto complete = [&](const std::vector<std::string> &roots) {
    std::string json = snapshot();
    for (const auto &id : roots) {
      json.insert(json.size() - 2, "," + list(id));
    }
    return json;
  };
  MenuSnapshot out{};
  std::string error;
  ASSERT_TRUE(parse_menu_snapshot(complete(ids), out, error)) << error;
  ASSERT_EQ(out.menus.size(), 20);
  EXPECT_EQ(out.menus.back().id, "internal");
  for (size_t count = 3; count < ids.size() - 1; count++) {
    const std::vector<std::string> partial(ids.begin(), ids.begin() + count);
    out.generation = 99;
    EXPECT_FALSE(parse_menu_snapshot(complete(partial), out, error)) << count + 4;
    EXPECT_EQ(out.generation, 99);
  }
  auto reordered = ids;
  std::swap(reordered[0], reordered[1]);
  auto incomplete = ids;
  incomplete.erase(incomplete.end() - 2);
  auto extra = ids;
  extra.push_back("unknown.extra");
  auto early_internal = ids;
  std::swap(early_internal[14], early_internal[15]);
  for (const auto &bad : {complete(reordered), complete(incomplete), complete(extra),
                          complete(early_internal), complete({"internal"}),
                          replace(complete(ids), list("internal"), menu("internal"))}) {
    out.generation = 99;
    out.style = "sentinel";
    EXPECT_FALSE(parse_menu_snapshot(bad, out, error));
    EXPECT_EQ(out.generation, 99);
    EXPECT_EQ(out.style, "sentinel");
    EXPECT_EQ(out.menus.size(), 20);
  }
}

TEST(hotbox_model, AllMayaReferenceIndicatorsRequireExactIdentityStyleAndFalseState)
{
  ASSERT_EQ(maya_menu_unavailable_indicators.size(), 197);
  MenuSnapshot out{};
  std::string error;
  for (const auto &[id_view, indicator_view] : maya_menu_unavailable_indicators) {
    const std::string id(id_view), indicator(indicator_view);
    const std::string state = "{\"id\":\"" + id +
        "\",\"kind\":\"disabled\",\"label\":\"Reference State\",\"command\":\"\","
        "\"enabled\":false,\"reason\":\"Unavailable\",\"indicator\":\"" + indicator +
        "\",\"checked\":false,\"children\":[]}";
    const bool generate = id.starts_with("maya.modeling.generate.");
    const auto document = [&](const std::string &leaf) {
      if (!generate) {
        return snapshot(leaf);
      }
      const std::string list = replace(menu("modeling.generate", leaf),
                                       "\"children\":", "\"presentation\":\"list\",\"children\":");
      return replace(snapshot(), menu("modeling"), menu("modeling", list));
    };
    const auto parsed_row = [&]() -> const MenuNode & {
      return generate ? out.menus[3].children.front().children.front() :
                        out.menus.front().children.front();
    };
    ASSERT_TRUE(parse_menu_snapshot(document(state), out, error)) << id << ": " << error;
    ASSERT_EQ(out.menus[generate ? 3 : 0].children.size(), 1);
    if (generate) {
      ASSERT_EQ(out.menus[3].children.front().children.size(), 1);
      ASSERT_FALSE(parse_menu_snapshot(snapshot(state), out, error)) << id;
    }
    ASSERT_EQ(parsed_row().id, id);
    ASSERT_EQ(parsed_row().indicator, indicator);
    EXPECT_EQ(parsed_row().kind, MenuKind::Disabled);
    EXPECT_FALSE(parsed_row().checked);
    EXPECT_FALSE(parsed_row().enabled);
    EXPECT_TRUE(parsed_row().command.empty());
    for (const auto &bad : {
             replace(state, id, id + ".unknown"),
             replace(state, "\"indicator\":\"" + indicator + "\"",
                     "\"indicator\":\"" + std::string(indicator == "radio" ? "checkbox" : "radio") + "\""),
             replace(state, "\"checked\":false", "\"checked\":true"),
             replace(state, "\"checked\":false", "\"checked\":0"),
             replace(state, "\"enabled\":false", "\"enabled\":true"),
             replace(state, "\"children\":", "\"direction\":\"N\",\"children\":"),
             replace(state, "\"command\":\"\"", "\"command\":\"selection.clear\"")}) {
      out.generation = 99;
      out.style = "sentinel";
      EXPECT_FALSE(parse_menu_snapshot(document(bad), out, error)) << id;
      EXPECT_EQ(out.generation, 99);
      EXPECT_EQ(out.style, "sentinel");
      EXPECT_EQ(parsed_row().id, id);
    }
  }
}

TEST(hotbox_model, TrailingContentIsRejectedAtomically)
{
  for (const std::string suffix : {" {}", " true", " garbage", "\n[]"}) {
    MenuSnapshot out{};
    out.generation = 77;
    out.style = "sentinel";
    std::string error;
    EXPECT_FALSE(parse_menu_snapshot(snapshot() + suffix, out, error)) << suffix;
    EXPECT_EQ(out.generation, 77);
    EXPECT_EQ(out.style, "sentinel");
    EXPECT_FALSE(error.empty());
  }
  MenuSnapshot out{};
  std::string error;
  EXPECT_TRUE(parse_menu_snapshot(snapshot() + " \t\r\n", out, error));
  EXPECT_EQ(out.generation, 7);
}
}  // namespace blender::axismeld
