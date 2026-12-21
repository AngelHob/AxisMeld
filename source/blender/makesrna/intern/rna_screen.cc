/* SPDX-FileCopyrightText: 2023 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup RNA
 */

#include <cstddef>
#include <cstdlib>

#include "DNA_space_types.h"

#include "RNA_define.hh"
#include "RNA_enum_types.hh"

#include "rna_internal.hh"

#include "DNA_screen_types.h"

#include "UI_interface_c.hh"

#include "WM_api.hh"
#include "WM_types.hh"

namespace blender {

const EnumPropertyItem rna_enum_region_type_items[] = {
    {RGN_TYPE_WINDOW, "WINDOW", 0, "Window", ""},
    {RGN_TYPE_HEADER, "HEADER", 0, "Header", ""},
    {RGN_TYPE_CHANNELS, "CHANNELS", 0, "Channels", ""},
    {RGN_TYPE_TEMPORARY, "TEMPORARY", 0, "Temporary", ""},
    {RGN_TYPE_UI, "UI", 0, "Sidebar", ""},
    {RGN_TYPE_TOOLS, "TOOLS", 0, "Tools", ""},
    {RGN_TYPE_TOOL_PROPS, "TOOL_PROPS", 0, "Tool Properties", ""},
    {RGN_TYPE_ASSET_SHELF, "ASSET_SHELF", 0, "Asset Shelf", ""},
    {RGN_TYPE_ASSET_SHELF_HEADER, "ASSET_SHELF_HEADER", 0, "Asset Shelf Header", ""},
    {RGN_TYPE_PREVIEW, "PREVIEW", 0, "Preview", ""},
    {RGN_TYPE_HUD, "HUD", 0, "Floating Region", ""},
    {RGN_TYPE_NAV_BAR, "NAVIGATION_BAR", 0, "Navigation Bar", ""},
    {RGN_TYPE_EXECUTE, "EXECUTE", 0, "Execute Buttons", ""},
    {RGN_TYPE_FOOTER, "FOOTER", 0, "Footer", ""},
    {RGN_TYPE_TOOL_HEADER, "TOOL_HEADER", 0, "Tool Header", ""},
    {RGN_TYPE_XR, "XR", 0, "XR", ""},
    {RGN_TYPE_SCRUBBING, "SCRUBBING", 0, "Scrubbing", ""},
    {0, nullptr, 0, nullptr, nullptr},
};

const EnumPropertyItem rna_enum_region_panel_category_items[] = {
    {-1, "UNSUPPORTED", 0, "Not Supported", "This region does not support panel categories"},
    {0, nullptr, 0, nullptr, nullptr},
};

}  // namespace blender

#ifdef RNA_RUNTIME

#  include "BLI_listbase.hh"
#  include "BLI_utildefines.hh"

#  include "DNA_windowmanager_types.h"

#  include "RNA_access.hh"

#  include "BKE_context.hh"
#  include "BKE_global.hh"
#  include "BKE_main.hh"
#  include "BKE_screen.hh"
#  include "BKE_workspace.hh"

#  include "DEG_depsgraph.hh"

#  include "ED_axismeld_layout.hh"
#  include "ED_info.hh"
#  include "ED_node.hh"
#  include "ED_screen.hh"
#  include "../../editors/screen/screen_dock_state.hh"

#  include "UI_view2d.hh"

#  include "BLT_translation.hh"

#  include "rna_screen_utils.hh"

#  ifdef WITH_PYTHON
#    include "BPY_extern.hh"
#  endif

