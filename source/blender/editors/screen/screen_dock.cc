/* SPDX-FileCopyrightText: 2026 AxisMeld Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edscreen
 *
 * Native editor tabs for the Maya workspace. Keep modal previews read-only.
 * A committed move transfers the actual SpaceLink, never a reconstructed editor.
 */

#include <algorithm>
#include <memory>
#include <string>

#include "BKE_context.hh"
#include "BKE_global.hh"
#include "BKE_idprop.hh"
#include "BKE_layer.hh"
#include "BKE_screen.hh"
#include "BKE_wm_runtime.hh"
#include "BLF_api.hh"
#include "BLI_hash.hh"
#include "BLI_listbase.hh"
#include "BLI_math_vector_c.hh"
#include "BLI_rect.hh"
#include "BLI_string.hh"
#include "BLI_string_utf8.hh"
#include "BLT_lang.hh"
#include "BLT_translation.hh"
#include "DNA_action_types.h"
#include "DNA_scene_types.h"
#include "DNA_userdef_types.h"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"
#include "ED_axismeld_layout.hh"
#include "ED_screen.hh"
#include "ED_screen_types.hh"
#include "GPU_immediate.hh"
#include "GPU_state.hh"
#include "MEM_guardedalloc.h"
#include "RNA_access.hh"
#include "RNA_define.hh"
#include "UI_axismeld_dock.hh"
#include "UI_interface.hh"
#include "UI_interface_c.hh"
#include "UI_interface_layout.hh"
#include "UI_resources.hh"
#include "WM_api.hh"
#include "WM_types.hh"
#include "wm_event_system.hh"
#include "wm_window.hh"

#include "screen_dock_state.hh"
#include "screen_dock_strip.hh"
#include "screen_intern.hh"

