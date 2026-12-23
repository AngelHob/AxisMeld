/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */

#include "view3d_axismeld_mesh_menus.hh"

#include "AXM_hotbox_menu.hh"
#include "BKE_context.hh"
#include "BKE_editmesh.hh"
#include "BKE_global.hh"
#include "BLI_span.hh"
#include "BLI_string.hh"
#include "BLT_lang.hh"
#include "BLT_translation.hh"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"
#include "ED_screen.hh"
#include "RNA_access.hh"
#include "WM_api.hh"
#include "WM_toolsystem.hh"
#include "WM_types.hh"

#include <algorithm>
#include <cmath>
#include <iterator>

namespace blender::axismeld::mesh_menu {
namespace {

constexpr char bevel[] = "tools.bevel";
constexpr char inset[] = "tools.inset";
constexpr char append[] = "tools.append";
constexpr char extrude[] = "tools.extrude";

/* Both direct invocation and commit use this table. Never derive a tool name, an operator
 * or an RNA path from a serialized menu, the UI label or the key that posted the menu. */
enum class Action { Branch, Toggle, Offset, Miter, Segments, Step, Tool, UV, Divisions, Limit };
struct Choice {
  const char *id, *direction, *en, *zh;
  Action action;
  const char *key = nullptr;
  int amount = 0;
  bool State::*flag = nullptr;
};

constexpr Choice bevel_choices[] = {
    {"tools.bevel.segments", "N", "Segments", "分段", Action::Branch},
    {"tools.bevel.segments.one", "W", "1", "1", Action::Segments, nullptr, 1},
    {"tools.bevel.segments.two", "N", "2", "2", Action::Segments, nullptr, 2},
    {"tools.bevel.segments.three", "E", "3", "3", Action::Segments, nullptr, 3},
    {"tools.bevel.segments.four", "S", "4", "4", Action::Segments, nullptr, 4},
    {"tools.bevel.segments.less", "SW", "−1", "−1", Action::Step, nullptr, -1},
    {"tools.bevel.segments.more", "SE", "+1", "+1", Action::Step, nullptr, 1},
    {"tools.bevel.width", "NE", "Width", "宽度", Action::Offset, "WIDTH"},
    {"tools.bevel.percent", "E", "Percent", "百分比", Action::Offset, "PERCENT"},
    {"tools.bevel.clamp",
     "SE",
     "Clamp Overlap",
     "限制重叠",
     Action::Toggle,
     "clamp_overlap",
     0,
     &State::clamp_overlap},
    {"tools.bevel.miter", "S", "Outer Miter", "外斜接", Action::Branch},
    {"tools.bevel.miter.sharp", "W", "Sharp", "尖角", Action::Miter, "SHARP"},
    {"tools.bevel.miter.patch", "S", "Patch", "补块", Action::Miter, "PATCH"},
    {"tools.bevel.miter.arc", "E", "Arc", "圆弧", Action::Miter, "ARC"},
    {"tools.bevel.absolute", "SW", "Absolute", "绝对", Action::Offset, "ABSOLUTE"},
    {"tools.bevel.depth", "W", "Depth", "深度", Action::Offset, "DEPTH"},
    {"tools.bevel.offset", "NW", "Offset", "偏移", Action::Offset, "OFFSET"},
};

constexpr Choice inset_choices[] = {
    {"tools.inset.outset", "N", "Outset", "向外", Action::Toggle, "use_outset", 0, &State::outset},
    {"tools.inset.even",
     "E",
     "Even Offset",
     "均匀偏移",
     Action::Toggle,
     "use_even_offset",
     0,
     &State::even},
    {"tools.inset.individual",
     "S",
     "Individual",
     "逐面",
     Action::Toggle,
     "use_individual",
     0,
     &State::individual},
    {"tools.inset.relative",
     "W",
     "Relative Offset",
     "相对偏移",
     Action::Toggle,
     "use_relative_offset",
     0,
     &State::relative},
};

constexpr Choice extrude_choices[] = {
    {"tools.extrude.region",
     "N",
     "Extrude Region",
     "区域挤出",
     Action::Tool,
     "builtin.extrude_region"},
    {"tools.extrude.normals",
     "E",
     "Along Normals",
     "沿法线挤出",
     Action::Tool,
     "builtin.extrude_along_normals"},
    {"tools.extrude.individual",
     "S",
     "Individual Faces",
     "逐面挤出",
     Action::Tool,
     "builtin.extrude_individual"},
    {"tools.extrude.manifold",
     "W",
     "Extrude Manifold",
     "流形挤出",
     Action::Tool,
     "builtin.extrude_manifold"},
    {"tools.extrude.cursor",
     "SW",
     "To Cursor",
     "挤出到游标",
     Action::Tool,
     "builtin.extrude_to_cursor"},
};

constexpr Choice append_choices[] = {
    {"tools.append.uv", "N", "Texture Space", "纹理空间", Action::Branch},
    {"tools.append.uv.normalize", "N", "Normalize", "规格化", Action::UV, "NORMALIZE"},
    {"tools.append.uv.unitize", "W", "Unitize", "单位化", Action::UV, "UNITIZE"},
    {"tools.append.uv.none", "E", "None", "无", Action::UV, "NONE"},
    {"tools.append.divisions", "W", "Divisions", "每边分段", Action::Branch},
    {"tools.append.divisions.one", "W", "1", "1", Action::Divisions, nullptr, 1},
    {"tools.append.divisions.two", "N", "2", "2", Action::Divisions, nullptr, 2},
    {"tools.append.divisions.three", "E", "3", "3", Action::Divisions, nullptr, 3},
    {"tools.append.divisions.four", "S", "4", "4", Action::Divisions, nullptr, 4},
    {"tools.append.limit", "E", "Limit Points", "点数限制", Action::Branch},
    {"tools.append.limit.off", "E", "Off", "关闭限制", Action::Limit},
    {"tools.append.limit.three", "W", "3", "3", Action::Limit, nullptr, 3},
    {"tools.append.limit.four", "NW", "4", "4", Action::Limit, nullptr, 4},
    {"tools.append.limit.five", "N", "5", "5", Action::Limit, nullptr, 5},
    {"tools.append.limit.six", "NE", "6", "6", Action::Limit, nullptr, 6},
    {"tools.append.planar",
     "S",
     "Keep Planar",
     "保持平面",
     Action::Toggle,
     "planar",
     0,
     &State::planar},
};

Span<Choice> choices(const std::string_view root)
{
  if (root == bevel) {
    return Span<Choice>(bevel_choices, std::size(bevel_choices));
  }
  if (root == inset) {
    return Span<Choice>(inset_choices, std::size(inset_choices));
  }
  if (root == append) {
    return Span<Choice>(append_choices, std::size(append_choices));
  }
  return Span<Choice>(extrude_choices, std::size(extrude_choices));
}

const char *operator_id(const std::string_view root)
{
  return root == bevel ? "MESH_OT_bevel" :
         root == inset ? "MESH_OT_inset" :
                         "MESH_OT_axismeld_append_polygon";
}

bool scalar(PointerRNA &props, const char *key, const PropertyType type)
{
  PropertyRNA *prop = RNA_struct_find_property(&props, key);
  return prop && RNA_property_type(prop) == type && !RNA_property_array_check(prop);
}

bool read_enum(bContext *C, PointerRNA &props, const char *key, std::string &value)
{
  PropertyRNA *prop = RNA_struct_find_property(&props, key);
  const char *id = nullptr;
  if (!prop || RNA_property_type(prop) != PROP_ENUM ||
      (RNA_property_flag(prop) & PROP_ENUM_FLAG) ||
      !RNA_property_enum_identifier(C, &props, prop, RNA_property_enum_get(&props, prop), &id))
  {
    return false;
  }
  value = id;
  return true;
}

bool enabled(const State &state, const Choice &choice)
{
  if (choice.flag == &State::outset) {
    return !state.individual;
  }
  if (choice.flag == &State::planar) {
    return state.planar || state.can_planar;
  }
  if (choice.action == Action::Step) {
    return choice.amount > 0 ? state.segments < state.max_segments : state.segments > 1;
  }
  if (choice.action == Action::Limit) {
    return !choice.amount || choice.amount >= state.pending_points;
  }
  if (choice.action == Action::Miter || std::string_view(choice.id) == "tools.bevel.miter") {
    return state.edge_bevel;
  }
  return true;
}

bool selected(const State &state, const Choice &choice)
{
  switch (choice.action) {
    case Action::Toggle:
      return state.*choice.flag;
    case Action::Offset:
      return state.offset_type == choice.key;
    case Action::Miter:
      return state.miter_outer == choice.key;
    case Action::Segments:
      return state.segments == choice.amount;
    case Action::Tool:
      return state.tool == choice.key;
    case Action::UV:
      return state.uv_mode == choice.key;
    case Action::Divisions:
      return state.divisions == choice.amount;
    case Action::Limit:
      return (state.limit ? state.corners : 0) == choice.amount;
    default:
      return false;
  }
}

}  // namespace

bool read(bContext *C, const std::string_view root, State &state)
{
  bToolRef *tool = WM_toolsystem_ref_from_context(C);
  BMEditMesh *em = BKE_editmesh_from_object(CTX_data_edit_object(C));
  if (!tool || !em || G.moving || !supports(root)) {
    return false;
  }
  state.select_mode = em->selectmode;
  if (root == extrude) {
    for (const Choice &choice : extrude_choices) {
      if (STREQ(tool->idname, choice.key)) {
        state.root = extrude;
        state.tool = choice.key;
        return true;
      }
    }
    return false;
  }

  state.root = root == bevel ? bevel : root == inset ? inset : append;
  state.tool = root == bevel ? "builtin.bevel" :
               root == inset ? "builtin.inset_faces" :
                               "builtin.axismeld_append";
  wmOperatorType *ot = WM_operatortype_find(operator_id(root), true);
  if (state.tool != tool->idname || !ot || !WM_operator_poll(C, ot)) {
    return false;
  }
  wmOperator *pending = WM_operator_find_modal_by_type(CTX_wm_window(C), ot);
  if (pending) {
    if (root != append || !scalar(*pending->ptr, "axismeld_menu_points", PROP_INT) ||
        !scalar(*pending->ptr, "axismeld_menu_planar", PROP_BOOLEAN))
    {
      return false;
    }
    state.pending_points = RNA_int_get(pending->ptr, "axismeld_menu_points");
    state.can_planar = RNA_boolean_get(pending->ptr, "axismeld_menu_planar");
    if (state.pending_points < 0) {
      return false;
    }
  }

  /* RNA defaults suffice until a choice is committed. Do not create tool properties
   * when opening, abandoning, or merely hovering a branch. */
  PointerRNA props;
  if (!WM_toolsystem_ref_properties_get_from_operator(tool, ot, &props)) {
    props = WM_operator_properties_create_ptr(ot);
  }
  for (const Choice &choice : choices(root)) {
    if (choice.action == Action::Toggle) {
      if (!scalar(props, choice.key, PROP_BOOLEAN)) {
        return false;
      }
      state.*choice.flag = RNA_boolean_get(&props, choice.key);
    }
  }
  if (root == bevel) {
    std::string affect;
    if (!scalar(props, "segments", PROP_INT) || !read_enum(C, props, "affect", affect) ||
        !read_enum(C, props, "offset_type", state.offset_type) ||
        !read_enum(C, props, "miter_outer", state.miter_outer))
    {
      return false;
    }
    state.edge_bevel = affect == "EDGES";
    state.segments = RNA_int_get(&props, "segments");
    int min;
    RNA_property_int_range(
        &props, RNA_struct_find_property(&props, "segments"), &min, &state.max_segments);
    return state.segments >= min && state.segments <= state.max_segments;
  }
  if (root == append) {
    if (!scalar(props, "divisions", PROP_INT) || !scalar(props, "corners", PROP_INT) ||
        !scalar(props, "limit_points", PROP_BOOLEAN) || !scalar(props, "rotation", PROP_FLOAT) ||
        !read_enum(C, props, "uv_mode", state.uv_mode))
    {
      return false;
    }
    state.divisions = RNA_int_get(&props, "divisions");
    state.corners = RNA_int_get(&props, "corners");
    state.limit = RNA_boolean_get(&props, "limit_points");
    state.rotation = RNA_float_get(&props, "rotation");
    return std::isfinite(state.rotation);
  }
  return true;
}

void build(MenuSnapshot &snapshot, const State &state)
{
  const bool zh = BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh");
  MenuNode root{};
  root.id = state.root;
  root.kind = MenuKind::Menu;
  root.presentation = "radial";
  root.enabled = true;
  for (const Choice &choice : choices(state.root)) {
    /* Parent rows precede their leaves. Re-find each parent after vector growth. */
    const std::string_view id = choice.id;
    const std::string_view owner = id.substr(0, id.rfind('.'));
    MenuNode *parent = &root;
    if (owner != root.id) {
      auto it = std::find_if(root.children.begin(), root.children.end(), [&](const MenuNode &row) {
        return row.id == owner;
      });
      if (it == root.children.end() || !it->enabled) {
        continue;
      }
      parent = &*it;
    }
    MenuNode &item = parent->children.emplace_back();
    item.id = choice.id;
    item.direction = choice.direction;
    item.label = zh ? choice.zh : choice.en;
    item.enabled = enabled(state, choice);
    if (!item.enabled) {
      item.kind = MenuKind::Disabled;
      if (choice.action == Action::Limit) {
        item.reason = zh ? "已有更多角点，请先撤回" : "Undo extra corners first";
      }
      else if (choice.action == Action::Step) {
        item.reason = zh ? "已达分段范围边界" : "Segment limit reached";
      }
      else if (choice.flag == &State::outset) {
        item.reason = zh ? "请先关闭逐面内插" : "Turn off Individual first";
      }
      else if (choice.flag == &State::planar) {
        item.reason = zh ? "已有角点不在同一平面" : "Existing corners are not coplanar";
      }
      else {
        item.reason = zh ? "仅适用于边倒角" : "Only available for edge bevels";
      }
      continue;
    }
    if (choice.action == Action::Branch) {
      item.kind = MenuKind::Menu;
      item.presentation = "radial";
      if (id == "tools.bevel.segments") {
        item.label += " " + std::to_string(state.segments);
      }
      else if (id == "tools.append.divisions") {
        item.label += " " + std::to_string(state.divisions);
      }
      else if (id == "tools.append.limit" && state.limit) {
        item.label += " " + std::to_string(state.corners);
      }
      continue;
    }
    item.kind = MenuKind::Command;
    item.command = item.id;
    if (choice.action != Action::Step) {
      item.indicator = choice.action == Action::Toggle ? "checkbox" : "radio";
      item.checked = selected(state, choice);
    }
  }
  snapshot.menus.push_back(std::move(root));
}

bool apply(bContext *C,
           const State &state,
           const std::string_view id,
           const std::string_view direction)
{
  const Span<Choice> rows = choices(state.root);
  const auto *row = std::find_if(rows.begin(), rows.end(), [&](const Choice &choice) {
    return id == choice.id && direction == choice.direction;
  });
  if (row == rows.end() || row->action == Action::Branch || !enabled(state, *row)) {
    return false;
  }
  if (row->action != Action::Toggle && selected(state, *row)) {
    return true;
  }
  if (row->action == Action::Tool) {
    /* This goes through WM_OT_tool_set_by_id and refreshes the group's gizmo and keymap. */
    return WM_toolsystem_ref_set_by_id(C, row->key) != nullptr;
  }

  wmOperatorType *ot = WM_operatortype_find(operator_id(state.root), true);
  bToolRef *tool = WM_toolsystem_ref_from_context(C);
  if (!ot || !tool || state.tool != tool->idname) {
    return false;
  }
  wmOperator *pending = state.pending_points >= 0 ?
                            WM_operator_find_modal_by_type(CTX_wm_window(C), ot) :
                            nullptr;
  if (state.pending_points >= 0 && !pending) {
    return false;
  }

  PointerRNA props;
  int enum_value = 0;
  const char *enum_key = nullptr;
  if (row->action == Action::Offset || row->action == Action::Miter || row->action == Action::UV) {
    enum_key = row->action == Action::Offset ? "offset_type" :
               row->action == Action::Miter  ? "miter_outer" :
                                               "uv_mode";
    if (!WM_toolsystem_ref_properties_get_from_operator(tool, ot, &props)) {
      props = WM_operator_properties_create_ptr(ot);
    }
    if (!RNA_property_enum_value(
            C, &props, RNA_struct_find_property(&props, enum_key), row->key, &enum_value))
    {
      return false;
    }
  }

  /* A pending Append stroke owns a second copy. Keep its settings in sync without
   * sending a synthetic mouse click, submitting a face or starting another operator. */
  WM_toolsystem_ref_properties_ensure_from_operator(tool, ot, &props);
  const auto write = [&](PointerRNA *target) {
    switch (row->action) {
      case Action::Toggle:
        RNA_boolean_set(target, row->key, !(state.*row->flag));
        break;
      case Action::Offset:
      case Action::Miter:
      case Action::UV:
        RNA_enum_set(target, enum_key, enum_value);
        break;
      case Action::Segments:
        RNA_int_set(target, "segments", row->amount);
        break;
      case Action::Step:
        RNA_int_set(target, "segments", state.segments + row->amount);
        break;
      case Action::Divisions:
        RNA_int_set(target, "divisions", row->amount);
        break;
      case Action::Limit:
        if (row->amount) {
          RNA_int_set(target, "corners", row->amount);
        }
        RNA_boolean_set(target, "limit_points", row->amount != 0);
        break;
      case Action::Tool:
      case Action::Branch:
        BLI_assert_unreachable();
        break;
    }
  };
  write(&props);
  if (pending) {
    write(pending->ptr);
  }
  ED_area_tag_redraw(CTX_wm_area(C));
  WM_event_add_notifier(C, NC_SPACE | ND_SPACE_VIEW3D, nullptr);
  return true;
}

}  // namespace blender::axismeld::mesh_menu
