/* SPDX-FileCopyrightText: 2023 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup edscr
 */

#include <cstdlib>
#include <cstring>

#include <fmt/format.h>

#include "BLI_fileops.hh"
#include "BLI_listbase.hh"
#include "BLI_path_utils.hh"
#include "BLI_string.hh"
#include "BLI_string_utf8.hh"
#include "BLI_utildefines.hh"

#include "BKE_appdir.hh"
#include "BKE_blendfile.hh"
#include "BKE_context.hh"
#include "BKE_global.hh"
#include "BKE_idprop.hh"
#include "BKE_layer.hh"
#include "BKE_lib_id.hh"
#include "BKE_main.hh"
#include "BKE_screen.hh"
#include "BKE_workspace.hh"

#include "BLO_readfile.hh"

#include "DNA_screen_types.h"
#include "DNA_space_types.h"
#include "DNA_userdef_types.h"
#include "BLI_rect.hh"
#include "DNA_windowmanager_types.h"
#include "DNA_workspace_types.h"
#include "DNA_view3d_types.h"

#include "ED_axismeld_layout.hh"
#include "ED_datafiles.h"
#include "ED_object.hh"
#include "ED_screen.hh"

#include "RNA_access.hh"
#include "RNA_define.hh"

#include "UI_axismeld_dock.hh"
#include "UI_interface.hh"
#include "UI_interface_c.hh"
#include "UI_interface_layout.hh"
#include "UI_resources.hh"

#include "BLT_translation.hh"

#include "WM_api.hh"
#include "WM_tool_handoff.hh"
#include "WM_types.hh"

#include "screen_dock_state.hh"
#include "screen_intern.hh"