namespace blender {

/* One identity per live origin region, shared by none of its copies. Each
 * detached category has its own record and only a weak link back to it. */
struct ui::SidebarOrigin {
  std::weak_ptr<SidebarOrigin> source;
  std::string signature;
  bool tab_clicked = false;
  int return_rank = 0;
  int return_type = SPACE_EMPTY;
};

static bool screen_maya_interface_enabled(const wmWindow *win, const bool require_normal)
{
  const bool maya = G.factory_startup ? STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") :
                                        !(U.flag & USER_AXISMELD_BLENDER_UI);
  if (!win || !win->workspace_hook || !maya) {
    return false;
  }
  const bScreen *screen = WM_window_get_active_screen(win);
  if (!screen || screen->temp || (require_normal && screen->state != SCREENNORMAL)) {
    return false;
  }
  const WorkSpace *ws = WM_window_get_active_workspace(win);
  const IDProperty *tag = ws ? IDP_GetPropertyFromGroup_null(ws->id.properties,
                                                             "axismeld_maya_layout") :
                               nullptr;
  return tag && tag->type == IDP_INT && IDP_int_get(tag) == 1;
}

bool screen_dock_enabled(const wmWindow *win)
{
  return screen_maya_interface_enabled(win, true);
}

bool screen_dock_is_sidebar_page(const ScrArea *area)
{
  return area->spacetype == SPACE_VIEW3D &&
         screen_dock_page(BKE_area_find_region_type(area, RGN_TYPE_UI)) != nullptr;
}

bool screen_maya_view_interface(const wmWindow *win)
{
  return screen_maya_interface_enabled(win, false) &&
         (!win->parent || (win->parent->workspace_hook &&
                           WM_window_get_active_workspace(win->parent) ==
                               WM_window_get_active_workspace(win)));
}

Vector<SpaceLink *> screen_dock_tabs(const ScrArea *area)
{
  Vector<SpaceLink *> tabs;
  SpaceLink *active = area->spacedata.first_as<SpaceLink>();
  if (!active || area->global || (active->link_flag & SPACE_FLAG_TYPE_TEMPORARY)) {
    return tabs;
  }
  tabs.append(active);
  if (screen_dock_rank(active)) {
    for (SpaceLink *sl = active->next; sl; sl = sl->next) {
      if (screen_dock_rank(sl) && !sl->regionbase.is_empty() &&
          !(sl->link_flag & SPACE_FLAG_TYPE_TEMPORARY))
      {
        tabs.append(sl);
      }
    }
    std::stable_sort(tabs.begin(), tabs.end(), [](const SpaceLink *a, const SpaceLink *b) {
      return screen_dock_rank(a) < screen_dock_rank(b);
    });
  }
  return tabs;
}

static std::string dock_extent_key(const int index)
{
  return "axismeld_dock_extent_" + std::to_string(index);
}

static void dock_clear_fold(bScreen *screen, ScrArea *area)
{
  area->flag = eScrArea_Flag(int(area->flag) & ~dock_collapse_mask);
  const std::string key = dock_extent_key(BLI_findindex(&screen->areabase, area));
  IDProperty *size = IDP_GetPropertyFromGroup_null(screen->id.properties, key.c_str());
  if (size && size->type == IDP_INT) {
    IDP_FreeFromGroup(screen->id.properties, size);
  }
}

void screen_dock_area_join(bScreen *screen,
                           ScrArea *kept,
                           const ScrArea *removed,
                           const eScreenDir dir)
{
  /* Absorbing the neighbor on the folded axis already expanded this area. */
  if (screen_dock_collapsed(kept) &&
      (screen_dock_side(kept) == DockSide::Top) == SCREEN_DIR_IS_VERTICAL(dir))
  {
    dock_clear_fold(screen, kept);
  }
  IDProperty *props = screen->id.properties;
  if (!props) {
    return;
  }
  /* The saved keys use the screen's area order. Move in ascending order so
   * consecutive collapsed groups never overwrite the next group's size. */
  int index = BLI_findindex(&screen->areabase, removed);
  for (const ScrArea *area = removed; area; area = area->next, index++) {
    if (!screen_dock_collapsed(area)) {
      continue;
    }
    IDProperty *size = IDP_GetPropertyFromGroup(props, dock_extent_key(index).c_str());
    if (!size || size->type != IDP_INT) {
      continue;
    }
    if (area == removed) {
      IDP_FreeFromGroup(props, size);
      continue;
    }
    IDP_RemoveFromGroup(props, size);
    STRNCPY(size->name, dock_extent_key(index - 1).c_str());
    IDP_ReplaceInGroup(props, size);
  }
}

namespace {

enum DockAction {
  Drag,
  Select,
  Float,
  Merge,
  Left,
  Right,
  Top,
  Bottom,
  Duplicate,
  Close,
  Toggle,
  AlignTop,
  AlignLeft,
  AlignRight,
  Sidebar,
  UseTabs,
  UseNative,
  AddTab,
  Invalid,
};

struct DockTarget {
  wmWindow *win = nullptr;
  ScrArea *area = nullptr;
  DockAction action = Invalid;
  int slot = -1;
  rcti marker = {};
};

static void dock_reindex(const Vector<SpaceLink *> &tabs)
{
  for (const int i : tabs.index_range()) {
    screen_dock_rank_set(tabs[i], tabs.size() == 1 ? 0 : i + 1);
  }
}

static void dock_refresh(wmWindow *win)
{
  bScreen *screen = WM_window_get_active_screen(win);
  screen->do_refresh = true;
  screen->do_draw = true;
  for (ScrArea &area : screen->areabase) {
    area.flag |= AREA_FLAG_REGION_SIZE_UPDATE;
    ED_area_tag_redraw(&area);
  }
  WM_event_add_mousemove(win);
}

static void dock_context(bContext *C, wmWindow *win, ScrArea *area)
{
  CTX_wm_window_set(C, win);
  CTX_wm_area_set(C, area);
  CTX_wm_region_set(C, nullptr);
  WM_window_get_active_screen(win)->active_region = nullptr;
}

static void dock_set_side(ScrArea *area, DockSide side)
{
  area->flag = eScrArea_Flag((int(area->flag) & ~dock_side_mask) | (int(side) << 10));
}

static bool dock_bottom_timeline(const wmWindow *win, const ScrArea *area)
{
  if (area->spacetype != SPACE_ACTION || area->global || !area->v1 ||
      area->spacedata.is_empty())
  {
    return false;
  }
  rcti rect;
  WM_window_screen_rect_calc(win, &rect);
  return area->v1->vec.y == rect.ymin &&
         area->spacedata.first_as<SpaceAction>()->mode == SACTCONT_TIMELINE;
}

static bool dock_timeline_header(const wmWindow *win, const ScrArea *area)
{
  if (!dock_bottom_timeline(win, area) || screen_dock_side(area) != DockSide::Top ||
      !screen_maya_layout(win) || screen_dock_tabs(area).size() != 1)
  {
    return false;
  }
  const ARegion *header = BKE_area_find_region_type(area, RGN_TYPE_HEADER);
  return header && !(header->flag & (RGN_FLAG_HIDDEN | RGN_FLAG_POLL_FAILED));
}

static int dock_timeline_extent()
{
  return ED_area_headersize() + int(14 * UI_SCALE_FAC) + 2;
}

enum class FoldMode { Independent, Shared, Restore, Resize };

/* Move only a connected internal boundary. Preserve T-junctions and leave every
 * neighboring editor its native minimum size. Store the last extent on the screen
 * (never on the scene or in a global pointer cache). */
static bool dock_fold_axis(const wmWindow *win,
                           ScrArea *area,
                           const FoldMode mode,
                           const bool alternate = false,
                           const bool timeline_only = false)
{
  bScreen *screen = WM_window_get_active_screen(win);
  if (screen->areabase.is_single()) {
    return false;
  }
  const int saved = (int(area->flag) & dock_collapse_mask) >> 12;
  const int saved_edge = saved & 3;
  const bool vertical = (screen_dock_side(area) != DockSide::Top) != alternate;
  const auto coord = [vertical](ScrVert *v) -> short & { return vertical ? v->vec.x : v->vec.y; };
  const int start = coord(area->v1), end = coord(area->v3);
  const int extent = end - start;
  const int minimum = vertical ? int(AREAMINX * UI_SCALE_FAC) + 2 : ED_area_headersize() + 2;
  const std::string key = dock_extent_key(BLI_findindex(&screen->areabase, area));
  const IDProperty *prev = IDP_GetPropertyFromGroup_null(screen->id.properties, key.c_str());
  const int span = vertical ? WM_window_native_pixel_x(win) : WM_window_native_pixel_y(win);
  /* Screen custom properties can be missing, edited, or saved on a larger display.
   * Validate before subtracting to avoid overflow and inverted region bounds. */
  const int stored = prev && prev->type == IDP_INT ? IDP_int_get(prev) : 0;
  const int restored = stored > minimum && stored <= span ?
                           stored :
                           std::max(minimum, std::min(int(UI_UNIT_X * 12), span));
  const bool header = !vertical && dock_timeline_header(win, area);
  const int folded = header ? dock_timeline_extent() : minimum;
  const int want = mode == FoldMode::Restore ? restored : folded;
  if (mode == FoldMode::Resize && extent == want) {
    return true;
  }
  const int near = start + end > span ? 1 : 2;
  for (int attempt = 0; attempt < (saved_edge ? 1 : 2); attempt++) {
    const int side = saved_edge ? saved_edge : (attempt ? 3 - near : near);
    if (timeline_only && side != 2) {
      continue;
    }
    ScrVert *a = side == 1 ? area->v1 : area->v3;
    ScrVert *b = (side == 1) == vertical ? area->v2 : area->v4;
    ScrEdge *edge = BKE_screen_find_edge(screen, a, b);
    if (!edge) {
      continue;
    }
    screen_geom_select_connected_edge(win, edge);
    const int sign = side == 1 ? 1 : -1;
    int delta = sign * (extent - want);
    bool internal = false;
    bool coupled = false;
    for (ScrArea &other : screen->areabase) {
      if (&other == area) {
        continue;
      }
      const bool lo = other.v1->flag && (vertical ? other.v2 : other.v4)->flag;
      const bool hi = other.v3->flag && (vertical ? other.v4 : other.v2)->flag;
      internal |= (side == 1 ? hi : lo);
      coupled |= (side == 1 ? lo : hi);
      const int room = std::max(0, coord(other.v3) - coord(other.v1) - minimum);
      if (lo) {
        delta = std::min(delta, room);
      }
      if (hi) {
        delta = std::max(delta, -room);
      }
    }
    const bool valid = internal && (!coupled || mode != FoldMode::Independent) &&
                       (!timeline_only || (!coupled && delta == sign * (extent - want) &&
                                           (!saved_edge || want > folded))) &&
                       (saved_edge || (extent > folded && abs(delta) > 1));
    ED_screen_verts_iter(win, screen, v)
    {
      if (valid && v->flag) {
        coord(v) += delta;
      }
      v->flag = 0;
    }
    if (valid) {
      if (mode == FoldMode::Resize) {
        /* Keep both the original expanded size and the tab strip direction. */
        return true;
      }
      if (mode == FoldMode::Restore) {
        dock_clear_fold(screen, area);
      }
      else {
        IDP_ReplaceInGroup(IDP_EnsureProperties(&screen->id), IDP_NewInt(extent, key.c_str()));
        area->flag = eScrArea_Flag((int(area->flag) & ~dock_collapse_mask) |
                                   ((side | (alternate ? 4 : 0)) << 12));
      }
      return true;
    }
  }
  return false;
}

static bool dock_fold(wmWindow *win, ScrArea *area)
{
  if (screen_dock_collapsed(area)) {
    if (!dock_fold_axis(win, area, FoldMode::Restore)) {
      /* Old files can retain a fold after its internal edge was removed.
       * The area already grew into the freed space. Let it be used again. */
      dock_clear_fold(WM_window_get_active_screen(win), area);
    }
    return true;
  }
  /* The default Outliner shares its bottom edge with the viewport. Try its
   * free side before shrinking both editors into the timeline. A full grid
   * may only have connected edges, so keep those as a last resort. */
  for (const FoldMode mode : {FoldMode::Independent, FoldMode::Shared}) {
    if (dock_fold_axis(win, area, mode) || dock_fold_axis(win, area, mode, true)) {
      return true;
    }
  }
  return false;
}

static bool dock_valid_area(const wmWindow *win, const ScrArea *area)
{
  if (!screen_dock_enabled(win) || !area ||
      BLI_findindex(&WM_window_get_active_screen(win)->areabase, area) == -1 || area->global ||
      area->spacedata.is_empty() || area->regionbase.is_empty() || !area->type)
  {
    return false;
  }
  for (const SpaceLink &sl : area->spacedata) {
    if (sl.link_flag & SPACE_FLAG_TYPE_TEMPORARY) {
      return false;
    }
  }
  return true;
}

/* A modal edit owns its editor regions until it commits or cancels. Check both
 * ends of a transfer, including calls from a script or a menu during a drag. */
static bool dock_busy(const wmWindow *win, const ScrArea *area, const wmOperator *self)
{
  if (G.moving) {
    return true;
  }
  for (const wmEventHandler &base : win->runtime->modalhandlers) {
    if (base.type != WM_HANDLER_TYPE_OP || (base.flag & WM_HANDLER_DO_FREE)) {
      continue;
    }
    const auto &handler = reinterpret_cast<const wmEventHandler_Op &>(base);
    if (handler.op && handler.op != self &&
        (handler.context.area == area || handler.is_fileselect ||
         (handler.op->type->flag & OPTYPE_BLOCKING)))
    {
      return true;
    }
  }
  return false;
}

static void dock_discard(ScrArea *area, SpaceLink *sl)
{
  BLI_assert(sl != area->spacedata.first());
  BLI_remlink(&area->spacedata, sl);
  ListBaseT<SpaceLink> discarded = {};
  BLI_addtail(&discarded, sl);
  BKE_spacedata_freelist(&discarded);
}

static bool dock_duplicate(bContext *C, ScrArea *area, SpaceLink *sl, Vector<SpaceLink *> &tabs)
{
  if (tabs.size() >= dock_max_tabs) {
    return false;
  }
  /* Build the whole copy off-list. Never expose a partial history if one of
   * the editors cannot be duplicated. */
  ListBaseT<SpaceLink> copies = {};
  for (SpaceLink *item = sl; item; item = screen_dock_history_next(item)) {
    SpaceType *type = BKE_spacetype_from_id(item->spacetype);
    SpaceLink *duplicate = type && type->duplicate ? type->duplicate(item) : nullptr;
    if (!duplicate) {
      BKE_spacedata_freelist(&copies);
      return false;
    }
    duplicate->regionbase.clear_no_delete();
    const auto &regions = item == area->spacedata.first() ? area->regionbase : item->regionbase;
    for (const ARegion &region : regions) {
      ARegion *copy = BKE_area_region_copy(type, &region);
      /* The active category identifies a detached page, even in hidden history. */
      if (const char *page = screen_dock_page(&region)) {
        ui::panel_category_active_set(copy, page);
      }
      BLI_addtail(&duplicate->regionbase, copy);
    }
    BLI_addtail(&copies, duplicate);
  }
  SpaceLink *copy = copies.first();
  BLI_movelisttolist(&area->spacedata, &copies);
  tabs.insert(tabs.first_index_of(sl) + 1, copy);
  dock_reindex(tabs);
  screen_dock_activate(C, area, copy);
  return true;
}

/* A detached Maya category is a temporary, otherwise empty VIEW_3D. Never
 * consume an editor with its own history, or an entire multi-tab group. */
static const ARegion *dock_return_region(const ScrArea *area, const SpaceLink *tab)
{
  if (!area) {
    return nullptr;
  }
  if (!tab) {
    if (!area->spacedata.is_single()) {
      return nullptr;
    }
    tab = area->spacedata.first();
  }
  if (tab->spacetype != SPACE_VIEW3D || screen_dock_history_next(tab)) {
    return nullptr;
  }
  const auto &regions = tab == area->spacedata.first() ? area->regionbase : tab->regionbase;
  for (const ARegion &region : regions) {
    const char *page = screen_dock_page(&region);
    if (page && STR_ELEM(page, "Channel Box", "Attribute Editor", "Modeling Toolkit", "Tool")) {
      return &region;
    }
  }
  return nullptr;
}

}  // namespace

static SpaceLink *dock_category_space(ScrArea *src, const Scene *scene, const std::string &page)
{
  SpaceLink *space = BKE_spacetype_from_id(SPACE_VIEW3D)->create(src, scene);
  for (ARegion &region : space->regionbase) {
    if (region.regiontype == RGN_TYPE_UI) {
      region.flag |= dock_page_flag;
      region.flag &= ~RGN_FLAG_HIDDEN;
      auto *category = MEM_new<PanelCategoryStack>(__func__);
      STRNCPY_UTF8(category->idname, page.c_str());
      BLI_addhead(&region.panels_category_active, category);
      if (page == "Channel Box") {
        if (ARegion *sidebar = BKE_area_find_region_type(src, RGN_TYPE_UI)) {
          ui::channel_split_set(region, ui::channel_split_get(*sidebar));
        }
      }
    }
  }
  return space;
}

SpaceLink *screen_dock_create_tool(ScrArea *area, const Scene *scene)
{
  return dock_category_space(area, scene, "Tool");
}

void screen_dock_add_outliner_tool(ScrArea *outline, ScrArea *view, const Scene *scene)
{
  SpaceLink *tool = screen_dock_create_tool(view, scene);
  screen_dock_rank_set(outline->spacedata.first(), 1);
  screen_dock_rank_set(tool, 2);
  BLI_addtail(&outline->spacedata, tool);
}

/* A selector-created Tool editor may have history. Only merging it back into a
 * sidebar needs dock_return_region's stricter rules for consuming the space. */
const ARegion *screen_dock_tool_region(const ScrArea *area, const SpaceLink *tab)
{
  if (!tab || tab->spacetype != SPACE_VIEW3D) {
    return nullptr;
  }
  const ARegion *region = BKE_spacedata_find_region_type(tab, area, RGN_TYPE_UI);
  const char *page = screen_dock_page(region);
  return page && STREQ(page, "Tool") ? region : nullptr;
}

static bool dock_tool_tab(const ScrArea *area, const SpaceLink *tab)
{
  return screen_dock_tool_region(area, tab) != nullptr;
}

static bool dock_tool_view(const wmWindow *win, const ScrArea *area);

/* An unbound Tool tab can use a single visible view. A recorded source must
 * still exist, even when a different view is now the only one left. */
static ScrArea *dock_tool_tab_source(const wmWindow *owner,
                                     const ui::SidebarOrigin *record,
                                     bScreen *&r_screen)
{
  const auto identity = record ? record->source.lock() : nullptr;
  if (record && !identity) {
    return nullptr;
  }
  bScreen *screen = WM_window_get_active_screen(owner);
  ScrArea *match = nullptr;
  for (ScrArea &area : screen->areabase) {
    if (!dock_tool_view(owner, &area)) {
      continue;
    }
    const ARegion *sidebar = BKE_area_find_region_type(&area, RGN_TYPE_UI);
    if (identity && sidebar->runtime->sidebar_origin != identity) {
      continue;
    }
    if (match) {
      return nullptr;
    }
    match = &area;
  }
  if (match) {
    r_screen = screen;
  }
  return match;
}

static void dock_bind_region(const ARegion &panel, ARegion *source)
{
  auto record = std::make_shared<ui::SidebarOrigin>();
  if (source) {
    auto &identity = source->runtime->sidebar_origin;
    if (!identity) {
      identity = std::make_shared<ui::SidebarOrigin>();
    }
    record->source = identity;
  }
  panel.runtime->sidebar_origin = std::move(record);
}

static void dock_remember_tool_tab(const wmWindow *owner, const ScrArea *src, SpaceLink *tab)
{
  const ARegion *panel = screen_dock_tool_region(src, tab);
  if (!panel || !panel->runtime || panel->runtime->sidebar_origin) {
    return;
  }
  bScreen *screen = nullptr;
  if (ScrArea *view = dock_tool_tab_source(owner, nullptr, screen)) {
    dock_bind_region(*panel, BKE_area_find_region_type(view, RGN_TYPE_UI));
  }
}

/* Derive the pairing from live tabs, never from a translated label or editor history.
 * Moving either tab out of the group immediately restores ordinary sidebar behavior. */
ScrArea *screen_dock_outliner_tool(const wmWindow *win)
{
  if (!screen_dock_enabled(win) || win->parent) {
    return nullptr;
  }
  ScrArea *found = nullptr;
  for (ScrArea &area : WM_window_get_active_screen(win)->areabase) {
    if (area.spacedata.is_empty() || !screen_dock_rank(area.spacedata.first())) {
      continue;
    }
    bool outline = false;
    int tools = 0;
    for (const SpaceLink *tab : screen_dock_tabs(&area)) {
      outline |= tab->spacetype == SPACE_OUTLINER;
      tools += int(dock_tool_tab(&area, tab));
    }
    if (outline && tools) {
      if (found || tools != 1) {
        return nullptr;
      }
      found = &area;
    }
  }
  return found;
}

bool screen_maya_sidebar_compact(const bContext *C, const ARegion *region)
{
  const ScrArea *area = CTX_wm_area(C);
  const wmWindow *win = CTX_wm_window(C);
  if (!area || area->spacetype != SPACE_VIEW3D || !region || region->regiontype != RGN_TYPE_UI ||
      screen_dock_page(region) || !win || !screen_maya_layout(win))
  {
    return false;
  }
  for (const ScrArea &candidate : CTX_wm_screen(C)->areabase) {
    if (candidate.spacetype == SPACE_PROPERTIES) {
      const ARegion *nav = BKE_area_find_region_type(&candidate, RGN_TYPE_NAV_BAR);
      if (nav && RGN_ALIGN_ENUM_FROM_MASK(nav->alignment) == RGN_ALIGN_RIGHT) {
        return true;
      }
    }
  }
  return false;
}

bool screen_dock_hide_tool_category(const bContext *C)
{
  const ScrArea *area = CTX_wm_area(C);
  return area && area->spacetype == SPACE_VIEW3D &&
         !screen_dock_page(BKE_area_find_region_type(area, RGN_TYPE_UI)) &&
         screen_dock_outliner_tool(CTX_wm_window(C));
}

bool screen_maya_panel_ready(bContext *C, wmWindow *child)
{
  wmWindow *owner = CTX_wm_window(C);
  ScrArea *area = CTX_wm_area(C);
  const auto single = [](ScrArea *a) {
    return a && a->spacetype == SPACE_VIEW3D && !a->butspacetype && !a->global &&
           !screen_dock_collapsed(a) && screen_dock_tabs(a).size() == 1 &&
           !screen_dock_rank(a->spacedata.first());
  };
  if (!owner || !screen_maya_layout(owner) || screen_maya_layout_locked(owner) ||
      CTX_wm_screen(C) != WM_window_get_active_screen(owner) || !single(area))
  {
    return false;
  }
  bool found = false;
  for (ScrArea &other : CTX_wm_screen(C)->areabase) {
    found |= &other == area;
    if (&other != area && other.spacetype == SPACE_VIEW3D) {
      return false;
    }
  }
  if (!found) {
    return false;
  }
  if (!child) {
    return true;
  }
  if (child->parent != owner || !screen_dock_enabled(child) ||
      WM_window_get_active_screen(child)->animtimer ||
      WM_window_get_active_workspace(child) != WM_window_get_active_workspace(owner) ||
      WM_window_get_active_scene(child) != WM_window_get_active_scene(owner) ||
      !STREQ(child->view_layer_name, owner->view_layer_name) ||
      !child->global_areas.areabase.is_empty())
  {
    return false;
  }
  /* Closing a window also recursively closes its children. */
  for (const wmWindow &other : CTX_wm_manager(C)->windows) {
    if (other.parent == child) {
      return false;
    }
  }
  bScreen *screen = WM_window_get_active_screen(child);
  ScrArea *floating = screen->areabase.first();
  return screen->areabase.is_single() && single(floating) && floating->spacedata.is_single() &&
         !dock_return_region(floating, nullptr);
}

/* Only the active View3D travels. The owner's other editors never enter the disposable window. */
static void dock_exchange_panel(bContext *C, wmWindow *child)
{
  wmWindow *owner = CTX_wm_window(C);
  ScrArea *area = CTX_wm_area(C);
  ScrArea *floating = WM_window_get_active_screen(child)->areabase.first();
  dock_context(C, owner, area);
  ED_area_exit(C, area);
  dock_context(C, child, floating);
  ED_area_exit(C, floating);
  SpaceLink *a = area->spacedata.first();
  SpaceLink *b = floating->spacedata.first();
  BLI_remlink(&area->spacedata, a);
  BLI_remlink(&floating->spacedata, b);
  BLI_addhead(&area->spacedata, b);
  BLI_addhead(&floating->spacedata, a);
  std::swap(area->regionbase, floating->regionbase);
  ED_area_init(C, child, floating);
  dock_refresh(child);
  dock_context(C, owner, area);
  ED_area_init(C, owner, area);
  dock_refresh(owner);
  WM_event_add_notifier(C, NC_SCREEN | NA_EDITED, nullptr);
}

wmWindow *screen_maya_float_panel(bContext *C)
{
  wmWindow *owner = CTX_wm_window(C);
  ScrArea *area = CTX_wm_area(C);
  if (!screen_maya_panel_ready(C, nullptr) || dock_busy(owner, area, nullptr)) {
    return nullptr;
  }
  const int x = owner->posx + area->totrct.xmin;
  const int y = owner->posy + area->totrct.ymin;
  const rcti rect = {x, x + area->winx, y, y + area->winy};
  wmWindow *child = WM_window_open(
      C, nullptr, &rect, SPACE_VIEW3D, false, false, false, WIN_ALIGN_ABSOLUTE, nullptr, nullptr);
  dock_context(C, owner, area);
  if (!child) {
    return nullptr;
  }
  dock_exchange_panel(C, child);
  return child;
}

bool screen_maya_return_panel(bContext *C, wmWindow *child)
{
  wmWindow *owner = CTX_wm_window(C);
  ScrArea *area = CTX_wm_area(C);
  /* Menu and drag handlers have released the child by the time we commit. */
  if (!child || !screen_maya_panel_ready(C, child) || dock_busy(owner, area, nullptr) ||
      !child->runtime->modalhandlers.is_empty())
  {
    return false;
  }
  dock_exchange_panel(C, child);
  dock_context(C, child, nullptr);
  wm_window_close_request(C, CTX_wm_manager(C), child);
  dock_context(C, owner, area);
  return true;
}

namespace {

static bool dock_sidebar_rect(ScrArea *area, rcti &rect)
{
  if (area->spacetype != SPACE_VIEW3D || screen_dock_collapsed(area)) {
    return false;
  }
  ARegion *region = BKE_area_find_region_type(area, RGN_TYPE_UI);
  if (!region || !region->runtime->type || (region->flag & (dock_page_flag | RGN_FLAG_POLL_FAILED))) {
    return false;
  }
  if (!(region->flag & RGN_FLAG_HIDDEN) && region->winx > 1) {
    rect = region->winrct;
    return true;
  }
  /* The active category hides the sidebar on tear-off. Keep its old footprint
   * available, leaving the middle of the view for ordinary tab merges. */
  rect = area->totrct;
  const int width = std::min(int(area->winx * 0.40f),
                             int(std::max<int>(region->sizex, 64) * UI_SCALE_FAC));
  if (RGN_ALIGN_ENUM_FROM_MASK(region->alignment) == RGN_ALIGN_LEFT) {
    rect.xmax = rect.xmin + width;
  }
  else {
    rect.xmin = rect.xmax - width;
  }
  return true;
}

static DockTarget dock_sidebar_target(wmWindow *source,
                                      wmWindow *win,
                                      const int local[2],
                                      const wmOperator *op)
{
  if (!screen_dock_enabled(win) || screen_maya_layout_locked(win) ||
      WM_window_get_active_workspace(win) != WM_window_get_active_workspace(source) ||
      win->scene != source->scene || !STREQ(win->view_layer_name, source->view_layer_name))
  {
    return {};
  }
  ScrArea *area = BKE_screen_find_area_xy(WM_window_get_active_screen(win), SPACE_TYPE_ANY, local);
  if (!dock_valid_area(win, area) || dock_busy(win, area, op)) {
    return {};
  }
  /* The cursor is already in destination pixels, even when looking through
   * the floating page. Measure both the strip and the hidden sidebar there. */
  const bool switch_dpi = win != source && win->runtime && win->runtime->ghostwin &&
                          source->runtime && source->runtime->ghostwin;
  if (switch_dpi) {
    WM_window_dpi_set_userdef(win);
  }
  rcti rect;
  const bool hit = screen_dock_strip_hit(win, area, local) == -2 &&
                   dock_sidebar_rect(area, rect) && BLI_rcti_isect_pt_v(&rect, local);
  if (switch_dpi) {
    WM_window_dpi_set_userdef(source);
  }
  if (hit) {
    return {win, area, Sidebar, -1, rect};
  }
  return {};
}

static DockTarget dock_target(wmWindow *source,
                              const ScrArea *origin,
                              const SpaceLink *tab,
                              const wmOperator *op,
                              const int xy[2],
                              DockAction action)
{
  if (action == Float) {
    return {nullptr, nullptr, Float};
  }
  int local[2];
  wmWindow *win = WM_window_find_under_cursor(source, xy, local);
  /* A torn-off view commonly covers the original panel. Target only its own placeholder
   * through the center of the child, leaving edge splits and ordinary tabs alone. */
  if (win == source && source->parent && origin && action == Drag &&
      screen_maya_layout(source->parent) && !screen_maya_layout_locked(source->parent) &&
      WM_window_get_active_screen(source)->areabase.is_single() && origin->spacedata.is_single() &&
      screen_dock_strip_hit(source, origin, local) == -2 &&
      (WM_capabilities_flag() & WM_CAPABILITY_WINDOW_POSITION))
  {
    wmWindow *owner = source->parent;
    int point[2] = {local[0], local[1]};
    wm_cursor_position_to_ghost_screen_coords(source, &point[0], &point[1]);
    wm_cursor_position_from_ghost_screen_coords(owner, &point[0], &point[1]);
    ScrArea *area = BKE_screen_find_area_xy(WM_window_get_active_screen(owner), SPACE_VIEW3D, point);
    if (dock_valid_area(owner, area) && !dock_busy(owner, area, op) &&
        screen_maya_panel_pair(owner, area, source, const_cast<ScrArea *>(origin)))
    {
      const auto in_center = [](const ScrArea *pane, const int pos[2]) {
        const rcti &r = pane->totrct;
        return std::min(pos[0] - r.xmin, r.xmax - pos[0]) > 0.22f * pane->winx &&
               std::min(pos[1] - r.ymin, r.ymax - pos[1]) > 0.22f * pane->winy;
      };
      if (in_center(area, point) && in_center(origin, local)) {
        return {owner, area, Merge};
      }
    }
  }
  if (win && action == Drag && dock_return_region(origin, tab)) {
    /* A floating category often covers the exact spot it came from. Only
     * look through that one-page child, and only for a real parent sidebar. */
    wmWindow *target = win;
    int point[2] = {local[0], local[1]};
    if (win == source && source->parent &&
        WM_window_get_active_screen(source)->areabase.is_single() &&
        origin->spacedata.is_single() && screen_dock_strip_hit(source, origin, local) == -2 &&
        (WM_capabilities_flag() & WM_CAPABILITY_WINDOW_POSITION))
    {
      target = source->parent;
      wm_cursor_position_to_ghost_screen_coords(source, &point[0], &point[1]);
      wm_cursor_position_from_ghost_screen_coords(target, &point[0], &point[1]);
    }
    const DockTarget sidebar = dock_sidebar_target(source, target, point, op);
    if (sidebar.action == Sidebar) {
      return sidebar;
    }
  }
  /* A whole one-area child cannot split against itself. Its outer drop zones may
   * cover the intended parent edge. Preserve center-to-move and the tab strip,
   * and resolve an otherwise impossible self-split against the parent only. */
  if (action == Drag && win == source && origin && source->parent &&
      (!tab || screen_dock_tabs(origin).size() == 1) &&
      WM_window_get_active_screen(source)->areabase.is_single() &&
      screen_dock_strip_hit(source, origin, local) == -2 &&
      (WM_capabilities_flag() & WM_CAPABILITY_WINDOW_POSITION))
  {
    const rcti &r = origin->totrct;
    if (std::min(local[0] - r.xmin, r.xmax - local[0]) <= 0.22f * origin->winx ||
        std::min(local[1] - r.ymin, r.ymax - local[1]) <= 0.22f * origin->winy)
    {
      wmWindow *owner = source->parent;
      if (screen_dock_enabled(owner)) {
        wm_cursor_position_to_ghost_screen_coords(source, &local[0], &local[1]);
        wm_cursor_position_from_ghost_screen_coords(owner, &local[0], &local[1]);
        if (!BKE_screen_find_area_xy(WM_window_get_active_screen(owner), SPACE_TYPE_ANY, local)) {
          return {nullptr, nullptr, Float};
        }
        win = owner;
      }
    }
  }
  if (!win) {
    rcti bounds;
    WM_window_rect_calc(source, &bounds);
    if (!BLI_rcti_isect_pt_v(&bounds, xy)) {
      return {nullptr, nullptr, action == Drag ? Float : Invalid};
    }
    return {};
  }
  if (screen_maya_layout_locked(win) ||
      WM_window_get_active_workspace(win) != WM_window_get_active_workspace(source) ||
      win->scene != source->scene || !STREQ(win->view_layer_name, source->view_layer_name))
  {
    return {};
  }
  ScrArea *area = BKE_screen_find_area_xy(WM_window_get_active_screen(win), SPACE_TYPE_ANY, local);
  if (!dock_valid_area(win, area) || dock_busy(win, area, op)) {
    return {};
  }
  int gap = -1;
  rcti marker{};
  /* Window-local coordinates need the destination's tab widths as well. */
  const bool switch_dpi = action == Drag && win != source && win->runtime &&
                          win->runtime->ghostwin && source->runtime && source->runtime->ghostwin;
  if (switch_dpi) {
    WM_window_dpi_set_userdef(win);
  }
  const int hit = screen_dock_strip_hit(
      win, area, local, action == Drag ? &gap : nullptr, &marker);
  if (switch_dpi) {
    WM_window_dpi_set_userdef(source);
  }
  if (gap >= 0) {
    if (area == origin) {
      if (!tab) {
        return {};
      }
      const Vector<SpaceLink *> tabs = screen_dock_tabs(area);
      const int from = tabs.first_index_of_try(const_cast<SpaceLink *>(tab));
      if (from < 0 || gap == from || gap == from + 1) {
        /* Dropping beside the source must not even activate an inactive tab. */
        return {};
      }
      if (from < gap) {
        gap--;
      }
    }
    return {win, area, Merge, gap, marker};
  }
  const rcti &r = area->totrct;
  const int x = local[0] - r.xmin, y = r.ymax - local[1];
  if (action == Drag) {
    const int zone = int(40 * UI_SCALE_FAC);
    if (hit != -2 || x + y < zone || screen_dock_collapsed(area)) {
      action = Merge;
    }
    else {
      const float dx = float(x) / std::max<int>(1, area->winx);
      const float dy = float(y) / std::max<int>(1, area->winy);
      const float d = std::min({dx, dy, 1 - dx, 1 - dy});
      /* Dragging into our own content has no merge target. Undock there,
       * preserving the original hit rules for tabs, corners and splits. */
      if (d > 0.22f && area == origin) {
        return {nullptr, nullptr, Float};
      }
      action = d > 0.22f ? Merge : d == dx ? Left : d == dy ? Top : dx > dy ? Right : Bottom;
    }
  }
  if (action != Merge && (screen_dock_collapsed(area) ||
                          (ELEM(action, Left, Right) ? area->winx < 4 * AREAMINX * UI_SCALE_FAC :
                                                       area->winy < 4 * ED_area_headersize())))
  {
    return {};
  }
  return {win, area, action, hit};
}

/* Closing the source is deliberately last. Area joins can resize other areas
 * or invalidate their pointers. No destination pointers are touched afterwards. */
static void dock_close_empty(bContext *C, wmOperator *op, wmWindow *win, ScrArea *area)
{
  bScreen *screen = WM_window_get_active_screen(win);
  dock_context(C, win, nullptr);
  if (screen->areabase.is_single()) {
    if (win->parent && win->global_areas.areabase.is_empty()) {
      wm_window_close_request(C, CTX_wm_manager(C), win);
      return;
    }
  }
  else {
    screen_area_close(C, op->reports, screen, area);
  }
  dock_refresh(win);
}

static void dock_remember_sidebar(wmWindow *owner, ScrArea *area, wmWindow *child, ScrArea *dst);

/** Common and the floating editor must agree on a single source. A tie is ambiguous. */
static ScrArea *dock_properties_view(const wmWindow *win, const ScrArea *props)
{
  if (!props->v1 || !props->v3) {
    return nullptr;
  }
  ScrArea *match = nullptr;
  int best = 0;
  for (ScrArea &view : WM_window_get_active_screen(win)->areabase) {
    if (!view.v1 || !view.v3 ||
        (view.v3->vec.x != props->v1->vec.x && view.v1->vec.x != props->v3->vec.x) ||
        !dock_tool_view(win, &view))
    {
      continue;
    }
    const int overlap = std::min(view.v3->vec.y, props->v3->vec.y) -
                        std::max(view.v1->vec.y, props->v1->vec.y);
    if (overlap >= best) {
      match = overlap > best ? &view : nullptr;
      best = overlap;
    }
  }
  return match;
}

/* Floating a native Properties editor keeps its original 3D source. Use the same
 * per-region weak identity as the Tool tab. Never pick an unrelated viewport when
 * the source was removed, hidden behind a tab, or duplicated into another area. */
static void dock_remember_properties(wmWindow *win, ScrArea *src, SpaceLink *tab)
{
  if (tab->spacetype != SPACE_PROPERTIES) {
    return;
  }
  auto &regions = tab == src->spacedata.first() ? src->regionbase : tab->regionbase;
  for (ARegion &nav : regions) {
    if (nav.regiontype != RGN_TYPE_NAV_BAR || !nav.runtime) {
      continue;
    }
    ScrArea *view = dock_properties_view(win, src);
    dock_bind_region(nav, view ? BKE_area_find_region_type(view, RGN_TYPE_UI) : nullptr);
    return;
  }
}

static bool dock_transfer(bContext *C,
                          wmOperator *op,
                          wmWindow *srcwin,
                          ScrArea *src,
                          Vector<SpaceLink *> tabs,
                          SpaceLink *chosen,
                          DockTarget to,
                          const int xy[2])
{
  const std::string page = RNA_string_get(op->ptr, "page");
  const bool panel = !page.empty();
  if (panel &&
      (src->spacetype != SPACE_VIEW3D ||
       !STR_ELEM(page.c_str(), "Channel Box", "Attribute Editor", "Modeling Toolkit", "Tool")))
  {
    return false;
  }
  if (to.action == Invalid || screen_maya_layout_locked(srcwin) || screen_dock_collapsed(src)) {
    return false;
  }
  /* A grip carries the group. A tab carries just that instance. */
  const bool empty = !panel && (!chosen || tabs.size() == 1);
  if (empty && srcwin->parent && to.win != srcwin &&
      WM_window_get_active_screen(srcwin)->areabase.is_single())
  {
    /* Moving the last editor closes its child window. Do not implicitly close
     * dialogs or lose the screen that owns the animation timer. */
    if (WM_window_get_active_screen(srcwin)->animtimer) {
      return false;
    }
    for (const wmWindow &other : CTX_wm_manager(C)->windows) {
      if (other.parent == srcwin) {
        return false;
      }
    }
  }
  if (to.action == Sidebar) {
    const ARegion *returning = dock_return_region(src, chosen);
    const char *category = screen_dock_page(returning);
    ARegion *sidebar = BKE_area_find_region_type(to.area, RGN_TYPE_UI);
    /* An inactive category tab can return to the visible view in its own group.
     * Never discard the receiving view or its entire group. */
    if (panel || !category || !sidebar ||
        (to.area == src && (empty || chosen == src->spacedata.first())) ||
        (empty && !srcwin->parent && WM_window_get_active_screen(srcwin)->areabase.is_single()))
    {
      return false;
    }
    /* Select explicitly. Clicking an already active category would collapse it. */
    dock_context(C, to.win, to.area);
    ui::panel_category_active_set(sidebar, category);
    if (STREQ(category, "Channel Box")) {
      ui::channel_split_set(*sidebar, ui::channel_split_get(*returning));
    }
    if (sidebar->sizex <= int(UI_PANEL_CATEGORY_MIN_WIDTH + 8)) {
      sidebar->sizex = UI_SIDEBAR_PANEL_WIDTH;
    }
    if (sidebar->flag & RGN_FLAG_HIDDEN) {
      sidebar->flag &= ~RGN_FLAG_HIDDEN;
      ED_region_visibility_change_update(C, to.area, sidebar);
    }
    /* A newly unhidden region has no category button block until the next
     * redraw. Start at the Maya tabs without querying a stale UI block. */
    sidebar->category_scroll = 0;
    dock_refresh(to.win);
    dock_context(C, srcwin, src);
    WM_event_add_notifier(C, NC_SCREEN | NA_EDITED, nullptr);
    if (empty) {
      dock_close_empty(C, op, srcwin, src);
    }
    else {
      tabs.remove(tabs.first_index_of(chosen));
      if (chosen == src->spacedata.first()) {
        screen_dock_activate(C, src, tabs.first());
      }
      dock_discard(src, chosen);
      dock_reindex(tabs);
      dock_refresh(srcwin);
    }
    return true;
  }
  SpaceLink *activate = chosen ? chosen : src->spacedata.first();
  if (!panel && to.area == src && to.action == Merge) {
    if (!chosen || tabs.size() < 2 || to.slot < 0 || to.slot >= tabs.size()) {
      return false;
    }
    tabs.remove(tabs.first_index_of(chosen));
    tabs.insert(to.slot, chosen);
    dock_reindex(tabs);
    screen_dock_activate(C, src, chosen);
    dock_refresh(srcwin);
    return true;
  }
  if (to.area == src && empty) {
    return false;
  }
  Vector<SpaceLink *> dest;
  if (to.action == Merge) {
    dest = screen_dock_tabs(to.area);
    /* A group has one active Tool Settings source. Two Tool tabs in a
     * single group would make the Outliner pairing ambiguous. */
    const bool carries_tool = panel ? page == "Tool" :
                              chosen ? dock_tool_tab(src, chosen) :
                                       std::any_of(tabs.begin(), tabs.end(), [&](SpaceLink *tab) {
                                         return dock_tool_tab(src, tab);
                                       });
    if (carries_tool && std::any_of(dest.begin(), dest.end(), [&](SpaceLink *tab) {
          return dock_tool_tab(to.area, tab);
        }))
    {
      return false;
    }
    if (dest.is_empty() || dest.size() + (chosen ? 1 : tabs.size()) > dock_max_tabs) {
      return false;
    }
    if (screen_dock_collapsed(to.area) && !dock_fold(to.win, to.area)) {
      return false;
    }
  }
  else if (to.action == Float) {
    const rcti rect = {
        xy[0],
        xy[0] + (panel ? int(340 * UI_SCALE_FAC) : std::max<int>(src->winx, 340 * UI_SCALE_FAC)),
        xy[1],
        xy[1] + std::max<int>(src->winy, 240 * UI_SCALE_FAC)};
    to.win = WM_window_open(C,
                            nullptr,
                            &rect,
                            SPACE_VIEW3D,
                            false,
                            false,
                            false,
                            WIN_ALIGN_LOCATION_CENTER,
                            nullptr,
                            nullptr);
    dock_context(C, srcwin, src);
    if (!to.win) {
      return false;
    }
    to.area = WM_window_get_active_screen(to.win)->areabase.first();
  }
  else {
    const bool vert = ELEM(to.action, Left, Right);
    const float fac = ELEM(to.action, Left, Bottom) ? 0.3f : 0.7f;
    to.area = area_split(to.win,
                         WM_window_get_active_screen(to.win),
                         to.area,
                         vert ? SCREEN_AXIS_V : SCREEN_AXIS_H,
                         fac);
    if (!to.area) {
      return false;
    }
    dock_context(C, to.win, to.area);
    ED_area_init(C, to.win, to.area);
    dock_context(C, srcwin, src);
  }

  if (!panel && !srcwin->parent) {
    for (SpaceLink *tab : tabs) {
      if (!chosen || chosen == tab) {
        dock_remember_tool_tab(srcwin, src, tab);
        if (to.win->parent == srcwin) {
          dock_remember_properties(srcwin, src, tab);
        }
      }
    }
  }
  const DockContainer source_mode = screen_dock_container_mode(src);
  /* Source exit callbacks must run in the old window, before unlinking any data.
   * Even the last-page case needs a valid area while the WM processes close. */
  Vector<SpaceLink *> carry;
  if (panel) {
    activate = dock_category_space(src, WM_window_get_active_scene(srcwin), page);
    ARegion *sidebar = BKE_area_find_region_type(src, RGN_TYPE_UI);
    carry.append(activate);
    if (sidebar && !screen_dock_page(sidebar) && !sidebar->panels_category_active.is_empty() &&
        page == sidebar->panels_category_active.first()->idname)
    {
      sidebar->flag |= RGN_FLAG_HIDDEN;
    }
  }
  else if (empty) {
    SpaceType *type = BKE_spacetype_from_id(SPACE_VIEW3D);
    SpaceLink *fallback = type->create(src, WM_window_get_active_scene(srcwin));
    BLI_addtail(&src->spacedata, fallback);
    screen_dock_activate(C, src, fallback);
    carry = tabs;
  }
  else {
    const int index = tabs.first_index_of(chosen);
    tabs.remove(index);
    if (chosen == src->spacedata.first()) {
      screen_dock_activate(C, src, tabs[std::min<int>(index, tabs.size() - 1)]);
    }
    carry.append(chosen);
  }

  ScrArea *dst = to.area;
  Vector<SpaceLink *> replaced;
  if (to.action != Merge) {
    /* Only the temporary clone generated by area_split/window_open is discarded. */
    for (SpaceLink &sl : dst->spacedata) {
      replaced.append(&sl);
    }
    dock_set_side(dst, screen_dock_side(src));
    /* A newly split area may carry unrelated flags from its former owner. */
    screen_dock_container_set(dst, empty ? source_mode : DockContainer::Automatic);
  }
  else if (screen_dock_container_mode(dst) == DockContainer::Native) {
    /* A drop into a single editor is an explicit request to show the new group. */
    screen_dock_container_set(dst, DockContainer::Tab);
    dock_set_side(dst, DockSide::Top);
  }
  int slot = to.slot >= 0 ? std::min<int>(to.slot, dest.size()) : dest.size();
  /* Move every tab with its own history. Do not clear the last remaining
   * sibling's rank until all source boundaries have been consumed. */
  for (SpaceLink *tab : carry) {
    for (SpaceLink *sl = tab; sl;) {
      SpaceLink *next = panel ? nullptr : screen_dock_history_next(sl);
      if (!panel) {
        BLI_remlink(&src->spacedata, sl);
      }
      BLI_addtail(&dst->spacedata, sl);
      sl = next;
    }
    dest.insert(slot++, tab);
  }
  if (!empty && !panel) {
    dock_reindex(tabs);
  }
  dock_reindex(dest);
  if (empty) {
    screen_dock_container_set(src, DockContainer::Automatic);
  }
  dock_context(C, to.win, dst);
  screen_dock_activate(C, dst, activate);
  for (SpaceLink *sl : replaced) {
    dock_discard(dst, sl);
  }
  if (panel && to.action == Float) {
    dock_remember_sidebar(srcwin, src, to.win, dst);
  }
  dock_refresh(to.win);
  dock_context(C, srcwin, src);
  WM_event_add_notifier(C, NC_SCREEN | NA_EDITED, nullptr);
  if (empty) {
    dock_close_empty(C, op, srcwin, src);
  }
  else {
    dock_refresh(srcwin);
  }
  return true;
}

/* A popup can outlive its tab. Match the original group before interpreting
 * its slot, without retaining or dereferencing any previous UI pointers. */
static std::string dock_menu_state(const wmWindow *win,
                                   const ScrArea *area,
                                   const Vector<SpaceLink *> &tabs)
{
  const bScreen *screen = WM_window_get_active_screen(win);
  uint64_t state = get_default_hash(win, screen->id.session_uid, area, area->spacedata.first());
  state = get_default_hash(state, int(screen_dock_container_mode(area)), int(screen_dock_side(area)));
  for (const SpaceLink *tab : tabs) {
    state = get_default_hash(tab, int(tab->spacetype), tab->regionbase.first(), state);
  }
  return std::to_string(tabs.size()) + ":" + std::to_string(state);
}

static bool panel_editor_window(const wmWindow *source, const wmWindow *win);
static std::string panel_editor_key(const wmWindow *source, const wmWindow *win, const ScrArea *area);

static std::string dock_sidebar_signature(
    wmWindow *owner, ScrArea *area, wmWindow *child, ScrArea *dst, const char *page)
{
  /* Hash live editor topology only. Resizing or moving a window between
   * monitors does not change which view owns this sidebar. */
  uint64_t topology = 0;
  for (const ScrArea &view : WM_window_get_active_screen(owner)->areabase) {
    if (view.spacetype == SPACE_VIEW3D) {
      topology = get_default_hash(topology, &view, view.v1, view.v2, view.v3, view.v4);
    }
  }
  return panel_editor_key(child, owner, area) + ":" + std::to_string(topology) + ":" +
         dock_menu_state(owner, area, screen_dock_tabs(area)) + ":" +
         dock_menu_state(child, dst, screen_dock_tabs(dst)) + ":" + page;
}

static void dock_remember_sidebar(wmWindow *owner, ScrArea *area, wmWindow *child, ScrArea *dst)
{
  if (owner->parent || child->parent != owner || !child->scene ||
      !panel_editor_window(child, owner) || area->spacetype != SPACE_VIEW3D)
  {
    return;
  }
  ARegion *sidebar = BKE_area_find_region_type(area, RGN_TYPE_UI);
  const ARegion *floating = dock_return_region(dst, nullptr);
  const char *page = screen_dock_page(floating);
  if (!sidebar || screen_dock_page(sidebar) || !page) {
    return;
  }
  auto &identity = sidebar->runtime->sidebar_origin;
  if (!identity) {
    identity = std::make_shared<ui::SidebarOrigin>();
  }
  auto record = std::make_shared<ui::SidebarOrigin>();
  record->source = identity;
  record->signature = dock_sidebar_signature(owner, area, child, dst, page);
  floating->runtime->sidebar_origin = std::move(record);
}

/* Without a live origin, only a single ordinary view is unambiguous. */
static DockTarget dock_menu_sidebar(bContext *C,
                                    wmOperator *op,
                                    std::string &state,
                                    bool *r_original = nullptr)
{
  wmWindow *child = CTX_wm_window(C);
  wmWindow *owner = child->parent;
  ScrArea *src = CTX_wm_area(C);
  if (!owner || owner->parent || !child->scene || !panel_editor_window(child, child) ||
      !panel_editor_window(child, owner) || !child->global_areas.areabase.is_empty() ||
      screen_maya_layout_locked(owner) || screen_maya_layout_locked(child) ||
      screen_dock_collapsed(src) || src->butspacetype || dock_busy(child, src, op))
  {
    return {};
  }
  bScreen *screen = WM_window_get_active_screen(child);
  bScreen *main = WM_window_get_active_screen(owner);
  const ARegion *floating = dock_return_region(src, nullptr);
  const char *page = screen_dock_page(floating);
  if (!page || screen != CTX_wm_screen(C) || screen->animtimer || main->animtimer ||
      !screen->areabase.is_single() || screen->areabase.first() != src)
  {
    return {};
  }
  /* Closing the empty window must never close another editor with it. */
  for (const wmWindow &other : CTX_wm_manager(C)->windows) {
    if (other.parent == child) {
      return {};
    }
  }
  const auto &record = floating->runtime->sidebar_origin;
  const auto identity = record ? record->source.lock() : nullptr;
  ScrArea *target = nullptr;
  ScrArea *original = nullptr;
  int views = 0;
  for (ScrArea &area : main->areabase) {
    if (area.spacetype != SPACE_VIEW3D) {
      continue;
    }
    const ARegion *sidebar = BKE_area_find_region_type(&area, RGN_TYPE_UI);
    if (screen_dock_page(sidebar)) {
      continue;
    }
    views++;
    target = &area;
    if (identity && sidebar && sidebar->runtime->sidebar_origin == identity) {
      if (original) {
        return {};
      }
      original = &area;
    }
  }
  if (original && record->signature == dock_sidebar_signature(owner, original, child, src, page)) {
    target = original;
  }
  else {
    original = nullptr;
    if (views != 1) {
      return {};
    }
  }
  rcti rect;
  if (!target || target->butspacetype || !dock_valid_area(owner, target) ||
      !dock_sidebar_rect(target, rect) || dock_busy(owner, target, op))
  {
    return {};
  }
  if (r_original) {
    *r_original = original != nullptr;
  }
  state = original ? "origin:" + record->signature :
                     panel_editor_key(child, owner, target) + ":" +
                         dock_menu_state(owner, target, screen_dock_tabs(target)) + ":" + page;
  return {owner, target, Sidebar};
}

/* An entire one-area child already floats. A single tab from a larger group
 * can still be torn out, even if it is the only area in that window. */
static bool dock_whole_child(const wmWindow *win, const bool group, const int tab_count)
{
  return win->parent && WM_window_get_active_screen(win)->areabase.is_single() &&
         (group || tab_count == 1);
}

static wmOperatorStatus dock_move_child(bContext *C, const int start[2], const int end[2])
{
  wmWindow *win = CTX_wm_window(C);
  if (!start || !win->runtime || !win->runtime->ghostwin) {
    return OPERATOR_CANCELLED;
  }
  /* Convert both samples at the source DPI. GHOST client Y runs downwards;
   * the saved window rectangle uses a bottom-left desktop origin. */
  int x0 = start[0], y0 = start[1], x1 = end[0], y1 = end[1];
  wm_cursor_position_to_ghost_client_coords(win, &x0, &y0);
  wm_cursor_position_to_ghost_client_coords(win, &x1, &y1);
  const char *id = "WM_OT_axismeld_layout_position";
  PointerRNA props = WM_operator_properties_create(id);
  RNA_int_set(&props, "x", win->posx + (x1 - x0));
  RNA_int_set(&props, "y", win->posy + (y0 - y1));
  RNA_int_set(&props, "width", win->sizex);
  RNA_int_set(&props, "height", win->sizey);
  const wmOperatorStatus result = WM_operator_name_call(
      C, id, wm::OpCallContext::ExecDefault, &props, nullptr);
  WM_operator_properties_free(&props);
  return result;
}

static wmOperatorStatus dock_run(bContext *C,
                                 wmOperator *op,
                                 DockAction action,
                                 int index,
                                 const int xy[2],
                                 bool group,
                                 const int drag_start[2] = nullptr)
{
  /* The editor type selector can reveal a tab directly, without an operator. */
  if (!op && action != Select) {
    return OPERATOR_CANCELLED;
  }
  wmWindow *win = CTX_wm_window(C);
  ScrArea *area = CTX_wm_area(C);
  if (!dock_valid_area(win, area) || dock_busy(win, area, op) ||
      (screen_maya_layout_locked(win) && action != Select))
  {
    return OPERATOR_CANCELLED;
  }
  Vector<SpaceLink *> tabs = screen_dock_tabs(area);
  if (tabs.is_empty() || index > tabs.size()) {
    return OPERATOR_CANCELLED;
  }
  if (op && RNA_struct_find_property(op->ptr, "menu_state") &&
      RNA_struct_property_is_set(op->ptr, "menu_state") &&
      RNA_string_get(op->ptr, "menu_state") != dock_menu_state(win, area, tabs))
  {
    return OPERATOR_CANCELLED;
  }
  SpaceLink *sl = index > 0 ? tabs[index - 1] : area->spacedata.first();
  if (action == Duplicate && (sl->spacetype == SPACE_OUTLINER || dock_tool_tab(area, sl))) {
    return OPERATOR_CANCELLED;
  }
  if (action == Sidebar) {
    std::string state;
    const DockTarget to = dock_menu_sidebar(C, op, state);
    if (to.action != Sidebar || !RNA_struct_property_is_set(op->ptr, "menu_state") ||
        RNA_string_get(op->ptr, "sidebar_target") != state || RNA_string_length(op->ptr, "page"))
    {
      return OPERATOR_CANCELLED;
    }
    return dock_transfer(C, op, win, area, tabs, sl, to, xy) ? OPERATOR_FINISHED :
                                                             OPERATOR_CANCELLED;
  }
  if (ELEM(action, Drag, Float, Merge, Left, Right, Top, Bottom)) {
    const bool panel = RNA_string_length(op->ptr, "page") != 0;
    const DockTarget to = dock_target(
        win, panel ? nullptr : area, group ? nullptr : sl, op, xy, action);
    if (!panel && to.action == Float && dock_whole_child(win, group, tabs.size())) {
      return screen_dock_collapsed(area) ? OPERATOR_CANCELLED : dock_move_child(C, drag_start, xy);
    }
    if (!panel && action == Drag && to.action == Merge && to.win == win->parent && to.win &&
        screen_maya_panel_pair(to.win, to.area, win, area))
    {
      /* Reuse the menu's deferred return, never close the modal operator's own window. */
      ARegion *region = CTX_wm_region(C);
      dock_context(C, to.win, to.area);
      CTX_wm_region_set(C, BKE_area_find_region_type(to.area, RGN_TYPE_WINDOW));
      wmOperatorStatus result = OPERATOR_CANCELLED;
      if (WM_operatortype_find("SCREEN_OT_axismeld_return_panel", true)) {
        result = WM_operator_name_call(
            C, "SCREEN_OT_axismeld_return_panel", wm::OpCallContext::ExecRegionWin, nullptr, nullptr);
      }
      dock_context(C, win, area);
      CTX_wm_region_set(C, region);
      return result;
    }
    return dock_transfer(C, op, win, area, tabs, group ? nullptr : sl, to, xy) ?
               OPERATOR_FINISHED :
               OPERATOR_CANCELLED;
  }
  const bool folded = screen_dock_collapsed(area);
  if (ELEM(action, UseNative, UseTabs, AddTab) &&
      (folded || RNA_string_length(op->ptr, "page") != 0 ||
       (action == AddTab && tabs.size() >= dock_max_tabs)))
  {
    return OPERATOR_CANCELLED;
  }
  if (folded && action != Toggle && !screen_maya_layout_locked(win) && !dock_fold(win, area)) {
    return OPERATOR_CANCELLED;
  }
  dock_context(C, win, area);
  switch (action) {
    case Select:
      screen_dock_activate(C, area, sl);
      break;
    case Toggle:
      if (!dock_fold(win, area)) {
        return OPERATOR_CANCELLED;
      }
      break;
    case UseNative:
      screen_dock_container_set(area, DockContainer::Native);
      dock_set_side(area, DockSide::Top);
      break;
    case UseTabs:
      screen_dock_container_set(area, DockContainer::Tab);
      dock_set_side(area, DockSide::Top);
      break;
    case AddTab: {
      /* Start a separate, empty editor history. Its normal editor picker handles
       * subtypes and routes Outliner to its existing instance. */
      SpaceType *type = BKE_spacetype_from_id(SPACE_VIEW3D);
      SpaceLink *added = type->create(area, WM_window_get_active_scene(win));
      if (!added) {
        return OPERATOR_CANCELLED;
      }
      for (ARegion &region : added->regionbase) {
        if (ELEM(region.regiontype, RGN_TYPE_HEADER, RGN_TYPE_TOOL_HEADER)) {
          region.alignment = RGN_ALIGN_TOP;
          region.flag &= ~(RGN_FLAG_HIDDEN | RGN_FLAG_HIDDEN_BY_USER);
        }
        if (region.regiontype == RGN_TYPE_UI) {
          region.flag |= RGN_FLAG_HIDDEN;
        }
      }
      if (!screen_dock_tab_container(area)) {
        dock_set_side(area, DockSide::Top);
      }
      screen_dock_container_set(area, DockContainer::Tab);
      BLI_addtail(&area->spacedata, added);
      tabs.insert(tabs.first_index_of(sl) + 1, added);
      dock_reindex(tabs);
      screen_dock_activate(C, area, added);
      break;
    }
    case Duplicate:
      if (!dock_duplicate(C, area, sl, tabs)) {
        return OPERATOR_CANCELLED;
      }
      if (screen_dock_container_mode(area) == DockContainer::Native) {
        screen_dock_container_set(area, DockContainer::Tab);
      }
      break;
    case Close:
      if (tabs.size() == 1) {
        if (WM_window_get_active_screen(win)->areabase.is_single() && !win->parent) {
          return OPERATOR_CANCELLED;
        }
        dock_close_empty(C, op, win, area);
        return OPERATOR_FINISHED;
      }
      tabs.remove(tabs.first_index_of(sl));
      if (sl == area->spacedata.first()) {
        screen_dock_activate(C, area, tabs.first());
      }
      while (SpaceLink *history = screen_dock_history_next(sl)) {
        dock_discard(area, history);
      }
      dock_discard(area, sl);
      dock_reindex(tabs);
      break;
    case AlignTop:
    case AlignLeft:
    case AlignRight:
      dock_set_side(area,
                    action == AlignTop  ? DockSide::Top :
                    action == AlignLeft ? DockSide::Left :
                                          DockSide::Right);
      break;
    default:
      return OPERATOR_CANCELLED;
  }
  dock_refresh(win);
  WM_event_add_notifier(C, NC_SCREEN | NA_EDITED, nullptr);
  return OPERATOR_FINISHED;
}

static wmOperatorStatus dock_exec(bContext *C, wmOperator *op)
{
  const int xy[2] = {RNA_int_get(op->ptr, "x"), RNA_int_get(op->ptr, "y")};
  return dock_run(C,
                  op,
                  DockAction(RNA_enum_get(op->ptr, "action")),
                  RNA_int_get(op->ptr, "index"),
                  xy,
                  RNA_boolean_get(op->ptr, "group"));
}

static const char *dock_text(const char *en, const char *zh)
{
  return BLT_translate_iface() && STRPREFIX(BLT_lang_get(), "zh") ? zh : en;
}

static void dock_menu(bContext *C, const wmEvent *event, int hit)
{
  const ScrArea *area = CTX_wm_area(C);
  const Vector<SpaceLink *> tabs = screen_dock_tabs(area);
  const std::string state = dock_menu_state(CTX_wm_window(C), area, tabs);
  ui::PopupMenu *pup = ui::popup_menu_begin(C, dock_text("Tabs", "选项卡"), ICON_NONE);
  ui::Layout &layout = *ui::popup_menu_layout(pup);
  auto item = [&](DockAction action, const char *title, int icon = ICON_NONE) {
    PointerRNA ptr = layout.op(
        "SCREEN_OT_axismeld_dock", title, icon, wm::OpCallContext::ExecDefault, UI_ITEM_NONE);
    RNA_enum_set(&ptr, "action", action);
    RNA_string_set(&ptr, "menu_state", state.c_str());
    RNA_int_set(&ptr, "index", hit + 1);
    RNA_boolean_set(&ptr, "group", hit == -1);
    RNA_int_set(&ptr, "x", event->xy[0]);
    RNA_int_set(&ptr, "y", event->xy[1]);
    return ptr;
  };
  if (screen_dock_collapsed(CTX_wm_area(C))) {
    item(Toggle, dock_text("Expand Tab Group", "展开选项卡组"));
  }
  else {
    const SpaceLink *selected_tab = hit < 0 ? area->spacedata.first() : tabs[hit];
    if (tabs.size() < dock_max_tabs) {
      item(AddTab, dock_text("New Editor Tab", "新建编辑器页签"), ICON_ADD);
    }
    if (selected_tab->spacetype != SPACE_OUTLINER && !dock_tool_tab(area, selected_tab)) {
      item(Duplicate, dock_text("Duplicate", "复制"), ICON_DUPLICATE);
    }
    item(Toggle, dock_text("Collapse Tab Group", "收拢选项卡组"));
    if (!dock_whole_child(CTX_wm_window(C), hit == -1, tabs.size())) {
      item(Float, dock_text("Float", "浮动"), ICON_WINDOW);
    }
    std::string target;
    bool original = false;
    if (dock_menu_sidebar(C, nullptr, target, &original).action == Sidebar) {
      PointerRNA ptr = item(Sidebar,
                            original ? dock_text("Return to Original Sidebar", "放回原侧栏") :
                                       dock_text("Return to Main Window Sidebar", "放回主窗口侧栏"));
      RNA_string_set(&ptr, "sidebar_target", target.c_str());
    }
    layout.separator();
    layout.label(dock_text("Tab Direction", "选项卡方向"), ICON_NONE);
    item(AlignTop, dock_text("Top", "顶"));
    item(AlignLeft, dock_text("Left", "左侧"));
    item(AlignRight, dock_text("Right", "右侧"));
    layout.separator();
    item(Close, dock_text("Close Tab", "关闭选项卡"), ICON_X);
  }
  ui::popup_menu_end(C, pup);
}

/* Restrict the picker to this desktop family. Another main window may share the
 * same scene, workspace and even the same editor names. */
static bool panel_editor_window(const wmWindow *source, const wmWindow *win)
{
  const wmWindow *owner = source->parent ? source->parent : source;
  return (win == owner || win->parent == owner) && win->runtime && win->runtime->ghostwin &&
         screen_dock_enabled(win) &&
         WM_window_get_active_workspace(win) == WM_window_get_active_workspace(source) &&
         win->scene == source->scene && STREQ(win->view_layer_name, source->view_layer_name);
}

static bool panel_editor_poll(bContext *C)
{
  const wmWindow *win = CTX_wm_window(C);
  return win && win->scene && screen_dock_enabled(win) && panel_editor_window(win, win) &&
         CTX_wm_screen(C) == WM_window_get_active_screen(win);
}

static std::string panel_editor_key(const wmWindow *source, const wmWindow *win, const ScrArea *area)
{
  const uint64_t scope = get_default_hash(source,
                                          WM_window_get_active_screen(source)->id.session_uid,
                                          WM_window_get_active_workspace(source)->id.session_uid,
                                          source->scene->id.session_uid);
  const uint64_t target = get_default_hash(scope, win->winid, win->parent, area);
  return std::to_string(target) + ":" + std::to_string(screen_dock_collapsed(area)) + ":" +
         source->view_layer_name;
}

static wmOperatorStatus panel_editor_invoke(bContext *C, wmOperator *op, const wmEvent * /*event*/)
{
  const wmWindow *source = CTX_wm_window(C);
  ui::PopupMenu *pup = ui::popup_menu_begin(
      C, dock_text("Panel Editor - Open Panels", "面板编辑器 · 已开面板"), ICON_WINDOW);
  ui::Layout &layout = *ui::popup_menu_layout(pup);
  bool any = false;
  for (wmWindow &win : CTX_wm_manager(C)->windows) {
    if (!panel_editor_window(source, &win)) {
      continue;
    }
    int group = 0;
    for (ScrArea &area : WM_window_get_active_screen(&win)->areabase) {
      if (!dock_valid_area(&win, &area)) {
        continue;
      }
      const Vector<SpaceLink *> tabs = screen_dock_tabs(&area);
      if (tabs.is_empty() || tabs.size() > dock_max_tabs) {
        continue;
      }
      if (group++ == 0) {
        if (any) {
          layout.separator();
        }
        const char *title = win.parent ? dock_text("Floating Window ", "浮窗 ") :
                                         dock_text("Main Window ", "主窗口 ");
        layout.label(title + std::to_string(win.winid), ICON_WINDOW);
        any = true;
      }
      const bool folded = screen_dock_collapsed(&area);
      const bool locked = folded && screen_maya_layout_locked(&win);
      const bool busy = dock_busy(&win, &area, op);
      const std::string key = panel_editor_key(source, &win, &area);
      const std::string state = dock_menu_state(&win, &area, tabs);
      for (const int i : tabs.index_range()) {
        std::string name = std::to_string(group) + "." + std::to_string(i + 1) + "  " +
                           screen_dock_tab_title(&area, tabs[i]);
        if (folded) {
          name += dock_text(" (Collapsed)", "（已收拢）");
        }
        if (locked || busy) {
          name += locked ? dock_text(" (Locked)", "（已锁定）") : dock_text(" (Busy)", "（忙碌）");
          layout.label(name, ICON_LOCKED);
          continue;
        }
        const int icon = tabs[i] == area.spacedata.first() ? ICON_CHECKMARK : ICON_BLANK1;
        PointerRNA ptr = layout.op("SCREEN_OT_axismeld_panel_editor",
                                   name,
                                   icon,
                                   wm::OpCallContext::ExecDefault,
                                   UI_ITEM_NONE);
        RNA_string_set(&ptr, "target", key.c_str());
        RNA_string_set(&ptr, "menu_state", state.c_str());
        RNA_int_set(&ptr, "index", i + 1);
      }
    }
  }
  if (!any) {
    layout.label(dock_text("No available panels", "没有可用面板"), ICON_INFO);
  }
  ui::popup_menu_end(C, pup);
  return OPERATOR_FINISHED;
}

/* Resolve only an unambiguous detached category. Never match an ordinary
 * sidebar, translated tab title, inactive history space or a different family. */
static bool panel_editor_category(bContext *C,
                                  const std::string &category,
                                  int &index,
                                  std::string &key,
                                  std::string &state)
{
  const wmWindow *source = CTX_wm_window(C);
  if (index || !key.empty() || !state.empty()) {
    return false;
  }
  for (wmWindow &win : CTX_wm_manager(C)->windows) {
    if (!panel_editor_window(source, &win)) {
      continue;
    }
    for (ScrArea &area : WM_window_get_active_screen(&win)->areabase) {
      if (!dock_valid_area(&win, &area)) {
        continue;
      }
      const Vector<SpaceLink *> tabs = screen_dock_tabs(&area);
      for (const int i : tabs.index_range()) {
        const ARegion *region = category == "Tool" ? screen_dock_tool_region(&area, tabs[i]) :
                                                    dock_return_region(&area, tabs[i]);
        const char *page = screen_dock_page(region);
        if (!page || category != page) {
          continue;
        }
        if (index || tabs.size() > dock_max_tabs ||
            (&area == CTX_wm_area(C) && tabs[i] != area.spacedata.first()))
        {
          return false;
        }
        index = i + 1;
        key = panel_editor_key(source, &win, &area);
        state = dock_menu_state(&win, &area, tabs);
      }
    }
  }
  return index != 0;
}

static wmOperatorStatus dock_focus_tab(
    bContext *C, wmOperator *op, wmWindow &win, ScrArea &area, SpaceLink *tab, const int index)
{
  wmWindow *source = CTX_wm_window(C);
  if (screen_dock_collapsed(&area) || area.spacedata.first() != tab) {
    ScrArea *origin = CTX_wm_area(C);
    ARegion *region = CTX_wm_region(C);
    CTX_wm_window_set(C, &win);
    CTX_wm_area_set(C, &area);
    const int xy[2] = {};
    const wmOperatorStatus result = dock_run(C, op, Select, index, xy, false);
    CTX_wm_window_set(C, source);
    CTX_wm_area_set(C, origin);
    /* Activating a different tab transfers its predecessor's regions into history. */
    if (origin != &area || (region && BLI_findindex(&area.regionbase, region) != -1)) {
      CTX_wm_region_set(C, region);
    }
    if (result != OPERATOR_FINISHED) {
      return result;
    }
  }
  if (source != &win) {
    wm_window_raise(&win);
  }
  return OPERATOR_FINISHED;
}

}  // namespace

void ui::axismeld_editor_type_menu(bContext *C, ui::Layout &layout, const int xy[2])
{
  wmWindow *win = CTX_wm_window(C);
  ScrArea *area = CTX_wm_area(C);
  if (!dock_valid_area(win, area) || screen_dock_collapsed(area)) {
    return;
  }
  const Vector<SpaceLink *> tabs = screen_dock_tabs(area);
  if (tabs.is_empty()) {
    return;
  }
  const std::string state = dock_menu_state(win, area, tabs);
  const bool enabled = !screen_maya_layout_locked(win) && !dock_busy(win, area, nullptr);
  auto item = [&](DockAction action, const char *title, int icon, bool group = false) {
    ui::Layout &row = layout.row(false);
    row.enabled_set(enabled);
    PointerRNA ptr = row.op(
        "SCREEN_OT_axismeld_dock", title, icon, wm::OpCallContext::ExecDefault, UI_ITEM_NONE);
    RNA_enum_set(&ptr, "action", action);
    RNA_string_set(&ptr, "menu_state", state.c_str());
    RNA_boolean_set(&ptr, "group", group);
    RNA_int_set(&ptr, "x", xy[0]);
    RNA_int_set(&ptr, "y", xy[1]);
  };
  const bool is_tab = screen_dock_tab_container(area);
  if (is_tab) {
    item(UseNative, dock_text("Use Single Editor", "切换为普通编辑器"), ICON_WINDOW);
  }
  else {
    item(UseTabs, dock_text("Use Tab Container", "切换为 Tab 页签容器"), ICON_DUPLICATE);
  }
  if (tabs.size() < dock_max_tabs) {
    item(AddTab, dock_text("New Editor Tab", "新建编辑器页签"), ICON_ADD);
  }
  if (!dock_whole_child(win, false, tabs.size())) {
    item(Float, dock_text("Float Editor", "浮动当前编辑器"), ICON_WINDOW);
  }
  if (tabs.size() > 1 && !dock_whole_child(win, true, tabs.size())) {
    item(Float, dock_text("Float Tab Group", "浮动整组页签"), ICON_WINDOW, true);
  }
  layout.separator();
}

/* Only PASS_THROUGH allows the caller to create an editor. Never use a locked or
 * temporarily busy target as permission for a second window. */
wmOperatorStatus screen_dock_focus_tool(bContext *C, ScrArea *area)
{
  wmWindow *win = CTX_wm_window(C);
  if (!win || !win->runtime || !dock_valid_area(win, area) || dock_busy(win, area, nullptr)) {
    return OPERATOR_CANCELLED;
  }
  /* Reuse the existing Tool tab of this group only. An independent editor
   * in a different area must not take focus away from the user's target. */
  const Vector<SpaceLink *> tabs = screen_dock_tabs(area);
  int match = -1;
  for (const int i : tabs.index_range()) {
    if (dock_tool_tab(area, tabs[i])) {
      if (match != -1) {
        /* Old layouts may have more than one. Leave explicit tab selection available. */
        return OPERATOR_CANCELLED;
      }
      match = i;
    }
  }
  if (match == -1) {
    return OPERATOR_PASS_THROUGH;
  }
  return dock_focus_tab(C, nullptr, *win, *area, tabs[match], match + 1);
}

wmOperatorStatus screen_dock_focus_outliner(bContext *C, wmOperator *op, const bool libraries)
{
  const wmWindow *source = CTX_wm_window(C);
  if (!screen_maya_view_interface(source)) {
    return OPERATOR_PASS_THROUGH;
  }
  const wmWindow *owner = source->parent ? source->parent : source;
  wmWindow *target = nullptr;
  ScrArea *area = nullptr;
  SpaceLink *tab = nullptr;
  int index = 0;
  int best = 100;
  bool incomplete = false;
  for (wmWindow &win : CTX_wm_manager(C)->windows) {
    if ((&win != owner && win.parent != owner) || !screen_maya_view_interface(&win) ||
        WM_window_get_active_workspace(&win) != WM_window_get_active_workspace(source))
    {
      continue;
    }
    /* Maximized screens hide their original layout. Do not infer absence from them. */
    incomplete |= !screen_dock_enabled(&win);
    for (ScrArea &candidate : WM_window_get_active_screen(&win)->areabase) {
      const Vector<SpaceLink *> tabs = screen_dock_tabs(&candidate);
      for (const int i : tabs.index_range()) {
        if (tabs[i]->spacetype != SPACE_OUTLINER) {
          continue;
        }
        const auto *space = reinterpret_cast<const SpaceOutliner *>(tabs[i]);
        if (screen_dock_reference_editor(*space) != libraries) {
          continue;
        }
        const int score = 4 * int(screen_dock_collapsed(&candidate)) +
                          2 * int(candidate.spacedata.first() != tabs[i]) + int(&win != source);
        if (score < best) {
          best = score;
          target = &win;
          area = &candidate;
          tab = tabs[i];
          index = i + 1;
        }
      }
    }
  }
  if (!target) {
    return incomplete ? OPERATOR_CANCELLED : OPERATOR_PASS_THROUGH;
  }
  if (!target->runtime || !target->runtime->ghostwin || !dock_valid_area(target, area) ||
      area->butspacetype || dock_busy(target, area, op) ||
      (screen_dock_collapsed(area) && screen_maya_layout_locked(target)))
  {
    return OPERATOR_CANCELLED;
  }
  return dock_focus_tab(C, op, *target, *area, tab, index);
}

static wmOperatorStatus focus_outliner_exec(bContext *C, wmOperator *op)
{
  return screen_dock_focus_outliner(C, op, RNA_boolean_get(op->ptr, "libraries"));
}

void SCREEN_OT_axismeld_focus_outliner(wmOperatorType *ot)
{
  ot->name = "Focus Outliner";
  ot->idname = "SCREEN_OT_axismeld_focus_outliner";
  ot->exec = focus_outliner_exec;
  ot->flag = OPTYPE_INTERNAL;
  RNA_def_boolean(ot->srna, "libraries", false, "Reference Editor", "");
}

namespace {

static wmOperatorStatus panel_editor_exec(bContext *C, wmOperator *op)
{
  wmWindow *source = CTX_wm_window(C);
  int index = RNA_int_get(op->ptr, "index");
  std::string key = RNA_string_get(op->ptr, "target");
  std::string state = RNA_string_get(op->ptr, "menu_state");
  const std::string category = RNA_string_get(op->ptr, "sidebar_page");
  if (!category.empty() && !panel_editor_category(C, category, index, key, state)) {
    return OPERATOR_CANCELLED;
  }
  for (wmWindow &win : CTX_wm_manager(C)->windows) {
    if (!panel_editor_window(source, &win)) {
      continue;
    }
    for (ScrArea &area : WM_window_get_active_screen(&win)->areabase) {
      if (!dock_valid_area(&win, &area) || key != panel_editor_key(source, &win, &area)) {
        continue;
      }
      const Vector<SpaceLink *> tabs = screen_dock_tabs(&area);
      const bool folded = screen_dock_collapsed(&area);
      if (index < 1 || index > tabs.size() || state != dock_menu_state(&win, &area, tabs) ||
          dock_busy(&win, &area, op) || (folded && screen_maya_layout_locked(&win)))
      {
        return OPERATOR_CANCELLED;
      }
      return dock_focus_tab(C, op, win, area, tabs[index - 1], index);
    }
  }
  return OPERATOR_CANCELLED;
}

struct DockDrag {
  wmWindow *source = nullptr;
  ScrArea *area = nullptr;
  bScreen *screen = nullptr;
  SpaceLink *tab = nullptr;
  SpaceLink *active = nullptr;
  Vector<SpaceLink *> order;
  rcti bounds = {};
  int start[2] = {};
  int hit = -1;
  bool moved = false;
  bool panel = false;
  wmWindow *overlay = nullptr;
  void *callback = nullptr;
  rctf rect = {};
  rcti marker = {};
  DockAction preview = Invalid;
  int last_xy[2] = {};
  bool original_sidebar = false;
  bool tab_click = false;
  bool return_on_release = false;
};

static void dock_draw_preview(const wmWindow * /*win*/, void *arg)
{
  const DockDrag *drag = static_cast<DockDrag *>(arg);
  const float inner[4] = {0.06f, 0.36f, 0.73f, 0.24f};
  const float edge[4] = {0.18f, 0.62f, 1.0f, 0.95f};
  ui::draw_roundbox_corner_set(ui::CNR_ALL);
  ui::draw_roundbox_4fv_ex(&drag->rect, inner, nullptr, 1, edge, 2 * UI_SCALE_FAC, 3);
  if (drag->preview == Merge) {
    const rcti &m = drag->marker;
    if (m.xmax > m.xmin || m.ymax > m.ymin) {
      const rctf line = {float(m.xmin), float(m.xmax + 1), float(m.ymin), float(m.ymax + 1)};
      const float accent[4] = {1.0f, 0.73f, 0.16f, 1.0f};
      ui::draw_roundbox_4fv(&line, true, 0.0f, accent);
      return;
    }
    const rctf &r = drag->rect;
    const float size = std::min({40.0f * UI_SCALE_FAC, BLI_rctf_size_x(&r), BLI_rctf_size_y(&r)});
    GPUVertFormat *format = immVertexFormat();
    const uint pos = GPU_vertformat_attr_add(format, "pos", gpu::VertAttrType::SFLOAT_32_32);
    immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
    immUniformColor4fv(edge);
    immBegin(GPU_PRIM_TRIS, 3);
    immVertex2f(pos, r.xmin, r.ymax);
    immVertex2f(pos, r.xmin, r.ymax - size);
    immVertex2f(pos, r.xmin + size, r.ymax);
    immEnd();
    immUnbindProgram();
  }
  const char *hint = drag->preview == Sidebar ? dock_text("Return to Sidebar", "放回侧栏") :
                     drag->preview == Merge ? dock_text("Tab", "合并选项卡") :
                     drag->preview == Float ? dock_text("Float", "浮动") :
                                              dock_text("Dock", "停靠");
  const int font = ui::style_get_dpi()->widget.uifont_id;
  BLF_size(font, 13 * UI_SCALE_FAC);
  if (drag->preview == Sidebar) {
    const float room = BLI_rctf_size_x(&drag->rect) - 8 * UI_SCALE_FAC;
    if (drag->original_sidebar) {
      hint = dock_text("Return to Original Sidebar", "放回原侧栏");
    }
    if (BLF_width(font, hint, BLF_DRAW_STR_DUMMY_MAX) > room) {
      hint = drag->original_sidebar ? dock_text("Original Sidebar", "原侧栏") :
                                      dock_text("Sidebar", "侧栏");
    }
    if (BLF_width(font, hint, BLF_DRAW_STR_DUMMY_MAX) > room) {
      return; /* Keep just the drop outline on a collapsed strip. */
    }
  }
  BLF_color4f(font, 1, 1, 1, 1);
  BLF_position(font,
               BLI_rctf_cent_x(&drag->rect) - BLF_width(font, hint, BLF_DRAW_STR_DUMMY_MAX) / 2,
               BLI_rctf_cent_y(&drag->rect),
               0);
  BLF_draw(font, hint, BLF_DRAW_STR_DUMMY_MAX);
}

static void dock_unpreview(bContext *C, DockDrag *drag)
{
  if (drag->callback && BLI_findindex(&CTX_wm_manager(C)->windows, drag->overlay) != -1) {
    WM_draw_cb_exit(drag->overlay, drag->callback);
    WM_window_get_active_screen(drag->overlay)->do_draw = true;
  }
  drag->callback = nullptr;
  drag->overlay = nullptr;
}

static DockAction dock_drag_action(const wmEvent *event)
{
  return event->modifier & KM_SHIFT ? Float : Drag;
}

static void dock_preview(bContext *C, wmOperator *op, DockDrag *drag, const wmEvent *event)
{
  const DockTarget to = dock_target(drag->source,
                                    drag->panel ? nullptr : drag->area,
                                    drag->tab,
                                    op,
                                    drag->last_xy,
                                    dock_drag_action(event));
  const bool same = !drag->panel && to.area == drag->area;
  const bool invalid = to.action == Invalid || screen_maya_layout_locked(drag->source) ||
                       (same && (!drag->tab || screen_dock_tabs(drag->area).size() < 2 ||
                                 (to.action == Merge && to.slot < 0)));
  wmWindow *overlay = invalid ? nullptr : (to.win ? to.win : drag->source);
  if (overlay != drag->overlay) {
    dock_unpreview(C, drag);
  }
  WM_cursor_modal_set(drag->source, invalid ? WM_CURSOR_STOP : WM_CURSOR_SWAP_AREA);
  if (!overlay) {
    return;
  }
  drag->overlay = overlay;
  drag->preview = to.action;
  drag->marker = to.marker;
  rctf &r = drag->rect;
  BLI_rctf_rcti_copy(&r, to.area ? &to.area->totrct : &drag->area->totrct);
  const float w = BLI_rctf_size_x(&r), h = BLI_rctf_size_y(&r);
  switch (to.action) {
    case Sidebar: {
      drag->original_sidebar = false;
      if (to.win == drag->source->parent && CTX_wm_area(C) == drag->area) {
        std::string state;
        bool original = false;
        const DockTarget origin = dock_menu_sidebar(C, op, state, &original);
        drag->original_sidebar = original && origin.win == to.win && origin.area == to.area;
      }
      /* Reuse the hit rectangle after restoring the source window's DPI. */
      BLI_rctf_rcti_copy(&r, &to.marker);
      break;
    }
    case Left:
      r.xmax = r.xmin + 0.3f * w;
      break;
    case Right:
      r.xmin = r.xmax - 0.3f * w;
      break;
    case Top:
      r.ymin = r.ymax - 0.3f * h;
      break;
    case Bottom:
      r.ymax = r.ymin + 0.3f * h;
      break;
    default:
      break;
  }
  if (!drag->callback) {
    drag->callback = WM_draw_cb_activate(overlay, dock_draw_preview, drag);
  }
  WM_window_get_active_screen(overlay)->do_draw = true;
}

static void dock_cancel(bContext *C, wmOperator *op)
{
  DockDrag *drag = static_cast<DockDrag *>(op->customdata);
  if (drag) {
    dock_unpreview(C, drag);
    if (drag->moved && BLI_findindex(&CTX_wm_manager(C)->windows, drag->source) != -1) {
      WM_cursor_modal_restore(drag->source);
    }
    MEM_delete(drag);
    op->customdata = nullptr;
  }
}

static wmOperatorStatus dock_modal(bContext *C, wmOperator *op, const wmEvent *event)
{
  DockDrag *drag = static_cast<DockDrag *>(op->customdata);
  if (ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE, WINDEACTIVATE) ||
      CTX_wm_window(C) != drag->source || CTX_wm_screen(C) != drag->screen ||
      !dock_valid_area(drag->source, drag->area) || dock_busy(drag->source, drag->area, op) ||
      !BLI_rcti_compare(&drag->bounds, &drag->area->totrct) ||
      drag->active != drag->area->spacedata.first() || drag->order != screen_dock_tabs(drag->area))
  {
    dock_cancel(C, op);
    return OPERATOR_CANCELLED;
  }
  /* A modifier can change the drop action without any intervening mouse motion.
   * Keep the last actual pointer sample for the same cross-window hit test. */
  if (drag->moved && ELEM(event->type, EVT_LEFTSHIFTKEY, EVT_RIGHTSHIFTKEY) &&
      ELEM(event->val, KM_PRESS, KM_RELEASE))
  {
    dock_preview(C, op, drag, event);
  }
  if (ELEM(event->type, MOUSEMOVE, LEFTMOUSE)) {
    copy_v2_v2_int(drag->last_xy, event->xy);
    drag->moved |= len_manhattan_v2v2_int(event->xy, drag->start) > WM_event_drag_threshold(event);
    if (event->type == LEFTMOUSE && event->val == KM_RELEASE) {
      if (drag->panel && !drag->moved) {
        ARegion *sidebar = BKE_area_find_region_type(drag->area, RGN_TYPE_UI);
        if (sidebar) {
          const std::string page = RNA_string_get(op->ptr, "page");
          ui::dock_select_category(C, sidebar, page.c_str());
        }
        dock_cancel(C, op);
        return OPERATOR_FINISHED;
      }
      if (!drag->moved && drag->tab_click) {
        const bool click = !event->modifier && !event->keymodifier &&
                           screen_dock_strip_hit(drag->source, drag->area, event->xy) == 0;
        if (drag->return_on_release) {
          dock_context(C, drag->source, drag->area);
          dock_cancel(C, op);
          return click ? dock_run(C, op, Sidebar, 1, event->xy, false) : OPERATOR_CANCELLED;
        }
        if (click) {
          const ARegion *page = dock_return_region(drag->area, nullptr);
          if (page && page->runtime->sidebar_origin) {
            page->runtime->sidebar_origin->tab_clicked = true;
          }
        }
      }
      const bool repeated = drag->tab && drag->tab == drag->area->spacedata.first() &&
                            !screen_dock_collapsed(drag->area) &&
                            !screen_maya_layout_locked(drag->source);
      const DockAction action = drag->moved ? dock_drag_action(event) :
                                              (repeated ? Toggle : Select);
      const int hit = drag->hit;
      const int start[2] = {drag->start[0], drag->start[1]};
      dock_context(C, drag->source, drag->area);
      dock_cancel(C, op);
      const bool group = hit == -1 && !RNA_string_length(op->ptr, "page");
      return dock_run(C, op, action, hit + 1, event->xy, group, start);
    }
    if (drag->moved) {
      dock_preview(C, op, drag, event);
    }
  }
  return OPERATOR_RUNNING_MODAL;
}

static wmOperatorStatus dock_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  if (RNA_enum_get(op->ptr, "action") != Drag) {
    return dock_exec(C, op);
  }
  wmWindow *win = CTX_wm_window(C);
  ScrArea *area = CTX_wm_area(C);
  if (!dock_valid_area(win, area) || dock_busy(win, area, op)) {
    return OPERATOR_PASS_THROUGH;
  }
  const bool panel = RNA_string_length(op->ptr, "page") != 0;
  if (ELEM(event->type, WHEELUPMOUSE, WHEELDOWNMOUSE)) {
    if (panel || event->val != KM_PRESS || event->modifier || event->keymodifier ||
        !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") ||
        !screen_dock_wheel_hit(win, area, event->xy))
    {
      return OPERATOR_PASS_THROUGH;
    }
    const Vector<SpaceLink *> order = screen_dock_tabs(area);
    const int count = int(order.size());
    const int active = int(order.first_index_of_try(area->spacedata.first()));
    if (active < 0 || count < 2) {
      return OPERATOR_PASS_THROUGH;
    }
    const int delta = event->type == WHEELUPMOUSE ? -1 : 1;
    const int next = (active + count + delta) % count;
    return dock_run(C, op, Select, next + 1, event->xy, false);
  }
  const int hit = panel ? -1 : screen_dock_strip_hit(win, area, event->xy);
  const Vector<SpaceLink *> tabs = screen_dock_tabs(area);
  if (hit < -1 || tabs.is_empty() || hit >= tabs.size()) {
    return OPERATOR_PASS_THROUGH;
  }
  if (event->type == RIGHTMOUSE) {
    if (!screen_maya_layout_locked(win)) {
      dock_menu(C, event, hit);
    }
    return OPERATOR_FINISHED;
  }
  /* Only a real floating category label may consume the WM double-click.
   * The grip and trailing strip both use -1. Neither is a label. */
  const ARegion *floating = win->parent && !panel && hit == 0 ?
                                dock_return_region(area, nullptr) :
                                nullptr;
  const auto record = floating ? floating->runtime->sidebar_origin : nullptr;
  const bool tab_click = record && !record->source.expired() && event->type == LEFTMOUSE &&
                         !event->modifier && !event->keymodifier;
  const bool second = event->val == KM_DBL_CLICK;
  const bool first_click = record && record->tab_clicked;
  if (record) {
    record->tab_clicked = false;
  }
  std::string target;
  if (second) {
    bool original = false;
    if (!tab_click || !first_click || event->prev_press_type != LEFTMOUSE ||
        event->prev_press_modifier || event->prev_press_keymodifier ||
        screen_dock_strip_hit(win, area, event->prev_press_xy) != 0 ||
        dock_menu_sidebar(C, op, target, &original).action != Sidebar || !original)
    {
      return OPERATOR_PASS_THROUGH;
    }
  }
  DockDrag *drag = MEM_new<DockDrag>(__func__);
  drag->source = win;
  drag->screen = CTX_wm_screen(C);
  drag->area = area;
  /* Modal code elsewhere may replace an editor without deleting its area.
   * A stale numeric slot must never pick up a different editor on release. */
  drag->active = area->spacedata.first();
  drag->bounds = area->totrct;
  drag->order = tabs;
  drag->hit = hit;
  drag->tab = hit == -1 ? nullptr : tabs[hit];
  drag->panel = panel;
  drag->tab_click = tab_click;
  drag->return_on_release = second;
  if (second) {
    /* Revalidate both ends on release. A drag still chooses its own destination. */
    RNA_string_set(op->ptr, "menu_state", dock_menu_state(win, area, tabs).c_str());
    RNA_string_set(op->ptr, "sidebar_target", target.c_str());
  }
  if (panel) {
    drag->start[0] = RNA_int_get(op->ptr, "x");
    drag->start[1] = RNA_int_get(op->ptr, "y");
  }
  else {
    copy_v2_v2_int(drag->start, event->xy);
  }
  op->customdata = drag;
  WM_event_add_modal_handler(C, op);
  return OPERATOR_RUNNING_MODAL;
}

}  // namespace

