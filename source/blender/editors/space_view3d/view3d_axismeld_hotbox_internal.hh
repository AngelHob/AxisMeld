/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include "AXM_hotbox_menu.hh"
#include "AXM_hotbox_state.hh"
#include "WM_types.hh"
#include <string>

namespace blender::axismeld {
bool parse_menu_snapshot(std::string_view json, MenuSnapshot &out, std::string &error);
const MenuNode *hotbox_find_node(const std::vector<MenuNode> &nodes, std::string_view id);
/* One owning visual model. Coordinates are logical region pixels, including real pointer origins.
 */
struct HotboxVisual {
  MenuSnapshot snapshot;
  /* Effective layout only. Retain user bindings and row checks in the snapshot. */
  std::string center_popup;
  std::vector<std::string> popup_rows;
  std::string tool_root;
  std::vector<std::string> open_path;
  std::vector<std::string> companion_path;
  RadialCenters radial_centers;
  std::unordered_map<std::string, int> scroll_offsets;
  // Immutable display values for this measured snapshot. Kept by value because
  // menu roots can move when posting a popup or replacing a companion.
  struct Display {
    std::string label, compact, command;
    MenuKind kind;
    int icon, state_icon;
    bool enabled, state_column;
  };
  std::unordered_map<std::string, Display> display;
  std::unordered_map<std::string, float> label_widths;
  std::unordered_map<std::string, std::string> command_shortcuts;
  MenuLayout menu_layout;
  std::string pending_leaf;
  std::string hover_id;
  int hover_depth = -1;
  int active_mouse = 0;
  bool marking = false;
  bool outer_zones = false;
  bool in_outer_zone() const
  {
    return open_path.size() >= 2 && open_path[0] == "center" && hotbox_zone_root(open_path[1]);
  }
  const MenuRect *zone_anchor() const
  {
    if (outer_zones && open_path.empty() && menu_layout.supported) {
      for (const MenuRect &rect : menu_layout.rects) {
        if (rect.depth == 0 && rect.id == "views") {
          return &rect;
        }
      }
    }
    return nullptr;
  }
  bool tap_eligible = true;
  float center[2], origin[2];
  float press_position[2] = {0, 0};
  float pointer_position[2] = {0, 0};
  float scale = 1;
  MenuBounds safe_bounds;  // Window surface in logical coordinates of the source region.
};
/* An active native operation can own a minimal, visual-only background menu.
 * No nested handler and no command string leave this interface. */
struct CompletionRing;
enum class CompletionPick { Stay, Resume, Confirm, Cancel };
struct PivotMenu {
  bool snap_position = true;
  bool snap_orientation = true;
  bool rotate_handle = true;
  std::string action;
};
CompletionRing *completion_begin(bContext *C, const wmEvent *event, PivotMenu *pivot = nullptr);
CompletionPick completion_event(bContext *C, CompletionRing &ring, const wmEvent *event);
void completion_end(CompletionRing *&ring);

void hotbox_measure(HotboxVisual &data);
void hotbox_layout(HotboxVisual &data);
void hotbox_draw(const bContext *C, const HotboxVisual &data,
                 const int *draw_offset = nullptr);
}  // namespace blender::axismeld

namespace blender {
struct bContext;
/* Copy a fresh Python snapshot; empty on failure, never a previous response. */
std::string axismeld_hotbox_refresh(bContext *C,
                                     bool include_workflows = true,
                                     bool component_rmb = false,
                                     unsigned int control_uid = 0,
                                     const char *personal_menu = nullptr,
                                     const char *modeling_menu = nullptr,
                                     const char *requested_page = nullptr);
/* A lookup only returns a candidate. Resolve it against the live title before dispatch. */
bool axismeld_hotbox_history(bContext *C,
                             const char *title,
                             bool clear,
                             std::string &r_row,
                             std::string &r_command);
/* Caller owns UI lifetime: close-before policy, remove visuals, dispatch, then guard. */
wmOperatorStatus axismeld_hotbox_dispatch(bContext *C, const char *command,
                                        int *r_file_token = nullptr,
                                        const char *source_row = nullptr,
                                        unsigned int control_uid = 0,
                                        const char *title = nullptr,
                                        const char *title_row = nullptr);
wmOperatorStatus axismeld_hotbox_setting(bContext *C, const char *setting, const char *value);
wmOperatorStatus axismeld_hotbox_guard_begin(
    bContext *C, int trigger_type, int mouse_type, bool trigger_down, bool mouse_down,
    bool tool_session = false, int file_release_token = 0);
/* Only a disjoint tool-key release may coexist with a newly armed tool session. */
bool axismeld_hotbox_guard_allows_tool_session(const wmOperator *op, int trigger_type);
}  // namespace blender