namespace blender {

/* -------------------------------------------------------------------- */
/** \name Workspace API
 *
 * \brief API for managing workspaces and their data.
 * \{ */

WorkSpace *ED_workspace_add(Main *bmain, const char *name)
{
  return BKE_workspace_add(bmain, name);
}

static bool workspace_is_axismeld(const WorkSpace &workspace)
{
  const IDProperty *tag = IDP_GetPropertyFromGroup_null(workspace.id.properties,
                                                       "axismeld_maya_layout");
  return tag && tag->type == IDP_INT && IDP_int_get(tag) == 1;
}

bool ED_axismeld_workspace_visible(const WorkSpace &workspace, const wmWindow *win)
{
  if (G.background || G.factory_startup) {
    return true;
  }
  if (U.flag & USER_AXISMELD_BLENDER_UI) {
    return !workspace_is_axismeld(workspace);
  }
  /* Keep native project workspaces accessible until the first AxisMeld layout is active. */
  return !win || !screen_maya_layout(win) || workspace_is_axismeld(workspace);
}

static bool workspace_same_group(const WorkSpace &a, const WorkSpace &b)
{
  return G.background || G.factory_startup || workspace_is_axismeld(a) == workspace_is_axismeld(b);
}

static void workspace_exit(WorkSpace *workspace, wmWindow *win)
{
  /* Scene pinning: Store whatever scene was active when leaving the workspace. It's reactivated
   * when the workspace gets reactivated as well. */
  if (workspace->flags & WORKSPACE_USE_PIN_SCENE) {
    workspace->pin_scene = WM_window_get_active_scene(win);
  }
  else {
    /* The active scene may have been changed. So also always update the unpinned scene to the
     * latest when leaving a workspace that has no scene pinning. */
    win->unpinned_scene = WM_window_get_active_scene(win);
  }
}

/**
 * State changes (old workspace to new workspace):
 * 1) unpinned -> pinned
 *    * Store current scene as the unpinned one (done in #workspace_exit()).
 *    * Change the current scene to the pinned one.
 * 2) pinned   -> pinned
 *    * Change the current scene to the new pinned one.
 * 3) pinned   -> unpinned
 *    * Change current scene back to the unpinned one
 * 4) unpinned -> unpinned
 *    * Make sure the unpinned scene is active.
 *
 * Note that the pin scene must also be updated when leaving a workspace with a pinned scene.
 * That's done separately via workspace_exit() above.
 */
static void workspace_scene_pinning_update(WorkSpace *workspace_new,
                                           const WorkSpace *workspace_old,
                                           bContext *C)
{
  wmWindow *win = CTX_wm_window(C);
  Main *bmain = CTX_data_main(C);
  Scene *active_scene = WM_window_get_active_scene(win);

  const bool is_new_pinned = (workspace_new->flags & WORKSPACE_USE_PIN_SCENE);
  const bool is_old_pinned = (workspace_old->flags & WORKSPACE_USE_PIN_SCENE);

  /* State changes 1 and 2. */
  if (is_new_pinned) {
    if (workspace_new->pin_scene && (workspace_new->pin_scene != active_scene)) {
      WM_window_set_active_scene(bmain, C, win, workspace_new->pin_scene);
      workspace_new->pin_scene = nullptr;
    }
  }
  /* State change 3 - Changing from workspace with pinned scene to unpinned scene. */
  else if (is_old_pinned) {
    if (win->unpinned_scene) {
      WM_window_set_active_scene(bmain, C, win, win->unpinned_scene);
    }
    else {
      /* When leaving a workspace where the pinning was just enabled, the unpinned scene wasn't set
       * yet. */
      win->unpinned_scene = active_scene;
    }
  }
  else {
    /* When leaving a workspace where the pinning was just disabled, we still want to restore the
     * unpinned scene. */
    if (win->unpinned_scene) {
      WM_window_set_active_scene(bmain, C, win, win->unpinned_scene);
    }
  }

  BLI_assert(WM_window_get_active_scene(win));
}

/**
 * Changes the object mode (if needed) to the one set in \a workspace_new.
 * Object mode is still stored on object level. In future it should all be workspace level instead.
 */
static void workspace_change_update(WorkSpace *workspace_new,
                                    WorkSpace *workspace_old,
                                    bContext *C,
                                    wmWindowManager *wm)
{
  workspace_scene_pinning_update(workspace_new, workspace_old, C);
  /* needs to be done before changing mode! (to ensure right context) */
  UNUSED_VARS(wm);
#if 0
  Object *ob_act = CTX_data_active_object(C);
  eObjectMode mode_old = workspace_old->object_mode;
  eObjectMode mode_new = workspace_new->object_mode;

  if (mode_old != mode_new) {
    ed::object::mode_set(C, mode_new);
  }
#endif
}

static WorkSpaceLayout *workspace_change_get_new_layout(Main *bmain,
                                                        WorkSpace *workspace_new,
                                                        wmWindow *win)
{
  WorkSpaceLayout *layout_new;

  /* ED_workspace_duplicate may have stored a layout to activate
   * once the workspace gets activated. */
  if (win->workspace_hook->temp_layout_store) {
    layout_new = win->workspace_hook->temp_layout_store;
  }
  else {
    layout_new = BKE_workspace_active_layout_for_workspace_get(win->workspace_hook, workspace_new);
    if (!layout_new) {
      layout_new = workspace_new->layouts.first();
    }
  }

  return workspace_find_unused_layout(bmain, workspace_new, layout_new, win);
}

static bool workspace_follows_parent(const WorkSpace *workspace_new, wmWindow *win)
{
  /* The parent has already stored the old scene and switched the entire
   * window family. A following floating editor must not overwrite the shared
   * pin with the scene the parent just activated. */
  return win->parent && win->parent->scene == win->scene &&
         WM_window_get_active_workspace(win->parent) == workspace_new &&
         screen_maya_layout(win->parent);
}

static bool workspace_change_tool_prepare(wmWindowManager *wm,
                                          wmWindow *win,
                                          WorkSpace *workspace_new,
                                          bScreen *screen_new,
                                          const bool follows_parent,
                                          const bool apply)
{
  const WorkSpace *workspace_old = WM_window_get_active_workspace(win);
  /* Resolve scene pinning before exiting the old workspace. Leaving an unpinned
   * workspace will set unpinned_scene to the current scene in workspace_exit(). */
  const Scene *target_scene = nullptr;
  if (workspace_new->flags & WORKSPACE_USE_PIN_SCENE) {
    target_scene = workspace_new->pin_scene;
  }
  else if (workspace_old->flags & WORKSPACE_USE_PIN_SCENE) {
    target_scene = win->unpinned_scene;
  }
  const bool changes_scene = !follows_parent && target_scene &&
                             target_scene != WM_window_get_active_scene(win);
  const bool changes_mode = workspace_old->object_mode != workspace_new->object_mode;
  if (!WM_modal_tool_workspace_change(wm, win, screen_new, changes_mode, changes_scene, apply)) {
    WM_global_report(RPT_WARNING,
                     "Finish or cancel the active cut before switching to this workspace");
    return false;
  }
  return true;
}

bool workspace_change_tool_test(Main *bmain,
                                wmWindowManager *wm,
                                wmWindow *win,
                                WorkSpace *workspace)
{
  WorkSpaceLayout *layout = workspace_change_get_new_layout(bmain, workspace, win);
  bScreen *screen = layout ? BKE_workspace_layout_screen_get(layout) : nullptr;
  return workspace_change_tool_prepare(
      wm, win, workspace, screen, workspace_follows_parent(workspace, win), false);
}

bool ED_workspace_change(WorkSpace *workspace_new, bContext *C, wmWindowManager *wm, wmWindow *win)
{
  Main *bmain = CTX_data_main(C);
  WorkSpace *workspace_old = WM_window_get_active_workspace(win);
  /* Check the destination when consuming the notifier. Newly built AxisMeld layouts are
   * tagged only after workspace_change_tool_test() succeeds. */
  if (workspace_old != workspace_new && !ED_axismeld_workspace_visible(*workspace_new, win)) {
    win->workspace_hook->temp_layout_store = nullptr;
    return false;
  }
  WorkSpaceLayout *layout_new = workspace_change_get_new_layout(bmain, workspace_new, win);
  bScreen *screen_new = layout_new ? BKE_workspace_layout_screen_get(layout_new) : nullptr;
  bScreen *screen_old = BKE_workspace_active_screen_get(win->workspace_hook);

  win->workspace_hook->temp_layout_store = nullptr;
  if (workspace_old == workspace_new) {
    /* Could also return true, everything that needs to be done was done (nothing :P),
     * but nothing changed */
    return false;
  }

  const bool follows_parent = workspace_follows_parent(workspace_new, win);
  if (!workspace_change_tool_prepare(wm, win, workspace_new, screen_new, follows_parent, true)) {
    return false;
  }
  if (!layout_new) {
    /* No free screen. Never append a duplicate to the target before a modal veto. */
    layout_new = ED_workspace_layout_duplicate(
        bmain, workspace_new, WM_window_get_active_layout(win), win);
    screen_new = BKE_workspace_layout_screen_get(layout_new);
  }

  if (follows_parent) {
    win->unpinned_scene = win->parent->unpinned_scene;
  }
  else {
    workspace_exit(workspace_old, win);
  }

  screen_change_prepare(screen_old, screen_new, bmain, C, win);

  if (screen_new == nullptr) {
    return false;
  }

  BKE_workspace_active_layout_set(win->workspace_hook, win->winid, workspace_new, layout_new);
  BKE_workspace_active_set(win->workspace_hook, workspace_new);

  /* update screen *after* changing workspace - which also causes the
   * actual screen change and updates context (including CTX_wm_workspace) */
  screen_change_update(C, win, screen_new);
  if (!follows_parent) {
    workspace_change_update(workspace_new, workspace_old, C, wm);
  }

  BLI_assert(CTX_wm_workspace(C) == workspace_new);
  WM_modal_tool_workspace_refresh(C);

  /* Automatic mode switching. */
  if (workspace_new->object_mode != workspace_old->object_mode) {
    const Object *object = nullptr;
    if (const Base *base = CTX_data_active_base(C)) {
      object = base->object;
      /* Behavior that depends on the active area is not expected in the context of workspace
       * switching, ignore the view-port even if it's available. */
      const View3D *v3d = nullptr;

      const bool base_visible = BKE_base_is_visible(v3d, base);
      if (!base_visible && object->mode == OB_MODE_OBJECT) {
        /* Set this to nullptr to indicate that the mode should not be switched. This matches
         * CTX_data_active_object behavior in the 3D Viewport. See `view3d_context` for more
         * details. */
        object = nullptr;
      }
    }

    if (object) {
      ed::object::mode_set(C, eObjectMode(workspace_new->object_mode));
    }
  }

  return true;
}

static void workspace_copy_sidebar_pages(const bScreen *source, bScreen *copy)
{
  if (!source || !copy || source == copy || source->areabase.count() != copy->areabase.count()) {
    return;
  }
  const ScrArea *src = source->areabase.first();
  for (ScrArea &dst : copy->areabase) {
    screen_dock_copy_sidebar_pages(*src, dst);
    src = src->next;
  }
}

WorkSpace *ED_workspace_duplicate(WorkSpace *workspace_old, Main *bmain, wmWindow *win)
{
  WorkSpaceLayout *layout_active_old = BKE_workspace_active_layout_get(win->workspace_hook);
  WorkSpace *workspace_new = id_cast<WorkSpace *>(BKE_id_copy(bmain, &workspace_old->id));

  /* Try to keep active the layout from the new workspace matching the current active one from
   * the old workspace. */
  WorkSpaceLayout *layout_old = workspace_old->layouts.first();
  WorkSpaceLayout *layout_new = workspace_new->layouts.first();
  const bool maya = workspace_is_axismeld(*workspace_old);
  for (; layout_old && layout_new; layout_old = layout_old->next, layout_new = layout_new->next) {
    if (maya) {
      workspace_copy_sidebar_pages(layout_old->screen, layout_new->screen);
    }
    if (layout_old == layout_active_old) {
      win->workspace_hook->temp_layout_store = layout_new;
    }
  }
  return workspace_new;
}

bool ED_workspace_delete(WorkSpace *workspace, Main *bmain, bContext *C, wmWindowManager *wm)
{
  if (bmain->workspaces.is_single()) {
    return false;
  }

  Vector<ID *> ordered = BKE_id_ordered_list(
      reinterpret_cast<const ListBaseT<ID> *>(&bmain->workspaces));
  /* Recheck after earlier queued deletions. Never use a hidden layout as the replacement. */
  ordered.remove_if([&](ID *id) {
    return !workspace_same_group(*workspace, *id_cast<WorkSpace *>(id));
  });
  if (ordered.size() < 2) {
    return false;
  }
  const int index = ordered.first_index_of(&workspace->id);

  WorkSpace *new_active = reinterpret_cast<WorkSpace *>(index == 0 ? ordered[1] :
                                                                     ordered[index - 1]);

  for (wmWindow &win : wm->windows) {
    WorkSpace *workspace_active = WM_window_get_active_workspace(&win);
    if (workspace_active == workspace && !ED_workspace_change(new_active, C, wm, &win)) {
      /* A blocked compatibility layout must not leave a window pointing at freed data. */
      return false;
    }
  }

  /* Also delete managed screens if they have no other users. */
  for (WorkSpaceLayout &layout : workspace->layouts) {
    bScreen *screen = layout.screen;
    /* Freeing the last user unlinks the ID from Main. Clear our reference first
     * so that the unlink traversal cannot decrement this same user again. */
    layout.screen = nullptr;
    BKE_id_free_us(bmain, screen);
  }

  BKE_id_free(bmain, &workspace->id);
  return true;
}

void ED_workspace_scene_data_sync(WorkSpaceInstanceHook *hook, Scene *scene)
{
  bScreen *screen = BKE_workspace_active_screen_get(hook);
  BKE_screen_view3d_scene_sync(screen, scene);
}

/** \} Workspace API */

/* -------------------------------------------------------------------- */
/** \name Workspace Operators
 * \{ */

static WorkSpace *workspace_context_get(bContext *C)
{
  ID *id = ui::context_active_but_get_tab_ID(C);
  if (id && GS(id->name) == ID_WS) {
    return id_cast<WorkSpace *>(id);
  }

  return CTX_wm_workspace(C);
}

static bool workspace_context_poll(bContext *C)
{
  const WorkSpace *workspace = workspace_context_get(C);
  return workspace && ED_axismeld_workspace_visible(*workspace, CTX_wm_window(C));
}

static bool workspace_delete_poll(bContext *C)
{
  const WorkSpace *workspace = workspace_context_get(C);
  if (!workspace || !ED_axismeld_workspace_visible(*workspace, CTX_wm_window(C))) {
    return false;
  }
  for (const WorkSpace &candidate : CTX_data_main(C)->workspaces) {
    if (&candidate != workspace && workspace_same_group(*workspace, candidate)) {
      return true;
    }
  }
  return false;
}

static wmOperatorStatus workspace_maya_exec(bContext *C, wmOperator *op)
{
  Main *bmain = CTX_data_main(C);
  wmWindow *win = CTX_wm_window(C);
  if (!win || win->parent || !STREQ(U.keyconfigstr, "AxisMeld_Maya_2026") ||
      (!G.factory_startup && (U.flag & USER_AXISMELD_BLENDER_UI)))
  {
    return OPERATOR_CANCELLED;
  }
  /* During a release change startup.blend can contain old tagged screens.
   * Keep their data, but build the same initial screen as a clean install. */
  if (!RNA_boolean_get(op->ptr, "fresh")) {
    for (WorkSpace &workspace : bmain->workspaces) {
      if (workspace_is_axismeld(workspace)) {
        WM_event_add_notifier(C, NC_SCREEN | ND_WORKSPACE_SET, &workspace);
        return OPERATOR_FINISHED;
      }
    }
  }
  const rcti rect = screen_factory_layout_rect(win);
  const int width = BLI_rcti_size_x(&rect);
  const int height = BLI_rcti_size_y(&rect);
  if (width < 480 * UI_SCALE_FAC || height < 300 * UI_SCALE_FAC) {
    return OPERATOR_CANCELLED;
  }

  /* Build a separate layout. No area or region from the old screen is moved. */
  WorkSpace *workspace = ED_workspace_add(bmain, "Maya");
  bScreen *screen = screen_add(bmain, "Maya", &rect);
  BKE_workspace_layout_add(bmain, *workspace, *screen, "Maya");
  ScrArea *view = screen->areabase.first();
  ScrArea *time = area_split(win, screen, view, SCREEN_AXIS_H,
                             std::min(0.21f, 94.0f * UI_SCALE_FAC / height));
  ScrArea *outline = area_split(win, screen, view, SCREEN_AXIS_V,
                                std::min(0.28f, 266.0f * UI_SCALE_FAC / width));
  /* Keep a real, independently discoverable Properties area. Region layout and
   * panel registration stay entirely in Blender's Properties space. */
  const int body_width = view->v4->vec.x - view->v1->vec.x;
  const float properties_width = std::min(281.0f * UI_SCALE_FAC, width / 3.0f);
  ScrArea *properties = time && outline && body_width > 0 ?
                            area_split(win,
                                       screen,
                                       view,
                                       SCREEN_AXIS_V,
                                       std::max(0.54f, 1.0f - properties_width / body_width)) :
                            nullptr;
  if (!properties) {
    /* Unpublished, still untagged, and possibly the only workspace without a marker. */
    BKE_workspace_remove(bmain, workspace);
    return OPERATOR_CANCELLED;
  }
  auto setup = [&](ScrArea *area, const eSpace_Type type) {
    area->spacetype = type;
    area->type = BKE_spacetype_from_id(type);
    screen_area_spacelink_add(WM_window_get_active_scene(win), area, type);
  };
  setup(view, SPACE_VIEW3D);
  setup(outline, SPACE_OUTLINER);
  screen_dock_add_outliner_tool(outline, view, WM_window_get_active_scene(win));
  setup(properties, SPACE_PROPERTIES);
  BKE_area_find_region_type(properties, RGN_TYPE_NAV_BAR)->alignment = RGN_ALIGN_RIGHT;
  /* Only the initial filter changes. The native Visible Tabs popup can restore Tool. */
  auto &props = *properties->spacedata.first_as<SpaceProperties>();
  props.visible_tabs &= ~(1u << BCONTEXT_TOOL);
  props.mainb = props.mainbuser = BCONTEXT_AXISMELD_CHANNEL;
  ARegion &body = *BKE_area_find_region_type(properties, RGN_TYPE_WINDOW);
  ui::channel_split_set(body, ui::channel_layer_split_default);
  ui::channel_modifier_split_set(body, ui::channel_modifier_split_default);
  setup(time, SPACE_ACTION);
  time->type->space_subtype_set(time, SACTCONT_TIMELINE);
  for (ARegion &region : time->regionbase) {
    if (region.regiontype == RGN_TYPE_CHANNELS) {
      region.flag |= RGN_FLAG_HIDDEN;
    }
    if (region.regiontype == RGN_TYPE_HEADER) {
      region.alignment = RGN_ALIGN_TOP;
    }
  }
  for (ARegion &region : view->regionbase) {
    if (region.regiontype == RGN_TYPE_UI) {
      region.sizex = std::min(UI_SIDEBAR_PANEL_WIDTH, int(width / UI_SCALE_FAC / 3));
      region.flag |= RGN_FLAG_HIDDEN;
      auto *tab = MEM_new<PanelCategoryStack>(__func__);
      STRNCPY_UTF8(tab->idname, "Modeling Toolkit");
      BLI_addhead(&region.panels_category_active, tab);
    }
    if (region.regiontype == RGN_TYPE_TOOL_HEADER) {
      region.flag &= ~(RGN_FLAG_HIDDEN | RGN_FLAG_HIDDEN_BY_USER);
    }
  }
  /* The collapsed sidebar's native toggle belongs below both header rows. */
  ARegion *tools = BKE_area_find_region_type(view, RGN_TYPE_TOOL_HEADER);
  BLI_remlink(&view->regionbase, tools);
  BLI_addhead(&view->regionbase, tools);
  auto *rv3d = static_cast<RegionView3D *>(
      BKE_area_find_region_type(view, RGN_TYPE_WINDOW)->regiondata);
  /* An elevated, three-quarter perspective into the Z-up scene. */
  const float orbit[4] = {0.800103f, -0.461940f, 0.191342f, 0.331414f};
  std::copy_n(orbit, 4, rv3d->viewquat);
  rv3d->dist = 18.0f;
  IDP_AddToGroup(IDP_EnsureProperties(&workspace->id), IDP_NewInt(1, "axismeld_maya_layout"));
  WM_event_add_notifier(C, NC_SCREEN | ND_WORKSPACE_SET, workspace);
  return OPERATOR_FINISHED;
}

static void WORKSPACE_OT_axismeld_maya(wmOperatorType *ot)
{
  ot->name = "Maya Workspace";
  ot->description = "Open a dedicated Maya layout without replacing any existing workspace";
  ot->idname = "WORKSPACE_OT_axismeld_maya";
  ot->exec = workspace_maya_exec;
  ot->flag = OPTYPE_INTERNAL;
  PropertyRNA *prop = RNA_def_boolean(
      ot->srna, "fresh", false, "Fresh Layout", "Create the current release's default screen");
  RNA_def_property_flag(prop, PROP_HIDDEN | PROP_SKIP_SAVE);
}

static wmOperatorStatus workspace_new_exec(bContext *C, wmOperator * /*op*/)
{
  Main *bmain = CTX_data_main(C);
  wmWindow *win = CTX_wm_window(C);
  WorkSpace *workspace = workspace_context_get(C);

  workspace = ED_workspace_duplicate(workspace, bmain, win);

  WM_event_add_notifier(C, NC_SCREEN | ND_WORKSPACE_SET, workspace);

  return OPERATOR_FINISHED;
}

static void WORKSPACE_OT_duplicate(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "New Workspace";
  ot->description = "Add a new workspace";
  ot->idname = "WORKSPACE_OT_duplicate";

  /* API callbacks. */
  ot->poll = workspace_context_poll;
  ot->exec = workspace_new_exec;
}

static wmOperatorStatus workspace_delete_exec(bContext *C, wmOperator * /*op*/)
{
  WorkSpace *workspace = workspace_context_get(C);
  WM_event_add_notifier(C, NC_SCREEN | ND_WORKSPACE_DELETE, workspace);
  WM_event_add_notifier(C, NC_WINDOW, nullptr);

  return OPERATOR_FINISHED;
}

static void WORKSPACE_OT_delete(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Delete Workspace";
  ot->description = "Delete the active workspace";
  ot->idname = "WORKSPACE_OT_delete";

  /* API callbacks. */
  ot->poll = workspace_delete_poll;
  ot->exec = workspace_delete_exec;
}

static wmOperatorStatus workspace_delete_all_others_exec(bContext *C, wmOperator * /*op*/)
{
  Main *bmain = CTX_data_main(C);
  WorkSpace *workspace = workspace_context_get(C);

  for (WorkSpace &ws : bmain->workspaces) {
    if (&ws != workspace && workspace_same_group(*workspace, ws)) {
      WM_event_add_notifier(C, NC_SCREEN | ND_WORKSPACE_DELETE, &ws);
      WM_event_add_notifier(C, NC_WINDOW, nullptr);
    }
  }

  return OPERATOR_FINISHED;
}

static void WORKSPACE_OT_delete_all_others(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Delete Other Workspaces";
  ot->description = "Delete all workspaces except this one";
  ot->idname = "WORKSPACE_OT_delete_all_others";

  /* api callbacks */
  ot->poll = workspace_delete_poll;
  ot->exec = workspace_delete_all_others_exec;
}

static wmOperatorStatus workspace_append_activate_exec(bContext *C, wmOperator *op)
{
  Main *bmain = CTX_data_main(C);
  char idname[MAX_ID_NAME - 2], filepath[FILE_MAX];

  if (!RNA_struct_property_is_set(op->ptr, "idname") ||
      !RNA_struct_property_is_set(op->ptr, "filepath"))
  {
    return OPERATOR_CANCELLED;
  }
  RNA_string_get(op->ptr, "idname", idname);
  RNA_string_get(op->ptr, "filepath", filepath);
  /* Not expected, but a blank filename causes an assert
   * (trips up the "importing from self" assert as both paths are blank). */
  if (idname[0] == '\0' || filepath[0] == '\0') {
    return OPERATOR_CANCELLED;
  }

  WorkSpace *appended_workspace = nullptr;
  /* NOTE: Need to check `filepath`, in the rare case where the usual source of work-spaces
   * (the startup blend-file) is the one currently open (see #144305). */
  const char *blendfile_path = BKE_main_blendfile_path(bmain);
  if ((blendfile_path[0] != '\0') && (BLI_path_cmp(blendfile_path, filepath) == 0)) {
    appended_workspace = reinterpret_cast<WorkSpace *>(
        BKE_libblock_find_name(bmain, ID_WS, idname, nullptr));
    if (appended_workspace) {
      /* Copy, to mimic behavior when appending from another file (which always creates a new copy
       * of the data). */
      appended_workspace = ED_workspace_duplicate(appended_workspace, bmain, CTX_wm_window(C));
    }
  }
  else {
    appended_workspace = reinterpret_cast<WorkSpace *>(
        WM_file_append_datablock(bmain,
                                 CTX_data_scene(C),
                                 CTX_data_view_layer(C),
                                 CTX_wm_view3d(C),
                                 filepath,
                                 ID_WS,
                                 idname,
                                 BLO_LIBLINK_APPEND_RECURSIVE));
  }

  if (appended_workspace) {
    /* Translate workspace name, unless it was taken from current blendfile. */
    if (BLT_translate_new_dataname()) {
      BKE_libblock_rename(
          *bmain, appended_workspace->id, CTX_DATA_(BLT_I18NCONTEXT_ID_WORKSPACE, idname));
    }

    /* Set defaults. */
    BLO_update_defaults_workspace(appended_workspace, nullptr);

    /* Reorder to last position. */
    BKE_id_reorder(reinterpret_cast<const ListBaseT<ID> *>(&bmain->workspaces),
                   &appended_workspace->id,
                   nullptr,
                   true);

    /* Changing workspace changes context. Do delayed! */
    WM_event_add_notifier(C, NC_SCREEN | ND_WORKSPACE_SET, appended_workspace);

    return OPERATOR_FINISHED;
  }

  return OPERATOR_CANCELLED;
}

static void WORKSPACE_OT_append_activate(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Append and Activate Workspace";
  ot->description = "Append a workspace and make it the active one in the current window";
  ot->idname = "WORKSPACE_OT_append_activate";

  /* API callbacks. */
  ot->exec = workspace_append_activate_exec;

  PropertyRNA *prop;
  RNA_def_string(ot->srna,
                 "idname",
                 nullptr,
                 MAX_ID_NAME - 2,
                 "Identifier",
                 "Name of the workspace to append and activate");
  prop = RNA_def_string(
      ot->srna, "filepath", nullptr, FILE_MAX, "Filepath", "Path to the library");
  RNA_def_property_subtype(prop, PROP_FILEPATH);
  RNA_def_property_flag(prop, PROP_PATH_SUPPORTS_BLEND_RELATIVE);
}

static WorkspaceConfigFileData *workspace_config_file_read(const char *app_template)
{
  const std::optional<std::string> cfgdir = BKE_appdir_folder_id(BLENDER_USER_CONFIG,
                                                                 app_template);
  char startup_file_path[FILE_MAX] = {0};

  if (cfgdir.has_value()) {
    BLI_path_join(
        startup_file_path, sizeof(startup_file_path), cfgdir->c_str(), BLENDER_STARTUP_FILE);
  }

  bool has_path = BLI_exists(startup_file_path);
  return (has_path) ? BKE_blendfile_workspace_config_read(startup_file_path, nullptr, 0, nullptr) :
                      nullptr;
}

static WorkspaceConfigFileData *workspace_system_file_read(const char *app_template)
{
  if (app_template == nullptr) {
    return BKE_blendfile_workspace_config_read(
        nullptr, datatoc_startup_blend, datatoc_startup_blend_size, nullptr);
  }

  char template_dir[FILE_MAX];
  if (!BKE_appdir_app_template_id_search(app_template, template_dir, sizeof(template_dir))) {
    return nullptr;
  }

  char startup_file_path[FILE_MAX];
  BLI_path_join(startup_file_path, sizeof(startup_file_path), template_dir, BLENDER_STARTUP_FILE);

  bool has_path = BLI_exists(startup_file_path);
  return (has_path) ? BKE_blendfile_workspace_config_read(startup_file_path, nullptr, 0, nullptr) :
                      nullptr;
}

static void workspace_append_button(ui::Layout &layout,
                                    wmOperatorType *ot_append,
                                    const WorkSpace *workspace,
                                    const Main *from_main)
{
  const ID *id = id_cast<ID *>(const_cast<WorkSpace *>(workspace));
  const char *filepath = from_main->filepath;

  if (filepath[0] == '\0') {
    filepath = BLO_EMBEDDED_STARTUP_BLEND;
  }

  BLI_assert(STREQ(ot_append->idname, "WORKSPACE_OT_append_activate"));

  PointerRNA opptr;
  opptr = layout.op(ot_append,
                    CTX_DATA_(BLT_I18NCONTEXT_ID_WORKSPACE, workspace->id.name + 2),
                    ICON_NONE,
                    wm::OpCallContext::ExecDefault,
                    UI_ITEM_NONE);
  RNA_string_set(&opptr, "idname", id->name + 2);
  RNA_string_set(&opptr, "filepath", filepath);
}

static void workspace_add_menu(bContext *C, ui::Layout *layout, void *template_v)
{
  const wmWindow *win = CTX_wm_window(C);
  const std::string *app_template_str = static_cast<const std::string *>(template_v);
  const char *app_template = app_template_str ? app_template_str->c_str() : nullptr;
  bool has_startup_items = false;

  wmOperatorType *ot_append = WM_operatortype_find("WORKSPACE_OT_append_activate", true);
  WorkspaceConfigFileData *startup_config = workspace_config_file_read(app_template);
  WorkspaceConfigFileData *builtin_config = workspace_system_file_read(app_template);

  if (startup_config) {
    for (WorkSpace &workspace : startup_config->workspaces) {
      if (!ED_axismeld_workspace_visible(workspace, win)) {
        continue;
      }
      ui::Layout &row = layout->row(false);
      workspace_append_button(row, ot_append, &workspace, startup_config->main);
      has_startup_items = true;
    }
  }

  if (builtin_config) {
    bool has_title = false;

    for (WorkSpace &workspace : builtin_config->workspaces) {
      if (!ED_axismeld_workspace_visible(workspace, win)) {
        continue;
      }
      if (startup_config) {
        const auto *saved = static_cast<const WorkSpace *>(
            BLI_findstring(&startup_config->workspaces, workspace.id.name, offsetof(ID, name)));
        /* A hidden, renamed workspace must not shadow the factory Layout. */
        if (saved && ED_axismeld_workspace_visible(*saved, win)) {
          continue;
        }
      }

      if (!has_title) {
        if (has_startup_items) {
          layout->separator();
        }
        has_title = true;
      }

      ui::Layout &row = layout->row(false);
      workspace_append_button(row, ot_append, &workspace, builtin_config->main);
    }
  }

  if (startup_config) {
    BKE_blendfile_workspace_config_data_free(startup_config);
  }
  if (builtin_config) {
    BKE_blendfile_workspace_config_data_free(builtin_config);
  }
}

static void workspace_add_menu_draw(ui::Layout &layout)
{
  {
    PointerRNA props = layout.op("WM_OT_search_single_menu",
                                 "Search...",
                                 ICON_VIEWZOOM,
                                 wm::OpCallContext::InvokeDefault,
                                 UI_ITEM_NONE);
    RNA_string_set(&props, "menu_idname", "WORKSPACE_MT_add");
  }
  layout.separator();

  layout.menu_fn(IFACE_("General"), ICON_NONE, workspace_add_menu, nullptr);

  ListBaseT<LinkData> templates;
  BKE_appdir_app_templates(&templates);

  for (LinkData &link : templates) {
    char *app_template = static_cast<char *>(link.data);
    char display_name[FILE_MAX];

    BLI_path_to_display_name(display_name, sizeof(display_name), IFACE_(app_template));

    layout.menu_fn_argN_free(display_name,
                             ICON_NONE,
                             workspace_add_menu,
                             MEM_new<std::string>(__func__, app_template),
                             ui::but_func_argN_free<std::string>,
                             ui::but_func_argN_copy<std::string>);
    MEM_delete(app_template);
  }

  templates.free_no_destruct();

  layout.separator();
  layout.op("WORKSPACE_OT_duplicate",
            CTX_IFACE_(BLT_I18NCONTEXT_OPERATOR_DEFAULT, "Duplicate Current"),
            ICON_DUPLICATE);
}

static void workspace_add_menu_register()
{
  MenuType *mt = MEM_new_zeroed<MenuType>("workspace_add_invoke");
  STRNCPY_UTF8(mt->idname, "WORKSPACE_MT_add");
  STRNCPY_UTF8(mt->label, N_("Add Workspace"));
  mt->flag = MenuTypeFlag::SearchOnKeyPress;
  mt->draw = [](const bContext * /*C*/, Menu *menu) {
    ui::Layout &layout = *menu->layout;
    workspace_add_menu_draw(layout);
  };

  WM_menutype_add(mt);
}

static wmOperatorStatus workspace_add_invoke(bContext *C,
                                             wmOperator * /*op*/,
                                             const wmEvent * /*event*/)
{
  WM_menu_name_call(C, "WORKSPACE_MT_add", wm::OpCallContext::InvokeDefault);
  return OPERATOR_INTERFACE;
}

static void WORKSPACE_OT_add(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Add Workspace";
  ot->description =
      "Add a new workspace by duplicating the current one or appending one "
      "from the user configuration";
  ot->idname = "WORKSPACE_OT_add";

  /* API callbacks. */
  ot->invoke = workspace_add_invoke;
}

static wmOperatorStatus workspace_reorder_to_back_exec(bContext *C, wmOperator * /*op*/)
{
  Main *bmain = CTX_data_main(C);
  WorkSpace *workspace = workspace_context_get(C);

  BKE_id_reorder(
      reinterpret_cast<const ListBaseT<ID> *>(&bmain->workspaces), &workspace->id, nullptr, true);
  WM_event_add_notifier(C, NC_WINDOW, nullptr);

  return OPERATOR_INTERFACE;
}

static void WORKSPACE_OT_reorder_to_back(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Workspace Reorder to Back";
  ot->description = "Reorder workspace to be last in the list";
  ot->idname = "WORKSPACE_OT_reorder_to_back";

  /* API callbacks. */
  ot->poll = workspace_context_poll;
  ot->exec = workspace_reorder_to_back_exec;
}

static wmOperatorStatus workspace_reorder_to_front_exec(bContext *C, wmOperator * /*op*/)
{
  Main *bmain = CTX_data_main(C);
  WorkSpace *workspace = workspace_context_get(C);

  BKE_id_reorder(
      reinterpret_cast<const ListBaseT<ID> *>(&bmain->workspaces), &workspace->id, nullptr, false);
  WM_event_add_notifier(C, NC_WINDOW, nullptr);

  return OPERATOR_INTERFACE;
}

static void WORKSPACE_OT_reorder_to_front(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Workspace Reorder to Front";
  ot->description = "Reorder workspace to be first in the list";
  ot->idname = "WORKSPACE_OT_reorder_to_front";

  /* API callbacks. */
  ot->poll = workspace_context_poll;
  ot->exec = workspace_reorder_to_front_exec;
}

static wmOperatorStatus workspace_scene_pin_toggle_exec(bContext *C, wmOperator * /*op*/)
{
  WorkSpace *workspace = workspace_context_get(C);

  /* Trivial. The operator is only needed to display a superimposed extra icon, which
   * requires an operator. */
  workspace->flags ^= WORKSPACE_USE_PIN_SCENE;

  WM_event_add_notifier(C, NC_WORKSPACE, nullptr);

  return OPERATOR_FINISHED;
}

static void WORKSPACE_OT_scene_pin_toggle(wmOperatorType *ot)
{
  /* identifiers */
  ot->name = "Pin Scene to Workspace";
  ot->description =
      "Remember the last used scene for the current workspace and switch to it whenever this "
      "workspace is activated again";
  ot->idname = "WORKSPACE_OT_scene_pin_toggle";

  /* API callbacks. */
  ot->poll = workspace_context_poll;
  ot->exec = workspace_scene_pin_toggle_exec;

  ot->flag = OPTYPE_INTERNAL;
}

void ED_operatortypes_workspace()
{
  workspace_add_menu_register();

  WM_operatortype_append(WORKSPACE_OT_axismeld_maya);
  WM_operatortype_append(WORKSPACE_OT_axismeld_capture);
  WM_operatortype_append(WORKSPACE_OT_axismeld_toolbox);
  WM_operatortype_append(WORKSPACE_OT_axismeld_layout);
  WM_operatortype_append(WORKSPACE_OT_duplicate);
  WM_operatortype_append(WORKSPACE_OT_delete);
  WM_operatortype_append(WORKSPACE_OT_delete_all_others);
  WM_operatortype_append(WORKSPACE_OT_add);
  WM_operatortype_append(WORKSPACE_OT_append_activate);
  WM_operatortype_append(WORKSPACE_OT_reorder_to_back);
  WM_operatortype_append(WORKSPACE_OT_reorder_to_front);
  WM_operatortype_append(WORKSPACE_OT_scene_pin_toggle);
}

/** \} Workspace Operators */

}  // namespace blender