static bool dock_tool_view(const wmWindow *win, const ScrArea *area)
{
  if (!area || area->spacetype != SPACE_VIEW3D || area->butspacetype ||
      !dock_valid_area(win, area) || screen_dock_collapsed(area) ||
      area->spacedata.first()->spacetype != SPACE_VIEW3D)
  {
    return false;
  }
  const ARegion *sidebar = BKE_area_find_region_type(area, RGN_TYPE_UI);
  if (!sidebar || !sidebar->runtime || screen_dock_page(sidebar)) {
    return false;
  }
  for (const ARegion &region : area->regionbase) {
    if (region.regiontype == RGN_TYPE_WINDOW && region.runtime && region.runtime->visible &&
        region.winx > 1 && region.winy > 1)
    {
      return true;
    }
  }
  return false;
}

bool ED_axismeld_outliner_tool(bContext *C, const bool show_only, bool &r_success)
{
  wmWindow *win = CTX_wm_window(C);
  ScrArea *group = screen_dock_outliner_tool(win);
  if (!group) {
    return false;
  }
  r_success = false;
  ScrArea *view = CTX_wm_area(C);
  if (group == view || !dock_tool_view(win, view) || !dock_valid_area(win, group) ||
      group->butspacetype || (screen_dock_collapsed(group) && screen_maya_layout_locked(win)))
  {
    return true;
  }

  const Vector<SpaceLink *> tabs = screen_dock_tabs(group);
  SpaceLink *target = nullptr;
  for (SpaceLink *tab : tabs) {
    if (dock_tool_tab(group, tab)) {
      target = tab;
      break;
    }
  }
  if (!target) {
    return true;
  }
  /* Dock activation rotates the list. Its next element need not be the previous tab.
   * Keep a runtime-only return location, with Outliner as the fallback after file load. */
  SpaceLink *previous = group->spacedata.first();
  const bool reveal = show_only || screen_dock_collapsed(group) || target != previous;
  int return_rank = screen_dock_rank(previous);
  int return_type = previous->spacetype;
  if (target == previous) {
    const auto &record = screen_dock_tool_region(group, target)->runtime->sidebar_origin;
    return_rank = record ? record->return_rank : 0;
    return_type = record ? record->return_type : SPACE_EMPTY;
  }
  if (!reveal) {
    target = nullptr;
    for (SpaceLink *tab : tabs) {
      if (tab == previous) {
        continue;
      }
      if (screen_dock_rank(tab) == return_rank && tab->spacetype == return_type) {
        target = tab;
        break;
      }
      if (tab->spacetype == SPACE_OUTLINER) {
        target = tab;
      }
    }
    if (!target) {
      return true;
    }
  }
  const int index = tabs.first_index_of(target) + 1;
  if (dock_focus_tab(C, nullptr, *win, *group, target, index) != OPERATOR_FINISHED) {
    return true;
  }
  if (reveal) {
    ARegion *sidebar = BKE_area_find_region_type(view, RGN_TYPE_UI);
    ARegion *panel = BKE_area_find_region_type(group, RGN_TYPE_UI);
    auto &identity = sidebar->runtime->sidebar_origin;
    if (!identity) {
      identity = std::make_shared<ui::SidebarOrigin>();
    }
    auto record = std::make_shared<ui::SidebarOrigin>();
    record->source = identity;
    record->return_rank = return_rank;
    record->return_type = return_type;
    panel->runtime->sidebar_origin = std::move(record);
    ED_region_tag_redraw(panel);
  }
  r_success = true;
  return true;
}

