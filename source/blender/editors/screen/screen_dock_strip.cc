/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edscr
 */

#include <algorithm>
#include <cmath>
#include <string>

#include "DNA_userdef_types.h"

#include "BLI_listbase.hh"
#include "BLI_rect.hh"
#include "BLI_string_utf8.hh"

#include "BKE_screen.hh"
#include "BLF_api.hh"
#include "BLT_translation.hh"

#include "ED_screen.hh"
#include "UI_interface.hh"
#include "UI_resources.hh"
#include "WM_api.hh"

#include "screen_dock_state.hh"
#include "screen_dock_strip.hh"
#include "screen_intern.hh"

namespace blender {

static int scaled(const int pixels)
{
  return std::max(1, int(std::round(pixels * UI_SCALE_FAC)));
}

int screen_dock_strip_size()
{
  return scaled(19);
}

static bool dock_area_enabled(const wmWindow *win, const ScrArea *area)
{
  return win && area && !area->global && screen_dock_enabled(win) && !area->spacedata.is_empty() &&
         !(area->spacedata.first()->link_flag & SPACE_FLAG_TYPE_TEMPORARY);
}

bool screen_dock_strip_rect(const wmWindow *win, const ScrArea *area, rcti *r_rect)
{
  if (!dock_area_enabled(win, area)) {
    return false;
  }
  const DockSide side = screen_dock_side(area);
  const rcti &bounds = area->totrct;
  const int width = BLI_rcti_size_x(&bounds) + 1;
  const int height = BLI_rcti_size_y(&bounds) + 1;
  if (width <= 1 || height <= 1) {
    return false;
  }
  /* The grip belongs to a tab strip. A standalone editor never reserves space for
   * it, even if the header is hidden or too narrow for the editor selector. */
  if (!screen_dock_collapsed(area) && !screen_dock_tab_container(area)) {
    bool detached = false;
    for (const ARegion &region : area->regionbase) {
      if (screen_dock_page(&region)) {
        detached = true;
        break;
      }
    }
    if (!detached) {
      return false;
    }
  }

  /* Preserve the native controls of shallow timelines and very small editors.
   * The reserved rectangle and the hit target must shrink together. */
  const bool horizontal = side == DockSide::Top;
  const int extent = horizontal ? height : width;
  int size = screen_dock_strip_size();
  if (screen_dock_collapsed(area)) {
    /* Preserve the transport header. Old folded layouts may only fit the tab itself. */
    size = (horizontal && screen_dock_timeline_folded(win, area) &&
            extent >= ED_area_headersize() + scaled(4)) ?
               extent - ED_area_headersize() :
               std::min(extent, std::max(size, scaled(32)));
  }
  else {
    if (horizontal && height < scaled(88)) {
      size = scaled(14);
    }
    size = std::min(size, extent - (horizontal ? ED_area_headersize() : scaled(26)));
    if (size < scaled(4)) {
      return false;
    }
  }

  *r_rect = bounds;
  if (horizontal) {
    r_rect->ymin = bounds.ymax - size + 1;
  }
  else if (side == DockSide::Left) {
    r_rect->xmax = bounds.xmin + size - 1;
  }
  else {
    r_rect->xmin = bounds.xmax - size + 1;
  }
  return true;
}

void screen_dock_strip_reserve(const wmWindow *win, const ScrArea *area, rcti *rect)
{
  rcti strip;
  if (!screen_dock_strip_rect(win, area, &strip)) {
    return;
  }
  /* Keep region_rect_recursive's remainder valid even when the group is collapsed. */
  switch (screen_dock_side(area)) {
    case DockSide::Top:
      rect->ymax = std::max(rect->ymin, strip.ymin - 1);
      break;
    case DockSide::Left:
      rect->xmin = std::min(rect->xmax, strip.xmax + 1);
      break;
    case DockSide::Right:
      rect->xmax = std::max(rect->xmin, strip.xmin - 1);
      break;
  }
}

std::string screen_dock_tab_title(const ScrArea *area, SpaceLink *sl)
{
  const auto &regions = sl == area->spacedata.first() ? area->regionbase : sl->regionbase;
  for (const ARegion &region : regions) {
    if (const char *page = screen_dock_page(&region)) {
      return STREQ(page, "Tool") ? IFACE_("Tool Settings") : IFACE_(page);
    }
  }
  /* Use Blender's editor name callbacks for inactive subtypes (Timeline, UV,
   * node trees, etc.) without relinking anything in the actual group. */
  ScrArea view{};
  view.spacetype = sl->spacetype;
  view.type = BKE_spacetype_from_id(sl->spacetype);
  view.spacedata.first_ = view.spacedata.last_ = sl;
  return view.type ? IFACE_(ED_area_name(&view).c_str()) : IFACE_("Editor");
}

namespace {

struct DockTab {
  std::string title;
  int extent;
  bool active;
};

static int grip_size(const int span)
{
  return std::min(scaled(20), span / 3);
}

static Vector<DockTab> measure_tabs(const ScrArea *area, int &r_total)
{
  Vector<DockTab> items;
  r_total = 0;
  const Vector<SpaceLink *> tabs = screen_dock_tabs(area);
  for (SpaceLink *sl : tabs) {
    std::string title = screen_dock_tab_title(area, sl);
    const int columns = BLI_str_utf8_column_count(title.c_str(), title.size());
    const int length = scaled(std::clamp(7 * columns + 18, 48, 180));
    items.append({std::move(title), length, sl == area->spacedata.first()});
    r_total += length;
  }
  return items;
}

static Vector<DockTab> layout_tabs(const ScrArea *area, const int span)
{
  int total;
  Vector<DockTab> items = measure_tabs(area, total);
  const int available = span - grip_size(span);
  if (total <= available) {
    return items;
  }
  if (items.size() == 1) {
    items.first().extent = available;
    return items;
  }

  /* Reserve the active label before allocating the remaining space. A compact
   * strip should still fit one pixel per tab whenever physically possible. */
  const int others = int(items.size()) - 1;
  int remaining = available;
  for (DockTab &tab : items) {
    if (tab.active) {
      const int proportional = int(int64_t(tab.extent) * available / total);
      const int preferred = std::max(available / 2, proportional);
      total -= tab.extent;
      tab.extent = std::min({tab.extent, preferred, std::max(1, available - others)});
      remaining -= tab.extent;
      break;
    }
  }
  /* Allocate a common hit width first, then share the rest by label length.
   * Measure, draw, hit testing and insertion all retain the original order. */
  const int minimum = std::min(scaled(20), remaining / others);
  remaining -= minimum * others;
  total -= minimum * others;
  for (DockTab &tab : items) {
    if (!tab.active) {
      const int weight = tab.extent - minimum;
      const int extra = total > 0 ? int(int64_t(weight) * remaining / total) : 0;
      tab.extent = minimum + extra;
      total -= weight;
      remaining -= extra;
    }
  }
  return items;
}

static void fill(const rcti &box, const float color[4])
{
  const rctf rect = {float(box.xmin), float(box.xmax + 1), float(box.ymin), float(box.ymax + 1)};
  ui::draw_roundbox_4fv(&rect, true, 0.0f, color);
}

static void draw_label(const DockTab &tab, const DockSide side, const rcti &box, const int size)
{
  const int available = tab.extent - scaled(8);
  if (size < scaled(11) || available < scaled(7)) {
    return;
  }

  const uiFontStyle *style = UI_FSTYLE_WIDGET;
  const int font = style->uifont_id;
  BLF_size(font, std::min(float(style->points) * UI_SCALE_FAC, float(size - scaled(3))));
  const char *text = tab.title.c_str();
  const size_t len = BLF_width_to_strlen(font, text, tab.title.size(), float(available), nullptr);
  if (!len) {
    return;
  }
  const float length = BLF_width(font, text, len);
  const float height = BLF_ascender(font) + BLF_descender(font);
  const float x = BLI_rcti_cent_x_fl(&box);
  const float y = BLI_rcti_cent_y_fl(&box);
  float color[4];
  ui::theme::get_color_4fv(tab.active ? TH_TAB_TEXT_HI : TH_TAB_TEXT, color);
  BLF_color4fv(font, color);
  if (side == DockSide::Top) {
    BLF_position(font, std::round(x - length / 2), std::round(y - height / 2), 0.0f);
    BLF_draw(font, text, len);
  }
  else {
    const float sign = side == DockSide::Left ? 1.0f : -1.0f;
    BLF_enable(font, BLF_ROTATION);
    BLF_rotation(font, sign * float(M_PI_2));
    BLF_position(font, std::round(x + sign * height / 2), std::round(y - sign * length / 2), 0.0f);
    BLF_draw(font, text, len);
    BLF_disable(font, BLF_ROTATION);
  }
}

}  // namespace

bool screen_dock_wheel_hit(const wmWindow *win, const ScrArea *area, const int xy[2])
{
  rcti strip;
  return screen_dock_strip_rect(win, area, &strip) && BLI_rcti_isect_pt_v(&strip, xy) &&
         !screen_dock_collapsed(area) && screen_dock_tab_container(area) &&
         screen_dock_tabs(area).size() > 1;
}

bool screen_dock_header_hit(const wmWindow *win,
                            const ScrArea *area,
                            const ARegion *region,
                            const int xy[2])
{
  if (!region || !ELEM(region->regiontype, RGN_TYPE_HEADER, RGN_TYPE_TOOL_HEADER) ||
      !region->runtime || !region->runtime->visible || !BLI_rcti_isect_pt_v(&region->winrct, xy) ||
      !dock_area_enabled(win, area) || screen_dock_collapsed(area) ||
      screen_maya_layout_locked(win) || ui::region_active_but_get(region))
  {
    return false;
  }
  /* Leave the native split corners, scroll bars and resize handles alone. This
   * query only tests the action zones, it does not update the mutable area. */
  if (ED_area_actionzone_find_xy(const_cast<ScrArea *>(area), xy)) {
    return false;
  }
  rcti point;
  BLI_rcti_init_pt_radius(&point, xy, 1);
  if (ui::region_but_find_rect_over(region, &point)) {
    return false;
  }
  /* The movable range bar is drawn in a gap between ordinary buttons. */
  return area->spacetype != SPACE_ACTION || !timeline_range_hit(win, area, region, xy);
}

int screen_dock_strip_hit(const wmWindow *win,
                          const ScrArea *area,
                          const int xy[2],
                          int *r_gap,
                          rcti *r_marker)
{
  if (r_gap) {
    *r_gap = -1;
  }
  rcti strip;
  if (!screen_dock_strip_rect(win, area, &strip) || !BLI_rcti_isect_pt_v(&strip, xy)) {
    const ARegion *region = ED_area_find_region_xy_visual(area, RGN_TYPE_ANY, xy);
    return screen_dock_header_hit(win, area, region, xy) ? -1 : -2;
  }
  const bool top = screen_dock_side(area) == DockSide::Top;
  const int span = (top ? BLI_rcti_size_x(&strip) : BLI_rcti_size_y(&strip)) + 1;
  const int offset = top ? xy[0] - strip.xmin : strip.ymax - xy[1];
  int cursor = grip_size(span);
  if (offset < cursor) {
    return -1;
  }
  /* The gap is in the original list, before any removal. Both side strips
   * advance downwards regardless of their label rotation. */
  const auto insertion = [&](const int gap, const int boundary) {
    if (!r_gap) {
      return;
    }
    *r_gap = gap;
    if (!r_marker) {
      return;
    }
    const int width = std::min(scaled(3), span);
    const int start = std::clamp(boundary - width / 2, 0, span - width);
    *r_marker = strip;
    if (top) {
      r_marker->xmin = strip.xmin + start;
      r_marker->xmax = r_marker->xmin + width - 1;
    }
    else {
      r_marker->ymax = strip.ymax - start;
      r_marker->ymin = r_marker->ymax - width + 1;
    }
  };
  int index = 0;
  for (const DockTab &tab : layout_tabs(area, span)) {
    if (offset < cursor + tab.extent) {
      const bool after = 2 * (offset - cursor) >= tab.extent;
      insertion(index + int(after), cursor + (after ? tab.extent : 0));
      return index;
    }
    cursor += tab.extent;
    index++;
  }
  /* Blank strip beyond the last visible tab still starts a group drag on press. */
  if (index > 0) {
    insertion(index, cursor);
  }
  return -1;
}

void screen_dock_strip_draw(const wmWindow *win, const ScrArea *area)
{
  rcti strip;
  if (!screen_dock_strip_rect(win, area, &strip)) {
    return;
  }
  const DockSide side = screen_dock_side(area);
  const bool top = side == DockSide::Top;
  const int span = (top ? BLI_rcti_size_x(&strip) : BLI_rcti_size_y(&strip)) + 1;
  const int size = (top ? BLI_rcti_size_y(&strip) : BLI_rcti_size_x(&strip)) + 1;
  ui::draw_roundbox_corner_set(ui::CNR_ALL);
  float color[4];
  ui::theme::get_color_4fv(TH_TAB_BACK, color);
  color[3] = 1.0f;
  fill(strip, color);
  int cursor = grip_size(span);
  ui::theme::get_color_4fv(TH_TAB_TEXT, color);
  const int dot = scaled(2);
  for (int i : {-1, 1}) {
    const int offset = cursor / 2 + i * scaled(3);
    const int x = top ? strip.xmin + offset : BLI_rcti_cent_x(&strip);
    const int y = top ? BLI_rcti_cent_y(&strip) : strip.ymax - offset;
    fill({x - dot / 2, x + (dot - 1) / 2, y - dot / 2, y + (dot - 1) / 2}, color);
  }
  for (const DockTab &tab : layout_tabs(area, span)) {
    if (tab.extent <= 0) {
      continue;
    }
    rcti box = strip;
    if (top) {
      box.xmin += cursor;
      box.xmax = box.xmin + tab.extent - 1;
    }
    else {
      box.ymax -= cursor;
      box.ymin = box.ymax - tab.extent + 1;
    }
    cursor += tab.extent;
    ui::theme::get_color_4fv(tab.active ? TH_TAB_ACTIVE : TH_TAB_INACTIVE, color);
    fill(box, color);
    if (tab.active) {
      rcti edge = box;
      if (top) {
        edge.ymin = edge.ymax - dot + 1;
      }
      else if (side == DockSide::Left) {
        edge.xmax = edge.xmin + dot - 1;
      }
      else {
        edge.xmin = edge.xmax - dot + 1;
      }
      const float accent[4] = {0.29f, 0.59f, 0.90f, 1.0f};
      fill(edge, accent);
    }
    draw_label(tab, side, box, size);
  }
}

}  // namespace blender