namespace blender {

static void rna_Screen_bar_update(Main * /*bmain*/, Scene * /*scene*/, PointerRNA *ptr)
{
  bScreen *screen = static_cast<bScreen *>(ptr->data);
  screen->do_draw = true;
  screen->do_refresh = true;
}

static void rna_Screen_redraw_update(Main * /*bmain*/, Scene * /*scene*/, PointerRNA *ptr)
{
  bScreen *screen = static_cast<bScreen *>(ptr->data);

  /* the settings for this are currently only available from a menu in the TimeLine,
   * hence refresh=SPACE_ACTION, as timeline is now in there
   */
  ED_screen_animation_timer_update(screen, screen->redraws_flag);
}

static bool rna_Screen_is_animation_playing_get(PointerRNA * /*ptr*/)
{
  /* can be nullptr on file load, #42619 */
  wmWindowManager *wm = G_MAIN->wm.first();
  return wm ? (ED_screen_animation_playing(wm) != nullptr) : 0;
}

static bool rna_Screen_is_scrubbing_get(PointerRNA *ptr)
{
  bScreen *screen = static_cast<bScreen *>(ptr->data);
  return screen->scrubbing;
}

static int rna_Region_alignment_get(PointerRNA *ptr)
{
  ARegion *region = static_cast<ARegion *>(ptr->data);
  return RGN_ALIGN_ENUM_FROM_MASK(region->alignment);
}

static bool rna_Screen_fullscreen_get(PointerRNA *ptr)
{
  bScreen *screen = static_cast<bScreen *>(ptr->data);
  return (screen->state == SCREENMAXIMIZED || screen->state == SCREENFULL);
}

static const bScreen *rna_toolkit_active_screen(const wmWindow &win)
{
  if (!win.workspace_hook || !BKE_workspace_active_layout_get(win.workspace_hook)) {
    return nullptr;
  }
  const bScreen *screen = WM_window_get_active_screen(&win);
  return screen && !screen->temp ? screen : nullptr;
}

enum class ToolGroupState { Any, Paired, Active };

static bool rna_area_axismeld_page_detached(PointerRNA *ptr,
                                             const char *category,
                                             const ToolGroupState state = ToolGroupState::Any)
{
  const wmWindowManager *wm = G_MAIN ? G_MAIN->wm.first() : nullptr;
  if (!wm || !ptr->owner_id || !ptr->data) {
    return false;
  }

  /* Resolve the actual owner, not the window currently receiving events. */
  const wmWindow *root = nullptr;
  for (const wmWindow &win : wm->windows) {
    const bScreen *screen = rna_toolkit_active_screen(win);
    if (!screen || &screen->id != ptr->owner_id) {
      continue;
    }
    for (const ScrArea &area : screen->areabase) {
      if (&area == ptr->data && area.spacetype == SPACE_VIEW3D) {
        root = win.parent ? win.parent : &win;
        break;
      }
    }
    break;
  }
  if (!root || root->parent) {
    return false;
  }
  if (state != ToolGroupState::Any) {
    ScrArea *group = screen_dock_outliner_tool(root);
    if (!group || &WM_window_get_active_screen(root)->id != ptr->owner_id) {
      return false;
    }
    if (state == ToolGroupState::Paired) {
      return true;
    }
    const char *page = screen_dock_page(BKE_area_find_region_type(group, RGN_TYPE_UI));
    return !screen_dock_collapsed(group) && page && STREQ(page, category);
  }

  for (const wmWindow &win : wm->windows) {
    if (&win != root && win.parent != root) {
      continue;
    }
    const bScreen *screen = rna_toolkit_active_screen(win);
    if (!screen) {
      continue;
    }
    for (const ScrArea &area : screen->areabase) {
      for (const SpaceLink *tab : screen_dock_tabs(&area)) {
        if (tab->spacetype != SPACE_VIEW3D) {
          continue;
        }
        const auto &regions = tab == area.spacedata.first() ? area.regionbase : tab->regionbase;
        for (const ARegion &region : regions) {
          const char *page = screen_dock_page(&region);
          if (page && STREQ(page, category)) {
            return true;
          }
        }
      }
    }
  }
  return false;
}

static PointerRNA rna_Area_axismeld_tool_source(PointerRNA self, bContext *C)
{
  const bScreen *screen = CTX_wm_screen(C);
  const ScrArea *host = static_cast<const ScrArea *>(self.data);
  if (!screen || self.owner_id != &screen->id || !host) {
    return {};
  }
  bScreen *owner = nullptr;
  /* A viewport gesture can query its adjacent Properties area. Detached panels
   * continue to require their original, active window and area. */
  ScrArea *area = host == CTX_wm_area(C) && host->spacetype != SPACE_PROPERTIES ?
                      ED_axismeld_tool_source(C, owner) :
                      ED_axismeld_properties_source(C, host, owner);
  if (!area) {
    return {};
  }
  return RNA_pointer_create_discrete(&owner->id, RNA_Area, area);
}

static PointerRNA rna_Area_axismeld_active_view_region_get(PointerRNA *ptr)
{
  const ScrArea *area = static_cast<const ScrArea *>(ptr->data);
  if (area->spacetype != SPACE_VIEW3D || area->butspacetype || area->spacedata.is_empty() ||
      area->spacedata.first()->spacetype != SPACE_VIEW3D)
  {
    return {};
  }

  const auto visible_window = [](const ARegion &region) {
    return region.regiontype == RGN_TYPE_WINDOW && region.runtime && region.runtime->visible &&
           region.winx > 1 && region.winy > 1;
  };
  ARegion *view = nullptr;
  for (ARegion &region : area->regionbase) {
    if (!visible_window(region)) {
      continue;
    }
    if (!view) {
      view = &region;
      continue;
    }

    /* With multiple panes never accept the kernel's fallback to the first window. */
    if (area->region_active_win < 0) {
      return {};
    }
    view = BKE_area_find_region_active_win(area);
    if (!view || !visible_window(*view) ||
        BLI_findindex(&area->regionbase, view) != area->region_active_win)
    {
      return {};
    }
    break;
  }
  if (!view || !view->regiondata ||
      view->runtime->type != BKE_regiontype_from_id(BKE_spacetype_from_id(SPACE_VIEW3D),
                                                    RGN_TYPE_WINDOW))
  {
    return {};
  }
  return RNA_pointer_create_discrete(ptr->owner_id, RNA_Region, view);
}

static bool rna_Area_axismeld_toolkit_detached_get(PointerRNA *ptr)
{
  return rna_area_axismeld_page_detached(ptr, "Modeling Toolkit");
}

static bool rna_Area_axismeld_attribute_detached_get(PointerRNA *ptr)
{
  return rna_area_axismeld_page_detached(ptr, "Attribute Editor");
}

static bool rna_Area_axismeld_channel_detached_get(PointerRNA *ptr)
{
  return rna_area_axismeld_page_detached(ptr, "Channel Box");
}

static int rna_Area_axismeld_container_get(PointerRNA *ptr)
{
  const auto *area = static_cast<const ScrArea *>(ptr->data);
  if (area->global) {
    return 0;
  }
  return screen_dock_tab_container(area) ? 2 : 1;
}

static bool rna_Area_axismeld_outliner_tool_get(PointerRNA *ptr)
{
  return rna_area_axismeld_page_detached(ptr, "Tool", ToolGroupState::Paired);
}

static bool rna_Area_axismeld_outliner_tool_active_get(PointerRNA *ptr)
{
  return rna_area_axismeld_page_detached(ptr, "Tool", ToolGroupState::Active);
}

static bool rna_Area_axismeld_tool_settings_detached_get(PointerRNA *ptr)
{
  return rna_area_axismeld_page_detached(ptr, "Tool");
}

static bool rna_Area_axismeld_has_view3d_history_get(PointerRNA *ptr)
{
  const ScrArea *area = static_cast<const ScrArea *>(ptr->data);
  const SpaceLink *active = area->spacedata.first();
  if (!active || active->spacetype == SPACE_VIEW3D ||
      (active->link_flag & SPACE_FLAG_TYPE_TEMPORARY))
  {
    return false;
  }
  for (const SpaceLink *sl = screen_dock_history_next(active); sl;
       sl = screen_dock_history_next(sl))
  {
    if (sl->spacetype == SPACE_VIEW3D && !sl->regionbase.is_empty() &&
        !screen_dock_page(BKE_spacedata_find_region_type(sl, area, RGN_TYPE_UI)))
    {
      return true;
    }
  }
  return false;
}

static int rna_Area_type_get(PointerRNA *ptr)
{
  ScrArea *area = static_cast<ScrArea *>(ptr->data);
  /* Usually 'spacetype' is used. It lags behind a bit while switching area
   * type though, then we use 'butspacetype' instead (#41435). */
  return (area->butspacetype == SPACE_EMPTY) ? area->spacetype : area->butspacetype;
}

static void rna_Area_type_set(PointerRNA *ptr, int value)
{
  if (ELEM(value, SPACE_TOPBAR, SPACE_STATUSBAR)) {
    /* Special case: An area can not be set to show the top-bar editor (or
     * other global areas). However it should still be possible to identify
     * its type from Python. */
    return;
  }

  ScrArea *area = static_cast<ScrArea *>(ptr->data);
  /* Runtime-only window decorations must not be replaced by an editor. */
  if ((value == SPACE_EMPTY) || (area->spacetype == SPACE_EMPTY) || area->global) {
    return;
  }

  area->butspacetype = value;
}

static void rna_Area_type_update(bContext *C, PointerRNA *ptr)
{
  bScreen *screen = id_cast<bScreen *>(ptr->owner_id);
  ScrArea *area = static_cast<ScrArea *>(ptr->data);

  /* Running update without having called 'set', see: #64049 */
  if (area->butspacetype == SPACE_EMPTY) {
    return;
  }

  wmWindowManager *wm = CTX_wm_manager(C);
  wmWindow *win;
  /* XXX this call still use context, so we trick it to work in the right context */
  for (win = wm->windows.first(); win; win = win->next) {
    if (screen == WM_window_get_active_screen(win)) {
      wmWindow *prevwin = CTX_wm_window(C);
      ScrArea *prevsa = CTX_wm_area(C);
      ARegion *prevar = CTX_wm_region(C);

      CTX_wm_window_set(C, win);
      CTX_wm_area_set(C, area);
      CTX_wm_region_set(C, nullptr);

      /* Resolve an existing Tool tab in the target window, including updates from
       * another window's Python context. A pending switch would block activation. */
      const bool tool = area->butspacetype == SPACE_VIEW3D &&
                        area->butspacetype_subtype == dock_tool_settings_subtype;
      if (tool) {
        area->butspacetype = SPACE_EMPTY;
        area->butspacetype_subtype = 0;
        if (screen_dock_focus_tool(C, area) == OPERATOR_PASS_THROUGH) {
          area->butspacetype = SPACE_VIEW3D;
          area->butspacetype_subtype = dock_tool_settings_subtype;
        }
      }
      if (area->butspacetype != SPACE_EMPTY) {
        ED_area_newspace(C, area, area->butspacetype, false);
      }
      ED_area_tag_redraw(area);

      /* Unset so that rna_Area_type_get uses spacetype instead. */
      area->butspacetype = SPACE_EMPTY;

      /* It is possible that new layers becomes visible. */
      if (area->spacetype == SPACE_VIEW3D) {
        DEG_tag_on_visible_update(CTX_data_main(C), false);
      }
      else if (area->spacetype == SPACE_NODE) {
        ed::space_node::snode_set_context(*C);
      }

      CTX_wm_window_set(C, prevwin);
      CTX_wm_area_set(C, prevsa);
      if (prevsa != area || !prevar || BLI_findindex(&area->regionbase, prevar) != -1) {
        CTX_wm_region_set(C, prevar);
      }
      break;
    }
  }

  /* The set of visible geometry nodes gizmos depends on the visible node editors. So if a node
   * editor becomes visible/invisible, the gizmos have to be updated. */
  WM_main_add_notifier(NC_NODE | ND_NODE_GIZMO, nullptr);
}

/* Resolve the owning screen even when Python inspects an area in a different window. */
static bool rna_area_tool_editor_enabled(const PointerRNA *ptr)
{
  const ScrArea *area = static_cast<ScrArea *>(ptr->data);
  const wmWindowManager *wm = G_MAIN ? G_MAIN->wm.first() : nullptr;
  if (!wm || !area || area->global || area->spacetype == SPACE_EMPTY || !ptr->owner_id) {
    return false;
  }
  for (const wmWindow &win : wm->windows) {
    const bScreen *screen = rna_toolkit_active_screen(win);
    if (screen && &screen->id == ptr->owner_id) {
      return screen_dock_enabled(&win);
    }
  }
  return false;
}

static const EnumPropertyItem *rna_Area_ui_type_itemf(bContext *C,
                                                      PointerRNA *ptr,
                                                      PropertyRNA * /*prop*/,
                                                      bool *r_free)
{
  EnumPropertyItem *item = nullptr;
  int totitem = 0;

  ScrArea *area = static_cast<ScrArea *>(ptr->data);
  const EnumPropertyItem *item_from = rna_enum_space_type_items;
  if (area->spacetype != SPACE_EMPTY) {
    item_from += 1; /* +1 to skip SPACE_EMPTY */
  }

  for (; item_from->identifier; item_from++) {
    if (ELEM(item_from->value, SPACE_TOPBAR, SPACE_STATUSBAR)) {
      continue;
    }

    SpaceType *st = item_from->identifier[0] ? BKE_spacetype_from_id(item_from->value) : nullptr;
    int totitem_prev = totitem;
    if (C && st && st->space_subtype_item_extend != nullptr) {
      st->space_subtype_item_extend(C, &item, &totitem);
      while (totitem_prev < totitem) {
        item[totitem_prev++].value |= item_from->value << 16;
      }
    }
    else {
      RNA_enum_item_add(&item, &totitem, item_from);
      item[totitem_prev++].value = item_from->value << 16;
    }
    if (item_from->value == SPACE_PROPERTIES && rna_area_tool_editor_enabled(ptr)) {
      /* This lives in Data, next to Properties, rather than the General section. */
      static const EnumPropertyItem tool = {
          (SPACE_VIEW3D << 16) | dock_tool_settings_subtype,
          "AXISMELD_TOOL_SETTINGS",
          ICON_TOOL_SETTINGS,
          N_("Tool Settings"),
          N_("Edit the active tool and workspace settings")};
      RNA_enum_item_add(&item, &totitem, &tool);
    }
  }
  RNA_enum_item_end(&item, &totitem);
  *r_free = true;

  return item;
}

static int rna_Area_ui_type_get(PointerRNA *ptr)
{
  ScrArea *area = static_cast<ScrArea *>(ptr->data);
  /* This is for the Python API which may inspect empty areas. */
  if (area->spacetype == SPACE_EMPTY) [[unlikely]] {
    return SPACE_EMPTY;
  }
  const int area_type = rna_Area_type_get(ptr);
  const bool area_changing = area->butspacetype != SPACE_EMPTY;
  int value = area_type << 16;
  if (area_type == SPACE_VIEW3D &&
      (area_changing ? area->butspacetype_subtype == dock_tool_settings_subtype :
                       screen_dock_tool_region(area, area->spacedata.first()) != nullptr) &&
      rna_area_tool_editor_enabled(ptr))
  {
    return value | dock_tool_settings_subtype;
  }

  /* Area->type can be nullptr when not yet initialized (for example when accessed
   * through the outliner or API when not visible), or it can be wrong while
   * the area type is changing.
   * So manually do the lookup in those cases, but do not actually change area->type
   * since that prevents a proper exit when the area type is changing.
   * Logic copied from `ED_area_init()`. */
  SpaceType *type = area->type;
  if (type == nullptr || area_changing) {
    type = BKE_spacetype_from_id(area_type);
    if (type == nullptr) {
      type = BKE_spacetype_from_id(SPACE_VIEW3D);
    }
    BLI_assert(type != nullptr);
  }
  if (type->space_subtype_item_extend != nullptr) {
    value |= area_changing ? area->butspacetype_subtype : type->space_subtype_get(area);
  }
  return value;
}

static void rna_Area_ui_type_set(PointerRNA *ptr, int value)
{
  ScrArea *area = static_cast<ScrArea *>(ptr->data);
  const int space_type = value >> 16;
  /* Empty areas are locked. */
  if ((space_type == SPACE_EMPTY) || (area->spacetype == SPACE_EMPTY)) {
    return;
  }
  SpaceType *st = BKE_spacetype_from_id(space_type);

  rna_Area_type_set(ptr, space_type);

  if (st && (st->space_subtype_item_extend != nullptr || space_type == SPACE_VIEW3D)) {
    area->butspacetype_subtype = value & 0xffff;
  }
}

static void rna_Area_ui_type_update(bContext *C, PointerRNA *ptr)
{
  ScrArea *area = static_cast<ScrArea *>(ptr->data);

  /* The header editor selector uses ui_type. Leave the separate Area.type API available
   * to scripted layouts, including the dedicated Library References editor. */
  if (area->butspacetype == SPACE_OUTLINER &&
      CTX_wm_window(C) && id_cast<bScreen *>(ptr->owner_id) == CTX_wm_screen(C))
  {
    /* Clear the pending switch before looking up a background tab in this very area. */
    area->butspacetype = SPACE_EMPTY;
    if (screen_dock_focus_outliner(C, nullptr, false) != OPERATOR_PASS_THROUGH) {
      ED_area_tag_redraw(area);
      return;
    }
    area->butspacetype = SPACE_OUTLINER;
  }

  rna_Area_type_update(C, ptr);

  ED_area_tag_refresh(area);
}

static PointerRNA rna_Region_data_get(PointerRNA *ptr)
{
  ARegion *region = static_cast<ARegion *>(ptr->data);

  if (region->regiondata != nullptr) {
    if (region->regiontype == RGN_TYPE_WINDOW) {
      /* We could make this static, it won't change at run-time. */
      SpaceType *st = BKE_spacetype_from_id(SPACE_VIEW3D);
      if (region->runtime->type == BKE_regiontype_from_id(st, region->regiontype)) {
        PointerRNA newptr = RNA_pointer_create_discrete(
            ptr->owner_id, RNA_RegionView3D, region->regiondata);
        return newptr;
      }
    }
  }
  return {};
}

static int rna_region_has_panel_categories(const ARegion *region)
{
  return !region->runtime->panels_category.is_empty();
}

static int rna_Region_active_panel_category_editable_get(const PointerRNA *ptr,
                                                         const char **r_info)
{

  ARegion *region = static_cast<ARegion *>(ptr->data);
  if (!rna_region_has_panel_categories(region)) {
    if (r_info) {
      *r_info = N_("This region does not support panel categories");
    }
    return 0;
  }
  return PROP_EDITABLE;
}

int rna_region_active_panel_category_get(ARegion *region)
{
  const char *idname = ui::panel_category_active_get(region, true);
  return ui::panel_category_index_find(region, idname);
}
static int rna_Region_active_panel_category_get(PointerRNA *ptr)
{
  ARegion *region = static_cast<ARegion *>(ptr->data);
  return rna_region_active_panel_category_get(region);
}

void rna_region_active_panel_category_set(ARegion *region, const int value)
{
  ui::panel_category_index_active_set(region, value);
}
static void rna_Region_active_panel_category_set(PointerRNA *ptr, const int value)
{
  ARegion *region = static_cast<ARegion *>(ptr->data);
  BLI_assert(rna_region_has_panel_categories(region));

  rna_region_active_panel_category_set(region, value);
}

const EnumPropertyItem *rna_region_active_panel_category_itemf(const ARegion *region, bool *r_free)
{
  if (!rna_region_has_panel_categories(region)) {
    *r_free = false;
    return rna_enum_region_panel_category_items;
  }

  EnumPropertyItem *items = nullptr;
  EnumPropertyItem item = {0, "", 0, "", ""};
  int totitems = 0;

  for (const auto [category_index, pc_dyn] : region->runtime->panels_category.enumerate()) {
    item.value = category_index;
    item.identifier = pc_dyn.idname;
    item.name = pc_dyn.idname;
    RNA_enum_item_add(&items, &totitems, &item);
  }

  RNA_enum_item_end(&items, &totitems);
  *r_free = true;
  return items;
}
static const EnumPropertyItem *rna_Region_active_panel_category_itemf(bContext * /*C*/,
                                                                      PointerRNA *ptr,
                                                                      PropertyRNA * /*prop*/,
                                                                      bool *r_free)
{
  ARegion *region = static_cast<ARegion *>(ptr->data);
  return rna_region_active_panel_category_itemf(region, r_free);
}

static void rna_View2D_region_to_view(View2D *v2d, float x, float y, float result[2])
{
  ui::view2d_region_to_view(v2d, x, y, &result[0], &result[1]);
}

static void rna_View2D_view_to_region(View2D *v2d, float x, float y, bool clip, int result[2])
{
  if (clip) {
    ui::view2d_view_to_region_clip(v2d, x, y, &result[0], &result[1]);
  }
  else {
    ui::view2d_view_to_region(v2d, x, y, &result[0], &result[1]);
  }
}

static const char *rna_Screen_statusbar_info_get(bScreen * /*screen*/, Main *bmain, bContext *C)
{
  return ED_info_statusbar_string(bmain, CTX_data_scene(C), CTX_data_view_layer(C));
}

static void rna_Region_tag_refresh_ui(ARegion *region, ReportList *reports)
{
  if (region->regiontype != RGN_TYPE_TEMPORARY) {
    BKE_report(reports, RPT_ERROR, "Only supported for \"TEMPORARY\" type regions (pop-ups)");
    return;
  }
  ED_region_tag_refresh_ui(region);
}

static int rna_Region_axismeld_point_revision_get(PointerRNA *ptr)
{
  const ARegion *region = static_cast<const ARegion *>(ptr->data);
  return region->runtime ? int(region->runtime->axismeld_point_revision & 0x7fffffffU) : 0;
}

static void rna_Region_axismeld_menu_token_get(PointerRNA *ptr, char *value)
{
  const ARegion *region = static_cast<const ARegion *>(ptr->data);
  const auto *menu = region->runtime ? region->runtime->axismeld_menu.get() : nullptr;
  strcpy(value, menu ? menu->token.c_str() : "");
}

static int rna_Region_axismeld_menu_token_length(PointerRNA *ptr)
{
  const ARegion *region = static_cast<const ARegion *>(ptr->data);
  const auto *menu = region->runtime ? region->runtime->axismeld_menu.get() : nullptr;
  return menu ? int(menu->token.size()) : 0;
}

static void rna_Region_search_filter_get(PointerRNA *ptr, char *value)
{
  ARegion *region = static_cast<ARegion *>(ptr->data);
  strcpy(value, region->runtime->search_filter.c_str());
}

static int rna_Region_search_filter_length(PointerRNA *ptr)
{
  ARegion *region = static_cast<ARegion *>(ptr->data);
  return region->runtime->search_filter.size();
}

static void rna_Region_search_filter_set(PointerRNA *ptr, const char *value)
{
  ARegion *region = static_cast<ARegion *>(ptr->data);
  region->runtime->search_filter = value ? value : "";
}

static int rna_Region_search_filter_editable(const PointerRNA *ptr, const char **r_info)
{
  ARegion *region = static_cast<ARegion *>(ptr->data);

  if (!BKE_region_panel_categories_search_filter_visible(region)) {
    *r_info = N_("Only for side-panels");
    return 0;
  }
  return PROP_EDITABLE;
}

static void rna_Region_search_filter_update(Main * /*bmain*/, Scene * /*scene*/, PointerRNA *ptr)
{
  ARegion *region = static_cast<ARegion *>(ptr->data);
  ED_region_search_filter_update(nullptr, region);
}

}  // namespace blender

