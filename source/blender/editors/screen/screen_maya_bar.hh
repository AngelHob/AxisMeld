/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include "DNA_screen_types.h"

namespace blender {

enum class MayaBar { Menu, Workspace, Status, DockButtons, ShelfRail, ShelfTabs, ShelfItems };

inline MayaBar screen_maya_bar(const ARegion *region)
{
  int n = 0;
  for (const ARegion *prev = region->prev; prev; prev = prev->prev) {
    n += prev->regiontype == RGN_TYPE_HEADER;
  }
  return MayaBar(n);
}
constexpr int maya_bar_status = 1;
constexpr int maya_bar_shelf = 2;
constexpr int maya_bar_tabs = 4;
constexpr int maya_bar_command = 8;
constexpr int maya_bar_help = 16;
constexpr int maya_bar_range = 32;
/* Hide only the Maya titles. The native menu and workspace keep this header alive. */
constexpr int maya_bar_main_menu = 64;
/* Mask the viewport button row without changing either native header flag. */
constexpr int maya_bar_model_buttons = 128;
constexpr int maya_tab_height = 21;
constexpr int maya_shelf_height = 45;
constexpr int maya_rail_width = 35;
constexpr int maya_view_header = 22;
constexpr int maya_toolbox_width = 44;
constexpr char maya_toolbox_hidden[] = "axismeld_toolbox_hidden";

}  // namespace blender