ScrArea *ED_axismeld_properties_source(const bContext *C,
                                       const ScrArea *props,
                                       bScreen *&r_screen)
{
  r_screen = nullptr;
  const wmWindow *win = CTX_wm_window(C);
  if (!win || CTX_wm_screen(C) != WM_window_get_active_screen(win) ||
      !dock_valid_area(win, props) || props->spacetype != SPACE_PROPERTIES ||
      props->butspacetype || screen_dock_collapsed(props))
  {
    return nullptr;
  }
  if (win->parent) {
    return props == CTX_wm_area(C) ? ED_axismeld_tool_source(C, r_screen) : nullptr;
  }
  const ARegion *nav = BKE_area_find_region_type(props, RGN_TYPE_NAV_BAR);
  if (!nav) {
    return nullptr;
  }
  ScrArea *view = dock_properties_view(win, props);
  if (view) {
    r_screen = WM_window_get_active_screen(win);
  }
  return view;
}

ScrArea *ED_axismeld_tool_source(const bContext *C, bScreen *&r_screen)
{
  r_screen = nullptr;
  const wmWindowManager *wm = CTX_wm_manager(C);
  wmWindow *child = CTX_wm_window(C);
  ScrArea *src = CTX_wm_area(C);
  if (!wm || !child || !src || BLI_findindex(&wm->windows, child) == -1) {
    return nullptr;
  }
  const bool tool_tab = src->spacetype == SPACE_VIEW3D && !src->butspacetype &&
                        CTX_wm_screen(C) == WM_window_get_active_screen(child) &&
                        dock_valid_area(child, src) && !screen_dock_collapsed(src) &&
                        dock_tool_tab(src, src->spacedata.first());
  if (!child->parent && tool_tab) {
    const ARegion *panel = screen_dock_tool_region(src, src->spacedata.first());
    return panel->runtime ?
               dock_tool_tab_source(child, panel->runtime->sidebar_origin.get(), r_screen) :
               nullptr;
  }
  wmWindow *owner = child->parent;
  if (!owner || BLI_findindex(&wm->windows, owner) == -1 || owner->parent || !child->scene ||
      !panel_editor_window(child, child) || !panel_editor_window(child, owner) ||
      CTX_wm_workspace(C) != WM_window_get_active_workspace(child) ||
      CTX_data_scene(C) != child->scene)
  {
    return nullptr;
  }
  const ViewLayer *layer = BKE_view_layer_find(child->scene, child->view_layer_name);
  if (!layer || CTX_data_view_layer(C) != layer) {
    return nullptr;
  }

  bScreen *screen = WM_window_get_active_screen(child);
  if (tool_tab) {
    const ARegion *panel = screen_dock_tool_region(src, src->spacedata.first());
    if (!panel->runtime) {
      return nullptr;
    }
    const auto &record = panel->runtime->sidebar_origin;
    /* Only a sidebar tear-off carries a topology signature. Preserve its stricter
     * checks below. An editor tab keeps its own origin when moving as a group. */
    if (!record || record->signature.empty()) {
      return dock_tool_tab_source(owner, record.get(), r_screen);
    }
  }
  if (src->spacetype == SPACE_PROPERTIES && screen == CTX_wm_screen(C) &&
      dock_valid_area(child, src) && !src->butspacetype && !screen_dock_collapsed(src))
  {
    const ARegion *nav = BKE_area_find_region_type(src, RGN_TYPE_NAV_BAR);
    if (!nav || !nav->runtime) {
      return nullptr;
    }
    /* A restored workspace has no runtime link. As with Tool, only a single
     * visible viewport is unambiguous. A dead link never falls back. */
    const auto &record = nav->runtime->sidebar_origin;
    ScrArea *view = dock_tool_tab_source(owner, record.get(), r_screen);
    if (view && !record) {
      dock_bind_region(*nav, BKE_area_find_region_type(view, RGN_TYPE_UI));
    }
    return view;
  }
  if (screen != CTX_wm_screen(C) || !screen->areabase.is_single() ||
      screen->areabase.first() != src || !dock_valid_area(child, src) ||
      src->spacetype != SPACE_VIEW3D || src->butspacetype || screen_dock_collapsed(src))
  {
    return nullptr;
  }
  const ARegion *floating = dock_return_region(src, nullptr);
  const char *page = screen_dock_page(floating);
  if (!page || !STR_ELEM(page, "Tool", "Modeling Toolkit") || !floating->runtime) {
    return nullptr;
  }
  const auto &record = floating->runtime->sidebar_origin;
  const auto identity = record ? record->source.lock() : nullptr;
  if (!identity) {
    return nullptr;
  }

  /* Unlike a manual dock operation, editing viewport properties cannot fall back
   * to the last remaining 3D view. Only an exact live sidebar match is safe. */
  bScreen *main = WM_window_get_active_screen(owner);
  ScrArea *original = nullptr;
  for (ScrArea &area : main->areabase) {
    if (area.spacetype != SPACE_VIEW3D) {
      continue;
    }
    const ARegion *sidebar = BKE_area_find_region_type(&area, RGN_TYPE_UI);
    if (!sidebar || !sidebar->runtime || sidebar->runtime->sidebar_origin != identity) {
      continue;
    }
    if (original || screen_dock_page(sidebar) || !dock_valid_area(owner, &area) ||
        area.butspacetype || screen_dock_collapsed(&area) ||
        area.spacedata.first()->spacetype != SPACE_VIEW3D)
    {
      return nullptr;
    }
    original = &area;
  }
  if (!original || record->signature != dock_sidebar_signature(owner, original, child, src, page)) {
    return nullptr;
  }
  r_screen = main;
  return original;
}