#else

namespace blender {

/* Area.spaces */
static void rna_def_area_spaces(BlenderRNA *brna, PropertyRNA *cprop)
{
  StructRNA *srna;
  PropertyRNA *prop;

  RNA_def_property_srna(cprop, "AreaSpaces");
  srna = RNA_def_struct(brna, "AreaSpaces", nullptr);
  RNA_def_struct_sdna(srna, "ScrArea");
  RNA_def_struct_ui_text(srna, "Area Spaces", "Collection of spaces");

  prop = RNA_def_property(srna, "active", PROP_POINTER, PROP_NONE);
  RNA_def_property_pointer_sdna(prop, nullptr, "spacedata.first_");
  RNA_def_property_struct_type(prop, "Space");
  RNA_def_property_ui_text(prop, "Active Space", "Space currently being displayed in this area");
}

static void rna_def_area_api(StructRNA *srna)
{
  FunctionRNA *func;
  PropertyRNA *parm;

  func = RNA_def_function(srna, "axismeld_tool_source", "rna_Area_axismeld_tool_source");
  RNA_def_function_flag(func, FUNC_SELF_AS_RNA | FUNC_USE_CONTEXT);
  RNA_def_function_ui_description(
      func, "Return the live 3D view for Properties, Tool or Modeling Toolkit, or None");
  parm = RNA_def_pointer(func, "source", "Area", "Source", "Original 3D view");
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_RNAPTR);
  RNA_def_function_return(func, parm);

