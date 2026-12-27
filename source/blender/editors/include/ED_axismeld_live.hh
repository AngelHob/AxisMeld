/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <array>
#include <string>

namespace blender {

struct bContext;

/* Snapshot of an explicit Make Live selection. Never borrow a Base or evaluated mesh between
 * updates. Entries are sorted by object and mesh identity for the snap traversal. */
struct AxisMeldMoveTargets {
  static constexpr int capacity = 32;
  using Identity = std::array<unsigned int, 2>;
  std::array<Identity, capacity> ids;
  int count;

  bool operator==(const AxisMeldMoveTargets &) const = default;
};

enum class AxisMeldMoveStatus { Inactive, Ready, Unavailable, Selected };

int ED_view3d_axismeld_live_move_count(bContext *C);
std::string ED_view3d_axismeld_live_move_members(bContext *C, bool candidate);
AxisMeldMoveStatus ED_view3d_axismeld_live_move_targets(bContext *C,
                                                       AxisMeldMoveTargets &r_targets);

}  // namespace blender