void screen_dock_resize_strips(const wmWindow *win)
{
  if (!screen_dock_enabled(win)) {
    return;
  }
  /* Like a fixed-size header, a collapsed strip must not grow into a live
   * fragment of its editor. Only adjust the already folded edge. */
  for (ScrArea &area : WM_window_get_active_screen(win)->areabase) {
    if (screen_dock_collapsed(&area)) {
      dock_fold_axis(win, &area, FoldMode::Resize);
    }
  }
}

bool screen_dock_timeline_folded(const wmWindow *win, const ScrArea *area)
{
  return area->spacetype == SPACE_ACTION && (int(area->flag) & dock_collapse_mask) == (2 << 12) &&
         dock_timeline_header(win, area);
}

static ScrArea *dock_timeline_target(const wmWindow *win)
{
  if (!win || !screen_maya_layout(win)) {
    return nullptr;
  }
  ScrArea *target = nullptr;
  for (ScrArea &area : WM_window_get_active_screen(win)->areabase) {
    if (dock_bottom_timeline(win, &area)) {
      if (target || !dock_valid_area(win, &area) || !dock_timeline_header(win, &area) ||
          (screen_dock_collapsed(&area) && !screen_dock_timeline_folded(win, &area)))
      {
        return nullptr;
      }
      target = &area;
    }
  }
  return target;
}