  RNA_def_function(srna, "tag_redraw", "ED_area_tag_redraw");

  func = RNA_def_function(srna, "header_text_set", "ED_area_status_text");
  RNA_def_function_ui_description(func, "Set the header status text");
  parm = RNA_def_string(
      func, "text", nullptr, 0, "Text", "New string for the header, None clears the text");
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  RNA_def_property_clear_flag(parm, PROP_NEVER_NULL);
}

static void rna_def_area(BlenderRNA *brna)
{
  StructRNA *srna;
  PropertyRNA *prop;

  srna = RNA_def_struct(brna, "Area", nullptr);
  RNA_def_struct_ui_text(srna, "Area", "Area in a subdivided screen, containing an editor");
  RNA_def_struct_path_func(srna, "BKE_screen_path_to_area");
  RNA_def_struct_sdna(srna, "ScrArea");

  prop = RNA_def_property(srna, "spaces", PROP_COLLECTION, PROP_NONE);
  RNA_def_property_collection_sdna(prop, nullptr, "spacedata", nullptr);
  RNA_def_property_struct_type(prop, "Space");
  RNA_def_property_ui_text(prop,
                           "Spaces",
                           "Spaces contained in this area, the first being the active space "
                           "(NOTE: Useful for example to restore a previously used 3D view space "
                           "in a certain area to get the old view orientation)");
  rna_def_area_spaces(brna, prop);

  prop = RNA_def_property(srna, "axismeld_toolkit_detached", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_funcs(prop, "rna_Area_axismeld_toolkit_detached_get", nullptr);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "Detached Modeling Toolkit", "This window family has a Modeling Toolkit tab");

  prop = RNA_def_property(srna, "axismeld_attribute_detached", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_funcs(prop, "rna_Area_axismeld_attribute_detached_get", nullptr);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "Detached Attribute Editor", "This window family has a separate Attribute Editor tab");

  prop = RNA_def_property(srna, "axismeld_channel_detached", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_funcs(prop, "rna_Area_axismeld_channel_detached_get", nullptr);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "Detached Channel Box", "This window family has a separate Channel Box tab");

  static const EnumPropertyItem container_items[] = {
      {0, "FIXED", 0, "Fixed", "Window-level controls"},
      {1, "NATIVE", 0, "Single Editor", "One visible Blender editor"},
      {2, "TAB", 0, "Tab", "Blender editors in a shared tab group"},
      {0, nullptr, 0, nullptr, nullptr},
  };
  prop = RNA_def_property(srna, "axismeld_container", PROP_ENUM, PROP_NONE);
  RNA_def_property_enum_items(prop, container_items);
  RNA_def_property_enum_funcs(prop, "rna_Area_axismeld_container_get", nullptr, nullptr);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(prop, "Editor Container", "How this area presents editors in AxisMeld");

  prop = RNA_def_property(srna, "axismeld_outliner_tool", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_funcs(prop, "rna_Area_axismeld_outliner_tool_get", nullptr);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "Outliner Tool Settings", "Tool Settings shares a tab group with the Outliner");

  prop = RNA_def_property(srna, "axismeld_outliner_tool_active", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_funcs(prop, "rna_Area_axismeld_outliner_tool_active_get", nullptr);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "Tool Settings Visible", "The Outliner group is displaying Tool Settings");

  prop = RNA_def_property(srna, "axismeld_tool_settings_detached", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_funcs(prop, "rna_Area_axismeld_tool_settings_detached_get", nullptr);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "Detached Tool", "This window family has a separate Tool tab");

  prop = RNA_def_property(srna, "axismeld_has_view3d_history", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_funcs(prop, "rna_Area_axismeld_has_view3d_history_get", nullptr);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "Has 3D View History", "The current tab can return to its previous 3D Viewport");

  prop = RNA_def_property(srna, "axismeld_active_view_region", PROP_POINTER, PROP_NONE);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_struct_type(prop, "Region");
  RNA_def_property_pointer_funcs(
      prop, "rna_Area_axismeld_active_view_region_get", nullptr, nullptr, nullptr);
  RNA_def_property_ui_text(prop,
                           "Active 3D View Region",
                           "Only visible 3D pane or the recorded active pane, if available");

  prop = RNA_def_property(srna, "regions", PROP_COLLECTION, PROP_NONE);
  RNA_def_property_collection_sdna(prop, nullptr, "regionbase", nullptr);
  RNA_def_property_struct_type(prop, "Region");
  RNA_def_property_ui_text(prop, "Regions", "Regions this area is subdivided in");

  prop = RNA_def_property(srna, "show_menus", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_negative_sdna(prop, nullptr, "flag", HEADER_NO_PULLDOWN);
  RNA_def_property_ui_text(prop, "Show Menus", "Show menus in the header");

  /* Note on space type use of #SPACE_EMPTY, this is not visible to the user,
   * and script authors should be able to assign this value, however the value may be set
   * and needs to be read back by script authors.
   *
   * This happens when an area is full-screen (when #ScrArea.full is set).
   * in this case reading the empty value is needed, but it should never be set, see: #87187. */
  prop = RNA_def_property(srna, "type", PROP_ENUM, PROP_NONE);
  RNA_def_property_enum_sdna(prop, nullptr, "spacetype");
  RNA_def_property_enum_items(prop, rna_enum_space_type_items);
  RNA_def_property_enum_default(prop, SPACE_VIEW3D);
  RNA_def_property_enum_funcs(prop, "rna_Area_type_get", "rna_Area_type_set", nullptr);
  RNA_def_property_ui_text(prop, "Editor Type", "Current editor type for this area");
  RNA_def_property_flag(prop, PROP_CONTEXT_UPDATE);
  RNA_def_property_clear_flag(prop, PROP_ANIMATABLE);
  RNA_def_property_update(prop, 0, "rna_Area_type_update");

  prop = RNA_def_property(srna, "ui_type", PROP_ENUM, PROP_NONE);
  RNA_def_property_enum_items(prop, rna_enum_dummy_NULL_items); /* in fact dummy */
  RNA_def_property_enum_default(prop, SPACE_VIEW3D << 16);
  RNA_def_property_enum_funcs(
      prop, "rna_Area_ui_type_get", "rna_Area_ui_type_set", "rna_Area_ui_type_itemf");
  RNA_def_property_ui_text(prop, "Editor Type", "Current editor type for this area");
  RNA_def_property_flag(prop, PROP_CONTEXT_UPDATE);
  RNA_def_property_clear_flag(prop, PROP_ANIMATABLE);
  RNA_def_property_update(prop, 0, "rna_Area_ui_type_update");

  prop = RNA_def_property(srna, "x", PROP_INT, PROP_NONE);
  RNA_def_property_int_sdna(prop, nullptr, "totrct.xmin");
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "X Position", "The window relative vertical location of the area");

  prop = RNA_def_property(srna, "y", PROP_INT, PROP_NONE);
  RNA_def_property_int_sdna(prop, nullptr, "totrct.ymin");
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "Y Position", "The window relative horizontal location of the area");

  prop = RNA_def_property(srna, "width", PROP_INT, PROP_UNSIGNED);
  RNA_def_property_int_sdna(prop, nullptr, "winx");
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(prop, "Width", "Area width");

  prop = RNA_def_property(srna, "height", PROP_INT, PROP_UNSIGNED);
  RNA_def_property_int_sdna(prop, nullptr, "winy");
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(prop, "Height", "Area height");

  rna_def_area_api(srna);
}

