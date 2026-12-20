/* SPDX-FileCopyrightText: 2008 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edinterface
 *
 * Floating Persistent Region
 */

#include <algorithm>
#include <cmath>
#include <cstring>

#include "MEM_guardedalloc.h"

#include "DNA_screen_types.h"
#include "DNA_userdef_types.h"

#include "BLI_listbase.hh"
#include "BLI_rect.hh"
#include "BLI_string_utf8.hh"
#include "BLI_utildefines.hh"

#include "BKE_context.hh"
#include "BKE_screen.hh"
#include "BKE_wm_runtime.hh"

#include "WM_api.hh"
#include "WM_types.hh"
#include "wm_event_system.hh"

#include "UI_axismeld_dock.hh"
#include "UI_axismeld_hud.hh"
#include "UI_interface_c.hh"
#include "UI_interface_layout.hh"
#include "UI_resources.hh"
#include "UI_view2d.hh"

#include "BLT_translation.hh"

#include "ED_screen.hh"

#include "GPU_framebuffer.hh"
#include "GPU_immediate.hh"
#include "interface_axismeld_inview.hh"
#include "interface_intern.hh"

namespace blender::ui {

/* -------------------------------------------------------------------- */
/** \name Utilities
 * \{ */

/**
 * Return the index of `region` of other regions in the area (of the same type).
 */
static int area_calc_region_type_index(const ScrArea *area, const ARegion *region)
{
  const int region_type = region->regiontype;
  int index = 0;
  for (const ARegion &region_iter : area->regionbase) {
    if (region_iter.regiontype != region_type) {
      continue;
    }
    if (&region_iter == region) {
      return index;
    }
    index += 1;
  }

  /* Bad input as the `region` was not found in the `area`,
   * -1 causes the first to be returned. */
  BLI_assert_unreachable();
  return -1;
}

/**
 * Find the areas region by type and index, or just by type (if the index isn't found).
 */
static ARegion *area_find_region_by_type_and_index_hint(const ScrArea *area,
                                                        const short region_type,
                                                        int index_hint)
{
  ARegion *region_match_type = nullptr;
  /* Any negative values can return the first match. */
  index_hint = std::max(0, index_hint);
  int index = 0;
  for (ARegion &region : area->regionbase) {
    if (region.regiontype != region_type) {
      continue;
    }
    if (index == index_hint) {
      region_match_type = &region;
      break;
    }
    if (region_match_type == nullptr) {
      region_match_type = &region;
    }
    index += 1;
  }
  return region_match_type;
}

struct HudPlacement {
  float x, y, width;
  bool moved;
};

struct HudRegionData {
  short regionid;
  /**
   * The region index of this region type in the `area`.
   * When this cannot be resolved, use the first region of `regionid`.
   *
   * This is needed because it's possible the index is no longer available
   * if exiting quad-view in the 3D viewport after performing an operation for example.
   * so in this case use the first region.
   */
  int region_index_hint;
  bool restore_expansion;
  bool was_closed;
  HudPlacement placement;
  rcti bounds;
  uint64_t gesture;
};

static bool hud_maya(const bContext *C)
{
  const ScrArea *area = CTX_wm_area(C);
  const wmWindow *win = CTX_wm_window(C);
  return area && area->spacetype == SPACE_VIEW3D && win &&
         STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") && screen_maya_view_interface(win);
}

static void hud_reflow(ScrArea *area, ARegion *region)
{
  ED_area_tag_region_size_update(area, region);
  ED_region_tag_redraw(region);
}

void axismeld_hud_reset(ScrArea *area)
{
  if (!area || area->spacetype != SPACE_VIEW3D) {
    return;
  }
  ARegion *region = BKE_area_find_region_type(area, RGN_TYPE_HUD);
  if (region && region->regiondata) {
    auto &data = *static_cast<HudRegionData *>(region->regiondata);
    data.placement = {};
    data.gesture = 0;
    hud_reflow(area, region);
  }
}

static bool hud_expanded(const ARegion *region)
{
  const Panel *panel = region->panels.first();
  return panel && !panel_is_closed(panel);
}

static bool hud_apply_width(const ARegion *region, const HudPlacement &placement, int &width)
{
  if (placement.width <= 0 || !hud_expanded(region)) {
    return false;
  }
  width = std::max(int(10 * UI_UNIT_X), int(std::round(placement.width * UI_SCALE_FAC)));
  return true;
}

bool axismeld_hud_place(ARegion *region, const rcti &bounds, int &width, const int height)
{
  auto *data = static_cast<HudRegionData *>(region->regiondata);
  if (!data) {
    return false;
  }
  data->bounds = bounds;
  const HudPlacement &placement = data->placement;
  const bool custom = hud_apply_width(region, placement, width);
  rcti &rect = region->winrct;
  if (placement.moved) {
    rect.xmin = bounds.xmin + int(std::round(placement.x * UI_SCALE_FAC));
    rect.ymin = bounds.ymin + int(std::round(placement.y * UI_SCALE_FAC));
  }
  /* Never store a short window's temporary clamp in the requested position or width. */
  rect.xmin = std::clamp(rect.xmin, bounds.xmin, std::max(bounds.xmin, bounds.xmax - width + 1));
  rect.ymin = std::clamp(rect.ymin, bounds.ymin, std::max(bounds.ymin, bounds.ymax - height + 1));
  return custom;
}

/* The grip lives in the footer margin. The native scrollbar and controls take precedence. */
static rcti hud_grip(const ARegion *region)
{
  const int right = region->winx - 1 -
                    ((region->flag & RGN_FLAG_SIZE_CLAMP_Y) ? int(UI_UNIT_X) : 0);
  return {right - int(UI_UNIT_X), right, 0, int(UI_UNIT_Y * 0.56f)};
}

static void hud_grip_draw(const ARegion *region)
{
  const rcti grip = hud_grip(region);
  const float unit = std::max(1.0f, std::round(float(UI_UNIT_X) / 15.0f));
  const uint pos = GPU_vertformat_attr_add(
      immVertexFormat(), "pos", gpu::VertAttrType::SFLOAT_32_32);
  immBindBuiltinProgram(GPU_SHADER_3D_UNIFORM_COLOR);
  float color[4];
  theme::get_color_4fv(TH_TEXT, color);
  immUniformColor4f(color[0], color[1], color[2], 1.0f);
  for (int i = 0; i < 3; i++) {
    const float x = grip.xmax - (4 + 3 * i) * unit;
    immRectf(pos, x, unit * 2, x + unit, unit * (7 - i));
  }
  immUnbindProgram();
}

static bool hud_title_hit(ARegion *region, const wmEvent *event)
{
  for (Block &block : region->runtime->uiblocks) {
    if (!block.panel || block.panel != region->panels.first()) {
      continue;
    }
    int x = event->xy[0], y = event->xy[1];
    window_to_block(region, &block, &x, &y);
    if (IN_RANGE(float(x), block.rect.xmin + UI_UNIT_X, block.rect.xmax) &&
        IN_RANGE(float(y), block.rect.ymax, block.rect.ymax + PNL_HEADER))
    {
      return true;
    }
  }
  return false;
}

struct HudDrag {
  HudPlacement initial;
  int xy[2];
  int x, y, width;
  uint64_t gesture;
  bool resize;
  bool started;
};

static HudRegionData *hud_drag_data(ARegion *region, const HudDrag &drag)
{
  if (!region || region->regiontype != RGN_TYPE_HUD) {
    return nullptr;
  }
  auto *data = static_cast<HudRegionData *>(region->regiondata);
  return data && data->gesture == drag.gesture ? data : nullptr;
}

static void hud_drag_remove(bContext *C, void *user_data)
{
  auto *drag = static_cast<HudDrag *>(user_data);
  ARegion *region = CTX_wm_region(C);
  if (HudRegionData *data = hud_drag_data(region, *drag)) {
    data->placement = drag->initial;
    data->gesture = 0;
    hud_reflow(CTX_wm_area(C), region);
  }
  if (wmWindow *win = CTX_wm_window(C)) {
    WM_cursor_modal_restore(win);
    win->tag_cursor_refresh = true;
  }
  MEM_delete(drag);
}

static int hud_drag_event(bContext *C, const wmEvent *event, void *user_data)
{
  auto &drag = *static_cast<HudDrag *>(user_data);
  wmWindow *win = CTX_wm_window(C);
  ARegion *region = CTX_wm_region(C);
  HudRegionData *data = hud_drag_data(region, drag);
  const bool cancel = !data || !hud_maya(C) || !region->runtime->visible ||
                      (region->flag & RGN_FLAG_HIDDEN) ||
                      ELEM(event->type, EVT_ESCKEY, RIGHTMOUSE, WINDEACTIVATE);
  const bool finish = event->type == LEFTMOUSE && event->val == KM_RELEASE;
  if (!cancel && (finish || event->type == MOUSEMOVE)) {
    drag.started |= WM_event_drag_test(event, drag.xy);
    if (drag.started) {
      const int dx = event->xy[0] - drag.xy[0];
      const int dy = event->xy[1] - drag.xy[1];
      const rcti &bounds = data->bounds;
      const int width = BLI_rcti_size_x(&bounds) + 1;
      const int height = BLI_rcti_size_y(&bounds) + 1;
      HudPlacement &p = data->placement;
      if (drag.resize) {
        const int minimum = 10 * UI_UNIT_X;
        p.width = std::clamp(drag.width + dx, minimum, std::max(minimum, width - drag.x)) /
                  UI_SCALE_FAC;
      }
      else {
        p.x = std::clamp(drag.x + dx, 0, std::max(0, width - region->winx)) / UI_SCALE_FAC;
        p.y = std::clamp(drag.y + dy, 0, std::max(0, height - region->winy)) / UI_SCALE_FAC;
        p.moved = true;
      }
      hud_reflow(CTX_wm_area(C), region);
    }
  }
  if (cancel || finish) {
    const bool toggle = !cancel && !drag.resize && !drag.started && hud_title_hit(region, event);
    if (!cancel) {
      data->gesture = 0;
    }
    WM_event_remove_ui_handler(
        &win->runtime->modalhandlers, hud_drag_event, hud_drag_remove, user_data, true);
    hud_drag_remove(C, user_data);
    WM_event_add_mousemove(win);
    if (toggle) {
      /* Use the panel's own toggle without starting a drag-collapse on mouse release. */
      wmEvent toggle_event = *event;
      toggle_event.type = EVT_RETKEY;
      toggle_event.val = KM_PRESS;
      toggle_event.modifier = {};
      handler_panel_region(C, &toggle_event, region, nullptr);
    }
    return WM_UI_HANDLER_BREAK;
  }
  return ELEM(event->type, LEFTMOUSE, MOUSEMOVE, MOUSEPAN, WHEELUPMOUSE, WHEELDOWNMOUSE) ?
             WM_UI_HANDLER_BREAK :
             WM_UI_HANDLER_CONTINUE;
}

static int hud_placement_event(bContext *C, const wmEvent *event, void * /*user_data*/)
{
  if (event->type != LEFTMOUSE || !ELEM(event->val, KM_PRESS, KM_DBL_CLICK) ||
      event->modifier != 0 || !hud_maya(C))
  {
    return WM_UI_HANDLER_CONTINUE;
  }
  ARegion *region = CTX_wm_region(C);
  if (!region || region->regiontype != RGN_TYPE_HUD || !region->runtime->visible ||
      !region->regiondata || !BLI_rcti_isect_pt_v(&region->winrct, event->xy) ||
      view2d_mouse_in_scrollers(region, &region->v2d, event->xy) ||
      but_find_mouse_over(region, event) || region_find_active_but(region))
  {
    return WM_UI_HANDLER_CONTINUE;
  }
  auto &data = *static_cast<HudRegionData *>(region->regiondata);
  if (BLI_rcti_size_x(&data.bounds) <= 0 || BLI_rcti_size_y(&data.bounds) <= 0) {
    return WM_UI_HANDLER_CONTINUE;
  }
  const rcti grip = hud_grip(region);
  const bool resize = hud_expanded(region) &&
                      BLI_rcti_isect_pt(&grip,
                                        event->xy[0] - region->winrct.xmin,
                                        event->xy[1] - region->winrct.ymin);
  if (!resize && (event->val == KM_DBL_CLICK || !hud_title_hit(region, event))) {
    return WM_UI_HANDLER_CONTINUE;
  }
  if (event->val == KM_DBL_CLICK) {
    axismeld_hud_reset(CTX_wm_area(C));
    return WM_UI_HANDLER_BREAK;
  }
  static uint64_t next_gesture = 0;
  auto *drag = MEM_new_zeroed<HudDrag>(__func__);
  data.gesture = ++next_gesture;
  drag->gesture = data.gesture;
  drag->initial = data.placement;
  drag->resize = resize;
  drag->xy[0] = event->xy[0];
  drag->xy[1] = event->xy[1];
  drag->x = region->winrct.xmin - data.bounds.xmin;
  drag->y = region->winrct.ymin - data.bounds.ymin;
  drag->width = region->winx;
  wmWindow *win = CTX_wm_window(C);
  WM_tooltip_clear(C, win);
  WM_cursor_modal_set(win, resize ? WM_CURSOR_X_MOVE : WM_CURSOR_MOVE);
  WM_event_add_ui_handler(C,
                          &win->runtime->modalhandlers,
                          hud_drag_event,
                          hud_drag_remove,
                          drag,
                          eWM_EventHandlerFlag(0));
  return WM_UI_HANDLER_BREAK;
}

static bool last_redo_poll(const bContext *C, short region_type, int region_index_hint)
{
  wmOperator *op = WM_operator_last_redo(C);
  if (op == nullptr) {
    return false;
  }

  bool success = false;
  {
    /* Make sure that we are using the same region type as the original
     * operator call. Otherwise we would be polling the operator with the
     * wrong context.
     */
    ScrArea *area = CTX_wm_area(C);
    ARegion *region_op = (region_type != -1) ? area_find_region_by_type_and_index_hint(
                                                   area, region_type, region_index_hint) :
                                               nullptr;
    ARegion *region_prev = CTX_wm_region(C);
    CTX_wm_region_set(const_cast<bContext *>(C), region_op);

    if (WM_operator_repeat_check(C, op) && WM_operator_ui_poll(op->type, op->ptr)) {
      success = WM_operator_poll(const_cast<bContext *>(C), op->type);
    }
    CTX_wm_region_set(const_cast<bContext *>(C), region_prev);
  }
  return success;
}

static void hud_region_hide(ARegion *region)
{
  region->flag |= RGN_FLAG_HIDDEN;
  /* Avoids setting 'AREA_FLAG_REGION_SIZE_UPDATE'
   * since other regions don't depend on this. */
  BLI_rcti_init(&region->winrct, 0, 0, 0, 0);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Redo Panel
 * \{ */

static bool hud_panel_operator_redo_poll(const bContext *C, PanelType * /*pt*/)
{
  ScrArea *area = CTX_wm_area(C);
  ARegion *region = BKE_area_find_region_type(area, RGN_TYPE_HUD);
  if (region != nullptr) {
    HudRegionData *hrd = static_cast<HudRegionData *>(region->regiondata);
    if (hrd != nullptr) {
      return last_redo_poll(C, hrd->regionid, hrd->region_index_hint);
    }
  }
  return false;
}

static void hud_panel_operator_redo_draw_header(const bContext *C, Panel *panel)
{
  wmOperator *op = WM_operator_last_redo(C);
  const std::string opname = WM_operatortype_name(op->type, op->ptr);
  panel_drawname_set(panel, opname);
  axismeld_inview::draw_header(C, *op, *panel->layout);
}

static void hud_panel_operator_redo_draw(const bContext *C, Panel *panel)
{
  wmOperator *op = WM_operator_last_redo(C);
  if (op == nullptr) {
    return;
  }
  if (!WM_operator_check_ui_enabled(C, op->type->name)) {
    panel->layout->enabled_set(false);
  }
  Layout &col = panel->layout->column(false);
  /* Redo HUD is a kind of popup, use persistent layout panel states for the redo operator. */
  panel->runtime->layout_panel_states_storage = &popup_persistent_layout_panel_states(
      op->type->idname);
  template_operator_redo_properties(&col, C);
  if (hud_maya(C)) {
    panel->layout->separator(0.6f);
  }
}

static void hud_panels_register(ARegionType *art, int space_type, int region_type)
{
  PanelType *pt = MEM_new_zeroed<PanelType>(__func__);
  STRNCPY_UTF8(pt->idname, "OPERATOR_PT_redo");
  STRNCPY_UTF8(pt->label, N_("Redo"));
  STRNCPY_UTF8(pt->translation_context, BLT_I18NCONTEXT_DEFAULT_BPYRNA);
  pt->draw_header = hud_panel_operator_redo_draw_header;
  pt->draw = hud_panel_operator_redo_draw;
  pt->poll = hud_panel_operator_redo_poll;
  pt->space_type = space_type;
  pt->region_type = region_type;
  pt->flag |= PANEL_TYPE_DEFAULT_CLOSED;
  BLI_addtail(&art->paneltypes, pt);
}

/** \} */

/* -------------------------------------------------------------------- */
/** \name Callbacks for Floating Region
 * \{ */

static void hud_region_init(wmWindowManager *wm, ARegion *region)
{
  ED_region_panels_init(wm, region);

  /* Reset zoom from panels init because we don't want zoom allowed for redo panel. */
  region->v2d.maxzoom = 1.0f;
  region->v2d.minzoom = 1.0f;

  region_handlers_add(&region->runtime->handlers);
  auto &handlers = region->runtime->handlers;
  WM_event_remove_ui_handler(&handlers, hud_placement_event, nullptr, nullptr, false);
  WM_event_add_ui_handler(
      nullptr, &handlers, hud_placement_event, nullptr, nullptr, eWM_EventHandlerFlag(0));
  region->flag |= RGN_FLAG_TEMP_REGIONDATA;
}

static void hud_region_free(ARegion *region)
{
  if (region->regiondata) {
    MEM_delete(static_cast<HudRegionData *>(region->regiondata));
    region->regiondata = nullptr;
  }
}

static void hud_region_layout(const bContext *C, ARegion *region)
{
  HudRegionData *hrd = static_cast<HudRegionData *>(region->regiondata);
  if (hrd == nullptr || !last_redo_poll(C, hrd->regionid, hrd->region_index_hint)) {
    ED_region_tag_redraw(region);
    hud_region_hide(region);
    return;
  }

  ScrArea *area = CTX_wm_area(C);
  const int size_y = region->sizey;

  ED_region_panels_layout(C, region);

  if (region->panels.first() &&
      ((area->flag & AREA_FLAG_REGION_SIZE_UPDATE) || (region->sizey != size_y)))
  {
    int winx_new = UI_SCALE_FAC * (region->sizex + 0.5f);
    if (hud_maya(C)) {
      hud_apply_width(region, hrd->placement, winx_new);
    }
    int winy_new = UI_SCALE_FAC * (region->sizey + 0.5f);
    View2D *v2d = &region->v2d;

    if (region->flag & RGN_FLAG_SIZE_CLAMP_X) {
      CLAMP_MAX(winx_new, region->winx);
    }
    if (region->flag & RGN_FLAG_SIZE_CLAMP_Y) {
      CLAMP_MAX(winy_new, region->winy);
    }

    region->winx = winx_new;
    region->winy = winy_new;

    region->winrct.xmax = (region->winrct.xmin + region->winx) - 1;
    region->winrct.ymax = (region->winrct.ymin + region->winy) - 1;

    view2d_region_reinit(v2d, V2D_COMMONVIEW_LIST, region->winx, region->winy);

    /* Weak, but needed to avoid glitches, especially with hi-dpi
     * (where resizing the view glitches often).
     * Fortunately this only happens occasionally. */
    ED_region_panels_layout(C, region);
  }

  /* restore view matrix */
  view2d_view_restore(C);
}

static void hud_region_draw(const bContext *C, ARegion *region)
{
  view2d_view_ortho(&region->v2d);
  wmOrtho2_region_pixelspace(region);
  GPU_clear_color(0.0f, 0.0f, 0.0f, 0.0f);

  if ((region->flag & RGN_FLAG_HIDDEN) == 0) {
    rcti reset_rect = {};
    reset_rect.xmax = region->winx;
    reset_rect.ymax = region->winy;
    draw_menu_back(nullptr, nullptr, &reset_rect);
    ED_region_panels_draw(C, region);
    if (hud_maya(C) && hud_expanded(region)) {
      wmOrtho2_region_pixelspace(region);
      hud_grip_draw(region);
    }
  }
}

static void hud_region_listener(const wmRegionListenerParams *params)
{
  ARegion *region = params->region;
  const wmNotifier *wmn = params->notifier;

  switch (wmn->category) {
    case NC_WM:
      if (wmn->data == ND_HISTORY) {
        ED_region_tag_redraw(region);
      }
      break;
  }
}

ARegionType *ED_area_type_hud(int space_type)
{
  ARegionType *art = MEM_new_zeroed<ARegionType>(__func__);
  art->regionid = RGN_TYPE_HUD;
  art->keymapflag = ED_KEYMAP_UI | ED_KEYMAP_VIEW2D;
  art->listener = hud_region_listener;
  art->layout = hud_region_layout;
  art->draw = hud_region_draw;
  art->init = hud_region_init;
  art->free = hud_region_free;

  /* We need to indicate a preferred size to avoid false `RGN_FLAG_TOO_SMALL`
   * the first time the region is created. */
  art->prefsizex = AREAMINX;
  art->prefsizey = HEADERY;

  hud_panels_register(art, space_type, art->regionid);

  art->lock = REGION_DRAW_LOCK_ALL;
  return art;
}

static ARegion *hud_region_add(ScrArea *area)
{
  ARegion *region = BKE_area_region_new();
  ARegion *region_win = BKE_area_find_region_type(area, RGN_TYPE_WINDOW);
  if (region_win) {
    BLI_insertlinkbefore(&area->regionbase, region_win, region);
  }
  else {
    BLI_addtail(&area->regionbase, region);
  }
  region->regiontype = RGN_TYPE_HUD;
  region->alignment = RGN_ALIGN_FLOAT;
  region->overlap = true;
  region->flag |= RGN_FLAG_DYNAMIC_SIZE;

  return region;
}

void ED_area_type_hud_clear(wmWindowManager *wm, ScrArea *area_keep)
{
  for (wmWindow &win : wm->windows) {
    bScreen *screen = WM_window_get_active_screen(&win);
    for (ScrArea &area : screen->areabase) {
      if (&area != area_keep) {
        for (ARegion &region : area.regionbase) {
          if (region.regiontype == RGN_TYPE_HUD) {
            if ((region.flag & RGN_FLAG_HIDDEN) == 0) {
              hud_region_hide(&region);
              ED_region_tag_redraw(&region);
              ED_area_tag_redraw(&area);
            }
          }
        }
      }
    }
  }
}

void ED_area_type_hud_ensure(bContext *C, ScrArea *area)
{
  wmWindowManager *wm = CTX_wm_manager(C);
  ED_area_type_hud_clear(wm, area);

  ARegionType *art = BKE_regiontype_from_id(area->type, RGN_TYPE_HUD);
  if (art == nullptr) {
    return;
  }

  ARegion *region = BKE_area_find_region_type(area, RGN_TYPE_HUD);

  if (region && (region->flag & RGN_FLAG_HIDDEN_BY_USER)) {
    /* The region is intentionally hidden by the user, don't show it. */
    hud_region_hide(region);
    return;
  }

  bool init = false;
  const bool was_hidden = region == nullptr || region->runtime->visible == false;
  ARegion *region_op = CTX_wm_region(C);
  BLI_assert((region_op == nullptr) || (region_op->regiontype != RGN_TYPE_HUD));
  const int region_index_hint = region_op ? area_calc_region_type_index(area, region_op) : -1;
  if (!last_redo_poll(C, region_op ? region_op->regiontype : -1, region_index_hint)) {
    if (region) {
      ED_region_tag_redraw(region);
      hud_region_hide(region);
    }
    return;
  }

  if (region == nullptr) {
    init = true;
    region = hud_region_add(area);
    region->runtime->type = art;
  }

  /* Let 'ED_area_update_region_sizes' do the work of placing the region.
   * Otherwise we could set the 'region->winrct' & 'region->winx/winy' here. */
  if (init) {
    ED_area_tag_region_size_update(area, region);
  }
  else {
    if (region->flag & RGN_FLAG_HIDDEN) {
      /* Also forces recalculating HUD size in hud_region_layout(). */
      ED_area_tag_region_size_update(area, region);
    }
    region->flag &= ~RGN_FLAG_HIDDEN;
  }

  {
    HudRegionData *hrd = static_cast<HudRegionData *>(region->regiondata);
    if (hrd == nullptr) {
      hrd = MEM_new_zeroed<HudRegionData>(__func__);
      region->regiondata = hrd;
    }
    if (region_op) {
      hrd->regionid = region_op->regiontype;
      hrd->region_index_hint = region_index_hint;
    }
    else {
      hrd->regionid = -1;
      hrd->region_index_hint = -1;
    }
  }

  if (init) {
    /* This is needed or 'winrct' will be invalid. */
    wmWindow *win = CTX_wm_window(C);
    ED_area_update_region_sizes(wm, win, area);
  }

  ED_region_floating_init(region);
  ED_region_tag_redraw(region);

  /* We need to update/initialize the runtime offsets. */
  ARegion *region_win = BKE_area_find_region_type(area, RGN_TYPE_WINDOW);
  if (region_win) {
    float x, y;

    view2d_scroller_size_get(&region_win->v2d, true, &x, &y);
    region->runtime->offset_x = x;
    region->runtime->offset_y = y;
  }

  /* Reset zoom level (not well supported). */
  rctf reset_rect = {};
  reset_rect.xmax = region->winx;
  reset_rect.ymax = region->winy;
  region->v2d.cur = region->v2d.tot = reset_rect;
  region->v2d.minzoom = 1.0f;
  region->v2d.maxzoom = 1.0f;

  region->runtime->visible = !(region->flag & RGN_FLAG_HIDDEN);

  /* We shouldn't need to do this every time :S */
  /* XXX, this is evil! - it also makes the menu show on first draw. :( */
  if (region->runtime->visible) {
    ARegion *region_prev = CTX_wm_region(C);
    CTX_wm_region_set(C, region);
    hud_region_layout(C, region);
    auto *data = static_cast<HudRegionData *>(region->regiondata);
    if (data && !(region->flag & RGN_FLAG_HIDDEN) &&
        axismeld_inview::initial_expansion(C, *region, data->restore_expansion, data->was_closed))
    {
      hud_reflow(area, region);
      hud_region_layout(C, region);
    }
    if (was_hidden) {
      region->winx = region->v2d.winx;
      region->winy = region->v2d.winy;
      region->v2d.cur = region->v2d.tot = reset_rect;
    }
    CTX_wm_region_set(C, region_prev);
  }

  region->runtime->visible = !((region->flag & RGN_FLAG_HIDDEN) ||
                               (region->flag & RGN_FLAG_TOO_SMALL));
}

ARegion *ED_area_type_hud_redo_region_find(const ScrArea *area, const ARegion *hud_region)
{
  BLI_assert(hud_region->regiontype == RGN_TYPE_HUD);
  HudRegionData *hrd = static_cast<HudRegionData *>(hud_region->regiondata);

  if (hrd->regionid == -1) {
    return nullptr;
  }

  return area_find_region_by_type_and_index_hint(area, hrd->regionid, hrd->region_index_hint);
}

/** \} */

}  // namespace blender::ui