bool ED_axismeld_time_slider_visible(const wmWindow *win)
{
  const ScrArea *area = dock_timeline_target(win);
  return area && !screen_dock_collapsed(area);
}

static bool time_slider_poll(bContext *C)
{
  const wmWindow *win = CTX_wm_window(C);
  const ScrArea *area = dock_timeline_target(win);
  if (!area || screen_maya_layout_locked(win) ||
      CTX_wm_screen(C) != WM_window_get_active_screen(win) ||
      (!screen_dock_collapsed(area) &&
       area->v3->vec.y - area->v1->vec.y <= dock_timeline_extent() + 1))
  {
    return false;
  }
  /* Reject adjacent rows with the same connected top edge. A taller side dock is fine. */
  for (const ScrArea &other : CTX_wm_screen(C)->areabase) {
    if (&other != area && (area->v2 == other.v3 || area->v3 == other.v2)) {
      return false;
    }
  }
  return true;
}

static wmOperatorStatus time_slider_exec(bContext *C, wmOperator *op)
{
  wmWindow *win = CTX_wm_window(C);
  ScrArea *area = dock_timeline_target(win);
  if (!area || !time_slider_poll(C) || dock_busy(win, area, op)) {
    return OPERATOR_CANCELLED;
  }
  const FoldMode mode = screen_dock_collapsed(area) ? FoldMode::Restore : FoldMode::Independent;
  /* A grouped Show or Restore may just have expanded the global bars. Scale
   * the folded strip first so their height does not shrink the restored timeline. */
  if (mode == FoldMode::Restore && CTX_wm_screen(C)->do_refresh) {
    screen_geom_vertices_scale(win, CTX_wm_screen(C));
  }
  if (!dock_fold_axis(win, area, mode, false, true)) {
    return OPERATOR_CANCELLED;
  }
  dock_refresh(win);
  WM_event_add_notifier(C, NC_SCREEN | NA_EDITED, nullptr);
  return OPERATOR_FINISHED;
}