static void rna_def_view2d_api(StructRNA *srna)
{
  FunctionRNA *func;
  PropertyRNA *parm;

  static const float view_default[2] = {0.0f, 0.0f};
  static const int region_default[2] = {0, 0};

  func = RNA_def_function(srna, "region_to_view", "rna_View2D_region_to_view");
  RNA_def_function_ui_description(func, "Transform region coordinates to 2D view");
  parm = RNA_def_float(func, "x", 0, -FLT_MAX, FLT_MAX, "x", "Region x coordinate", -10000, 10000);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float(func, "y", 0, -FLT_MAX, FLT_MAX, "y", "Region y coordinate", -10000, 10000);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float_array(func,
                             "result",
                             2,
                             view_default,
                             -FLT_MAX,
                             FLT_MAX,
                             "Result",
                             "View coordinates",
                             -10000.0f,
                             10000.0f);
  RNA_def_parameter_flags(parm, PROP_THICK_WRAP, ParameterFlag(0));
  RNA_def_function_output(func, parm);

  func = RNA_def_function(srna, "view_to_region", "rna_View2D_view_to_region");
  RNA_def_function_ui_description(func, "Transform 2D view coordinates to region");
  parm = RNA_def_float(
      func, "x", 0.0f, -FLT_MAX, FLT_MAX, "x", "2D View x coordinate", -10000.0f, 10000.0f);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  parm = RNA_def_float(
      func, "y", 0.0f, -FLT_MAX, FLT_MAX, "y", "2D View y coordinate", -10000.0f, 10000.0f);
  RNA_def_parameter_flags(parm, PropertyFlag(0), PARM_REQUIRED);
  RNA_def_boolean(func, "clip", true, "Clip", "Clip coordinates to the visible region");
  parm = RNA_def_int_array(func,
                           "result",
                           2,
                           region_default,
                           INT_MIN,
                           INT_MAX,
                           "Result",
                           "Region coordinates",
                           -10000,
                           10000);
  RNA_def_parameter_flags(parm, PROP_THICK_WRAP, ParameterFlag(0));
  RNA_def_function_output(func, parm);
}

