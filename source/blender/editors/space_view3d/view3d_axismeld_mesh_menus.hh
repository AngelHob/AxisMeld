/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#include <string>
#include <string_view>

namespace blender {
struct bContext;
}

namespace blender::axismeld {
struct MenuSnapshot;

namespace mesh_menu {

inline constexpr bool supports(const std::string_view root)
{
  return root == "tools.bevel" || root == "tools.inset" || root == "tools.append" ||
         root == "tools.extrude";
}

/** Only value snapshots may cross the press/release boundary. Tool IDs are static literals. */
struct State {
  std::string_view root, tool;
  int select_mode = 0;

  int segments = 0, max_segments = 0;
  bool edge_bevel = false, clamp_overlap = false;
  std::string offset_type, miter_outer;

  bool outset = false, even = false, individual = false, relative = false;

  int divisions = 0, corners = 0, pending_points = -1;
  bool planar = false, limit = false, can_planar = true;
  float rotation = 0;
  std::string uv_mode;

  bool operator==(const State &) const = default;
};

bool read(bContext *C, std::string_view root, State &state);
void build(MenuSnapshot &snapshot, const State &state);
bool apply(bContext *C, const State &state, std::string_view id, std::string_view direction);

}  // namespace mesh_menu
}  // namespace blender::axismeld