void SCREEN_OT_axismeld_time_slider(wmOperatorType *ot)
{
  ot->name = "Toggle AxisMeld Time Slider";
  ot->idname = "SCREEN_OT_axismeld_time_slider";
  ot->poll = time_slider_poll;
  ot->exec = time_slider_exec;
  ot->flag = OPTYPE_INTERNAL;
}

void SCREEN_OT_axismeld_panel_editor(wmOperatorType *ot)
{
  ot->name = "Panel Editor";
  ot->idname = "SCREEN_OT_axismeld_panel_editor";
  ot->description = "Show an existing editor tab or floating window in this workspace";
  ot->poll = panel_editor_poll;
  ot->invoke = panel_editor_invoke;
  ot->exec = panel_editor_exec;
  ot->flag = OPTYPE_INTERNAL;
  PropertyRNA *prop = RNA_def_string(ot->srna, "target", nullptr, 0, "Panel", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_string(ot->srna, "menu_state", nullptr, 32, "Menu State", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_int(ot->srna, "index", 0, 0, dock_max_tabs, "Tab", "", 0, dock_max_tabs);
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_string(ot->srna, "sidebar_page", nullptr, 64, "Detached Sidebar Category", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

void SCREEN_OT_axismeld_dock(wmOperatorType *ot)
{
  static const EnumPropertyItem actions[] = {
      {Drag, "DRAG", 0, "Drag", ""},
      {Select, "SELECT", 0, "Select", ""},
      {Float, "FLOAT", 0, "Float", ""},
      {Merge, "MERGE", 0, "Merge", ""},
      {Left, "LEFT", 0, "Dock Left", ""},
      {Right, "RIGHT", 0, "Dock Right", ""},
      {Top, "TOP", 0, "Dock Top", ""},
      {Bottom, "BOTTOM", 0, "Dock Bottom", ""},
      {Duplicate, "DUPLICATE", 0, "Duplicate", ""},
      {Close, "CLOSE", 0, "Close", ""},
      {Toggle, "TOGGLE", 0, "Collapse or Expand", ""},
      {AlignTop, "ALIGN_TOP", 0, "Top", ""},
      {AlignLeft, "ALIGN_LEFT", 0, "Left", ""},
      {AlignRight, "ALIGN_RIGHT", 0, "Right", ""},
      {Sidebar, "RETURN_SIDEBAR", 0, "Return to Main Window Sidebar", ""},
      {UseTabs, "USE_TABS", 0, "Use Tab Container", "Show a tab bar above the editors in this area"},
      {UseNative, "USE_NATIVE", 0, "Use Single Editor", "Keep the other tabs without displaying their tab bar"},
      {AddTab, "ADD_TAB", 0, "New Editor Tab", "Add a 3D Viewport and choose its editor type in the upper left"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  ot->name = "Dock Editor";
  ot->idname = "SCREEN_OT_axismeld_dock";
  ot->description = "Move an editor tab or its group in the Maya workspace";
  ot->invoke = dock_invoke;
  ot->exec = dock_exec;
  ot->modal = dock_modal;
  ot->cancel = dock_cancel;
  ot->flag = OPTYPE_INTERNAL;
  RNA_def_enum(ot->srna, "action", actions, Drag, "Action", "");
  RNA_def_string(ot->srna, "page", nullptr, 64, "Sidebar Category", "");
  PropertyRNA *prop = RNA_def_string(ot->srna, "menu_state", nullptr, 32, "Menu State", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  prop = RNA_def_string(ot->srna, "sidebar_target", nullptr, 0, "Sidebar Target", "");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
  RNA_def_boolean(ot->srna, "group", false, "Whole Group", "");
  RNA_def_int(
      ot->srna, "index", 0, 0, dock_max_tabs, "Tab", "Zero for the active tab", 0, dock_max_tabs);
  RNA_def_int(ot->srna, "x", 0, INT_MIN, INT_MAX, "X", "", INT_MIN, INT_MAX);
  RNA_def_int(ot->srna, "y", 0, INT_MIN, INT_MAX, "Y", "", INT_MIN, INT_MAX);
}

}  // namespace blender
