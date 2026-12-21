/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

#pragma once

#include <string>

#include "BLI_vector.hh"
#include "DNA_screen_types.h"
#include "DNA_space_types.h"
#include "DNA_windowmanager_enums.h"
#include "UI_axismeld_dock.hh"

namespace blender {

struct Scene;
struct wmWindow;
struct bContext;
struct wmOperatorType;
struct wmOperator;
void SCREEN_OT_axismeld_focus_outliner(wmOperatorType *ot);
wmOperatorStatus screen_dock_focus_outliner(bContext *C, wmOperator *op, bool libraries);
void SCREEN_OT_axismeld_dock(wmOperatorType *ot);
void SCREEN_OT_axismeld_panel_editor(wmOperatorType *ot);
std::string screen_dock_tab_title(const ScrArea *area, SpaceLink *sl);
void SCREEN_OT_axismeld_time_slider(wmOperatorType *ot);
bool screen_dock_timeline_folded(const wmWindow *win, const ScrArea *area);
enum class DockSide { Top, Left, Right };

/* Workspace restoration and single-instance lookup must agree on this role. */
inline bool screen_dock_reference_editor(const SpaceOutliner &space)
{
  return space.outlinevis == SO_LIBRARIES && (space.filter & SO_FILTER_ID_TYPE) &&
         space.filter_id_type == ID_LI;
}

/* The two low bits belong to temporary/full-screen spaces. Zero rank is ordinary
 * editor history. Explicit ranks keep the visual order stable on activation. */
constexpr int dock_max_tabs = 63;
inline int screen_dock_rank(const SpaceLink *sl)
{
  return static_cast<unsigned char>(sl->link_flag) >> 2;
}
inline void screen_dock_rank_set(SpaceLink *sl, int rank)
{
  BLI_assert(rank >= 0 && rank <= dock_max_tabs);
  sl->link_flag = eSpace_Link_Flag((int(sl->link_flag) & 3) | (rank << 2));
}

/* A tab owns the ordinary spaces immediately after it, up to the next tab.
 * This also works for a single unranked tab. Keep the saved list order intact
 * for older files, which have no additional history ownership information. */
inline SpaceLink *screen_dock_history_next(const SpaceLink *sl)
{
  SpaceLink *next = sl->next;
  return next && !screen_dock_rank(next) && !(next->link_flag & SPACE_FLAG_TYPE_TEMPORARY) ?
             next :
             nullptr;
}

/* Bits 1 and 2 are unused in this Blender baseline. Leave both clear to infer
 * the container from saved tab ranks in layouts predating this switch. */
enum class DockContainer : int { Automatic = 0, Native = 1, Tab = 2 };
constexpr int dock_container_mask = 3 << 1;
inline DockContainer screen_dock_container_mode(const ScrArea *area)
{
  const int mode = (int(area->flag) & dock_container_mask) >> 1;
  return mode <= int(DockContainer::Tab) ? DockContainer(mode) : DockContainer::Automatic;
}
inline void screen_dock_container_set(ScrArea *area, DockContainer mode)
{
  area->flag = eScrArea_Flag((int(area->flag) & ~dock_container_mask) | (int(mode) << 1));
}
inline bool screen_dock_tab_container(const ScrArea *area)
{
  if (!area || area->global || area->spacedata.is_empty()) {
    return false;
  }
  const DockContainer mode = screen_dock_container_mode(area);
  return mode == DockContainer::Tab ||
         (mode == DockContainer::Automatic && screen_dock_rank(area->spacedata.first()) != 0);
}

constexpr int dock_side_mask = 3 << 10;
constexpr int dock_collapse_mask = 7 << 12;
inline DockSide screen_dock_side(const ScrArea *area)
{
  const DockSide side = DockSide((int(area->flag) & dock_side_mask) >> 10);
  /* When no edge exists on this axis, collapse on the other axis. */
  if (int(area->flag) & (1 << 14)) {
    return side == DockSide::Top ? DockSide::Left : DockSide::Top;
  }
  return side;
}
inline bool screen_dock_collapsed(const ScrArea *area)
{
  return (int(area->flag) & dock_collapse_mask) != 0;
}

/* Upper bit reserved only on the UI region of a detached editor category. */
constexpr eRegion_Flag dock_page_flag = eRegion_Flag(1 << 14);
inline const char *screen_dock_page(const ARegion *region)
{
  if (region && region->regiontype == RGN_TYPE_UI && (region->flag & dock_page_flag) &&
      !region->panels_category_active.is_empty())
  {
    return region->panels_category_active.first()->idname;
  }
  return nullptr;
}
/* A selector subtype of VIEW_3D. No new SpaceLink type or file format. */
constexpr int dock_tool_settings_subtype = 1;
void screen_dock_copy_sidebar_pages(const ScrArea &source, ScrArea &copy);
const ARegion *screen_dock_tool_region(const ScrArea *area, const SpaceLink *tab);
SpaceLink *screen_dock_create_tool(ScrArea *area, const Scene *scene);
wmOperatorStatus screen_dock_focus_tool(bContext *C, ScrArea *area);
bool screen_dock_enabled(const wmWindow *win);
void screen_dock_add_outliner_tool(ScrArea *outline, ScrArea *view, const Scene *scene);
ScrArea *screen_dock_outliner_tool(const wmWindow *win);
bool screen_dock_hide_tool_category(const bContext *C);
Vector<SpaceLink *> screen_dock_tabs(const ScrArea *area);
void screen_dock_activate(bContext *C, ScrArea *area, SpaceLink *sl);

}  // namespace blender