static void rna_def_view2d(BlenderRNA *brna)
{
  StructRNA *srna;
  // PropertyRNA *prop;

  srna = RNA_def_struct(brna, "View2D", nullptr);
  RNA_def_struct_ui_text(srna, "View2D", "Scroll and zoom for a 2D region");
  RNA_def_struct_sdna(srna, "View2D");

  /* TODO: more View2D properties could be exposed here (read-only). */

  rna_def_view2d_api(srna);
}

static void rna_def_region_api(StructRNA *srna)
{
  FunctionRNA *func;
  // PropertyRNA *parm;

  RNA_def_function(srna, "tag_redraw", "ED_region_tag_redraw");

  /* Wrap #ED_region_tag_refresh_ui (with some additional checks). */
  func = RNA_def_function(srna, "tag_refresh_ui", "rna_Region_tag_refresh_ui");
  RNA_def_function_flag(func, FUNC_USE_REPORTS);
}

static void rna_def_region(BlenderRNA *brna)
{
  StructRNA *srna;
  PropertyRNA *prop;

  static const EnumPropertyItem alignment_types[] = {
      {RGN_ALIGN_NONE, "NONE", 0, "None", "Don't use any fixed alignment, fill available space"},
      {RGN_ALIGN_TOP, "TOP", 0, "Top", ""},
      {RGN_ALIGN_BOTTOM, "BOTTOM", 0, "Bottom", ""},
      {RGN_ALIGN_LEFT, "LEFT", 0, "Left", ""},
      {RGN_ALIGN_RIGHT, "RIGHT", 0, "Right", ""},
      {RGN_ALIGN_HSPLIT, "HORIZONTAL_SPLIT", 0, "Horizontal Split", ""},
      {RGN_ALIGN_VSPLIT, "VERTICAL_SPLIT", 0, "Vertical Split", ""},
      {RGN_ALIGN_FLOAT,
       "FLOAT",
       0,
       "Float",
       "Region floats on screen, does not use any fixed alignment"},
      {RGN_ALIGN_QSPLIT,
       "QUAD_SPLIT",
       0,
       "Quad Split",
       "Region is split horizontally and vertically"},
      {0, nullptr, 0, nullptr, nullptr},
  };

  srna = RNA_def_struct(brna, "Region", nullptr);
  RNA_def_struct_ui_text(srna, "Region", "Region in a subdivided screen area");
  RNA_def_struct_sdna(srna, "ARegion");

  prop = RNA_def_property(srna, "type", PROP_ENUM, PROP_NONE);
  RNA_def_property_enum_sdna(prop, nullptr, "regiontype");
  RNA_def_property_enum_items(prop, rna_enum_region_type_items);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(prop, "Region Type", "Type of this region");

  prop = RNA_def_property(srna, "x", PROP_INT, PROP_NONE);
  RNA_def_property_int_sdna(prop, nullptr, "winrct.xmin");
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "X Position", "The window relative vertical location of the region");

  prop = RNA_def_property(srna, "y", PROP_INT, PROP_NONE);
  RNA_def_property_int_sdna(prop, nullptr, "winrct.ymin");
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "Y Position", "The window relative horizontal location of the region");

  prop = RNA_def_property(srna, "width", PROP_INT, PROP_UNSIGNED);
  RNA_def_property_int_sdna(prop, nullptr, "winx");
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(prop, "Width", "Region width");

  prop = RNA_def_property(srna, "height", PROP_INT, PROP_UNSIGNED);
  RNA_def_property_int_sdna(prop, nullptr, "winy");
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(prop, "Height", "Region height");

  prop = RNA_def_property(srna, "view2d", PROP_POINTER, PROP_NONE);
  RNA_def_property_pointer_sdna(prop, nullptr, "v2d");
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_flag(prop, PROP_NEVER_NULL);
  RNA_def_property_ui_text(prop, "View2D", "2D view of the region");

  prop = RNA_def_property(srna, "alignment", PROP_ENUM, PROP_NONE);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_enum_items(prop, alignment_types);
  RNA_def_property_enum_funcs(prop, "rna_Region_alignment_get", nullptr, nullptr);
  RNA_def_property_ui_text(prop, "Alignment", "Alignment of the region within the area");

  prop = RNA_def_property(srna, "data", PROP_POINTER, PROP_NONE);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(
      prop, "Region Data", "Region specific data (the type depends on the region type)");
  RNA_def_property_struct_type(prop, "AnyType");
  RNA_def_property_pointer_funcs(prop, "rna_Region_data_get", nullptr, nullptr, nullptr);

  prop = RNA_def_property(srna, "active_panel_category", PROP_ENUM, PROP_NONE);
  RNA_def_property_editable_func(prop, "rna_Region_active_panel_category_editable_get");
  RNA_def_property_enum_items(prop, rna_enum_region_panel_category_items);
  RNA_def_property_enum_funcs(prop,
                              "rna_Region_active_panel_category_get",
                              "rna_Region_active_panel_category_set",
                              "rna_Region_active_panel_category_itemf");
  RNA_def_property_ui_text(
      prop,
      "Active Panel Category",
      "The current active panel category, may be Null if the region does not "
      "support this feature (NOTE: these categories are generated at runtime, so list may be "
      "empty at initialization, before any drawing took place)");

  prop = RNA_def_property(srna, "axismeld_point_revision", PROP_INT, PROP_NONE);
  RNA_def_property_int_funcs(prop, "rna_Region_axismeld_point_revision_get", nullptr, nullptr);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE | PROP_ANIMATABLE);
  RNA_def_property_ui_text(prop, "Point Revision", "Runtime selection and geometry revision");

  prop = RNA_def_property(srna, "axismeld_menu_token", PROP_STRING, PROP_NONE);
  RNA_def_property_string_funcs(prop,
                                "rna_Region_axismeld_menu_token_get",
                                "rna_Region_axismeld_menu_token_length",
                                nullptr);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_ui_text(prop, "Menu Token", "Runtime identifier for a torn-off menu");

  prop = RNA_def_property(srna, "search_filter", PROP_STRING, PROP_NONE);
  /* The search filter is stored in the region's runtime as #std::string, so use the getter /
   * setter here. */
  RNA_def_property_string_funcs(prop,
                                "rna_Region_search_filter_get",
                                "rna_Region_search_filter_length",
                                "rna_Region_search_filter_set");
  RNA_def_property_editable_func(prop, "rna_Region_search_filter_editable");
  RNA_def_property_ui_text(prop, "Display Filter", "Live search filtering string");
  RNA_def_property_flag(prop, PROP_TEXTEDIT_UPDATE);
  RNA_def_property_update(prop, 0, "rna_Region_search_filter_update");

  rna_def_region_api(srna);
}

