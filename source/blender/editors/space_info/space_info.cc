/* SPDX-FileCopyrightText: 2008 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup spinfo
 */

#include <cstring>

#include "DNA_space_types.h"
#include "DNA_userdef_types.h"
#include "DNA_windowmanager_types.h"

#include "MEM_guardedalloc.h"

#include "BLI_listbase.hh"
#include "BLI_string_utf8.hh"
#include "BLI_utildefines.hh"

#include "BKE_context.hh"
#include "BKE_screen.hh"
#include "BKE_wm_runtime.hh"

#include "ED_screen.hh"
#include "ED_space_api.hh"

#include "WM_api.hh"
#include "WM_message.hh"
#include "WM_types.hh"
#include "wm_window.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "UI_interface.hh"
#include "UI_resources.hh"
#include "UI_view2d.hh"

#include "BLO_read_write.hh"

#include "info_intern.hh" /* own include */

namespace blender {

/* ******************** default callbacks for info space ***************** */

static SpaceLink *info_create(const ScrArea * /*area*/, const Scene * /*scene*/)
{
  ARegion *region;
  SpaceInfo *sinfo;

  sinfo = MEM_new<SpaceInfo>("initinfo");
  sinfo->spacetype = SPACE_INFO;

  sinfo->rpt_mask = INFO_RPT_OP;

  /* header */
  region = BKE_area_region_new();

  BLI_addtail(&sinfo->regionbase, region);
  region->regiontype = RGN_TYPE_HEADER;
  region->alignment = (U.uiflag & USER_HEADER_BOTTOM) ? RGN_ALIGN_BOTTOM : RGN_ALIGN_TOP;

  /* main region */
  region = BKE_area_region_new();

  BLI_addtail(&sinfo->regionbase, region);
  region->regiontype = RGN_TYPE_WINDOW;

  /* keep in sync with console */
  region->v2d.scroll |= V2D_SCROLL_RIGHT | V2D_SCROLL_VERTICAL_HIDE;
  region->v2d.align |= V2D_ALIGN_NO_NEG_X | V2D_ALIGN_NO_NEG_Y; /* align bottom left */
  region->v2d.keepofs |= V2D_LOCKOFS_X;
  region->v2d.keepzoom = (V2D_LOCKZOOM_X | V2D_LOCKZOOM_Y | V2D_LIMITZOOM | V2D_KEEPASPECT);
  region->v2d.keeptot = V2D_KEEPTOT_BOUNDS;
  region->v2d.minzoom = region->v2d.maxzoom = 1.0f;

  /* for now, aspect ratio should be maintained, and zoom is clamped within sane default limits */
  // region->v2d.keepzoom = (V2D_KEEPASPECT|V2D_LIMITZOOM);

  return reinterpret_cast<SpaceLink *>(sinfo);
}

/* Doesn't free the space-link itself. */
static void info_free(SpaceLink * /*sl*/)
{
  //  SpaceInfo *sinfo = (SpaceInfo *) sl;
}

/* spacetype; init callback */
static void info_init(wmWindowManager * /*wm*/, ScrArea * /*area*/) {}

static SpaceLink *info_duplicate(SpaceLink *sl)
{
  SpaceInfo *sinfon = MEM_dupalloc(reinterpret_cast<SpaceInfo *>(sl));

  /* clear or remove stuff from old */

  return reinterpret_cast<SpaceLink *>(sinfon);
}

/* add handlers, stuff you only do once or on area/region changes */
static void info_main_region_init(wmWindowManager *wm, ARegion *region)
{
  if (region->runtime->axismeld_menu) {
    ED_region_panels_init(wm, region);
    return;
  }

  wmKeyMap *keymap;

  view2d_region_reinit(&region->v2d, ui::V2D_COMMONVIEW_CUSTOM, region->winx, region->winy);

  /* own keymap */
  keymap = WM_keymap_ensure(wm->runtime->defaultconf, "Info", SPACE_INFO, RGN_TYPE_WINDOW);
  WM_event_add_keymap_handler(&region->runtime->handlers, keymap);
}

static void info_textview_update_rect(const bContext *C, ARegion *region)
{
  SpaceInfo *sinfo = CTX_wm_space_info(C);
  View2D *v2d = &region->v2d;

  ui::view2d_totRect_set(
      v2d, region->winx - 1, info_textview_height(sinfo, region, CTX_wm_reports(C)));
}

static void info_main_region_layout(const bContext *C, ARegion *region)
{
  if (region->runtime->axismeld_menu) {
    ED_region_panels_layout(C, region);
  }
}

static void info_main_region_draw(const bContext *C, ARegion *region)
{
  if (region->runtime->axismeld_menu) {
    ED_region_panels_draw(C, region);
    return;
  }
  /* draw entirely, view changes should be handled here */
  SpaceInfo *sinfo = CTX_wm_space_info(C);
  View2D *v2d = &region->v2d;

  /* clear and setup matrix */
  ui::theme::frame_buffer_clear(TH_BACK);

  /* quick way to avoid drawing if not bug enough */
  if (region->winy < 16) {
    return;
  }

  info_textview_update_rect(C, region);

  /* Works best with no view2d matrix set. */
  ui::view2d_view_ortho(v2d);

  info_textview_main(sinfo, region, CTX_wm_reports(C));

  /* reset view matrix */
  ui::view2d_view_restore(C);

  /* scrollers */
  ui::view2d_scrollers_draw(v2d, nullptr);
}

static void menu_window_setup(bScreen * /*screen*/, ScrArea *area, void *user_data)
{
  const auto &menu = *static_cast<const bke::ARegionRuntime::MenuWindow *>(user_data);
  /* The new temporary layout may contain an initial View3D, as for area duplication. */
  BKE_screen_area_free(area);
  area->spacetype = SPACE_INFO;
  area->butspacetype = 0;
  area->type = BKE_spacetype_from_id(SPACE_INFO);
  SpaceInfo *space = MEM_new<SpaceInfo>(__func__);
  space->spacetype = SPACE_INFO;
  BLI_addhead(&area->spacedata, reinterpret_cast<SpaceLink *>(space));

  ARegion *region = BKE_area_region_new();
  region->regiontype = RGN_TYPE_WINDOW;
  region->runtime->axismeld_menu = std::make_shared<const bke::ARegionRuntime::MenuWindow>(menu);
  BLI_addhead(&area->regionbase, region);
}

static bool menu_window_poll(bContext *C)
{
  wmWindow *win = CTX_wm_window(C);
  return win && win->runtime->ghostwin && WM_window_get_active_screen(win) &&
         WM_window_is_main_top_level(win) && !CTX_wm_manager(C)->runtime->is_interface_locked;
}

static wmOperatorStatus menu_window_invoke(bContext *C, wmOperator *op, const wmEvent *event)
{
  bke::ARegionRuntime::MenuWindow menu;
  menu.token = RNA_string_get(op->ptr, "token");
  menu.title = RNA_string_get(op->ptr, "title");
  if (menu.token.empty() || menu.token.size() > 128 || menu.title.empty() ||
      menu.title.size() > 255)
  {
    return OPERATOR_CANCELLED;
  }
  for (const unsigned char c : menu.token) {
    if (c < 33 || c > 126) {
      return OPERATOR_CANCELLED;
    }
  }
  for (const unsigned char c : menu.title) {
    if (c < 32 || c == 127) {
      return OPERATOR_CANCELLED;
    }
  }
  for (wmWindow &other : CTX_wm_manager(C)->windows) {
    const bScreen *screen = WM_window_get_active_screen(&other);
    if (!screen || !screen->temp) {
      continue;
    }
    for (const ScrArea &area : screen->areabase) {
      if (area.spacetype == SPACE_INFO) {
        const ARegion *region = BKE_area_find_region_type(&area, RGN_TYPE_WINDOW);
        if (region && region->runtime->axismeld_menu &&
            region->runtime->axismeld_menu->token == menu.token)
        {
          if (other.parent == CTX_wm_window(C) && other.runtime->ghostwin) {
            wm_window_raise(&other);
            return OPERATOR_FINISHED;
          }
          return OPERATOR_CANCELLED;
        }
      }
    }
  }

  wmWindow *parent = CTX_wm_window(C);
  WM_window_dpi_set_userdef(parent);
  const int width = int(RNA_int_get(op->ptr, "width") * UI_SCALE_FAC);
  const int height = int(RNA_int_get(op->ptr, "height") * UI_SCALE_FAC);
  const int x = event->xy[0], y = event->xy[1];
  const rcti rect = {x, x + width, y, y + height};

  /* WM_window_open switches the supplied context, also on its failure path. Keep the
   * caller's popup, Python override and current editor out of child initialization. */
  bContext *child_context = CTX_copy(C);
  bContext_PyState state;
  CTX_py_state_push(child_context, &state, nullptr);
  CTX_store_set(child_context, nullptr);
  CTX_wm_region_popup_set(child_context, nullptr);
  CTX_wm_window_set(child_context, parent);
  wmWindow *child = WM_window_open(child_context,
                                   menu.title.c_str(),
                                   &rect,
                                   SPACE_EMPTY,
                                   false,
                                   false,
                                   true,
                                   WIN_ALIGN_LOCATION_CENTER,
                                   menu_window_setup,
                                   &menu);
  CTX_py_state_pop(child_context, &state);
  CTX_free(child_context);
  WM_window_dpi_set_userdef(parent);
  return child ? OPERATOR_FINISHED : OPERATOR_CANCELLED;
}

static void WM_OT_axismeld_menu_window(wmOperatorType *ot)
{
  ot->name = "Tear Off Menu";
  ot->idname = "WM_OT_axismeld_menu_window";
  ot->description = "Open a temporary menu window";
  ot->flag = OPTYPE_INTERNAL;
  ot->poll = menu_window_poll;
  ot->invoke = menu_window_invoke;
  RNA_def_string(ot->srna, "token", nullptr, 0, "Token", "");
  RNA_def_string(ot->srna, "title", nullptr, 0, "Title", "");
  RNA_def_int(ot->srna, "width", 260, 160, 2048, "Width", "", 160, 2048);
  RNA_def_int(ot->srna, "height", 420, 100, 2048, "Height", "", 100, 2048);
}

static void info_operatortypes()
{
  WM_operatortype_append(WM_OT_axismeld_menu_window);
  WM_operatortype_append(FILE_OT_autopack_toggle);
  WM_operatortype_append(FILE_OT_pack_all);
  WM_operatortype_append(FILE_OT_pack_libraries);
  WM_operatortype_append(FILE_OT_unpack_all);
  WM_operatortype_append(FILE_OT_unpack_item);
  WM_operatortype_append(FILE_OT_unpack_libraries);

  WM_operatortype_append(FILE_OT_make_paths_relative);
  WM_operatortype_append(FILE_OT_make_paths_absolute);
  WM_operatortype_append(FILE_OT_report_missing_files);
  WM_operatortype_append(FILE_OT_find_missing_files);
  WM_operatortype_append(INFO_OT_reports_display_update);

  /* `info_report.cc` */
  WM_operatortype_append(INFO_OT_select_pick);
  WM_operatortype_append(INFO_OT_select_all);
  WM_operatortype_append(INFO_OT_select_box);

  WM_operatortype_append(INFO_OT_report_replay);
  WM_operatortype_append(INFO_OT_report_delete);
  WM_operatortype_append(INFO_OT_report_copy);
}

static void info_keymap(wmKeyConfig *keyconf)
{
  WM_keymap_ensure(keyconf, "Window", SPACE_EMPTY, RGN_TYPE_WINDOW);
  WM_keymap_ensure(keyconf, "Info", SPACE_INFO, RGN_TYPE_WINDOW);
}

/* add handlers, stuff you only do once or on area/region changes */
static void info_header_region_init(wmWindowManager * /*wm*/, ARegion *region)
{
  ED_region_header_init(region);
}

static void info_header_region_draw(const bContext *C, ARegion *region)
{
  ED_region_header(C, region);
}

static void info_main_region_listener(const wmRegionListenerParams *params)
{
  ARegion *region = params->region;
  const wmNotifier *wmn = params->notifier;

  if (region->runtime->axismeld_menu) {
    if (ELEM(wmn->category, NC_SCREEN, NC_WORKSPACE, NC_SCENE, NC_OBJECT, NC_GEOM, NC_ID,
             NC_ANIMATION, NC_WINDOW) ||
        (wmn->category == NC_SPACE && wmn->data != ND_SPACE_INFO_REPORT))
    {
      ED_region_tag_redraw(region);
    }
    return;
  }

  /* context changes */
  switch (wmn->category) {
    case NC_SPACE:
      if (wmn->data == ND_SPACE_INFO_REPORT) {
        /* redraw also but only for report view, could do less redraws by checking the type */
        ED_region_tag_redraw(region);
      }
      break;
  }
}

static void info_header_listener(const wmRegionListenerParams *params)
{
  ARegion *region = params->region;
  const wmNotifier *wmn = params->notifier;

  /* context changes */
  switch (wmn->category) {
    case NC_SCREEN:
      if (ELEM(wmn->data, ND_LAYER, ND_ANIMPLAY)) {
        ED_region_tag_redraw(region);
      }
      break;
    case NC_WM:
      if (wmn->data == ND_JOB) {
        ED_region_tag_redraw(region);
      }
      break;
    case NC_SCENE:
      if (wmn->data == ND_RENDER_RESULT) {
        ED_region_tag_redraw(region);
      }
      break;
    case NC_SPACE:
      if (wmn->data == ND_SPACE_INFO) {
        ED_region_tag_redraw(region);
      }
      break;
    case NC_ID:
      if (wmn->action == NA_RENAME) {
        ED_region_tag_redraw(region);
      }
      break;
  }
}

static void info_header_region_message_subscribe(const wmRegionMessageSubscribeParams *params)
{
  wmMsgBus *mbus = params->message_bus;
  ARegion *region = params->region;

  wmMsgSubscribeValue msg_sub_value_region_tag_redraw = {nullptr};
  msg_sub_value_region_tag_redraw.owner = region;
  msg_sub_value_region_tag_redraw.user_data = region;
  msg_sub_value_region_tag_redraw.notify = ED_region_do_msg_notify_tag_redraw;

  WM_msg_subscribe_rna_anon_prop(mbus, Window, view_layer, &msg_sub_value_region_tag_redraw);
  WM_msg_subscribe_rna_anon_prop(mbus, ViewLayer, name, &msg_sub_value_region_tag_redraw);
}

static void info_space_blend_write(BlendWriter *writer, SpaceLink *sl)
{
  writer->write_struct_cast<SpaceInfo>(sl);
}

void ED_spacetype_info()
{
  std::unique_ptr<SpaceType> st = std::make_unique<SpaceType>();
  ARegionType *art;

  st->spaceid = SPACE_INFO;
  STRNCPY_UTF8(st->name, "Info");

  st->create = info_create;
  st->free = info_free;
  st->init = info_init;
  st->duplicate = info_duplicate;
  st->operatortypes = info_operatortypes;
  st->keymap = info_keymap;
  st->blend_write = info_space_blend_write;

  /* regions: main window */
  art = MEM_new_zeroed<ARegionType>("spacetype info region");
  art->regionid = RGN_TYPE_WINDOW;
  art->keymapflag = ED_KEYMAP_UI | ED_KEYMAP_VIEW2D | ED_KEYMAP_FRAMES;

  art->init = info_main_region_init;
  art->layout = info_main_region_layout;
  art->draw = info_main_region_draw;
  art->listener = info_main_region_listener;

  BLI_addhead(&st->regiontypes, art);

  /* regions: header */
  art = MEM_new_zeroed<ARegionType>("spacetype info region");
  art->regionid = RGN_TYPE_HEADER;
  art->prefsizey = HEADERY;

  art->keymapflag = ED_KEYMAP_UI | ED_KEYMAP_VIEW2D | ED_KEYMAP_FRAMES | ED_KEYMAP_HEADER;
  art->listener = info_header_listener;
  art->message_subscribe = info_header_region_message_subscribe;
  art->init = info_header_region_init;
  art->draw = info_header_region_draw;

  BLI_addhead(&st->regiontypes, art);

  BKE_spacetype_register(std::move(st));
}

}  // namespace blender