static void rna_def_screen(BlenderRNA *brna)
{
  StructRNA *srna;
  PropertyRNA *prop;

  FunctionRNA *func;
  PropertyRNA *parm;

  srna = RNA_def_struct(brna, "Screen", "ID");
  RNA_def_struct_sdna(srna, "bScreen");
  RNA_def_struct_ui_text(
      srna, "Screen", "Screen data-block, defining the layout of areas in a window");
  RNA_def_struct_ui_icon(srna, ICON_WORKSPACE);

  /* collections */
  prop = RNA_def_property(srna, "areas", PROP_COLLECTION, PROP_NONE);
  RNA_def_property_collection_sdna(prop, nullptr, "areabase", nullptr);
  RNA_def_property_struct_type(prop, "Area");
  RNA_def_property_ui_text(prop, "Areas", "Areas the screen is subdivided into");

  /* readonly status indicators */
  prop = RNA_def_property(srna, "is_animation_playing", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_boolean_funcs(prop, "rna_Screen_is_animation_playing_get", nullptr);
  RNA_def_property_ui_text(prop, "Animation Playing", "Animation playback is active");

  prop = RNA_def_property(srna, "is_scrubbing", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_boolean_funcs(prop, "rna_Screen_is_scrubbing_get", nullptr);
  RNA_def_property_ui_text(
      prop, "User is Scrubbing", "True when the user is scrubbing through time");

  prop = RNA_def_property(srna, "is_temporary", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_boolean_sdna(prop, nullptr, "temp", 1);
  RNA_def_property_ui_text(prop, "Temporary", "");

  prop = RNA_def_property(srna, "show_fullscreen", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_clear_flag(prop, PROP_EDITABLE);
  RNA_def_property_boolean_funcs(prop, "rna_Screen_fullscreen_get", nullptr);
  RNA_def_property_ui_text(prop, "Maximize", "An area is maximized, filling this screen");

  /* Status Bar. */

  prop = RNA_def_property(srna, "show_statusbar", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_negative_sdna(prop, nullptr, "flag", SCREEN_COLLAPSE_STATUSBAR);
  RNA_def_property_ui_text(prop, "Show Status Bar", "Show status bar");
  RNA_def_property_update(prop, 0, "rna_Screen_bar_update");

  func = RNA_def_function(srna, "statusbar_info", "rna_Screen_statusbar_info_get");
  RNA_def_function_flag(func, FUNC_USE_MAIN | FUNC_USE_CONTEXT);
  parm = RNA_def_string(func, "statusbar_info", nullptr, 0, "Status Bar Info", "");
  RNA_def_function_return(func, parm);

  /* Define Anim Playback Areas */
  prop = RNA_def_property(srna, "use_play_top_left_3d_editor", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_sdna(prop, nullptr, "redraws_flag", TIME_REGION);
  RNA_def_property_ui_text(prop, "Top-Left 3D Editor", "");
  RNA_def_property_update(prop, NC_SPACE | ND_SPACE_TIME, "rna_Screen_redraw_update");

  prop = RNA_def_property(srna, "use_play_3d_editors", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_sdna(prop, nullptr, "redraws_flag", TIME_ALL_3D_WIN);
  RNA_def_property_ui_text(prop, "All 3D Viewports", "");
  RNA_def_property_update(prop, NC_SPACE | ND_SPACE_TIME, "rna_Screen_redraw_update");

  prop = RNA_def_property(srna, "use_follow", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_sdna(prop, nullptr, "redraws_flag", TIME_FOLLOW);
  RNA_def_property_ui_text(prop, "Follow", "Follow current frame in editors");
  RNA_def_property_update(prop, NC_SPACE | ND_SPACE_TIME, "rna_Screen_redraw_update");

  prop = RNA_def_property(srna, "use_play_animation_editors", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_sdna(prop, nullptr, "redraws_flag", TIME_ALL_ANIM_WIN);
  RNA_def_property_ui_text(prop, "Animation Editors", "");
  RNA_def_property_update(prop, NC_SPACE | ND_SPACE_TIME, "rna_Screen_redraw_update");

  prop = RNA_def_property(srna, "use_play_properties_editors", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_sdna(prop, nullptr, "redraws_flag", TIME_ALL_BUTS_WIN);
  RNA_def_property_ui_text(prop, "Property Editors", "");
  RNA_def_property_update(prop, NC_SPACE | ND_SPACE_TIME, "rna_Screen_redraw_update");

  prop = RNA_def_property(srna, "use_play_image_editors", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_sdna(prop, nullptr, "redraws_flag", TIME_ALL_IMAGE_WIN);
  RNA_def_property_ui_text(prop, "Image Editors", "");
  RNA_def_property_update(prop, NC_SPACE | ND_SPACE_TIME, "rna_Screen_redraw_update");

  prop = RNA_def_property(srna, "use_play_sequence_editors", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_sdna(prop, nullptr, "redraws_flag", TIME_SEQ);
  RNA_def_property_ui_text(prop, "Sequencer Editors", "");
  RNA_def_property_update(prop, NC_SPACE | ND_SPACE_TIME, "rna_Screen_redraw_update");

  prop = RNA_def_property(srna, "use_play_node_editors", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_sdna(prop, nullptr, "redraws_flag", TIME_NODES);
  RNA_def_property_ui_text(prop, "Node Editors", "");
  RNA_def_property_update(prop, NC_SPACE | ND_SPACE_TIME, "rna_Screen_redraw_update");

  prop = RNA_def_property(srna, "use_play_clip_editors", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_sdna(prop, nullptr, "redraws_flag", TIME_CLIPS);
  RNA_def_property_ui_text(prop, "Clip Editors", "");
  RNA_def_property_update(prop, NC_SPACE | ND_SPACE_TIME, "rna_Screen_redraw_update");

  prop = RNA_def_property(srna, "use_play_spreadsheet_editors", PROP_BOOLEAN, PROP_NONE);
  RNA_def_property_boolean_sdna(prop, nullptr, "redraws_flag", TIME_SPREADSHEETS);
  RNA_def_property_ui_text(prop, "Spreadsheet Editors", "");
  RNA_def_property_update(prop, NC_SPACE | ND_SPACE_TIME, "rna_Screen_redraw_update");
}

void RNA_def_screen(BlenderRNA *brna)
{
  rna_def_screen(brna);
  rna_def_area(brna);
  rna_def_region(brna);
  rna_def_view2d(brna);
}

}  // namespace blender

#endif
